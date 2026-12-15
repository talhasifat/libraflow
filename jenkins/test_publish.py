"""Offline publishing regressions. No registry writes, login or image builds."""
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import publish

REV = "a" * 40
REGISTRY = "123456789012.dkr.ecr.us-east-2.amazonaws.com"
REPO = "trainee-30260-libraflow-ecr-book-service"
TAG = "git-" + REV
CONFIG = "sha256:" + "b" * 64
OTHER = "sha256:" + "c" * 64
MEDIA = "application/vnd.oci.image.manifest.v1+json"
RAW = json.dumps({"schemaVersion": 2, "mediaType": MEDIA,
                  "config": {"digest": CONFIG}, "layers": [{"digest": OTHER}]}, indent=2)
MANIFEST = "sha256:" + hashlib.sha256(RAW.encode()).hexdigest()


def image(repo=REPO, tag=TAG):
    return dict(registryId=REGISTRY.split(".")[0], repositoryName=repo,
                imageId=dict(imageTag=tag, imageDigest=MANIFEST),
                imageManifest=RAW, imageManifestMediaType=MEDIA)


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.reports = Path(tmp.name)
        self.select(["book-service"])
        self.labels = {"org.opencontainers.image.revision": REV, "org.opencontainers.image.source": publish.SOURCE}
        self.local = {"Id": MANIFEST, "Config": {"Labels": self.labels},
                      "Descriptor": {"digest": MANIFEST, "mediaType": MEDIA,
                                     "annotations": {"config.digest": CONFIG}}}
        self.remote = {(REPO, TAG): image()}
        self.mutability = "IMMUTABLE"
        self.writes = []
        self.commands = self.enterContext(patch("publish.subprocess"))
        self.commands.check_output.side_effect = self.read
        self.commands.run.side_effect = self.write

    def select(self, services):
        (self.reports / "selection.json").write_text(json.dumps(dict(head=REV, build=services)))
        (self.reports / "build.list").write_text("".join(s + "\n" for s in services))
        for svc in services:
            (self.reports / (svc + ".iid")).write_text(MANIFEST + "\n")

    def read(self, cmd):
        if cmd[:3] == ["docker", "image", "inspect"]:
            return json.dumps([self.local])
        self.assertEqual(cmd[:2], ["aws", "ecr"])
        repo = cmd[cmd.index("--repository-name" if cmd[2] == "batch-get-image" else "--repository-names") + 1]
        if cmd[2] == "describe-repositories":
            return json.dumps({"repositories": [dict(repositoryUri=f"{REGISTRY}/{repo}",
                                                     imageTagMutability=self.mutability)]})
        self.assertEqual(cmd[2], "batch-get-image")
        tag = cmd[cmd.index("--image-ids") + 1].removeprefix("imageTag=")
        if (repo, tag) in self.remote:
            return json.dumps(dict(images=[self.remote[repo, tag]], failures=[]))
        return json.dumps(dict(images=[], failures=[dict(failureCode="ImageNotFound", imageId=dict(imageTag=tag))]))

    def write(self, cmd, check):
        self.assertTrue(check)
        self.assertEqual(cmd[0], "docker")
        self.writes.append(cmd)
        if cmd[1] == "tag":
            self.assertEqual(cmd[2], MANIFEST)
            return
        self.assertEqual(cmd[1], "push")
        repo, tag = cmd[2].split("/", 1)[1].split(":")
        self.assertNotIn((repo, tag), self.remote)
        self.remote[repo, tag] = image(repo, tag)

    def attempt(self):
        publish.main(REV, REGISTRY, self.reports)
        return [json.loads(row) for row in (self.reports / "release.jsonl").read_text().splitlines()]

    def test_existing_manifest_id_and_distinct_config(self):
        row, = self.attempt()
        self.assertNotEqual(MANIFEST, CONFIG)
        self.assertEqual(row, dict(commit=REV, service="book-service", tag=f"{REGISTRY}/{REPO}:{TAG}",
                                   digest=MANIFEST, configDigest=CONFIG))
        self.assertFalse(self.writes)

    def test_manifest_binds_config_even_without_annotation(self):
        del self.local["Descriptor"]["annotations"]
        self.assertEqual(self.attempt()[0]["configDigest"], CONFIG)
        self.remote[REPO, TAG]["imageManifest"] = RAW.replace(CONFIG, OTHER)
        with self.assertRaisesRegex(ValueError, "manifest differs"):
            self.attempt()
        self.assertFalse(self.writes)

    def test_config_id_with_typed_manifest(self):
        self.local["Id"] = CONFIG
        (self.reports / "book-service.iid").write_text(CONFIG)
        self.assertEqual(self.attempt()[0]["digest"], MANIFEST)

    def test_reject_wrong_immutable_content_or_origin(self):
        altered = RAW.replace(OTHER, CONFIG)
        for field, value in [
            ("registryId", "000000000000"), ("repositoryName", REPO + "-other"),
            ("imageId", dict(imageDigest=MANIFEST, imageTag=TAG + "-other")),
            ("imageId", dict(imageDigest=OTHER, imageTag=TAG)),
            ("imageManifest", altered), ("imageManifestMediaType", "application/vnd.oci.image.index.v1+json")
        ]:
            with self.subTest(field=field, value=value):
                self.remote[REPO, TAG] = {**image(), field: value}
                with self.assertRaises(ValueError):
                    self.attempt()
        self.remote[REPO, TAG] = image()
        self.local["Descriptor"]["annotations"]["config.digest"] = OTHER
        with self.assertRaisesRegex(ValueError, "config mismatch"):
            self.attempt()
        self.assertFalse(self.writes)

    def test_changed_candidate_or_revision_never_pushed(self):
        self.remote.clear()
        for field in self.labels:
            with self.subTest(field=field), patch.dict(self.labels, {field: "wrong"}):
                with self.assertRaisesRegex(ValueError, "source or revision"):
                    self.attempt()
        self.local["Id"] = OTHER
        with self.assertRaisesRegex(ValueError, "local image changed"):
            self.attempt()
        with self.assertRaisesRegex(ValueError, "revision differs"):
            publish.main("f" * 40, REGISTRY, self.reports)
        self.assertFalse(self.writes)

    def test_missing_tag_requires_unambiguous_lookup_and_immutable_repo(self):
        self.mutability = "MUTABLE"
        with self.assertRaisesRegex(ValueError, "mutable repository"):
            self.attempt()
        for response in [
            dict(images=[], failures=[]), dict(images=[image(), image()], failures=[]),
            dict(images=[None], failures=[]),
            dict(images=[], failures=[dict(failureCode="ImageNotFound", imageId=dict(imageTag="wrong"))]),
            dict(images=[], failures=[dict(failureCode="AccessDenied")]),
            dict(images=[image()], failures=[dict(failureCode="ImageNotFound")])
        ]:
            with self.subTest(response=response), patch("publish.aws", return_value=response):
                with self.assertRaises(ValueError):
                    publish.lookup(REPO, TAG)
        self.assertFalse(self.writes)

    def test_partial_retry_reuses_book_and_recovers_lost_push_ack(self):
        self.select(["book-service", "frontend", "loan-export"])
        def interrupted(cmd, check):
            self.write(cmd, check)
            if cmd[1] == "push":
                raise OSError("lost acknowledgement")
        self.commands.run.side_effect = interrupted
        with self.assertRaisesRegex(OSError, "lost acknowledgement"):
            self.attempt()
        self.assertEqual(len((self.reports / "release.jsonl").read_text().splitlines()), 1)
        self.commands.run.side_effect = self.write
        rows = self.attempt()
        self.assertEqual([r["service"] for r in rows], ["book-service", "frontend", "loan-export"])
        self.assertEqual(self.attempt(), rows)
        self.assertEqual([cmd[2] for cmd in self.writes if cmd[1] == "push"], [
            f"{REGISTRY}/trainee-30260-libraflow-ecr-frontend:{TAG}",
            f"{REGISTRY}/trainee-30260-libraflow-ecr-loan-service:exporter-{TAG}"])

    def test_unverified_push_cannot_enter_release(self):
        self.remote.clear()
        self.commands.run.side_effect = None
        with self.assertRaisesRegex(ValueError, "missing after push"):
            self.attempt()
        self.assertEqual((self.reports / "release.jsonl").read_text(), "")


@unittest.skipUnless(os.name == "posix", "Jenkins uses Bash")
class LoginCleanup(unittest.TestCase):
    def test_temporary_docker_auth_removed_on_success_failure_and_signal(self):
        pipeline = (Path(__file__).resolve().parents[1] / "Jenkinsfile").read_text()
        block = pipeline.split("stage('Publish immutable candidates')", 1)[1].split("'''", 2)[1]
        block = block[block.index("umask 077"):]
        # All commands capable of accessing AWS or Docker are shell fixtures.
        stubs = """
set -euo pipefail
export DOCKER_CONFIG REGISTRY=123.example
aws() {
  if [[ $1 == sts ]]; then echo arn:aws:iam::123:user/trainee-30260-libraflow-ci; else echo dummy; fi
}
docker() {
  read -r token
  echo "$DOCKER_CONFIG" > auth-path
  echo "$token" > "$DOCKER_CONFIG/config.json"
  test "$(stat -c %a "$DOCKER_CONFIG")" = 700
  test "$(stat -c %a "$DOCKER_CONFIG/config.json")" = 600
  [[ $MODE != login-error ]]
}
python3() {
  if [[ $MODE == signal ]]; then kill -TERM $$; fi
  [[ $MODE != verification-error ]]
}
"""
        for mode in ["success", "login-error", "verification-error", "signal"]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                result = subprocess.run(["bash", "-c", stubs + block], cwd=tmp,
                                        env=dict(os.environ, MODE=mode, TMPDIR=tmp))
                self.assertEqual(result.returncode == 0, mode == "success")
                auth = Path((Path(tmp) / "auth-path").read_text().strip())
                self.assertFalse(auth.exists())
