"""CD-09 recovery checks. All Helm and Kubernetes writes are simulated."""
import datetime as dt
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import prod_deploy as client
import prod_node as node


class Recovery(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(node, "ROOT", self.root))
        self.images = {name: "sha256:"+"a"*64 for name in node.APPS}
        self.chart = {("Deployment", "libraflow-frontend"): {"image": "before"}}
        self.candidate = {("Deployment", "libraflow-frontend"): {"image": "after"}}
        self.values = {"environment": "prod"}
        self.guard = {"volumes": {"claim-id": "volume"}, "secrets": {"id": "7"}, "cron": "intact"}
        self.record = node.record(6, self.images, self.chart, self.values, self.guard)
        self.history = [{"revision": 8, "status": "failed"}]
        self.report = {}

    def apply_recovery_fixtures(self):
        self.enterContext(patch.object(node, "shutdown_budget"))
        self.enterContext(patch.object(node, "exporter_idle"))
        self.enterContext(patch.object(node, "migrations"))
        self.guarded = self.enterContext(patch.object(node, "protected", return_value=self.guard))
        self.enterContext(patch.object(node, "release_values", return_value=self.values))
        self.enterContext(patch.object(node, "release_objects", side_effect=lambda rev: self.chart if rev==6 else self.candidate))
        self.verified = self.enterContext(patch.object(node, "verify_live"))
        self.enterContext(patch.object(node, "helm", return_value=node.canonical(self.history)))
        self.acquire = self.enterContext(patch.object(node, "ScopedKube")).return_value
        self.acquire.run.side_effect = lambda *a, **kw: node.canonical(self.history) if a[1]=="history" else b""
        self.enterContext(patch.object(node.time, "sleep"))

    def recover(self):
        return node.recover(self.record, self.chart, self.values, self.guard,
                            {6: node.rendered(self.chart), 8: node.rendered(self.candidate)}, self.root, self.report, {})

    def test_seed_anchor_and_record_integrity(self):
        with self.assertRaisesRegex(ValueError, "Missing verified"):
            node.known_good(self.record)
        with patch.object(node, "SEED_RENDER", self.record["renderedSha256"]), \
                patch.object(node, "SEED_VALUES", self.record["valuesSha256"]):
            self.assertEqual(node.known_good(self.record), self.record)
        path = self.root/"known-good.json"
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaisesRegex(ValueError, "differs"):
            node.known_good(dict(self.record, revision=8))
        path.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "differs"):
            node.known_good(self.record)

    def test_rollback_uses_verified_revision_and_samples_three_times(self):
        self.apply_recovery_fixtures()
        self.recover()
        rollback = self.acquire.run.call_args
        self.assertEqual(rollback.args[:4], ("helm", "rollback", "libraflow", "6"))
        self.assertIn("--no-hooks", rollback.args)
        self.assertIn("--wait", rollback.args)
        self.assertEqual(self.report["status"], "recovered")
        self.assertEqual(self.report["recoveryRevision"], 9)
        self.assertEqual(self.report["recoveredDigests"], self.images)
        self.assertEqual(len(self.report["availabilitySamples"]), 3)
        self.assertEqual(self.verified.call_count, 3)
        self.assertEqual(json.loads((self.root/"known-good.json").read_bytes()), dict(self.record, revision=9))

    def test_foreign_or_pending_release_refuses_rollback(self):
        for row in ({"revision":8,"status":"pending-upgrade"},{"revision":15,"status":"deployed"}):
            with self.subTest(row=row):
                self.history[:] = [row]
                # Use a single distinct fixture stack for each run.
                with patch.object(node, "shutdown_budget"), patch.object(node, "exporter_idle"), \
                     patch.object(node, "migrations"), \
                     patch.object(node, "protected", return_value=self.guard), \
                     patch.object(node, "release_values", return_value=self.values), \
                     patch.object(node, "release_objects", return_value=self.chart), \
                     patch.object(node, "helm", return_value=node.canonical(self.history)), \
                     patch.object(node, "ScopedKube") as kube, self.assertRaisesRegex(ValueError, "Ambiguous"):
                    self.recover()
                kube.assert_not_called()
                self.assertFalse((self.root/"known-good.json").exists())

    def test_protected_drift_refuses_rollback(self):
        self.apply_recovery_fixtures()
        self.guarded.return_value = {"volumes": {"different": "volume"}}
        with self.assertRaisesRegex(ValueError, "Protected"):
            self.recover()
        self.acquire.run.assert_not_called()

    def test_rollback_failure_or_unhealthy_recovery_keeps_original_known_good(self):
        self.apply_recovery_fixtures()
        node.save(self.root/"known-good.json", self.record)
        self.verified.side_effect = ValueError("Unhealthy application")
        with self.assertRaisesRegex(ValueError, "Unhealthy"):
            self.recover()
        self.assertEqual(self.report["status"], "rollback-failed")
        self.assertEqual(json.loads((self.root/"known-good.json").read_bytes()), self.record)

    def test_helm_rollback_failure_never_runs_recovery_verification(self):
        self.apply_recovery_fixtures()
        self.acquire.run.side_effect = [node.canonical(self.history),
                                       subprocess.CalledProcessError(1, ["helm","rollback"])]
        with self.assertRaises(subprocess.CalledProcessError):
            self.recover()
        self.assertEqual(self.report["step"], "helm-rollback")
        self.verified.assert_not_called()

    def test_confirmed_failed_release_stays_failed_after_recovery(self):
        approval = dict(build=14, manifest="a"*64)
        result = dict(instance=node.INSTANCE, build=14, manifest=approval["manifest"],
                      approvalSha256=node.sha(node.canonical(approval)), status="recovered", step="rollback-verified",
                      rollbackTarget=6, previousRevision=6, recoveredDigests=self.images, previousDigests=self.images,
                      rollbackApplied=True, recoveryRevision=9, availabilitySamples=["a","b","c"], knownGoodSha256="e"*64)
        with self.assertRaisesRegex(ValueError, "PROD release failed"):
            client.failure(result, approval, self.report)
        self.assertEqual(self.report["status"], "recovered")
        self.assertEqual(self.report["recoveryRevision"], 9)

    def test_interrupted_rollout_has_no_success_or_recovery_receipt(self):
        with patch.object(client, "sign", return_value=b"proof"), patch.object(node, "validate"), \
                patch.dict("os.environ", PROD_SIGNING_KEY="fixture"), \
                patch.object(node, "receive", return_value={"component":"frontend"}), \
                patch.object(client, "upgrade", side_effect=subprocess.TimeoutExpired("helm", 330)):
            guard = Mock(stdin=io.BytesIO(), stdout=io.BytesIO())
            with self.assertRaises(subprocess.TimeoutExpired):
                client.exchange(guard, 16443, {"approval": {}}, dict(completed=[]))
            self.assertEqual(guard.stdin.getvalue(), b"proof")


class Renewal(unittest.TestCase):
    def test_token_file_updates_behind_one_running_command(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            script = folder/"helm-fixture"
            script.write_text(f"#!{sys.executable}\n"
                              "import json,os,time\nfrom pathlib import Path\n"
                              "cfg=json.loads(Path(os.environ['KUBECONFIG']).read_text())\n"
                              "path=Path(cfg['users'][0]['user']['tokenFile'])\n"
                              "assert path.stat().st_mode & 0o777 == 0o600\n"
                              "assert path.read_text()=='first.test.token'\n"
                              "limit=time.monotonic()+3\n"
                              "while path.read_text()!='second.test.token':\n"
                              " if time.monotonic()>limit: raise SystemExit(2)\n"
                              " time.sleep(.01)\n"
                              "print('renewed in the same process')\n")
            script.chmod(0o700)
            expiry=(node.now()+dt.timedelta(minutes=10)).isoformat()
            acquire=Mock(side_effect=[dict(token="first.test.token",expires=expiry),
                                      dict(token="second.test.token",expires=expiry)])
            session=node.ScopedKube(work,"https://127.0.0.1:1","/private/test-ca",acquire)
            original=session.refresh
            def next_token():
                original()
                if acquire.call_count==1:
                    session.renew_at=time.monotonic()+0.8
            with patch.object(session,"refresh",side_effect=next_token):
                self.assertIn(b"renewed in the same process",session.run(str(script),timeout=4))
            self.assertEqual(acquire.call_count,2)
            self.assertNotIn("second.test.token",(folder/"kubeconfig").read_text())

    def test_expired_token_never_starts_a_command(self):
        with tempfile.TemporaryDirectory() as work, patch.object(subprocess, "Popen") as launch:
            session = node.ScopedKube(work,"https://127.0.0.1:1","/test-ca",
                                      lambda: dict(token="expired.test.token", expires=node.now().isoformat()))
            with self.assertRaisesRegex(ValueError,"Invalid token"):
                session.run("helm","rollback","libraflow","6")
            launch.assert_not_called()
