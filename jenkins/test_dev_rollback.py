"""Offline rollback regression checks. No operational clients or Helm writes."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dev_deploy as dd
import dev_rollback as rb
import dev_smoke as smoke
import release_manifest as rm
from test_release_manifest import fixture


class Rollback(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(dd, "DELIVERY", self.root))
        self.candidate = rm.generate(fixture(), None)
        self.snapshot = dict(claims={"postgres": "original"}, stores={}, pods={},
                             applications={n: dict(template="a") for n in dd.dev.APPS})
        self.proof = dict(helm=dict(revision=2, status="deployed"), manifest="a"*64, digests={})
        self.record = dict(attempt=smoke.INITIAL, before=dict(revision=6, status="deployed"),
                           step="upgrade", upgradeRequested=True, manifest=rm.checksum(self.candidate),
                           renderSha256=rm.checksum([]), beforeSchema={"loans": "v1"},
                           beforeWorkloads=self.snapshot, rollback=dict(proof=rm.checksum(self.proof), secrets={"x": 1}))
        self.report = {}
        self.current = dict(revision=7, status="failed")
        self.restored = dict(revision=8, status="deployed")
        self.helm = self.enterContext(patch.object(dd, "helm"))
        self.revision = self.enterContext(patch.object(dd, "revision", return_value=self.current))

    def setup_guard(self):
        receipt = dict(afterSchema=self.record["beforeSchema"], afterWorkloads=self.snapshot)
        self.enterContext(patch.object(rb, "target", return_value=(self.proof, receipt, self.candidate, {})))
        self.enterContext(patch.object(rb, "manifest", return_value={}))
        self.enterContext(patch.object(dd, "reviewed", return_value={}))
        self.enterContext(patch.object(rb, "backups"))
        self.schema = self.enterContext(patch.object(dd.db, "schemas", return_value=self.record["beforeSchema"]))
        self.enterContext(patch.object(dd, "snapshot", return_value=self.snapshot))
        self.versions = self.enterContext(patch.object(rb, "secret_versions", return_value={"x": 1}))

    def test_missing_known_good(self):
        with self.assertRaises(FileNotFoundError):
            rb.handle(self.record, self.candidate, self.report)
        self.helm.assert_not_called()

    def test_never_revision_one(self):
        dd.atomic(self.root / "known-good.json", rm.canonical(dict(helm={"revision": 1})))
        with self.assertRaises(ValueError):
            rb.handle(self.record, self.candidate, self.report)
        self.helm.assert_not_called()

    def test_no_write_before_upgrade_or_no_new_revision(self):
        self.record["upgradeRequested"] = False
        rb.handle(self.record, self.candidate, self.report)
        self.record["upgradeRequested"] = True
        self.revision.return_value = self.record["before"]
        rb.handle(self.record, self.candidate, self.report)
        self.assertEqual(self.report["status"], "no-upgrade")
        self.assertFalse(self.report["promotionAllowed"])
        self.helm.assert_not_called()

    def test_incompatible_migration(self):
        self.setup_guard()
        self.schema.return_value = {"loans": "v2"}
        with self.assertRaisesRegex(ValueError, "Migration"):
            rb.handle(self.record, self.candidate, self.report)
        self.helm.assert_not_called()

    def test_intervening_helm_upgrade(self):
        self.setup_guard()
        self.revision.return_value = self.restored
        with self.assertRaisesRegex(ValueError, "Stale"):
            rb.handle(self.record, self.candidate, self.report)
        self.helm.assert_not_called()

    def test_changed_secret_or_backup(self):
        self.setup_guard()
        self.versions.return_value = {"x": 2}
        with self.assertRaisesRegex(ValueError, "Secret drift"):
            rb.handle(self.record, self.candidate, self.report)
        with patch.object(rb, "backups", side_effect=ValueError("bad copy")), self.assertRaises(ValueError):
            rb.handle(self.record, self.candidate, self.report)
        self.helm.assert_not_called()

    def test_upgrade_failure_recovers_explicit_older_revision_and_keeps_failure(self):
        self.setup_guard()
        self.revision.side_effect = [self.current]*3 + [self.restored]*2
        with patch.object(dd, "rollouts", return_value={}), patch.object(smoke, "verify") as verify, \
                patch.object(smoke, "run_workflow", side_effect=lambda _, r: r.update(checks=smoke.CHECKS)):
            rb.handle(self.record, self.candidate, self.report)
        self.assertEqual(verify.call_count, 2)
        self.assertEqual(self.helm.call_args.args[:3], ("rollback", "libraflow", "2"))
        self.assertIn("--no-hooks", self.helm.call_args.args)
        self.assertNotIn("--force", self.helm.call_args.args)
        self.assertEqual(self.report["status"], "recovered")
        self.assertEqual(self.report["recoveredHelm"]["revision"], 8)
        self.assertEqual(self.report["delivery"], "failed")
        self.assertFalse(self.report["promotionAllowed"])

    def test_rollout_health_and_smoke_failures_recover(self):
        self.current["status"] = "deployed"
        for stage in ("rollouts", "health", "complete"):
            self.record["step"] = stage
            with patch.object(rb, "recover") as recover:
                rb.handle(self.record, self.candidate, self.report)
                recover.assert_called_once()
                self.assertFalse(self.report["promotionAllowed"])

    def test_rollback_failure_no_second_attempt(self):
        self.setup_guard()
        self.helm.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            rb.handle(self.record, self.candidate, self.report)
        self.helm.assert_called_once()
        self.assertEqual(self.report["status"], "blocked")

    def test_recovery_smoke_failure_blocks(self):
        self.setup_guard()
        self.revision.side_effect = [self.current]*3 + [self.restored]
        with patch.object(dd, "rollouts"), patch.object(smoke, "verify"), \
                patch.object(smoke, "run_workflow", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            rb.handle(self.record, self.candidate, self.report)
        self.assertEqual(self.report["status"], "blocked")
        self.assertFalse(self.report["promotionAllowed"])
        self.helm.assert_called_once()
