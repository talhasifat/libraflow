"""Check the existing PROD host. Optionally restore an exact backup only in local Docker."""

import argparse
import base64
import datetime as dt
import hashlib
import json
import re
import sys
import tempfile
import time
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
APPS = (
    "frontend",
    "user-service",
    "book-service",
    "loan-service",
    "notification-service",
)
STORES = ("postgres", "mongodb", "rabbitmq")
REGION = "us-east-2"
BUCKET = "trainee-30260-libraflow-s3-backup"
DHAKA = dt.timezone(dt.timedelta(hours=6))
# The SSM payload is fixed. No input values are interpolated into commands.
OBSERVE = r"""
import json, subprocess, hashlib
from pathlib import Path
def read(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=24).stdout.decode()
def k(*args):
    return read('k3s','kubectl','-n','libraflow-prod',*args)
def db(component,*args):
    return k('exec','libraflow-'+component+'-0','-c',component,'--',*args)
def resources(kind):
    return json.loads(k('get',kind,'-o','json'))['items']
lines=read('journalctl','-u','libraflow-backup.service','-n','100','--no-pager','-o','cat').splitlines()
receipt={}
for line in reversed(lines):
    if not line.startswith('{'): continue
    r=json.loads(line)
    if r.get('version_id') and r.get('verified_utc'):
        receipt={key:r[key] for key in ['archive','bytes','sha256','version_id','verified_utc','bucket','key']}
        break
record=Path('/var/lib/libraflow/deployments')
good=json.loads((record/'known-good.json').read_bytes()) if (record/'known-good.json').is_file() else {}
release,=json.loads(read('env','HELM_DRIVER=configmap','helm','list','--kubeconfig','/etc/rancher/k3s/k3s.yaml',
                        '-n','libraflow-prod','--filter','^libraflow$','-o','json'))
workloads={}
for w in resources('deployments,statefulsets'):
    n=w['metadata']['name'].removeprefix('libraflow-')
    spec=w['spec']
    state=w['status']
    ready=spec['replicas']>0 and state.get('readyReplicas')==state.get('updatedReplicas')==spec['replicas']
    image=spec['template']['spec']['containers'][0]['image']
    workloads[n]=dict(ready=ready, image=image)
claims={p['metadata']['name']:p['status']['phase'] for p in resources('pvc')}
cron=json.loads(k('get','cronjob','libraflow-loan-export','-o','json'))
timer=Path('/etc/systemd/system/libraflow-backup.timer')
units=['libraflow-backup.timer','libraflow-readiness.timer','libraflow-monitoring-gateway.service']
services={n:read('systemctl','show',n,'--property=ActiveState','--value').strip() for n in units}
routes={}
for n in ('frontend','user-service','book-service','loan-service','notification-service'):
    routes[n]=read('curl','-sS','--max-time','5','http://127.0.0.1:19106/health/'+n).strip()=='libraflow-ready'
counts={}
for name,dbname in [('users','users_db'),('loans','loans_db'),('outbox_events','loans_db')]:
    counts[name]=int(db('postgres','psql','-XqwAt','-v','ON_ERROR_STOP=1','-U','postgres','-d',dbname,
                       '-c','SELECT count(*) FROM public.'+name))
js='''const a=db.getSiblingDB("admin").auth(process.env.MONGO_INITDB_ROOT_USERNAME,process.env.MONGO_INITDB_ROOT_PASSWORD);
if(a!==1 && !a.ok) quit(2);
print(JSON.stringify({books:db.getSiblingDB("books_db").books.countDocuments(),
                       notifications:db.getSiblingDB("notifications_db").notifications.countDocuments()}));
'''
counts.update(json.loads(db('mongodb','mongosh','--quiet','--norc','--eval',js).strip().splitlines()[-1]))
print(json.dumps(dict(receipt=receipt,revision=int(release['revision']),deployed=release['status']=='deployed',
    known_revision=good.get('revision'),known_digests=good.get('digests',{}),pending=(record/'pending.json').exists(),
    workloads=workloads,claims=claims,units=services,routes=routes,counts=counts,
    timer_sha=hashlib.sha256(timer.read_bytes()).hexdigest() if timer.exists() else None,
    cron_suspended=cron['spec'].get('suspend',False),cron_active=bool(cron.get('status',{}).get('active')),
    cron_last=cron.get('status',{}).get('lastSuccessfulTime'),
    cron_image=cron['spec']['jobTemplate']['spec']['template']['spec']['containers'][0]['image'])))
"""


class Blocked(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


# Allow the read-only workflow on an older checkout without mixing recovery sources.
# Only the fixed Git snapshot may provide the fallback verifier and chart.
SNAPSHOT_SHA = "c9c073bfd1b83f900a77ccb214365dd09c505d8d7ee43ff3bdcd3ea8f14548f0"


def sources():
    if (ROOT / "scripts/isolated_restore.py").is_file():
        return ROOT, None
    support = ROOT / ".cache/prod-readiness-26fcdc4/support"
    require((support / "files.json").is_file(), "Run from a complete handover checkout")
    index = (support / "files.json").read_bytes()
    require(
        hashlib.sha256(index).hexdigest() == SNAPSHOT_SHA, "Incorrect support revision"
    )
    files = json.loads(index)
    for name, pin in files.items():
        require(
            hashlib.sha256((support / name).read_bytes()).hexdigest() == pin,
            "Incorrect support file digest",
        )
    sys.path.append(str(support / "scripts"))
    return support, [name for name in files if name.startswith("helm/libraflow/")]


def chart_check(folder, metadata, first_date, source, files):
    import rebuild_prod

    digests = {}
    for item in metadata["workload_specs"]:
        n = item["name"].removeprefix("libraflow-")
        if n in APPS + ("loan-export",):
            digests[n] = item["images"][n].rsplit("@", 1)[-1]
    for row in metadata["running_pod_image_ids"]:
        for n in STORES:
            if row["name"] == "libraflow-" + n + "-0":
                digests[n] = row["image_ids"][n].rsplit("@", 1)[-1]
    if set(digests) != set(APPS + STORES + ("loan-export",)) or not all(
        re.fullmatch("sha256:[a-f0-9]{64}", d) for d in digests.values()
    ):
        return False
    # Local lint + template only. No Kubernetes API call or image pulls.
    try:
        rebuild_prod.prepare_charts(
            folder,
            {"digests": digests},
            metadata["aws"]["account"],
            "10.60.1.100",
            first_date,
            snapshot=(source, files) if files else None,
        )
    except rebuild_prod.Stop:
        return False
    return True


def observe(target):
    """Run only the fixed inventory in the normal authenticated operator terminal."""
    import queue
    import threading
    import zlib

    from winpty import PtyProcess

    # Short lines survive terminal wrapping. A digest detects missing or altered lines.
    program = OBSERVE.replace(
        "print(json.dumps(dict(receipt=", "output=(json.dumps(dict(receipt="
    )
    program += """
import zlib,base64,textwrap
payload=base64.b64encode(zlib.compress(output.encode())).decode()
for fragment in textwrap.wrap(payload,48):
    print('LFD:'+fragment)
print('LFH:'+hashlib.sha256(output.encode()).hexdigest())
"""
    encoded = base64.b64encode(zlib.compress(program.encode())).decode()
    require(len(encoded) < 3700, "Host observation exceeds terminal line budget")
    shell = PtyProcess.spawn(
        [
            "aws.exe",
            "ssm",
            "start-session",
            "--profile",
            "libraflow",
            "--region",
            REGION,
            "--target",
            target,
            "--no-cli-pager",
        ],
        dimensions=(60, 160),
    )
    chunks = queue.Queue()

    def reader():
        try:
            while True:
                chunks.put(shell.read(4096))
        except (EOFError, OSError):
            chunks.put(None)

    threading.Thread(target=reader, daemon=True).start()

    def wait(pattern, seconds):
        text = ""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and len(text) < 60000:
            try:
                chunk = chunks.get(timeout=1)
            except queue.Empty:
                continue
            if not chunk:
                break
            text += chunk
            clean = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", text)
            if re.search(pattern, clean):
                return clean
        raise Blocked("No complete response from the approved Session Manager shell")

    try:
        wait(r"[$#] *$", 45)
        shell.write(
            "sudo -n python3 -IB -c 'import zlib,base64;exec(zlib.decompress(base64.b64decode(\""
            + encoded
            + "\")))'\r"
        )
        text = wait(r"LFH:[a-f0-9]{64}|Traceback \(most recent call last\)", 125)
        require("Traceback" not in text, "Host observation did not complete")
        raw = zlib.decompress(
            base64.b64decode(
                "".join(re.findall(r"LFD:([a-zA-Z0-9+/=]+)", text)), validate=True
            )
        )
        require(
            hashlib.sha256(raw).hexdigest()
            == re.search(r"LFH:([a-f0-9]{64})", text)[1],
            "Terminal inventory incomplete",
        )
        return json.loads(raw)
    finally:
        if shell.isalive():
            shell.write("exit\r")
            for _ in range(30):
                if not shell.isalive():
                    break
                time.sleep(0.1)
        shell.close(force=True)


def clouds(cw, target, now):
    queries = []
    for i, service in enumerate((*APPS, "collector")):
        dimensions = [{"Name": "InstanceId", "Value": target}]
        if service != "collector":
            dimensions.append({"Name": "Service", "Value": service})
        metric = "ReadinessHeartbeat" if service == "collector" else "ReadinessSuccess"
        queries.append(
            {
                "Id": "q" + str(i),
                "Label": service,
                "MetricStat": {
                    "Period": 60,
                    "Stat": "Minimum",
                    "Metric": {
                        "Namespace": "LibraFlow/Host",
                        "MetricName": metric,
                        "Dimensions": dimensions,
                    },
                },
            }
        )
    rows = cw.get_metric_data(
        MetricDataQueries=queries, StartTime=now - dt.timedelta(minutes=7), EndTime=now
    )
    health = {}
    for row in rows["MetricDataResults"]:
        points = sorted(zip(row["Timestamps"], row["Values"]), reverse=True)
        health[row["Label"]] = (
            row["StatusCode"] == "Complete"
            and len(points) >= 3
            and dt.timedelta(0) <= now - points[0][0] <= dt.timedelta(minutes=3)
            and all(
                value == 1 and points[0][0] - t == dt.timedelta(minutes=i)
                for i, (t, value) in enumerate(points[:3])
            )
        )
    alarms = [
        a
        for page in cw.get_paginator("describe_alarms").paginate()
        for a in page["MetricAlarms"]
        if "libraflow" in a["AlarmName"].lower()
    ]
    return health, sum(a["StateValue"] == "OK" for a in alarms), len(alarms)


def check_host(host, report, source):
    w = host["workloads"]
    pins = host["known_digests"]
    expected = {"libraflow-" + s + "-data" for s in STORES} | {
        "libraflow-loan-export-state"
    }
    timer = (
        (source / "infra/k3s/libraflow-backup.timer")
        .read_bytes()
        .replace(b"\r\n", b"\n")
    )
    report["helm_revision"] = host["revision"]
    report["counts"] = host["counts"]
    report["exporter_last_success_utc"] = host["cron_last"]
    report["checks"].update(
        {
            "release_revision_and_digests": host["deployed"]
            and not host["pending"]
            and host["revision"] == host["known_revision"]
            and set(pins) == set(APPS)
            and all(
                re.fullmatch("sha256:[a-f0-9]{64}", pins[n])
                and w.get(n, {}).get("image", "").endswith("@" + pins[n])
                for n in APPS
            ),
            "all_eight_workloads": set(w) == set(APPS + STORES)
            and all(i["ready"] for i in w.values()),
            "five_gateway_probes": set(host["routes"]) == set(APPS)
            and all(host["routes"].values()),
            "four_bound_claims": set(host["claims"]) == expected
            and all(v == "Bound" for v in host["claims"].values()),
            "timer_and_monitoring_units": len(host["units"]) == 3
            and all(v == "active" for v in host["units"].values()),
            "backup_timer_source": host["timer_sha"]
            == hashlib.sha256(timer).hexdigest(),
            "exporter_enabled_with_history": bool(host["cron_last"])
            and not host["cron_suspended"],
        }
    )


def fetch(s3, account, instance, host, report, tmp):
    import isolated_restore as restore

    receipt = host["receipt"]
    require(
        receipt
        and receipt["bucket"] == BUCKET
        and receipt["version_id"] not in ("", "null")
        and re.fullmatch(
            r"libraflow-prod-\d{8}T\d{6}Z-[a-f0-9]{8}\.tar", receipt["archive"]
        )
        and receipt["key"] == "prod/libraflow/" + receipt["archive"]
        and re.fullmatch("[a-f0-9]{64}", receipt["sha256"])
        and 0 < receipt["bytes"] <= restore.MAX_ARCHIVE,
        "Missing or invalid scheduled receipt",
    )
    args = {
        "Bucket": BUCKET,
        "Key": receipt["key"],
        "ExpectedBucketOwner": account,
        "VersionId": receipt["version_id"],
        "ChecksumMode": "ENABLED",
    }
    for call in (s3.head_object, s3.get_object):
        response = call(**args)
        require(
            response["VersionId"] == receipt["version_id"]
            and response["ServerSideEncryption"] == "AES256"
            and response["ContentLength"] == receipt["bytes"]
            and base64.b64decode(response["ChecksumSHA256"], validate=True).hex()
            == receipt["sha256"],
            "S3 receipt mismatch",
        )
    path = tmp / "backup.tar"
    with response["Body"] as stream, path.open("xb") as output:
        output.write(stream.read(receipt["bytes"] + 1))
    data, record, cutoff = restore.verify(path, receipt["sha256"])
    path.unlink()
    metadata = json.loads(data["recovery.json"])
    require(
        metadata["aws"] == {"account": account, "region": REGION, "instance": instance}
        and metadata["namespace"] == "libraflow-prod"
        and metadata["helm"]["name"] == "libraflow"
        and metadata["helm"]["status"] == "deployed",
        "Unexpected backup origin",
    )
    captured = restore.date(cutoff)
    age = (dt.datetime.now(dt.UTC) - captured).total_seconds()
    images = {w["name"]: w["images"] for w in metadata["workload_specs"]}
    report["backup"] = {
        "capture_dhaka": captured.astimezone(DHAKA).isoformat(),
        "sha256": receipt["sha256"],
        "version_verified": True,
        "artifacts": len(record["artifacts"]),
        "age_minutes": round(age / 60, 1),
        "checkpoint": record["exporter_checkpoint"],
    }
    report["checks"].update(
        {
            "backup_under_six_hours": 0 <= age <= 21600,
            "backup_matches_release": record["backup_helm_revision"] == host["revision"]
            and all(
                images["libraflow-" + n][n] == host["workloads"][n]["image"]
                for n in APPS + STORES
            )
            and images["libraflow-loan-export"]["loan-export"] == host["cron_image"],
            "exporter_checkpoint_idle": record["exporter_checkpoint"]["pending_runs"]
            == 0
            and not host["cron_active"],
        }
    )
    return data, record, cutoff


def drill(data, record, cutoff, report):
    import isolated_restore as restore

    restore.DOCKER[-1] = "desktop-linux"
    restore.restore(data, record, None, cutoff)
    require(
        record.get("status") == "PASS",
        "Isolated validation failed. Review store checks: "
        + str({s: record.get(s, {}).get("status") for s in STORES}),
    )
    counts = {
        name: record["postgres"][db]["restored_rows"][name]
        for db, name in [
            ("users_db", "users"),
            ("loans_db", "loans"),
            ("loans_db", "outbox_events"),
        ]
    }
    for db, n in [("books_db", "books"), ("notifications_db", "notifications")]:
        counts[n] = record["mongodb"][db]["documents"]
    report["isolated_restore"] = {
        "seconds": record["startup_restore_store_validation_cleanup_seconds"],
        "counts": counts,
        "cleanup": record["cleanup"],
        "consistency_checks": len(record["consistency"]["checks_failures"]),
        "queue_message_bodies": "not included",
    }
    report["checks"]["five_counts_match_current_host"] = counts == report["counts"]
    report["checks"]["isolated_store_restore"] = True


def inspect(report, rehearse):
    require(__debug__ and sys.version_info >= (3, 11), "Use Python 3.11+ without -O")
    source, files = sources()
    config = Config(connect_timeout=6, read_timeout=18, retries={"max_attempts": 2})
    session = boto3.Session(profile_name="libraflow", region_name=REGION)

    def client(name):
        return session.client(name, config=config)

    target = re.search(
        r'^INSTANCE = "(i-[a-f0-9]{17})"$',
        (source / "jenkins/prod_node.py").read_text(encoding="utf8"),
        re.MULTILINE,
    )[1]
    account = client("sts").get_caller_identity()["Account"]
    require(
        f'ACCOUNT = "{account}"'
        in (source / "scripts/prod-backup.py").read_text(encoding="utf8"),
        "Wrong account",
    )
    ec = client("ec2")
    (status,) = ec.describe_instance_status(
        InstanceIds=[target], IncludeAllInstances=True
    )["InstanceStatuses"]
    require(status["InstanceState"]["Name"] == "running", "Expected running PROD")
    report["checks"]["instance_health"] = all(
        status[key]["Status"] == "ok" for key in ("InstanceStatus", "SystemStatus")
    )
    print(
        "Inspecting live readiness and backup receipt. No changes to PROD.", flush=True
    )
    host = observe(target)
    check_host(host, report, source)
    print(
        "Release", host["revision"], "live aggregate counts", host["counts"], flush=True
    )
    health, ok, total = clouds(client("cloudwatch"), target, dt.datetime.now(dt.UTC))
    report["cloudwatch"] = {"samples": health, "alarms_ok": ok, "alarms_total": total}
    report["checks"]["independent_collector"] = set(health) == set(
        APPS + ("collector",)
    ) and all(health.values())
    report["checks"]["alarms_ok"] = ok == total == 17
    with tempfile.TemporaryDirectory(prefix="lf-recovery-") as folder:
        data, record, cutoff = fetch(
            client("s3"), account, target, host, report, Path(folder)
        )
    print(
        "Verified versioned archive and eight artifacts from",
        report["backup"]["capture_dhaka"],
        flush=True,
    )
    if rehearse:
        try:
            with tempfile.TemporaryDirectory(prefix="lf-render-") as folder:
                report["checks"]["offline_helm_stages"] = chart_check(
                    Path(folder),
                    json.loads(data["recovery.json"]),
                    record["exporter_checkpoint"]["first_date"],
                    source,
                    files,
                )
        except (OSError, RuntimeError, ValueError, KeyError, TimeoutError) as error:
            report["checks"]["offline_helm_stages"] = False
            report["render_error"] = type(error).__name__
        print("Restoring into disposable offline Docker stores...", flush=True)
        drill(data, record, cutoff, report)
    report["status"] = "PASS" if all(report["checks"].values()) else "REVIEW"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rehearse", action="store_true")
    parser.add_argument(
        "--report", type=Path, help="New local JSON file, never overwritten"
    )
    args = parser.parse_args()
    report = {
        "scope": "live checks plus isolated restore"
        if args.rehearse
        else "live checks only",
        "checked_at": dt.datetime.now(DHAKA).isoformat(),
        "status": "BLOCKED",
        "checks": {},
        "host_replacement": "NOT RUN",
        "end_to_end_rebuild": "NOT VERIFIED",
    }
    if args.report and args.report.exists():
        parser.error("Choose a new report path")
    try:
        inspect(report, args.rehearse)
    except ClientError as e:
        report["error"] = e.operation_name + " " + e.response["Error"]["Code"]
    except Blocked as e:
        report["error"] = str(e)
    except Exception as e:  # noqa: BLE001 - Never print private tool output.
        trace = e.__traceback__
        while trace.tb_next:
            trace = trace.tb_next
        report["error"] = (
            f"{type(e).__name__} at {Path(trace.tb_frame.f_code.co_filename).name}:{trace.tb_lineno}"
        )
    output = json.dumps(report, indent=2)
    print(output)
    if args.report:
        with args.report.open("x", encoding="utf8") as dest:
            dest.write(output + "\n")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
