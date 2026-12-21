"""Exercise CD-08 locally with synthetic credentials and no AWS or Kubernetes calls."""
from contextlib import contextmanager
import datetime as dt
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import yaml
import prod_deploy as client
import prod_tunnel as tunnel
import prod_node as node


class Tunnel(unittest.TestCase):
    def test_both_sessions_closed_on_failed_tls(self):
        events = []

        @contextmanager
        def forward(port, env):
            events.append(port)
            try:
                yield port
            finally:
                events.append(-port)

        with patch.object(tunnel, "forward", forward), patch.object(tunnel, "guard") as guard, \
                patch.object(tunnel, "check_tls", side_effect=ValueError), self.assertRaises(ValueError):
            client.deliver({}, {}, {})
        guard.assert_not_called()
        self.assertEqual(events, [6443, 22, -22, -6443])

    def test_session_cleanup_on_cancel_and_failed_termination(self):
        with patch.object(tunnel.socket, "socket") as socket, patch.object(subprocess, "Popen") as start, \
                patch.object(tunnel.select, "select", return_value=([1], [], [])), \
                patch.object(tunnel.os, "read", return_value=b"SessionId: fixture-123\nPort 16443 opened\n"), \
                patch.object(subprocess, "run", side_effect=TimeoutError) as end, \
                patch.object(tunnel, "stop") as stop, self.assertRaises(TimeoutError):
            socket.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 16443)
            proc = start.return_value.__enter__.return_value
            proc.poll.return_value = None
            with tunnel.forward(6443, {}) as port:
                self.assertEqual(port, 16443)
                raise InterruptedError
        self.assertIn("portNumber=6443,localPortNumber=16443", start.call_args.args[0])
        self.assertEqual(end.call_args.args[0][-3:], ["terminate-session", "--session-id", "fixture-123"])
        stop.assert_called_once_with(proc)

    def test_missing_owner_pin_never_reads_aws(self):
        with patch.object(tunnel, "ancestors", side_effect=FileNotFoundError), \
                patch.object(subprocess, "run") as aws, self.assertRaises(FileNotFoundError):
            tunnel.preflight()
        aws.assert_not_called()

    def test_no_wrong_principal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tunnel, "CONFIG", Path(tmp)), \
                patch.object(tunnel, "CA", Path(tmp)/"ca"), patch.object(tunnel, "ancestors"), \
                patch.object(tunnel, "inspect_path"), patch.dict(os.environ, PROD_AWS_FILE="/synthetic"), \
                patch.object(subprocess, "run", return_value=Mock(stdout=b"wrong")):
            (Path(tmp)/"authorized-arn").write_text("arn:aws:iam::072262450408:user/test")
            tunnel.CA.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "CA"):
                tunnel.preflight()
            with patch.object(tunnel, "CA_SHA", node.sha(b"bad")), self.assertRaisesRegex(ValueError, "principal"):
                tunnel.preflight()

    def test_restricted_role(self):
        policy = Path(__file__).resolve().parents[1]/"infra/k3s/prod-jenkins-rbac.yaml"
        sa, admission, binding, role, grant = yaml.safe_load_all(policy.read_text())
        self.assertFalse(sa["automountServiceAccountToken"])
        self.assertEqual(sa["metadata"]["name"], node.DEPLOYER)
        self.assertEqual(grant["subjects"][0]["namespace"], node.NS)
        self.assertEqual(binding["spec"]["validationActions"], ["Deny"])
        self.assertEqual(admission["spec"]["failurePolicy"], "Fail")
        writes = {}
        for rule in role["rules"]:
            self.assertFalse(set(rule["resources"]) & {"*", "pods/exec", "secrets", "serviceaccounts/token"})
            if set(rule["verbs"]) - {"list", "get", "watch"}:
                writes[tuple(rule["resources"])] = rule
        self.assertEqual(set(writes), {("deployments",), ("configmaps",)})
        self.assertEqual(set(writes["deployments",]["resourceNames"]), {"libraflow-"+n for n in node.APPS})

    def test_node_issues_only_for_fixed_identity_and_requires_ack(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(node, "kube") as kube, \
                patch.object(node, "receive", side_effect=[{"renew":"frontend"}, {"wrong":"frontend"}]), \
                patch.object(node.sys, "stdout", io.StringIO()) as pipe:
            kube.return_value = b'{"status":{"token":"test","expirationTimestamp":"fixture"}}'
            path = Path(tmp)/"values"
            path.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "acknowledged"):
                node.request_upgrade("frontend", path, 6)
            kube.assert_called_once_with("create", "token", "jenkins-deployer", "--duration=10m", "-o", "json")
            self.assertEqual(json.loads(pipe.getvalue().splitlines()[0])["valuesSha256"], node.sha(b"{}"))


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.values = dict(applications={"frontend": {"image": {"digest": "old"}}}, loanExport={"enabled": True})
        digest = "sha256:" + "c"*64
        intended = json.loads(json.dumps(self.values))
        intended["applications"]["frontend"]["image"]["digest"] = digest
        self.data = node.canonical(intended)
        self.step = dict(component="frontend", revision=6, token="fake.test.token", valuesSha256=node.sha(self.data),
                         expires=(client.gate.now()+dt.timedelta(minutes=10)).isoformat())
        self.payload = dict(approval=dict(digests={"frontend": digest}), manifest=dict(chart={"gitTree": "00"}), power={})
        self.enterContext(patch.object(client.gate.dd, "tree_id", return_value=b"\0"))
        self.enterContext(patch.object(node, "shutdown_budget"))
        self.context = self.enterContext(patch.object(node, "ScopedKube"))
        self.context.return_value.run.side_effect = self.run_command
        self.context.return_value.check_identity.side_effect = self.check_identity
        self.enterContext(patch.dict(os.environ, AWS_ACCESS_KEY_ID="fixture", PROD_AWS_FILE="/synthetic"))
        self.identity = True
        self.calls = []
        self.timeout_stage = None

    def check_identity(self):
        self.calls.append("auth")
        if not self.identity:
            raise ValueError("Wrong PROD ServiceAccount")

    def run_command(self, tool, action, *args, data=None, **kwargs):
        self.calls.append(action)
        if action == "upgrade":
            self.assertEqual(data, self.data)
            self.assertIn("--no-hooks", args)
            self.assertNotIn("--wait", args)
        if action == "rollout":
            self.assertIn("--timeout=5m", args)
            self.assertGreater(kwargs["timeout"], 300)
        if action == self.timeout_stage:
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        return node.canonical({"history":[dict(revision=6, status="deployed")], "get":self.values}.get(action, {}))

    def upgrade(self, step=None):
        return client.upgrade(16443, self.step if step is None else step, self.payload, lambda: self.step)

    def check_cleanup(self):
        self.assertFalse(Path(self.context.call_args.args[0]).exists())

    def test_upgrade_only_exact_values(self):
        self.upgrade()
        self.assertEqual(self.calls, ["auth", "history", "get", "upgrade", "rollout"])
        self.check_cleanup()

    def test_watch_command_failure_is_reportable(self):
        self.context.return_value.run.side_effect = [
            node.canonical([dict(revision=6, status="deployed")]), node.canonical(self.values),
            subprocess.CalledProcessError(1, ["helm"])
        ]
        with self.assertRaises(node.UpgradeFailed):
            self.upgrade()
        self.check_cleanup()

    def test_failed_upgrade_cleans_up(self):
        self.timeout_stage = "upgrade"
        with self.assertRaises(subprocess.TimeoutExpired):
            self.upgrade()
        self.assertNotIn("rollout", self.calls)
        self.check_cleanup()

    def test_read_only_rollout_timeout_triggers_recovery(self):
        self.timeout_stage = "rollout"
        with self.assertRaises(node.UpgradeFailed):
            self.upgrade()
        self.assertEqual(self.calls, ["auth", "history", "get", "upgrade", "rollout"])
        self.check_cleanup()

    def test_wrong_identity(self):
        self.identity = False
        with self.assertRaisesRegex(ValueError, "ServiceAccount"):
            self.upgrade()
        self.check_cleanup()
        self.assertEqual(self.calls, ["auth"])

    def test_values_and_revision_drift(self):
        for change in [dict(revision=7), dict(valuesSha256="0"*64)]:
            with self.assertRaises(ValueError):
                self.upgrade(dict(self.step, **change))
            self.check_cleanup()
        self.assertNotIn("upgrade", self.calls)
