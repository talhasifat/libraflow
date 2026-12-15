"""Offline CD-05 gates. No cluster, credentials or live transactions."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import dev_smoke as smoke
import dev_deploy as dd
import release_manifest as rm
from test_release_manifest import fixture


class Smoke(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(dd, "DELIVERY", self.root))
        self.enterContext(patch.object(dd, "REPORT", self.root / "reports"))
        self.enterContext(patch.object(smoke, "REPORT", self.root / "smoke.json"))
        self.candidate = rm.generate(fixture(), None)
        self.record = dict(attempt=smoke.INITIAL, namespace=dd.NS, release=dd.RELEASE,
                           status="success", step="complete", manifest=rm.checksum(self.candidate),
                           revision=self.candidate["candidateRevision"], build=self.candidate["jenkins"]["build"],
                           helm=dict(revision=2, status="deployed"), chart=self.candidate["chart"]["gitTree"],
                           renderSha256=rm.checksum([]), afterWorkloads=dict(pods={"user-service": ["p"]}))
        self.receipt = self.root / smoke.INITIAL / "deployment.json"
        dd.atomic(self.receipt, rm.canonical(self.record))
        dd.atomic(dd.REPORT / "deployment.json", self.receipt.read_bytes())
        self.enterContext(patch.object(dd, "current", return_value=self.candidate))
        self.enterContext(patch.object(dd, "revision", return_value=self.record["helm"]))
        self.enterContext(patch.object(dd, "pods", return_value=[{"metadata": {"uid": "p", "name": "users"}}]))

    def test_match_receipt_and_reject_workspace_drift(self):
        self.assertEqual(smoke.deployment(False), (self.candidate, self.record))
        self.record["manifest"] = "a"*64
        dd.atomic(dd.REPORT / "deployment.json", rm.canonical(self.record))
        with self.assertRaises(ValueError):
            smoke.deployment(False)
        dd.atomic(self.receipt, rm.canonical(self.record))
        with self.assertRaises(ValueError):
            smoke.deployment(False)

    def test_initial_rejects_other_receipts(self):
        with patch.object(dd, "seed", return_value=self.candidate), self.assertRaises(ValueError):
            smoke.deployment(True)

    def test_revision_drift_before_writes(self):
        with patch.object(dd, "revision", return_value={"revision": 3}), \
                patch.object(smoke, "run_workflow") as workflow, self.assertRaises(ValueError):
            smoke.execute(False, {})
        workflow.assert_not_called()

    def test_reused_private_password_and_unsafe_file(self):
        path = self.root / "credential"
        self.assertEqual(smoke.password(path), smoke.password(path))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            smoke.password(path)
        link = self.root / "link"
        link.symlink_to(path)
        with self.assertRaises(ValueError):
            smoke.password(link)

    def test_checkpoint_order_stdin_and_fixed_destinations(self):
        self.assertEqual(re.findall(r"passed\('([^']+)'\)", smoke.SCRIPT.read_text()), smoke.CHECKS)
        report = {}
        with patch.object(dd.dev, "run", side_effect=[b"", "\n".join(smoke.CHECKS).encode()]) as run:
            smoke.run_workflow(self.record, report)
        secret = (self.root / "smoke-librarian").read_text()
        for call in run.call_args_list:
            self.assertNotIn(secret, repr(call.args[0]))
            self.assertTrue(call.args[1].startswith(secret.encode() + b"\n"))
        self.assertNotIn(secret, json.dumps(report))
        for n, port in dd.PORTS.items():
            self.assertIn(f"{n.upper().replace('-', '_')}_URL=http://libraflow-{n}:{port}", run.call_args.args[0])

    def test_incomplete_or_injected_output(self):
        for checks in (smoke.CHECKS[:-1], smoke.CHECKS + ["untrusted"]):
            with patch.object(dd.dev, "run", side_effect=[b"", "\n".join(checks).encode()]), \
                    self.assertRaises(ValueError):
                smoke.run_workflow(self.record, {})

    def test_failure_redacts_output(self):
        report = {}
        failure = subprocess.CalledProcessError(1, ["exec"], output=b"librarian-login\nprivate\n", stderr=b"private")
        with patch.object(dd.dev, "run", side_effect=[b"", failure]), self.assertRaises(subprocess.CalledProcessError):
            smoke.run_workflow(self.record, report)
        self.assertEqual(report["checks"], ["librarian-login"])
        self.assertNotIn("private", json.dumps(report))

    def invoke(self, final):
        with patch("sys.argv", ["dev_smoke.py"]), patch.object(smoke.socket, "gethostname", return_value=dd.NS), \
                patch.dict(os.environ, KUBECONFIG=str(dd.dev.KUBE)), patch.object(Path, "home", return_value=Path(dd.dev.ENV["HOME"])), \
                patch.object(dd.dev, "kubernetes"), patch.object(dd.dev, "run", return_value=b"192.168.56.57/24"), \
                patch.object(smoke, "verify", side_effect=[{"frontend": "HTTP 200"}, final]), \
                patch.object(smoke, "run_workflow", side_effect=lambda _, report: report.update(checks=smoke.CHECKS)):
            return smoke.main()

    def test_failed_final_check_preserves_prior_known_good(self):
        path = self.root / "known-good.json"
        dd.atomic(path, b"previous")
        self.assertEqual(self.invoke(ValueError("drift")), 1)
        self.assertEqual(path.read_bytes(), b"previous")
        self.assertEqual(dd.rs.read(smoke.REPORT)["status"], "blocked")

    def test_success_binds_five_digests_and_manifest(self):
        self.assertEqual(self.invoke({"frontend": "HTTP 200"}), 0)
        record = dd.rs.read(self.root / "known-good.json")
        self.assertEqual(record, dd.rs.read(smoke.REPORT))
        self.assertEqual(record["manifest"], rm.checksum(self.candidate))
        self.assertEqual(set(record["digests"]), set(dd.dev.APPS))
        for name, digest in record["digests"].items():
            self.assertEqual(digest, self.candidate["components"][name]["manifestDigest"])
        self.assertEqual(record["checks"], smoke.CHECKS)
        self.assertEqual(record["helm"], self.record["helm"])
