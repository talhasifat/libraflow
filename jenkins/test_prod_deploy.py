"""Offline CD-08 checks. Synthetic approvals only. No network, AWS, Helm writes or live workloads."""
import base64
import datetime as dt
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import prod_approval as gate
import prod_deploy as client
import prod_node as node
import prod_tunnel as tunnel
import release_manifest as rm
from test_release_manifest import fixture

ROOT = Path(__file__).resolve().parents[1]
NOW = dt.datetime(2026, 12, 15, 11, 0, tzinfo=dt.timezone.utc)


class Delivery(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.attempt = "20261215T110000Z-123456789012"
        self.m = rm.generate(fixture(build=14), None)
        self.m["chart"]["gitTree"] = node.tree(ROOT/"helm/libraflow").hex()
        self.d = {n: self.m["components"][n]["manifestDigest"] for n in node.APPS}
        self.proof = dict(helm={"revision": 7, "status": "deployed"}, build=14, attempt=self.attempt,
                          revision=self.m["candidateRevision"], digests=self.d)
        self.req = dict(**gate.binding(self.m, self.proof), requestedAt=(NOW-gate.GRACE).isoformat(),
                        expiresAt=(NOW-gate.GRACE+gate.WINDOW).isoformat())
        self.a = dict(**self.req, requestSha256=rm.checksum(self.req), decision="APPROVED", approver="libraflow-ci-admin",
                      decidedAt=NOW.isoformat())
        self.payload = dict(instance=node.INSTANCE, manifest=self.m, approval=self.a, issuedAt=NOW.isoformat(),
                            power=dict(observedAt=NOW.isoformat(), stopAt=NOW.replace(hour=18).isoformat(),
                                       schedule=node.STOP_PREFIX+"20261216"))
        self.enterContext(patch.object(gate, "now", return_value=NOW))
        self.enterContext(patch.object(node, "now", return_value=NOW))
        self.enterContext(patch.object(gate, "REPORT", self.folder/"workspace.json"))
        self.enterContext(patch.object(gate.rollback, "attempt", return_value=self.folder))
        self.enterContext(patch.object(gate, "verified", return_value=(self.m, self.proof)))
        gate.atomic(self.folder/"prod-request.json", rm.canonical(self.req))
        gate.atomic(self.folder/"prod-approval.json", rm.canonical(self.a))
        gate.atomic(gate.REPORT, rm.canonical(self.a))
        self.handle = self.attempt + "." + self.a["requestSha256"]

    def test_binding_and_replay(self):
        folder, payload = client.authorized(self.handle, rm.checksum(self.a))
        self.assertEqual(payload, {k:v for k,v in self.payload.items() if k != "power"})
        (folder/"prod-dispatch.json").touch()
        with self.assertRaises(ValueError):
            client.authorized(self.handle, rm.checksum(self.a))

    def test_modified_or_missing_receipt(self):
        gate.atomic(gate.REPORT, rm.canonical(dict(self.a, build=15)))
        with self.assertRaises(ValueError):
            client.authorized(self.handle, rm.checksum(self.a))
        (self.folder/"prod-approval.json").unlink()
        with self.assertRaises(FileNotFoundError):
            client.authorized(self.handle, rm.checksum(self.a))

    def test_rejected_actor_decision_and_exporter(self):
        for change in (dict(approver="admin"), dict(decision="REJECTED"), dict(build=15),
                       dict(loanExporterApproved=True), dict(digests=dict(self.d, extra="export")),
                       dict(requestSha256="a"*64), dict(revision="c"*40)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                node.validate(dict(self.payload, approval=dict(self.a, **change)), NOW)

    def test_stale_or_queued(self):
        with self.assertRaises(ValueError):
            node.validate(self.payload, NOW+dt.timedelta(seconds=90))
        with self.assertRaises(ValueError):
            node.validate(dict(self.payload, issuedAt=NOW.isoformat(),
                               approval=dict(self.a, decidedAt=(NOW-gate.GRACE).isoformat())), NOW)

    def test_live_shutdown_budget(self):
        power = self.payload["power"]
        node.shutdown_budget(power, NOW, minutes=45, fresh=True)
        node.shutdown_budget(power, NOW.replace(hour=17, minute=30), minutes=15)
        with self.assertRaisesRegex(ValueError, "Stale PROD"):
            node.shutdown_budget(power, NOW+dt.timedelta(minutes=3), minutes=45, fresh=True)
        with self.assertRaisesRegex(ValueError, "Insufficient time"):
            node.shutdown_budget(power, NOW.replace(hour=17, minute=50), minutes=15)

    def test_real_signature_and_chart_packaging(self):
        key = self.folder/"test-key"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072",
                        "-out", str(key)], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(self.folder/"public")],
                       check=True, capture_output=True)
        packet = client.sign(self.payload, key)
        (self.folder/"chart").symlink_to(ROOT/"helm/libraflow", target_is_directory=True)
        here = Path.cwd()
        try:
            os.chdir(self.folder)
            self.assertEqual(node.signed_input(io.BytesIO(packet)), self.payload)
            data = rm.parse(packet)
            envelope = rm.parse(base64.b64decode(data["envelope"]))
            self.assertEqual(envelope["protocol"], node.GUARD_PROTOCOL)
            self.assertNotIn("manifest", envelope)
            old = rm.canonical(self.payload)
            signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key)],
                                       input=old, check=True, capture_output=True).stdout
            old_packet = rm.canonical(dict(envelope=base64.b64encode(old).decode(),
                                           signature=base64.b64encode(signature).decode()))
            with self.assertRaisesRegex(ValueError, "Unsupported PROD guard protocol"):
                node.signed_input(io.BytesIO(old_packet))
            data["envelope"] = "AAAA" + data["envelope"][4:]
            with self.assertRaises(subprocess.CalledProcessError):
                node.signed_input(io.BytesIO(rm.canonical(data)))
        finally:
            os.chdir(here)

    def test_guard_disconnect_and_out_of_order(self):
        with patch.object(client, "sign", return_value=b"approved"), patch.dict(os.environ, PROD_SIGNING_KEY="test"):
            for rows in ([], ["book-service", "user-service"], ["frontend", "frontend"]):
                proc = unittest.mock.Mock(stdin=io.BytesIO(), stdout=io.BytesIO(
                    b"".join(rm.canonical(dict(component=name)) for name in rows)))
                with patch.object(node, "receive", side_effect=lambda stream, *args: rm.parse(stream.readline())), \
                        patch.object(client, "upgrade") as upgrade, self.assertRaises(ValueError):
                    client.exchange(proc, 16443, self.payload, dict(completed=[]))
                self.assertEqual(upgrade.call_count, int(bool(rows)))

    def test_nonmatching_remote_proof(self):
        result = dict(instance=node.INSTANCE, status="success", step="complete", build=14, digests=self.d,
                      manifest=self.a["manifest"], approvalSha256=rm.checksum(self.a), previousDigests=self.d,
                      revision=6, previousRevision=6, completed=[], health=list(node.APPS), knownGoodSha256="9"*64)
        report = dict(completed=[])
        client.proof(result, self.a, report)
        self.assertEqual(report["revision"], 6)
        for change in (dict(approvalSha256="0"*64), dict(instance="other"), dict(revision=7)):
            with self.assertRaises(ValueError):
                client.proof(dict(result, **change), self.a, report)

    def test_restricted_identity(self):
        with self.assertRaises(ValueError), tunnel.forward(80, {}):
            self.fail("unexpected port allowed")
        source = (ROOT/"jenkins/prod_tunnel.py").read_text()
        self.assertIn("AWS-StartPortForwardingSession", source)
        self.assertIn("StrictHostKeyChecking=yes", source)
        self.assertNotIn("send-command", source)
        self.assertNotIn("s3://", source)

    def test_pipeline_runs_only_after_approval(self):
        pipeline = (ROOT/"Jenkinsfile").read_text()
        order = ["throw deliveryFailure", "approved = prodApproval()", "stage('Deploy, verify and recover PROD via SSM')",
                 "PROD_RECEIPT=", "withCredentials([", "libraflow-prod-aws", "prod_deploy.py", "reports/prod-deployment.json"]
        self.assertEqual(sorted(pipeline.index(x) for x in order), [pipeline.index(x) for x in order])
        self.assertEqual(pipeline.count("prod_deploy.py"), 1)
        self.assertNotIn("start-instances", pipeline)

    def setup_rollout(self):
        self.enterContext(patch.object(node, "ROOT", self.folder))
        self.enterContext(patch.object(node, "known_good", side_effect=lambda record: record))
        self.enterContext(patch.object(node, "kube"))
        self.collector = self.enterContext(patch.object(node, "run"))
        self.enterContext(patch.object(node, "backup_idle"))
        def remote(name, filename, revision):
            self.assertEqual(revision, 6 + len(self.upgrades))
            self.helm("upgrade", "-f", filename, "--wait")
        self.enterContext(patch.object(node, "request_upgrade", side_effect=remote))
        self.enterContext(patch.object(node, "capacity"))
        self.migrations = self.enterContext(patch.object(node, "migrations"))
        self.enterContext(patch.object(node, "protected", return_value={"pvc": "original"}))
        self.backup = self.enterContext(patch.object(node, "backup", return_value={"sha256": "b"*64}))
        self.runtime = self.enterContext(patch.object(node, "runtime"))
        self.enterContext(patch.object(node, "revision", side_effect=lambda: 6 + len(self.upgrades)))
        self.upgrades = []
        self.old = {n: "sha256:"+"b"*64 for n in node.APPS}
        self.old["frontend"] = self.d["frontend"]
        self.values = dict(environment="prod", loanExport=dict(enabled=True, suspend=False),
                           applications={n: dict(image=dict(digest=d)) for n, d in self.old.items()})
        self.enterContext(patch.object(node, "objects", side_effect=lambda data: data))
        self.enterContext(patch.object(node, "helm", side_effect=self.helm))

    def render(self, vals):
        result = {("CronJob", "libraflow-loan-export"): {"pvc": "original"}}
        for name in node.APPS:
            img = node.image(name, vals["applications"][name]["image"]["digest"])
            pod = dict(containers=[dict(name=name, image=img, imagePullPolicy="IfNotPresent")])
            if name in ("user-service", "loan-service"):
                pod["initContainers"] = [dict(name="migrate", image=img, imagePullPolicy="IfNotPresent")]
            result["Deployment", "libraflow-"+name] = dict(spec=dict(template=dict(spec=pod)))
        return result

    def helm(self, *args, **kwargs):
        if args[0] == "get":
            return json.dumps(self.values) if args[1] == "values" else self.render(self.values)
        values = json.loads(Path(args[args.index("-f")+1]).read_bytes())
        if args[0] == "template":
            return self.render(values)
        self.assertEqual(args[0], "upgrade")
        self.assertIn("--wait", args)
        self.assertEqual(values["loanExport"], self.values["loanExport"])
        changes = [n for n in node.APPS if values["applications"][n] != self.values["applications"][n]]
        self.assertEqual(len(changes), 1)
        self.upgrades.extend(changes)
        self.values = values

    def test_serialized_and_unchanged_skipped(self):
        self.setup_rollout()
        report = {}
        node.deploy(self.payload, self.folder, report)
        self.assertEqual(self.upgrades, list(node.APPS[:-1]))
        self.assertEqual(report["digests"], self.d)
        self.assertEqual(report["revision"], 10)
        self.assertEqual(self.runtime.call_count, 6)
        self.backup.assert_called_once()

    def test_migration_or_backup_failure_prevents_upgrade(self):
        self.setup_rollout()
        for guard in (self.migrations, self.backup):
            guard.side_effect = ValueError("stop")
            with self.assertRaises(ValueError):
                node.deploy(self.payload, self.folder, {})
            guard.side_effect = None
            self.assertFalse(self.upgrades)

    def test_confirmed_helm_failure_runs_recovery(self):
        self.setup_rollout()
        node.request_upgrade.side_effect = node.UpgradeFailed("user-service")
        with patch.object(node, "recover") as recovery:
            node.deploy(self.payload, self.folder, {})
        recovery.assert_called_once()
        self.assertEqual(recovery.call_args.args[0]["digests"], self.old)

    def test_lost_upgrade_ack_blocks_recovery_and_retains_pending(self):
        self.setup_rollout()
        node.request_upgrade.side_effect = ValueError("Guard channel interrupted")
        with patch.object(node, "recover") as recovery, self.assertRaisesRegex(ValueError, "interrupted"):
            node.dispatch(self.payload)
        recovery.assert_not_called()
        self.assertTrue((self.folder/"pending.json").is_file())

    def test_partial_rollout_retains_original_revision(self):
        self.setup_rollout()
        self.runtime.side_effect = [None, None, ValueError("bad second rollout")]
        with patch.object(node, "recover") as rollback:
            node.deploy(self.payload, self.folder, {})
        rollback.assert_called_once()
        self.assertEqual(rollback.call_args.args[0]["revision"], 6)
        recovery = json.loads((self.folder/"previous.json").read_bytes())
        self.assertEqual(recovery["revision"], 6)
        self.assertEqual(recovery["digests"], self.old)
        self.assertEqual(len(self.upgrades), 2)

    def test_exporter_refusal_before_first_write_archives_only_this_attempt(self):
        self.setup_rollout()
        for index, reason in enumerate((
            b"The next loan exporter launch is too close for this operation.",
            b"The scheduled loan exporter can still be dispatched.",
            b"The loan exporter has active or unfinished work.",
        )):
            with self.subTest(check=index), patch.object(node, "emit") as emit:
                root = self.folder/str(index)
                root.mkdir()
                attempt = root/self.a["manifest"]
                busy = subprocess.CalledProcessError(1, "backup", stderr=b"Backup failed: "+reason+b"\n")
                self.collector.side_effect = [None]*index + [busy]
                with patch.object(node, "ROOT", root):
                    with self.assertRaises(node.ExporterBusy):
                        node.dispatch(self.payload)
                    self.assertFalse(self.upgrades)
                    self.assertFalse((root/"pending.json").exists())
                    marker = json.loads((attempt/"pending.reconciled.json").read_bytes())
                    self.assertEqual(marker["manifest"], self.a["manifest"])
                    result = json.loads((attempt/"result.json").read_bytes())
                    emit.assert_called_once_with(result)
                    client_report = {}
                    with self.assertRaisesRegex(ValueError, "PROD release failed"):
                        client.failure(result, self.a, client_report)
                    self.assertEqual(client_report, dict(status="blocked", step="exporter-busy"))
                    with self.assertRaises(FileExistsError):
                        node.dispatch(self.payload)

    def test_exporter_refusal_cannot_clear_a_changed_marker(self):
        self.setup_rollout()
        pending = self.folder/"pending.json"

        def changed(*args):
            node.save(pending, {"manifest": "different"})
            raise node.ExporterBusy

        self.collector.side_effect = changed
        with self.assertRaises(node.ExporterBusy):
            node.dispatch(self.payload)
        self.assertEqual(json.loads(pending.read_bytes()), {"manifest": "different"})

    def test_unknown_exporter_error_retains_pending(self):
        self.setup_rollout()
        self.collector.side_effect = subprocess.CalledProcessError(
            1, "backup", stderr=b"Backup failed: Cannot establish the next loan exporter dispatch.")
        with self.assertRaises(subprocess.CalledProcessError):
            node.dispatch(self.payload)
        self.assertTrue((self.folder/"pending.json").is_file())

    def test_exporter_refusal_after_upgrade_retains_pending(self):
        self.setup_rollout()
        # Both the next upgrade and recovery encounter the same busy exporter.
        self.collector.side_effect = [None, None, None, node.ExporterBusy(), node.ExporterBusy()]
        with self.assertRaises(node.ExporterBusy):
            node.dispatch(self.payload)
        self.assertEqual(self.upgrades, [node.APPS[0]])
        self.assertTrue((self.folder/"pending.json").is_file())

    def test_interruption_blocks_following_release(self):
        with patch.object(node, "ROOT", self.folder), patch.object(node, "deploy", side_effect=TimeoutError) as deploy:
            with self.assertRaises(TimeoutError):
                node.dispatch(self.payload)
            original = (self.folder/"pending.json").read_bytes()
            other = dict(self.a, manifest="e"*64)
            with patch.object(node, "emit") as emit, self.assertRaisesRegex(ValueError, "Unresolved"):
                node.dispatch(dict(self.payload, approval=other))
            report = {}
            with self.assertRaisesRegex(ValueError, "PROD release failed"):
                client.failure(emit.call_args.args[0], other, report)
            self.assertEqual(report, dict(status="blocked", step="previous-deployment-pending"))
            self.assertEqual((self.folder/"pending.json").read_bytes(), original)
            deploy.assert_called_once()
            self.assertTrue((self.folder/"pending.json").is_file())
            self.assertEqual(json.loads((self.folder/self.a["manifest"]/"result.json").read_bytes())["status"], "blocked")

    def test_node_rejects_replay_after_success(self):
        def finish(payload, folder, report):
            report.update(status="success", step="complete")
        with patch.object(node, "ROOT", self.folder), patch.object(node, "deploy", side_effect=finish) as deploy:
            node.dispatch(self.payload)
            with self.assertRaises(FileExistsError):
                node.dispatch(self.payload)
            deploy.assert_called_once()

    def test_lost_send_response_burns_attempt(self):
        self.enterContext(patch.object(client, "REPORT", self.folder/"report"))
        self.enterContext(patch.object(gate.dd, "DELIVERY", self.folder))
        self.enterContext(patch.dict(os.environ, PROD_REQUEST=self.handle, PROD_RECEIPT=rm.checksum(self.a)))
        self.enterContext(patch.object(tunnel, "preflight", return_value={}))
        self.enterContext(patch.object(tunnel, "power_readback", return_value=self.payload["power"]))
        dispatch = self.enterContext(patch.object(client, "deliver", side_effect=TimeoutError))
        original = os.umask(0o077)
        try:
            with self.assertRaises(TimeoutError):
                client.main()
            with self.assertRaises(ValueError):
                client.main()
        finally:
            os.umask(original)
        dispatch.assert_called_once()
        self.assertTrue((self.folder/"prod-dispatch.json").exists())

    def test_chart_or_exporter_change_stops_before_backup(self):
        self.setup_rollout()
        render = self.render
        def drift(values):
            objects = render(values)
            if values != self.values:
                objects["CronJob", "libraflow-loan-export"]["pvc"] = "changed"
            return objects
        self.render = drift
        with self.assertRaisesRegex(ValueError, "outside approved images"):
            node.deploy(self.payload, self.folder, {})
        self.backup.assert_not_called()
        self.assertFalse(self.upgrades)

    def test_noop_never_upgrades(self):
        self.setup_rollout()
        for n in node.APPS:
            self.values["applications"][n]["image"]["digest"] = self.d[n]
        report = {}
        node.deploy(self.payload, self.folder, report)
        self.backup.assert_not_called()
        self.assertEqual(report["completed"], [])
        self.assertEqual(report["revision"], 6)
