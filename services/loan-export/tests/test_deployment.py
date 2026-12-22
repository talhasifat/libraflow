import json
import os
import runpy
import subprocess
import sys
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from loan_export import __main__ as cli


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("day", [12, 13, 16, 25])
def test_scheduled_runner_skips_weekends_and_project_holidays(day, monkeypatch, capsys):
    monkeypatch.setattr(cli, "datetime", SimpleNamespace(now=lambda zone: datetime(2026, 12, day, 10, 30, tzinfo=zone)))
    monkeypatch.setattr(sys, "argv", ["loan_export", "catch-up", "--scheduled"])
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out) == {"event": "non_working_day", "date": f"2026-12-{day:02d}"}


def test_scheduled_manifest():
    yaml = pytest.importorskip("yaml")
    helm = os.environ.get("LOAN_EXPORT_TEST_HELM")
    if not helm:
        pytest.skip("Set LOAN_EXPORT_TEST_HELM to the Helm executable for chart tests.")
    base = [helm, "template", "libraflow", "helm/libraflow", "-n", "libraflow-prod", "-f", "helm/libraflow/values-prod.yaml",
            "--set-string", "appImages.registry=072262450408.dkr.ecr.us-east-2.amazonaws.com",
            "--set-string", "storage.className=libraflow-local-retain"]
    for app in ("frontend", "user-service", "loan-service", "book-service", "notification-service"):
        base += ["--set-string", f"applications.{app}.image.digest=sha256:{'0'*64}"]
    enabled = ["-f", "helm/libraflow/values-loan-export-prod.yaml", "--set-string", f"loanExport.imageDigest=sha256:{'f'*64}",
               "--set-string", "loanExport.roleArn=arn:aws:iam::072262450408:role/trainee-30260-libraflow-role-loan-export",
               "--set-string", "loanExport.firstDate=2026-12-10", "--set-string", "loanExport.nodePrivateIp=10.60.1.197"]

    def render(*args):
        return [x for x in yaml.safe_load_all(subprocess.check_output([*base, *args], text=True, cwd=ROOT)) if x]

    baseline = render()
    chart = render(*enabled)
    assert len(baseline) + 4 == len(chart)
    assert not any(item["kind"] == "CronJob" for item in baseline)
    resources = {item["kind"]: item for item in chart if item["metadata"]["name"].startswith("libraflow-loan-export")}
    assert set(resources) == {"CronJob", "PersistentVolumeClaim", "ServiceAccount", "NetworkPolicy"}
    cron = resources["CronJob"]["spec"]
    assert (cron["schedule"], cron["timeZone"], cron["suspend"], cron["concurrencyPolicy"]) == ("30 10 * * 1-5", "Asia/Dhaka", True, "Forbid")
    pod = cron["jobTemplate"]["spec"]["template"]["spec"]
    assert pod["serviceAccountName"] == "libraflow-loan-export" and pod["automountServiceAccountToken"] is False
    token = next(vol for vol in pod["volumes"] if vol["name"] == "broker-identity")["projected"]["sources"][0]["serviceAccountToken"]
    assert token["audience"] == "libraflow-loan-export-credentials" and token["expirationSeconds"] == 600
    assert next(vol for vol in pod["volumes"] if vol["name"] == "broker-tls")["configMap"]["name"] == "libraflow-loan-export-broker-tls"
    env = {entry["name"]: entry.get("value") for entry in pod["containers"][0]["env"]}
    assert env["AWS_EC2_METADATA_DISABLED"] == "true"
    assert env["EXPORT_CREDENTIAL_BROKER_URL"] == "https://10.60.1.197:9443/credentials"
    assert "AWS_WEB_IDENTITY_TOKEN_FILE" not in env and "AWS_ACCESS_KEY_ID" not in env
    assert not pod.get("hostNetwork", False)
    assert pod["containers"][0]["args"] == ["catch-up", "--scheduled"]
    assert pod["containers"][0]["resources"]["limits"]["memory"] == "128Mi"
    assert resources["PersistentVolumeClaim"]["spec"]["storageClassName"] == "libraflow-local-retain"
    postgres = next(x for x in chart if x["kind"] == "NetworkPolicy" and x["metadata"]["name"] == "libraflow-postgres")
    assert any(rule["podSelector"]["matchLabels"]["app.kubernetes.io/component"] == "loan-export"
               for rule in postgres["spec"]["ingress"][0]["from"])
    assert "169.254.0.0/16" in resources["NetworkPolicy"]["spec"]["egress"][-1]["to"][0]["ipBlock"]["except"]
    assert {"to": [{"ipBlock": {"cidr": "10.60.1.197/32"}}], "ports": [{"protocol": "TCP", "port": 9443}]} in resources["NetworkPolicy"]["spec"]["egress"]
    active = next(item for item in render(*enabled, "--set", "loanExport.suspend=false") if item["kind"] == "CronJob")
    assert active["spec"]["suspend"] is False


@pytest.mark.parametrize(
    "payload",
    [b"", b'{"loan_id":"1","updated_at":"2026-12-03T18:00:00Z","borrowed_at":null,"returned_at":null}\n'],
    ids=["empty", "one-record"],
)
def test_existing_notebook_validates_daily_bytes(payload):
    parameters = {
        "export_path": "/Volumes/workspace/default/libraflow_checkpoint1/loans/date=2026-12-04/loans-daily.jsonl",
        "export_date": "2026-12-04", "sha256": sha256(payload).hexdigest(),
        "expected_rows": str(payload.count(b"\n")), "borrows": "0", "returns": "0",
    }
    proofs = []
    set_task_value = Mock()

    def open_volume_file(path, mode):
        assert path == parameters["export_path"]
        assert mode == "rb"
        return BytesIO(payload)

    scope = {
        "open": open_volume_file,
        "dbutils": SimpleNamespace(
            widgets=SimpleNamespace(text=lambda *_: None, get=parameters.__getitem__),
            jobs=SimpleNamespace(taskValues=SimpleNamespace(set=set_task_value)),
            notebook=SimpleNamespace(exit=proofs.append),
        ),
    }
    notebook = ROOT / "infra/databricks/validate-daily-loan-export.py"
    runpy.run_path(str(notebook), init_globals=scope)
    assert set_task_value.call_args_list == [
        call(key="all_borrows_in_file", value=True),
        call(key="all_returns_in_file", value=True),
    ]
    assert json.loads(proofs[0]) == {"date": "2026-12-04", "sha256": parameters["sha256"],
                                     "records": int(parameters["expected_rows"]), "borrows": 0, "returns": 0}
    set_task_value.reset_mock()
    parameters["sha256"] = "a" * 64
    with pytest.raises(ValueError, match="SHA-256"):
        runpy.run_path(str(notebook), init_globals=scope)
    set_task_value.assert_not_called()
    assert len(proofs) == 1
