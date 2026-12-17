"""Check the live operating safeguards without AWS or Kubernetes writes."""
import datetime as dt
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

import prod_node as node
import prod_tunnel as tunnel

spec = importlib.util.spec_from_file_location("backup_safety_fixture", Path(__file__).resolve().parents[1]/"scripts/prod-backup.py")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)
NOW = dt.datetime(2026, 12, 17, 3, 30, tzinfo=dt.timezone.utc)
NAME = node.STOP_PREFIX+"20261218"


class LiveShutdown(unittest.TestCase):
    def setUp(self):
        self.health = {"InstanceStatuses":[{
            "InstanceId":node.INSTANCE, "InstanceState":{"Name":"running"},
            "SystemStatus":{"Status":"ok"}, "InstanceStatus":{"Status":"ok"}}]}
        self.summary = {"Schedules":[{"Name":NAME,"GroupName":"default","State":"ENABLED"}]}
        self.schedule = {"Name":NAME,"GroupName":"default","State":"ENABLED",
            "ScheduleExpression":"at(2026-12-18T00:00:00)","ScheduleExpressionTimezone":"Asia/Dhaka",
            "FlexibleTimeWindow":{"Mode":"OFF"},
            "Target":{"Arn":"arn:aws:scheduler:::aws-sdk:ec2:stopInstances",
                      "RoleArn":"arn:aws:iam::072262450408:role/trainee-30260-libraflow-role-scheduler",
                      "Input":json.dumps({"InstanceIds":[node.INSTANCE]}),
                      "RetryPolicy":{"MaximumEventAgeInSeconds":300}}}
        self.enterContext(patch.object(tunnel,"now",return_value=NOW))
        self.enterContext(patch.object(subprocess,"run",side_effect=self.aws))

    def aws(self, args, **kwargs):
        for name, response in (("describe-instance-status",self.health),("list-schedules",self.summary),
                               ("get-schedule",self.schedule)):
            if name in args:
                return subprocess.CompletedProcess(args, 0, node.canonical(response))
        self.fail("Non-read-only AWS command")

    def test_morning_is_allowed_with_a_healthy_node_and_live_shutdown(self):
        proof=tunnel.power_readback({})
        self.assertEqual(proof["stopAt"],"2026-12-17T18:00:00+00:00")
        self.assertEqual(proof["schedule"],NAME)

    def test_unhealthy_host_cannot_promote(self):
        self.health["InstanceStatuses"][0]["SystemStatus"]["Status"]="impaired"
        with self.assertRaisesRegex(ValueError,"healthy"):
            tunnel.power_readback({})

    def test_wrong_target_and_insufficient_headroom_are_rejected(self):
        self.schedule["Target"]["Input"]='{"InstanceIds":["another-instance"]}'
        with self.assertRaisesRegex(ValueError,"Unsafe PROD"):
            tunnel.power_readback({})
        self.schedule["Target"]["Input"]=json.dumps({"InstanceIds":[node.INSTANCE]})
        with patch.object(tunnel,"now",return_value=dt.datetime(2026,12,17,17,40,tzinfo=dt.timezone.utc)), \
                self.assertRaisesRegex(ValueError,"Insufficient time"):
            tunnel.power_readback({})

    def test_missing_shutdown_and_active_retry_are_rejected(self):
        self.summary["Schedules"].clear()
        with self.assertRaisesRegex(ValueError,"No bounded set"):
            tunnel.power_readback({})
        self.summary["Schedules"]=[{"Name":NAME,"GroupName":"default","State":"ENABLED"}]
        with patch.object(tunnel,"now",return_value=dt.datetime(2026,12,17,18,0,20,tzinfo=dt.timezone.utc)), \
                self.assertRaisesRegex(ValueError,"still be retried"):
            tunnel.power_readback({})


class ExportAndBackup(unittest.TestCase):
    def setUp(self):
        zone=ZoneInfo("Asia/Dhaka")
        self.current=dt.datetime(2026,12,17,9,45,tzinfo=zone)
        self.cron={"spec":{"schedule":"30 10 * * 1-5","timeZone":"Asia/Dhaka","concurrencyPolicy":"Forbid",
                           "startingDeadlineSeconds":7200}}
        self.jobs=[]
        self.enterContext(patch.object(backup,"get",side_effect=lambda *a: self.cron if a[0]=="cronjob" else {"items":self.jobs}))

    def test_morning_has_no_fixed_gate_and_due_time_uses_live_cron(self):
        self.assertEqual(backup.exporter_guard(900,at=self.current), self.cron)
        self.cron["spec"]["schedule"]="55 9 * * 1-5"
        with self.assertRaisesRegex(backup.BackupError,"too close"):
            backup.exporter_guard(900,at=self.current)

    def test_newly_created_or_delayed_export_blocks_only_until_safe(self):
        self.jobs.append({"metadata":{"name":"libraflow-loan-export-new"}})
        with self.assertRaisesRegex(backup.BackupError,"unfinished"):
            backup.exporter_guard(at=self.current)
        self.jobs[:] = [{"metadata":{"name":"manual-export"},"spec":{"template":{"spec":{
            "serviceAccountName":"libraflow-loan-export"}}},"status":{"active":1}}]
        with self.assertRaisesRegex(backup.BackupError,"unfinished"):
            backup.exporter_guard(at=self.current)
        self.jobs.clear()
        late=self.current.replace(hour=10,minute=35)
        with self.assertRaisesRegex(backup.BackupError,"still be dispatched"):
            backup.exporter_guard(at=late)
        self.cron["status"]={"lastScheduleTime":late.replace(minute=30).isoformat()}
        self.assertEqual(backup.exporter_guard(at=late),self.cron)

    def test_same_backup_flock_excludes_conflicting_collection(self):
        with tempfile.TemporaryDirectory() as root, patch.object(node,"BACKUPS",Path(root)):
            p=Path(root)/".collect.lock"
            with os.fdopen(os.open(p,os.O_CREAT|os.O_RDWR,0o600),"r+b") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaisesRegex(ValueError,"conflicting PROD backup"):
                    with node.backup_idle():
                        self.fail("Contended lock allowed")
            with node.backup_idle():
                self.assertEqual(p.stat().st_mode&0o777,0o600)
