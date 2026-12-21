"""Offline PROD approval checks. No Jenkins input, network, registry or cluster access."""
import datetime as dt
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import dev_deploy as dd
import dev_smoke as smoke
import prod_approval as gate
import release_manifest as rm
from test_release_manifest import fixture


class Approval(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(dd, "DELIVERY", self.root))
        self.enterContext(patch.object(dd, "REPORT", self.root / "reports/dev-deployment"))
        self.enterContext(patch.object(smoke, "REPORT", self.root / "reports/dev-smoke.json"))
        self.enterContext(patch.object(gate, "REPORT", self.root / "reports/prod-approval.json"))
        self.clock = self.enterContext(patch.object(gate, "now", return_value=gate.now()))
        self.candidate = rm.generate(fixture(), None)
        self.folder = self.root / "20261215T120000Z-012345abcdef"
        self.health = {n: "HTTP 200" if n == "frontend" else "HTTP 2xx" for n in dd.dev.APPS}
        record = dict(attempt=self.folder.name, namespace=dd.NS, release=dd.RELEASE, health=self.health,
                      manifest=rm.checksum(self.candidate), build=12, revision=self.candidate["candidateRevision"],
                      helm=dict(revision=5, status="deployed"), chart=self.candidate["chart"]["gitTree"],
                      renderSha256="8"*64, step="complete", status="success")
        self.proof = dict(record, receipt=rm.checksum(record), run="7"*32, checks=smoke.CHECKS,
                          workflowSha256=rm.sha(smoke.SCRIPT.read_bytes()), beforeHealth=self.health,
                          afterHealth=self.health, verifiedAt=gate.now().isoformat(),
                          digests={k: v["manifest"] for k, v in dd.dev.targets(self.candidate).items()})
        for path in [dd.REPORT, self.folder]:
            gate.atomic(path / "deployment.json", rm.canonical(record))
        self.save_proof()
        for name, raw in rm.artifacts(self.candidate).items():
            gate.atomic(smoke.REPORT.parent / name, raw)
        self.current = self.enterContext(patch.object(dd, "current", side_effect=self.accepted))
        self.revision = self.enterContext(patch.object(dd, "revision", return_value=record["helm"]))
        self.live = self.enterContext(patch.object(smoke, "verify", return_value=self.health))
        self.enterContext(patch.dict(os.environ, CREDENTIALS_DIRECTORY="/synthetic"))
        self.git = self.enterContext(patch.object(gate.subprocess, "run"))
        self.git.return_value.stdout = (record["revision"] + "\trefs/heads/main\n").encode()

    def accepted(self):
        dd.rs.check_pair(smoke.REPORT.parent, self.candidate)
        return self.candidate

    def save_proof(self):
        for f in (smoke.REPORT, self.root / "known-good.json", self.folder / ("smoke-" + self.proof["run"] + ".json")):
            gate.atomic(f, rm.canonical(self.proof))

    def prepare(self):
        with redirect_stdout(io.StringIO()) as output:
            gate.prepare()
        self.handle, self.prompt = output.getvalue().strip().split("\n", 1)

    def result(self):
        self.assertEqual(gate.REPORT.read_bytes(), (self.folder / "prod-approval.json").read_bytes())
        return gate.rollback.private(self.folder / "prod-approval.json")

    def approve(self, actor="libraflow-ci-admin"):
        gate.decide(self.handle, "APPROVE", actor)

    def assert_blocked(self, actor="libraflow-ci-admin"):
        with self.assertRaises(ValueError):
            self.approve(actor)
        self.assertEqual(self.result()["decision"], "BLOCKED")

    def test_prompt_and_single_use_identity(self):
        self.prepare()
        for value in (self.proof["manifest"], self.proof["revision"], "#12", "15/15", "Trivy PASS",
                      "EXCLUDED: loan-export", "Changed images", "DEV Helm 5", "libraflow-ci-admin"):
            self.assertIn(value, self.prompt)
        for entry in self.candidate["components"].values():
            self.assertIn(entry["manifestDigest"], self.prompt)
        self.approve()
        result = self.result()
        self.assertEqual(result["decision"], "APPROVED")
        self.assertEqual(result["approver"], "libraflow-ci-admin")
        self.assertEqual(result["manifest"], self.proof["manifest"])
        self.assertEqual(result["smokeSha256"], rm.checksum(self.proof))
        self.assertEqual(result["decidedAt"], gate.now().isoformat())
        self.assertEqual(set(result["digests"]), set(dd.dev.APPS))
        self.assertFalse(result["loanExporterApproved"])
        self.live.assert_called_once()
        self.assertEqual(self.git.call_count, 2)
        with self.assertRaises(ValueError):
            self.approve()
        with self.assertRaises(ValueError):
            self.prepare()

    def test_other_administrator_cannot_approve(self):
        self.prepare()
        self.assert_blocked("admin")
        self.live.assert_not_called()

    def test_missing_actor(self):
        self.prepare()
        self.assert_blocked("")

    def test_reject_cannot_be_replayed(self):
        self.prepare()
        gate.decide(self.handle, "REJECT", "libraflow-ci-admin")
        self.assertEqual(self.result()["decision"], "REJECTED")
        self.assertEqual(self.result()["approver"], "libraflow-ci-admin")
        with self.assertRaises(ValueError):
            self.approve()
        self.live.assert_not_called()

    def test_cancel_preserves_known_good(self):
        self.prepare()
        gate.decide(self.handle, "INTERRUPTED", "")
        self.assertEqual(self.result()["decision"], "CANCELLED")
        self.assertIsNone(self.result()["approver"])
        self.assertEqual(dd.rs.read(self.root / "known-good.json"), self.proof)

    def test_timeout(self):
        self.prepare()
        self.clock.return_value += gate.WINDOW
        self.addCleanup(os.umask, os.umask(0o077))
        with patch("sys.argv", ["prod_approval.py", "decide"]), patch.dict(
            os.environ, {"PROD_REQUEST": self.handle, "PROD_DECISION": "INTERRUPTED"}, clear=True,
        ):
            gate.main()
        self.assertEqual(self.result()["decision"], "TIMED_OUT")
        self.assertIsNone(self.result()["approver"])

    def test_late_response(self):
        self.prepare()
        self.clock.return_value += gate.WINDOW
        self.assert_blocked()
        self.live.assert_not_called()

    def test_stale_smoke_before_input(self):
        self.clock.return_value += dt.timedelta(hours=1)
        with self.assertRaises(ValueError):
            self.prepare()

    def test_main_moved_during_input(self):
        self.prepare()
        self.git.return_value.stdout = b"c"*40 + b"\trefs/heads/main\n"
        self.assert_blocked()

    def test_superseded_while_checking_live_release(self):
        self.prepare()
        self.current.side_effect = [self.candidate, ValueError("Newer publishing baseline")]
        self.assert_blocked()

    def test_revalidation_took_too_long(self):
        self.prepare()
        self.clock.side_effect = [self.clock.return_value, self.clock.return_value + gate.GRACE]
        self.assert_blocked()

    def test_workspace_manifest_bytes_changed(self):
        self.prepare()
        with (smoke.REPORT.parent / "release-manifest.json").open("ab") as f:
            f.write(b" ")
        self.assert_blocked()

    def test_helm_revision_drift(self):
        self.prepare()
        self.revision.return_value = dict(revision=6, status="deployed")
        self.assert_blocked()

    def test_failed_live_recheck(self):
        self.prepare()
        self.live.side_effect = ValueError("drift")
        self.assert_blocked()

    def test_absent_known_good(self):
        (self.root / "known-good.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.prepare()

    def test_incomplete_checks_even_if_all_smoke_copies_agree(self):
        self.proof["checks"] = smoke.CHECKS[:-1]
        self.save_proof()
        with self.assertRaises(ValueError):
            self.prepare()

    def test_superseded_smoke_run(self):
        self.prepare()
        self.proof["run"] = "4"*32
        self.save_proof()
        self.assert_blocked()

    def test_digest_drift(self):
        self.proof["digests"]["frontend"] = "sha256:" + "4"*64
        self.save_proof()
        with self.assertRaises(ValueError):
            self.prepare()

    def test_request_tampering(self):
        self.prepare()
        path = self.folder / "prod-request.json"
        request = dd.rs.read(path)
        request["manifest"] = "0"*64
        gate.atomic(path, rm.canonical(request))
        with self.assertRaises(ValueError):
            self.approve()
        self.assertFalse(gate.REPORT.exists())

    def test_pipeline_separates_delivery_and_approval(self):
        pipeline = (Path(__file__).resolve().parents[1] / "Jenkinsfile").read_text()
        order = ["release_state.py finish", "dev_smoke.py", "throw deliveryFailure",
                 "reports/dev-rollback.json", "stage('Manual PROD approval')", "deleteDir()"]
        offset = 0
        for item in order:
            offset = pipeline.index(item, offset) + len(item)
        self.assertIn("submitter: 'libraflow-ci-admin', submitterParameter: 'JENKINS_USER'", pipeline)
        self.assertIn("choices: ['REJECT', 'APPROVE']", pipeline)
        self.assertIn("timeout(time: 15, unit: 'MINUTES')", pipeline)
        self.assertIn("timeout(time: 180, unit: 'MINUTES')", pipeline)
        self.assertIn("timeout(time: 5, unit: 'MINUTES')", pipeline)
        self.assertIn("error 'PROD promotion declined.", pipeline)
        self.assertIn("throw stopped", pipeline)
        self.assertIn("reports/prod-approval.json", pipeline)
