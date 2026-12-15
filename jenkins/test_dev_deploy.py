"""Offline fixtures only. No kubectl calls, Helm writes, ECR traffic or database access."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import dev_backup as db
import dev_deploy as dd
import release_manifest as rm
from test_release_manifest import fixture


class Delivery(unittest.TestCase):
    def setUp(self):
        self.receipt = fixture()
        self.candidate = rm.generate(self.receipt, None)
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.temp)
        self.enterContext(patch.object(dd, "REPORT", self.path / "report"))
        self.old = {key: {} for key in dd.inventory()}
        for name in dd.dev.APPS:
            spec = dict(containers=[dict(name=name, image="local", imagePullPolicy="Never")])
            if name in dd.MIGRATE:
                spec["initContainers"] = [dict(name="migrate", image="local", imagePullPolicy="Never",
                                               command=dd.MIGRATE[name])]
            self.old["Deployment", "libraflow-" + name] = dict(spec=dict(template=dict(spec=spec)))
        self.new = copy.deepcopy(self.old)
        for name in dd.dev.APPS:
            spec = dd.pod_spec(self.new["Deployment", "libraflow-" + name])
            for c in spec["containers"] + spec.get("initContainers", []):
                c.update(image=self.candidate["components"][name]["imageRef"], imagePullPolicy="IfNotPresent")

    def test_deterministic_manifest_references(self):
        result = dd.values(self.candidate)
        self.assertEqual(set(result["applications"]), set(dd.dev.APPS))
        self.assertFalse(result["loanExport"]["enabled"])
        self.assertEqual(result["appImages"]["pullPolicy"], "IfNotPresent")
        self.assertEqual(result["appImages"]["registry"], rm.REGISTRY)
        for name, config in result["applications"].items():
            self.assertEqual(config["image"]["digest"], self.candidate["components"][name]["manifestDigest"])
        self.candidate["components"] = dict(reversed(self.candidate["components"].items()))
        self.assertEqual(rm.canonical(result), rm.canonical(dd.values(self.candidate)))

    def test_wrong_repository_digest_and_exporter(self):
        for key, value in [("repository", "wrong"), ("manifestDigest", "sha256:" + "9"*64),
                           ("eligibleEnvironments", ["DEV", "PROD"])]:
            candidate = copy.deepcopy(self.candidate)
            candidate["components"]["loan-export" if key == "eligibleEnvironments" else "frontend"][key] = value
            with self.assertRaises(ValueError):
                dd.values(candidate)

    def test_seed_requires_pinned_original_evidence(self):
        for name, raw in rm.artifacts(self.candidate).items():
            dd.atomic(self.path / name, raw)
        dd.atomic(self.path / "verification.json", rm.canonical(self.receipt))
        with self.assertRaises(ValueError):
            dd.seed(self.path)
        with patch.object(rm, "SEED", self.candidate["candidateRevision"]), \
                patch.object(dd.rs, "ANCHOR", rm.checksum(self.candidate)), \
                patch.object(dd.rs, "ANCHOR_RECEIPT", rm.checksum(self.receipt)):
            self.assertEqual(dd.seed(self.path), self.candidate)
            self.receipt["build"] += 1
            dd.atomic(self.path / "verification.json", rm.canonical(self.receipt))
            with self.assertRaises(ValueError):
                dd.seed(self.path)

    def test_no_change_and_incremental(self):
        self.assertEqual(dd.reviewed(self.new, self.new, self.candidate), {})
        old = copy.deepcopy(self.new)
        old["Deployment", "libraflow-user-service"] = self.old["Deployment", "libraflow-user-service"]
        self.assertEqual(dd.reviewed(old, self.new, self.candidate), {"user-service": ["user-service", "migrate"]})

    def test_changed_secrets_claims_stores_and_app_config_refused(self):
        for kind in ("ConfigMap", "StatefulSet", "PersistentVolumeClaim", "Deployment", "Service", "Ingress"):
            altered = copy.deepcopy(self.new)
            key = next(k for k in altered if k[0] == kind)
            altered[key]["unexpected"] = "changed"
            with self.assertRaises(ValueError):
                dd.reviewed(self.old, altered, self.candidate)
        spec = dd.pod_spec(self.new["Deployment", "libraflow-user-service"])
        spec["initContainers"][0]["env"] = [{"secretKeyRef": {"name": "other"}}]
        with self.assertRaises(ValueError):
            dd.reviewed(self.old, self.new, self.candidate)

    def test_duplicate_objects_and_export_job_refused(self):
        self.new["CronJob", "libraflow-loan-export"] = {}
        with self.assertRaises(ValueError):
            dd.reviewed(self.old, self.new, self.candidate)
        obj = "kind: Service\nmetadata: {name: x}\n"
        with self.assertRaises(ValueError):
            dd.objects(obj + "---\n" + obj)

    def test_wrong_migration_command_and_schema_version(self):
        spec = dd.pod_spec(self.old["Deployment", "libraflow-loan-service"])
        spec["initContainers"][0]["command"] = ["unexpected"]
        with self.assertRaises(ValueError):
            dd.reviewed(self.old, self.new, self.candidate)
        for database, history in [("loans", []), ("loans", ["other"]), ("users", ["failed"])]:
            with self.assertRaises(ValueError):
                db.check_history(database, history)
        db.check_history("users", [f"20260101000000_initial|{db.PRISMA}|t|t|1"])
        db.check_history("loans", ["20260101_initial"])

    def test_no_unreviewed_migration_source(self):
        with patch.object(db.subprocess, "check_output", return_value="0"*40), self.assertRaises(ValueError):
            db.migration_sources(self.candidate)

    def test_no_delivery_on_missing_or_failed_preflight(self):
        args = SimpleNamespace(seed=None, retry=None, review=False)
        with patch.object(dd, "current", return_value=self.candidate), patch.object(dd, "upgrade") as call, \
                patch.object(dd.rs, "read", side_effect=FileNotFoundError), self.assertRaises(FileNotFoundError):
            dd.execute(args, self.path, {})
        call.assert_not_called()
        args.retry = rm.checksum(self.candidate)
        with patch.object(dd, "current", return_value=self.candidate), patch.object(dd, "upgrade") as call, \
                patch.object(dd.dev, "ready", side_effect=PermissionError), self.assertRaises(PermissionError):
            dd.execute(args, self.path, {})
        call.assert_not_called()

    def test_helm_failure_no_automatic_rollback(self):
        with patch.object(dd, "helm", side_effect=subprocess.CalledProcessError(1, "helm")) as command:
            with self.assertRaises(subprocess.CalledProcessError):
                dd.upgrade([], 2)
            command.assert_called_once()
            args = command.call_args.args
            self.assertEqual(args[0], "upgrade")
            for opt in ("--force", "--atomic", "--install", "--cleanup-on-fail", "rollback"):
                self.assertNotIn(opt, args)

    def test_rollout_timeout_blocks(self):
        with patch.object(dd, "kubectl", side_effect=subprocess.TimeoutExpired("rollout", 120)), \
                self.assertRaises(subprocess.TimeoutExpired):
            dd.rollouts(self.candidate, self.new)

    def test_runtime_identity_and_init_exit(self):
        name = "loan-service"
        entry = self.candidate["components"][name]
        spec = dd.pod_spec(self.new["Deployment", "libraflow-" + name])
        spec["nodeName"] = dd.NS
        status = dict(phase="Running",
                      containerStatuses=[dict(name=name, imageID=entry["imageRef"], ready=True, state={"running": {}})],
                      initContainerStatuses=[dict(name="migrate", imageID=entry["imageRef"],
                                                  state=dict(terminated=dict(exitCode=0)))])
        pod = dict(metadata=dict(labels={"app.kubernetes.io/component": name}), spec=spec, status=status)
        self.assertEqual(dd.runtime(pod, entry)["migrationExit"], 0)
        status["initContainerStatuses"][0]["state"]["terminated"]["exitCode"] = 1
        with self.assertRaises(ValueError):
            dd.runtime(pod, entry)
        status["initContainerStatuses"][0]["state"]["terminated"]["exitCode"] = 0
        status["containerStatuses"][0]["imageID"] = entry["configDigest"]
        with self.assertRaises(ValueError):
            dd.runtime(pod, entry)

    def test_preserve_original_claims_and_unchanged_pods(self):
        old = dict(claims={"pg": "uid"}, stores={"pg": "original"}, pods={"postgres": ["a"]},
                   applications={n: dict(template="before") for n in dd.dev.APPS})
        after = copy.deepcopy(old)
        after["applications"]["frontend"]["template"] = "after"
        dd.persistence(old, after, {"frontend"})
        with self.assertRaises(ValueError):
            dd.persistence(old, after, {})
        after["claims"]["pg"] = "replacement"
        with self.assertRaises(ValueError):
            dd.persistence(old, after, {"frontend"})

    def test_failed_upgrade_preserves_publication_and_recovery(self):
        args = SimpleNamespace(seed=None, retry=None, review=False)
        marker = self.path / "true"
        marker.write_text("accepted")
        rev = dict(revision=1, status="deployed")
        patches = {"current": self.candidate, "admit": None, "revision": rev,
                   "render": ([], self.old, self.new, {"frontend": ["frontend"]}),
                   "live_objects": None, "snapshot": {}, "diagnostics": []}
        for name, value in patches.items():
            self.enterContext(patch.object(dd, name, return_value=value))
        self.enterContext(patch.object(db, "client"))
        self.enterContext(patch.object(db, "schemas", return_value={}))
        self.enterContext(patch.object(db, "recovery", return_value={"checksums": "verified"}))
        self.enterContext(patch.object(dd, "STATE", self.path))
        self.enterContext(patch("dev_rollback.prepare", return_value={}))
        self.enterContext(patch.object(dd, "tree_id", return_value=bytes.fromhex(self.candidate["chart"]["gitTree"])))
        with patch.object(dd, "upgrade", side_effect=RuntimeError), patch.object(dd, "health") as health, \
                patch.object(dd.rs.Store, "finish") as finish, self.assertRaises(RuntimeError):
            dd.execute(args, self.path, {})
        finish.assert_not_called()
        health.assert_not_called()
        self.assertEqual(marker.read_text(), "accepted")
        self.assertEqual(json.loads((self.path / "deployment.json").read_bytes())["backup"]["checksums"], "verified")

    def test_nonempty_broker_blocks(self):
        with patch.object(db, "client") as backup:
            backup.run.return_value = b'[{"messages":1,"messages_unacknowledged":0}]'
            with self.assertRaises(ValueError):
                db.queue_counts(backup)

    def test_eligibility(self):
        for build, deferred, publish in [([], False, True), (["loan-export"], False, True),
                                         (["frontend"], True, True), (["frontend"], False, False)]:
            plan = dict(self.receipt["selection"], build=build, deferred=deferred, helm=False)
            self.assertFalse(dd.dev.eligible(plan, publish))
        self.assertTrue(dd.dev.eligible(self.receipt["selection"], True))
