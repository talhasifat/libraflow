"""Publish only missing immutable tags and verify the exact scanned image."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from affected import TARGETS

SOURCE = "https://github.com/talhasifat/libraflow"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
MANIFEST_TYPES = {
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def aws(*args):
    return json.loads(subprocess.check_output(["aws", "ecr", *args, "--output", "json"]))


def lookup(repo, tag):
    result = aws("batch-get-image", "--repository-name", repo, "--image-ids", f"imageTag={tag}")
    images, failures = result["images"], result["failures"]
    if images == [] and len(failures) == 1:
        failure = failures[0]
        if failure["failureCode"] == "ImageNotFound" and failure["imageId"].get("imageTag") == tag:
            return None
    require(len(images) == 1 and isinstance(images[0], dict) and failures == [],
            f"{repo}:{tag}: ambiguous or failed ECR lookup")
    return images[0]


def local_identity(service, revision, reports):
    ref = f"libraflow-ci/{service}:{revision}"
    iid = (reports / f"{service}.iid").read_text().strip()
    image, = json.loads(subprocess.check_output(["docker", "image", "inspect", ref]))
    require(DIGEST.fullmatch(iid) and image["Id"] == iid, f"{ref}: local image changed")
    labels = image["Config"]["Labels"]
    require(labels.get("org.opencontainers.image.revision") == revision and
            labels.get("org.opencontainers.image.source") == SOURCE, f"{ref}: source or revision mismatch")

    # Docker's containerd store reports the manifest as Id. Never infer a
    # config digest from that value or accept an untyped digest as either.
    descriptor = image["Descriptor"]
    manifest = descriptor["digest"]
    config = descriptor.get("annotations", {}).get("config.digest")
    require(descriptor["mediaType"] in MANIFEST_TYPES and DIGEST.fullmatch(manifest),
            f"{ref}: expected a single-platform manifest")
    if iid != manifest:
        # Some engines report the config as Id alongside a typed manifest.
        require(config in (None, iid), f"{ref}: inconsistent config identity")
        config = iid
    require(config is None or DIGEST.fullmatch(config), f"{ref}: invalid config digest")
    return iid, manifest, config


def verify(image, registry_id, repo, tag, manifest_digest, config_digest):
    ref = f"{repo}:{tag}"
    require(image is not None, f"{ref}: missing after push")
    require(image["registryId"] == registry_id and image["repositoryName"] == repo and
            image["imageId"]["imageTag"] == tag, f"{ref}: registry, repository or tag mismatch")
    raw = image["imageManifest"]
    calculated = "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()
    require(calculated == image["imageId"]["imageDigest"] == manifest_digest,
            f"{ref}: immutable manifest differs from the scanned candidate")
    manifest = json.loads(raw)
    require(manifest["schemaVersion"] == 2 and manifest["mediaType"] in MANIFEST_TYPES and
            manifest["mediaType"] == image["imageManifestMediaType"], f"{ref}: unexpected manifest type")
    # The exact manifest hash above binds the config and every layer even if
    # Docker omitted its optional config.digest annotation.
    actual_config = manifest["config"]["digest"]
    require(DIGEST.fullmatch(actual_config) and config_digest in (None, actual_config),
            f"{ref}: image config mismatch")
    return actual_config


def identity(service, revision):
    require(service in TARGETS and re.fullmatch(r"[0-9a-f]{40}", revision), "Invalid image identity")
    repo = "trainee-30260-libraflow-ecr-" + ("loan-service" if service == "loan-export" else service)
    tag = ("exporter-git-" if service == "loan-export" else "git-") + revision
    return repo, tag


def publish(service, revision, registry, reports, verified=None):
    repo, tag = identity(service, revision)
    ref = f"{registry}/{repo}:{tag}"
    iid, manifest, config = local_identity(service, revision, reports)
    repository, = aws("describe-repositories", "--repository-names", repo)["repositories"]
    require(repository["repositoryUri"] == f"{registry}/{repo}" and
            repository["imageTagMutability"] == "IMMUTABLE", f"{repo}: wrong or mutable repository")
    image = lookup(repo, tag)
    if image is None:
        # Tag the checked identity, not a local name that could have moved.
        subprocess.run(["docker", "tag", iid, ref], check=True)
        subprocess.run(["docker", "push", ref], check=True)
        image = lookup(repo, tag)
    else:
        print(f"Verifying existing immutable tag {ref}", flush=True)
    config = verify(image, registry.split(".")[0], repo, tag, manifest, config)
    row = dict(commit=revision, service=service, tag=ref, digest=manifest, configDigest=config)
    if verified is not None:
        verified(row, image)
    return row


def main(revision, registry, reports=Path("reports"), verified=None):
    selection = json.loads((reports / "selection.json").read_text())
    services = (reports / "build.list").read_text().splitlines()
    require(re.fullmatch(r"[0-9a-f]{40}", revision) and selection["head"] == revision,
            "Publication revision differs from checkout")
    require(services == selection["build"] and len(set(services)) == len(services)
            and set(services).issubset(TARGETS), "Invalid publication targets")
    # Reconstruct the ledger from verified ECR responses on each attempt.
    with (reports / "release.jsonl").open("w") as release:
        for service in services:
            record = publish(service, revision, registry, reports, verified)
            print(json.dumps(record), file=release, flush=True)


if __name__ == "__main__":
    main(os.environ["REVISION"], os.environ["REGISTRY"])
