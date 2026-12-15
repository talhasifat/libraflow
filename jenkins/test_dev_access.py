"""Offline CD-03 tests. No live authentication, pods or publication."""
import copy
import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import dev_access as dev
import release_manifest as rm
import release_state as rs
from test_release_manifest import fixture, REV

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("readiness", ROOT / "scripts/dev/libraflow-dev-readiness.py")
node = importlib.util.module_from_spec(spec)
spec.loader.exec_module(node)


def config():
    ctx = dict(cluster=dev.DEV, namespace=dev.DEV, user="jenkins-deployer")
    plugin = dict(apiVersion="client.authentication.k8s.io/v1", command=dev.EXEC[0],
                  args=dev.EXEC[1:], interactiveMode="Never")
    return {"current-context": dev.DEV, "contexts": [dict(name=dev.DEV, context=ctx)],
            "users": [dict(name=ctx["user"], user={"exec": plugin})],
            "clusters": [dict(name=dev.DEV, cluster={"server": "https://127.0.0.1:6443",
                                                    "certificate-authority-data": "fixture"})]}


class Access(unittest.TestCase):
    def setUp(self):
        self.proof = fixture()
        self.manifest = rm.generate(self.proof, None)
        self.plan = self.proof["selection"]
        self.images = dev.targets(self.manifest)

    def test_expected_host_and_context(self):
        dev.check_context(config(), dev.DEV)
        with self.assertRaises(ValueError):
            dev.check_context(config(), "other")

    def test_unexpected_context_endpoint_namespace_exec(self):
        for field in ("context", "namespace", "endpoint", "exec", "auth", "tls"):
            c = config()
            if field == "context":
                c["current-context"] = "prod"
            elif field == "namespace":
                c["contexts"][0]["context"]["namespace"] = "default"
            elif field == "endpoint":
                c["clusters"][0]["cluster"]["server"] = "https://example.invalid"
            elif field == "exec":
                c["users"][0]["user"]["exec"]["command"] = "/bin/false"
            elif field == "auth":
                c["users"][0]["user"]["token"] = "fixture"
            else:
                c["clusters"][0]["cluster"]["insecure-skip-tls-verify"] = True
            with self.subTest(field=field), self.assertRaises(ValueError):
                dev.check_context(c, dev.DEV)

    def test_expired_missing_or_short_credentials(self):
        now = dt.datetime.now(dt.timezone.utc)
        result = dict(apiVersion="client.authentication.k8s.io/v1", kind="ExecCredential")
        for token, minutes in [("fixture", -2), ("fixture", 1), ("", 60), ("fixture", 120)]:
            result["status"] = dict(token=token, expirationTimestamp=(now+dt.timedelta(minutes=minutes)).isoformat())
            with self.assertRaises(ValueError):
                dev.credential(result, now)
        result["status"]["expirationTimestamp"] = (now + dt.timedelta(hours=1)).isoformat()
        self.assertEqual(dev.credential(result, now), "fixture")

    def test_helm_secret_driver_and_negative_authorization(self):
        dev.permissions(lambda ns, resource, verb: ns == dev.DEV)
        for forbidden in [lambda ns, r, v: ns == dev.DEV and (r, v) != ("secrets", "update"),
                          lambda ns, r, v: ns in (dev.DEV, "default"),
                          lambda ns, r, v: ns in (dev.DEV, "")]:
            with self.assertRaises(ValueError):
                dev.permissions(forbidden)

    def test_no_auth_on_ineligible_changes(self):
        for builds, helm, deferred, publishing in [([], False, False, True), (["loan-export"], False, False, True),
                                                    (["frontend"], True, True, True), (["frontend"], True, False, False)]:
            plan = dict(self.plan, build=builds, helm=helm, deferred=deferred)
            self.assertFalse(dev.eligible(plan, publishing))
        self.assertTrue(dev.eligible(dict(self.plan, build=[]), True))
        self.assertTrue(dev.eligible(dict(self.plan, helm=False), True))

    def test_exact_dev_inventory_including_shared_repository(self):
        self.assertEqual(set(self.images), node.SERVICES)
        node.validate_request(self.images)
        self.assertNotIn("loan-export", self.images)
        self.images["loan-export"] = self.images["loan-service"]
        with self.assertRaises(ValueError):
            node.validate_request(self.images)

    def test_bad_repository_manifest_or_exporter_eligibility(self):
        for key, value in [("repository", "wrong"), ("manifestDigest", "sha256:" + "0"*64),
                           ("eligibleEnvironments", ["DEV", "PROD"])]:
            candidate = copy.deepcopy(self.manifest)
            candidate["components"]["loan-export" if key == "eligibleEnvironments" else "frontend"][key] = value
            with self.assertRaises(ValueError):
                dev.targets(candidate)

    def test_missing_untrusted_or_wrong_build(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            state = root / "state"
            state.mkdir(mode=0o700)
            store = rs.Store(state)
            with self.assertRaises(ValueError):
                dev.accepted(state, root, self.plan, 12, REV)
            store.persist(self.manifest, self.proof)
            rs.atomic(store.marker, (REV + "\n").encode())
            digest = rm.checksum(self.manifest)
            rs.save(store.pointer, dict(manifest=digest, revision=REV))
            for name, data in rm.artifacts(self.manifest).items():
                rs.atomic(root / name, data)
            with self.assertRaises(ValueError):
                dev.accepted(state, root, self.plan, 12, REV)
            with patch.object(rs, "ANCHOR", digest), patch.object(rs, "ANCHOR_RECEIPT", rm.checksum(self.proof)), \
                    patch.object(rs.affected, "changed_paths", return_value=[]):
                self.assertEqual(dev.accepted(state, root, self.plan, 12, REV), self.images)
                with self.assertRaises(ValueError):
                    dev.accepted(state, root, self.plan, 13, REV)
                (root / "release-manifest.sha256").write_bytes(b"bad")
                with self.assertRaises(ValueError):
                    dev.accepted(state, root, self.plan, 12, REV)

    def test_authentication_failure_blocks_progress(self):
        with patch.object(dev, "kubernetes", side_effect=PermissionError), patch.object(dev, "run") as run:
            with self.assertRaises(PermissionError):
                dev.ready(self.images)
            run.assert_not_called()
        with patch.object(dev, "kubernetes"), patch.object(dev, "run", return_value=b"unexpected"):
            with self.assertRaises(ValueError):
                dev.ready(self.images)

    def test_protected_subprocess_io(self):
        with patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=b"")) as run:
            dev.run(dev.EXEC)
            kwargs = run.call_args.kwargs
            self.assertTrue(kwargs["capture_output"] and kwargs["check"])
            self.assertEqual(kwargs["env"]["HELM_DRIVER"], "secret")
            self.assertFalse(any("AWS" in k for k in kwargs["env"]))

    def test_provider_renewal_failure(self):
        with patch.object(node, "command", side_effect=subprocess.TimeoutExpired("plugin", 2)):
            with self.assertRaises(subprocess.TimeoutExpired):
                node.provider("image")
        with patch.object(node, "command", return_value=dict(apiVersion=node.API,
                          kind="CredentialProviderResponse", cacheKeyType="Registry", cacheDuration="0s")):
            with self.assertRaises(ValueError):
                node.provider("image")

    def test_layer_download_denied_before_registry_use(self):
        name = "frontend"
        entry = self.images[name]
        image = self.proof["images"][name]
        raw = rm.parse(image["imageManifest"])
        layer = "sha256:" + "c"*64
        raw["layers"] = [dict(digest=layer)]
        image["imageManifest"] = rm.canonical(raw).decode()
        entry["manifest"] = image["imageId"]["imageDigest"] = "sha256:" + rm.checksum(raw)
        with patch.object(node, "aws", side_effect=[dict(images=[image], failures=[]),
                          dict(layers=[dict(layerDigest=layer, layerAvailability="AVAILABLE")], failures=[]),
                          PermissionError()]), patch.object(node.http.client, "HTTPSConnection") as connection:
            with self.assertRaises(PermissionError):
                node.probe(name, entry, "fixture")
            connection.assert_not_called()

    def test_disk_readiness_and_taints(self):
        data = dict(metadata=dict(name=dev.DEV), spec={},
                    status=dict(conditions=[dict(type="Ready", status="True"),
                                            dict(type="DiskPressure", status="False")]))
        usage = SimpleNamespace(free=20*2**30, used=30*2**30)
        node.check_node(data, usage)
        for bad in [SimpleNamespace(free=7*2**30, used=2**30), SimpleNamespace(free=10*2**30, used=40*2**30)]:
            with self.assertRaises(ValueError):
                node.check_node(data, bad)
        data["spec"]["taints"] = [dict(effect="NoSchedule")]
        with self.assertRaises(ValueError):
            node.check_node(data, usage)
        data["spec"].clear()
        data["status"]["conditions"][1]["status"] = "True"
        with self.assertRaises(ValueError):
            node.check_node(data, usage)

    def test_policy_has_no_writes_or_unassigned_repositories(self):
        auth, pull = json.loads((ROOT/"jenkins/dev-ecr-pull-policy.json").read_bytes())["Statement"]
        self.assertEqual(auth["Action"], "ecr:GetAuthorizationToken")
        self.assertEqual(auth["Resource"], "*")
        self.assertEqual(auth["Condition"]["StringEquals"]["aws:RequestedRegion"], "us-east-2")
        self.assertEqual(set(pull["Action"]), {"ecr:BatchGetImage", "ecr:BatchCheckLayerAvailability",
                                               "ecr:GetDownloadUrlForLayer"})
        prefix = "arn:aws:ecr:us-east-2:072262450408:repository/trainee-30260-libraflow-ecr-"
        self.assertEqual(set(pull["Resource"]), {prefix + name for name in dev.APPS})

    def test_provider_pins_and_policy_paths(self):
        folder = ROOT / "scripts/dev"
        installer = (folder / "install-ecr-provider.sh").read_text()
        source = (folder / "libraflow-dev-readiness.py").read_text()
        for name in ("90-libraflow-ecr.yaml", "ecr-credential-provider.yaml"):
            digest = hashlib.sha256((folder / name).read_text().encode()).hexdigest()
            self.assertIn(digest, installer)
            self.assertIn(digest, source)
        config = (folder / "ecr-credential-provider.yaml").read_text()
        self.assertEqual({line.strip()[2:] for line in config.splitlines() if dev.REGISTRY in line},
                         {e["imageRef"].split("@")[0] for e in self.manifest["components"].values()})
        self.assertNotIn("ECR_AWS_CREDENTIALS", config + installer + source)
        self.assertIn(str(node.SECRET), config)
        subprocess.run(["bash", "-n", str(folder / "install-ecr-provider.sh")], check=True)

    def test_pull_probe_only_runs_version_commands(self):
        probe = runpy.run_path(str(ROOT / "scripts/dev/verify-pulls.py"))["pod"]
        raw = rm.canonical(self.manifest)
        with self.assertRaises(RuntimeError):
            probe(raw, "fixture")
        with patch.dict(probe.__globals__, ANCHOR=rm.sha(raw)):
            workload = probe(raw, "fixture")["spec"]
        self.assertFalse(workload["automountServiceAccountToken"])
        self.assertNotIn("volumes", workload)
        self.assertEqual({c["name"] for c in workload["containers"]}, set(dev.APPS))
        for container in workload["containers"]:
            self.assertEqual(container["imagePullPolicy"], "Always")
            self.assertIn(container["command"][-1], ("-v", "--version"))
            self.assertTrue(container["securityContext"]["readOnlyRootFilesystem"])

    def test_enrollment_stops_on_boundary_mismatch(self):
        enroll = runpy.run_path(str(ROOT / "scripts/dev/enroll_pull.py"))["enroll"]
        with patch.dict(enroll.__globals__, aws=lambda *args: {"User": {"Arn": "unrelated"}}), \
                patch("subprocess.run") as remote, self.assertRaises(ValueError):
            enroll([])
        remote.assert_not_called()
