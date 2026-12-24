# LibraFlow operations runbook

**Version 2.1 · 24 December 2026 · Asia/Dhaka · MH10**

[Start](#daily-start) · [Health](#health-checks) · [Release](#release-and-rollback) · [Alarms](#incident-response) · [Backup](#backup-operations) · [Reports](#reporting-operations) · [Recovery](07-recovery.md) · [Rebuild](#rebuild-from-code) · [Stop](#end-of-day)

**Read** means inspection, including local evidence export. **Change** requires authorization on the named target. **Recovery** can lose data. Stop for an unexpected account, node, namespace, manifest, writer or claim. Never paste tokens, secret YAML, data rows or full logs into tickets. Use UTC for incident timestamps and Dhaka time for the calendar.

## Daily start

1. **Read, Windows PowerShell at repository root.** Use the existing Vagrant directory for normal VM operations. Run Terraform from the initialized repository root. Require the assigned MFA session, AWS CLI, Session Manager plugin and protected Terraform backend. Check the account and target against the operator inventory. The public IP can change.

```powershell
vagrant status
# Switch to the initialized repository root if the VM lives separately.
$env:AWS_PROFILE = 'libraflow'
$env:AWS_REGION = 'us-east-2'
aws sts get-caller-identity
$node = terraform -chdir=infra/terraform/aws/prod output -json prod_node | ConvertFrom-Json
$id = $node.instance_id
if ($LASTEXITCODE -ne 0 -or !$id) { throw 'Check the initialized PROD backend and workspace' }
aws ec2 describe-instances --instance-ids $id --query 'Reservations[].Instances[].[State.Name,PublicIpAddress,Placement.AvailabilityZone]'
aws scheduler list-schedules --name-prefix trainee-30260-libraflow-schedule- --query 'Schedules[].[Name,GroupName,State]'
```

2. **Change, DEV.** Start an existing stopped machine with `vagrant up --no-provision` or resume a suspended VM with `vagrant resume`. If no VM is registered, stop and use [rebuild](#rebuild-from-code). Run `vagrant ssh`. Check `ip route` and `sudo systemctl is-active k3s jenkins`. If DHCP or the default route is absent after resume, inspect the VM NAT and host-only adapters before touching pods.
3. **PROD.** Scheduler starts the assigned node at 09:00 and stops it at 18:30 on Dec 23, 24, 28 and 29. No events Dec 25–27. Inspect each applicable action with `aws scheduler get-schedule --name <actual-name> --group-name <actual-group>`. Use the returned name and group. Expect group `default`, state `ENABLED`, the matching start or stop action and only the verified instance. Stop and escalate any mismatch. Check target, zone, expression and state. Stop names retain next-day suffixes. On an approved manual start **only** for a confirmed stopped node, use `aws ec2 start-instances --instance-ids $id`. Never create a second server. Wait for `aws ec2 wait instance-status-ok --instance-ids $id`, repeat the address lookup, require `aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$id" --query "InstanceInformationList[].PingStatus"` to show Online and open `aws ssm start-session --target $id`. Reopen monitoring forwards separately.
4. If boot or SSM fails, inspect scheduled actions, EC2 status, instance role, agent and outbound route. Escalate to the cloud owner. Do not expose SSH. Use the allowlisted HTTP origin only with synthetic users.

## Health checks

**Read, Bash on the selected host.** Define ORIGIN as the approved HTTP base URL without a trailing slash. Set pod and job from the resource listings below. Set `ns=libraflow-dev` on DEV or `ns=libraflow-prod` on PROD. Confirm the node identity and namespace first. These commands require authorized host access. For restricted operators use the [scoped context](prod-deployer-access.md) and request privileged checks from the host owner.

```bash
: "${ns:?select namespace}"
k() { sudo k3s kubectl -n "$ns" "$@" ; }
k get nodes -o wide
k get deployments,statefulsets,pods,svc,pvc,ingress -o wide
k get endpointslices
k get events --sort-by=.metadata.creationTimestamp | tail -25
k top nodes
k top pods --containers
k get pods -o custom-columns='POD:.metadata.name,RESTARTS:.status.containerStatuses[*].restartCount,IMAGE:.status.containerStatuses[*].imageID'
k get pods -o custom-columns='POD:.metadata.name,INIT:.status.initContainerStatuses[*].state.terminated.exitCode'
df -h /
```

Expect Ready node, healthy endpoints, User and Loan migration exit 0 and stable restart counts. DEV has five app replicas and three stores, three Bound claims. PROD has nine app replicas, three stores and four Bound claims. Exclude completed exporter Jobs. Store readiness is TCP. Confirm business reads through the APIs. Compare `k describe node` and `k describe pod "$pod"` against [limits](../helm/libraflow/values-prod.yaml) if metrics are stale or throttling is suspected. Observe events, CPU, memory, disk pressure, OOM and probe failures before changing capacity.

**Read, authorized shell.** Check `curl -fsS "$ORIGIN/" -o /dev/null` and `curl -fsS "$ORIGIN/books-api/api/v1/books" -o /dev/null` against the selected origin. Confirm expected HTML and catalog data in the browser. Inside the host check Frontend at `/` and APIs at `/health/ready` through these temporary loopback forwards, one at a time. In another host shell run `curl -i http://127.0.0.1:18080/health/ready` for User. Expect HTTP 200. End each forward with Ctrl+C. Substitute component and port from the [service table](04-technical-specification.md#request-and-persistence-contract). Frontend uses `/`.

```bash
k port-forward --address 127.0.0.1 service/libraflow-user-service 18080:3001
```

A failed readiness check with passing liveness points to dependencies or configuration. Inspect `k logs "$pod" --tail=60`, or `k logs "$pod" --previous --tail=60` for a restart. Redact privately. On store failure inspect PVC binding, mount events, disk, permissions, Secret references, connection limits and dependencies. Check `k exec libraflow-postgres-0 -- pg_isready` and `k exec libraflow-rabbitmq-0 -- rabbitmq-diagnostics -q ping`. For MongoDB use `k exec libraflow-mongodb-0 -- mongosh --quiet --eval 'db.runCommand({ping:1}).ok'`. A protocol ping alone cannot establish data consistency. Escalate a stuck single-replica store before disruption. Never force-delete a pod or recreate its PVC.

## Release and rollback

1. **Read and local tests.** On Linux at the root of a disposable full checkout, record `git rev-parse HEAD`, `git status --short` and `git diff --check`. Review the task branch against main. Use the [Jenkins prerequisites](../jenkins/README.md) and an isolated Docker daemon. Tests create reports and disposable fixtures. Run `python3 -B -m unittest discover -s jenkins -p 'test_*.py'` and `bash jenkins/test-service.sh book-service`, substituting the affected component. For the chart use `helm lint helm/libraflow --strict -f helm/libraflow/values-dev.yaml -n libraflow-dev` with the complete approved overlay if required. Stop on failure.
2. **Change.** Submit reviewed work via a PR with Redmine reference and a merge commit. Check `systemctl list-timers libraflow-main-poll.timer --all` and `sudo journalctl -u libraflow-main-poll.service -n 30` on the controller. [Selection rules](../jenkins/poll_main.py) run every five minutes. Documentation, tests alone and exporter-only merges do not queue the app job. Investigate ancestry, the cursor and net paths before any manual action. Never reset the cursor just to make a build run.
3. In private Jenkins open `libraflow-main-ci` and match the checkout SHA. Require passing secret, test, Trivy and publication gates. In the authorized controller, use `/job/libraflow-main-ci/40/` for the promoted build and `/job/libraflow-main-ci/42/` for the later failed test stage. Compare the complete [manifest](release-manifest.md), ECR digests, DEV migration exits and all 15 [business checks](dev-deployment.md#business-smoke-tests). A smoke failure should invoke the DEV recovery handler. Verify the restored digest set before retry.
4. **Change, named approver.** Check the signed candidate, DEV proof, current PROD known-good record, recent verified backup, no pending release, exporter or backup conflict, and safe time before shutdown. Reject stale receipts. Verify the installed guard accepts the current stop calendar. Source alone cannot establish that. Only the human `libraflow-ci-admin` may approve through the [native Jenkins input](../jenkins/README.md#manual-prod-approval-cd-07). Verify the same-build request, expiry and all five DEV digests. Reject a changed main, timeout or missing receipt. Never reuse a decision. PROD reuses the DEV digests through SSM. No rebuild at promotion.
5. **Read.** With authorized host kubeconfig, run `HELM_DRIVER=configmap helm history libraflow -n libraflow-prod` for PROD or `HELM_DRIVER=secret helm history libraflow -n libraflow-dev` for DEV. Compare the deployed revision and guard receipt with the running image IDs, all five probes, claim identities and service workflow. [Build 40](https://redmine.bjitgroup.com/issues/660743#change-1740392) is the historical revision 37 reference. [Build #45](09-release-declaration.md#what-is-running) is the Dec 24 revision 42 baseline. Inspect fresh history before action.

**Failed release.** If a credential lookup fails after controller startup, verify the enrolled IDs and the protected startup sources with the Jenkins owner. A UI-only repair can be replaced at restart. Never display file contents. Before publication fix the failed source, mock or gate and review the next PR. After a failed rollout keep the job log, manifest and protected state. Review `/var/lib/libraflow/deployments/known-good.json` privately on the host with authorized read access. The [PROD guard](../jenkins/prod_node.py) checks the protected release and restores its content on eligible confirmed failure. Verify a new Helm revision, prior digests, readiness, protected state and absence of pending work. A failed build can have a successful recovery. If the worker timed out or the state is ambiguous, stop new builds, check the writer and lock, preserve receipts and involve the deployment owner using [PROD recovery controls](prod-deployment.md). Never blindly rerun Helm, clear a lock or change the known-good pointer. Helm cannot undo schema or data changes. For suspected data damage use [recovery](07-recovery.md).

## Incident response

**Read.** In PowerShell with the approved session, check `aws cloudwatch describe-alarms --alarm-name-prefix trainee-30260-libraflow-alarm-prod- --query 'MetricAlarms[].[AlarmName,StateValue,ActionsEnabled]'`. Check the transition history, timestamps, SNS target and confirmed subscription. Compare with the EC2 schedule before escalating. Record impact and first failure. Preserve sanitized samples. Verify the affected path and OK transition before closing.

| Alarm or symptom | First checks and recovery |
|---|---|
| EC2 system, instance or unavailable | Compare AWS status checks, scheduled power and SSM. System failures go to cloud support. For instance failures inspect boot, disk and K3s. Missing combined status can indicate a stopped node. |
| Collector heartbeat | Check `systemctl list-timers libraflow-readiness.timer --all`, `sudo journalctl -u libraflow-readiness.service -n 30`, host clock, profile grant and CloudWatch connectivity. Check the loopback gateway. Verify a new heartbeat before trusting missing service signals. |
| K3s API, workload replicas | Test `sudo k3s kubectl get --raw=/readyz` and inspect pending pods, image pulls, init failures, node pressure and crash loops. Correct the failed dependency or involve the release owner. |
| Readiness for five apps or three stores | Use [health checks](#health-checks). User or Loan → PostgreSQL. Book or Notification → MongoDB. Delayed notifications → outbox, RabbitMQ queues and consumer logs. Preserve business IDs privately. |
| Ingress HTTP | Compare host loopback response, Traefik endpoints, Frontend and office IP rules. Confirm the dynamic origin. Restore only the failing route under approval. |
| CPU or memory | Five-minute mean ≥80% for one period. Inspect top containers, EC2 CPU credit balance, OOM, migrations, backup and export overlaps. Defer optional work with approval. Check headroom and next period. |
| Grafana unavailable, slow or low availability | Check the tunnel and scraper first. Unavailable for 30 s, 15-minute p95 above 500 ms for 5 min, or one-hour success below 99% for 5 min with ≥180 observations. Compare independent metrics and application reads. |

The 15 [status and readiness rules](../infra/terraform/aws/prod/readiness-alarms.tf) use three breaches in five one-minute periods, 07:50–midnight on configured days. Missing heartbeat and combined EC2 status can page during scheduled downtime. The [two utilization alarms](../infra/terraform/aws/prod/host-alarms.tf) use separate missing-data rules. An OK state alone does not establish complete sampling.

### Private dashboards

**Local access.** Follow [monitoring setup](../monitoring/README.md) for a fresh stack. From `monitoring/` in WSL set `PROD_INSTANCE_ID` to the verified instance ID. Use `MONITOR_AWS_CLI=aws.exe bash prod/tunnel.sh` with the authorized Windows CLI and plugin. Keep the terminal open. This forwards local 19107 to node 19106. From the Vagrant root, DEV Loki uses `vagrant ssh -- -N -o ExitOnForwardFailure=yes -L 127.0.0.1:19108:127.0.0.1:19108`.

Open Grafana on `http://127.0.0.1:3000/d/libraflow-mh05/libraflow-dev-and-prod` and Prometheus on `http://127.0.0.1:9090`. Keep both private. On timeout test `curl -fsS http://127.0.0.1:19107/health/frontend`, then `/metrics/node`, and compare node-local 19106 in SSM. For DEV query `curl -fsS http://127.0.0.1:19108/ready` for the Loki forward. Verify the DEV gateway address against the active Prometheus targets. Check Docker Desktop reachability from WSL. Reopen only the stale monitoring session. Leave Jenkins and API forwards alone. Compare the same UTC interval in CloudWatch. Dec 23 09:23–10:32 Dhaka recorded 345/345 AWS successes and 17 enabled OK alarms despite intermittent workstation timeouts. Their exact cause remains open.

## Office-hours SLO

**Dec 22 acceptance PASS.** Asia/Dhaka 08:00 inclusive to 17:00 exclusive (02:00–11:00 UTC), one minute per service. The instructor confirmed this window. The denominator is always 540. Availability is 100 × successes / 540. Failed and missing slots contribute zero successes. Count duplicate samples separately and investigate them. Require complete, unambiguous coverage for a PASS. Use the nearest-rank successful latency at position `ceil(0.95 × successes)`, counting from one.

| Service | Success / expected | Failed / missing / duplicate | Availability | p95 ms |
|---|---|---|---:|---:|
| Frontend | 540 / 540 | 0 / 0 / 0 | 100% | 27.391 |
| User | 540 / 540 | 0 / 0 / 0 | 100% | 30.629 |
| Book | 540 / 540 | 0 / 0 / 0 | 100% | 29.187 |
| Loan | 540 / 540 | 0 / 0 / 0 | 100% | 34.818 |
| Notification | 540 / 540 | 0 / 0 / 0 | 100% | 29.447 |

**Read, private workstation.** Use Python 3.11+, boto3, the approved profile and the measured instance ID in `PROD_INSTANCE_ID`. Run below in a new private evidence directory outside Git after 17:03 Dhaka. Keep assertions enabled. This pins Dec 22. Requery identical bounds into a separate directory if publication is late. Retain raw output and SHA-256. For older data use the [verified minute export](https://redmine.bjitgroup.com/attachments/231347) if minute precision is unavailable.

```python
import boto3, hashlib, json, math, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
start = datetime(2026, 12, 22, 2, tzinfo=timezone.utc)
end = start + timedelta(hours=9)
slots = {start + timedelta(minutes=i) for i in range(540)}
cw = boto3.Session(profile_name="libraflow").client("cloudwatch", region_name="us-east-2")
queries = []
def add(key, metric, stat, service=None):
    dims = [{"Name":"InstanceId", "Value":os.environ["PROD_INSTANCE_ID"]}]
    if service:
        dims.append({"Name":"Service", "Value":service})
    m = {"Namespace":"LibraFlow/Host", "MetricName":metric, "Dimensions":dims}
    queries.append({"Id":key, "MetricStat":{"Metric":m, "Period":60, "Stat":stat}})
apps = ["frontend","user-service","book-service","loan-service","notification-service"]
for i, app in enumerate(apps):
    for key, metric, stat in [("s","ReadinessSuccess","Minimum"), ("l","ReadinessLatency","Maximum")]:
        add(key+str(i), metric, stat, app)
        add(key+"c"+str(i), metric, "SampleCount", app)
add("heartbeat","ReadinessHeartbeat","Minimum")
add("hc","ReadinessHeartbeat","SampleCount")
raw = cw.get_metric_data(StartTime=start, EndTime=end, MetricDataQueries=queries)
with Path("office.json").open("x") as f:
    json.dump(raw["MetricDataResults"], f, default=str)
print(hashlib.sha256(Path("office.json").read_bytes()).hexdigest())
assert not raw.get("NextToken")
series = {}
for r in raw["MetricDataResults"]:
    t = r["Timestamps"]
    assert r["StatusCode"] == "Complete" and set(t) <= slots
    assert len(t) == len(set(t)) and r["Id"] not in series
    series[r["Id"]] = dict(zip(t, r["Values"], strict=True))
assert set(series) == {q["Id"] for q in queries}
print("healthy heartbeat slots", sum(series["heartbeat"].get(t)==series["hc"].get(t)==1 for t in slots))
for i, app in enumerate(apps):
    s,l,sc,lc = (series[k+str(i)] for k in ("s","l","sc","lc"))
    good = {t for t in s if s[t] == 1}
    ok, missing = len(good), 540-len(s)
    duplicates = sum(v-1 for v in sc.values())
    valid = (s.keys()==sc.keys() and set(s.values()) <= {0,1}
             and l.keys()==lc.keys()==good and all(v==1 for v in [*sc.values(),*lc.values()]))
    p95 = sorted(l.values())[math.ceil(.95*ok)-1] if ok and valid else None
    pct = 100*ok/540
    result = "INCOMPLETE" if missing or not valid else (
        "PASS" if pct >= 99 and p95 is not None and p95 < 500 else "FAIL")
    print(app, ok, len(s)-ok, missing, duplicates, pct, p95, result)
```

Treat incomplete API results, repeated timestamps or mismatched latency samples as incomplete evidence. Check the 540 heartbeats separately. All five services must independently meet both targets. An unresolved incomplete series prevents an overall PASS. The [standard exporter](../monitoring/prod/readiness-sli.py) begins at 07:45 even with `--as-of`. Its 975-slot 07:45–midnight result is supplementary only. Frontend had 645 successes. Each API had 644 and one startup failure at 07:46. All five missed 07:45 and 329 minutes after the stop, giving 66.05–66.15%. No downtime was removed. A new 09:00 start cannot cover 08:00–09:00.

## Backup operations

**Read, PROD SSM shell.** Compare each expected calendar entry with its trigger, exit and S3 receipt. UTC 03:15, 08:00 and 12:15 correspond to 09:15, 14:00 and 18:15 Dhaka.

```bash
systemctl cat libraflow-backup.timer
systemctl list-timers libraflow-backup.timer --all
systemctl show libraflow-backup.timer -p LastTriggerUSec -p NextElapseUSecRealtime -p UnitFileState -p SubState
systemctl show libraflow-backup.service -p Result -p ExecMainStatus -p ExecMainStartTimestamp -p ExecMainExitTimestamp
sudo journalctl -u libraflow-backup.service --since today --no-pager
```

Expect enabled and waiting, last relevant service result success and exit 0. The proposed RPO is six hours. Check both the capture age and the [overnight gaps](07-recovery.md#backup-and-shutdown). A completed oneshot may be inactive. Match the actual scheduled time and version. [Verify the archive](07-recovery.md#select-and-verify-a-recovery-point) before relying on it. A lock conflict, active exporter, missed slot, disk, IAM or network error requires checking for an existing object first. Preserve earlier versions. Escalate if the last good point is too old or shutdown is close.

**Change, one approved manual backup.** Follow the separate [operator procedure](backup-recovery.md#one-approved-prod-backup) from its first step, including guarded collection, upload grant and exact-version `verify`. Use only the assigned host, approved script hash, private receipt path and protected workstation. Do not run during deployment, exporter activity or another backup. Review [timer installation restrictions](07-recovery.md#backup-and-shutdown) before rebuilding.

**Installation after recovery.** Require the [approved timer checksum and installation procedure](07-recovery.md#backup-and-shutdown), correct target, storage grants and time sync. Use the reviewed #660760 timer from PR #64 only after matching its checksum. For a fresh authorized installation verify the [staged bundle](07-recovery.md#installation-and-isolated-verification) with `systemd-analyze verify infra/k3s/libraflow-backup.service infra/k3s/libraflow-backup.timer` before the installer. It replaces the collector too. Never use it for a timer-only change. Verify `timedatectl status`, installed hash, explicit Asia/Dhaka entries and next enabled date against the shutdown calendar. Inspect the journal immediately for an extra trigger, then verify the next scheduled object and receipt independently. If the approved artifact is unavailable or a slot is missed, escalate and request a manual backup. Never infer execution from the next trigger.

## Reporting operations

**Read.** Set PROFILE to the authorized CLI profile and select the run ID from the job history. On PROD run `k get cronjob libraflow-loan-export` and `k get jobs --sort-by=.metadata.creationTimestamp`. Check 10:30 Monday–Friday Dhaka, suspension false and latest successful time. Read `k logs job/"$job" --tail=80` privately. On the authorized workstation use the Databricks CLI with the intended workspace profile.

```bash
databricks jobs list-runs --job-id 1027691409186832 --limit 5 --profile "$PROFILE"
databricks jobs get-run "$RUN_ID" --profile "$PROFILE"
```

Check validation → Bronze/Silver → Gold → dashboard. Verify the closed date, file SHA-256/length, expected rows, distinct loan IDs, daily totals and dashboard freshness, including zero-row exports. On failure capture run and failed task, failure email and last good refresh. Inspect missing file, mismatched count, permissions or totals before retrying. Check table history if a later task failed. Preserve the last good report and never bypass a gate.

**Change, authorized replay.** Copy the successful run's `export_path`, `export_date`, `sha256`, `expected_rows`, `borrows` and `returns` into `job_parameters` in private JSON. For strict checking on a known complete date add `verify_complete_date` as the string `true`. Use a fresh top-level `idempotency_token` per intentional run and reuse only for transport retries. For the REST workflow add the top-level `job_id` 1027691409186832 and use the authenticated `POST /api/2.2/jobs/run-now` contract in [the exporter](../services/loan-export/loan_export/destinations.py). In the UI select the existing job, then Run now with different parameters and supply just the approved job parameters. Confirm the target and values before submitting once. A replay can refresh timestamps. Stop if business fields, distinct keys or totals diverge.

**Backfill and rebuild.** Use the [external staging procedure](../infra/databricks/README.md#isolated-replay-from-retained-s3-versions) with exact versions and an isolated schema, volume and three-task job. Validate the manifest offline before permitting `--write-recovery-volume`. Compare downloaded bytes. Submit one closed date at a time, oldest first. Follow [reconciliation and disposal](loan-export.md#rerun-a-closed-date-or-rebuild-reporting-from-retained-raw). Never drop a live table or change retained S3 inputs. A new workspace needs the [separate deployment sequence](../infra/databricks/README.md#new-workspace).

## Security response

1. Inspect the [scan and access baseline](security-verification.md), affected digest, package, role, reachability and latest report. Dec 23 counts of high findings were PostgreSQL 34, MongoDB 92, RabbitMQ 13 and exporter 69. The two database images also contain CVE-2025-68121 in `gosu`. Escalate the digest-specific assessment to the security owner. No waiver exists in the reviewed evidence.
2. For suspected compromise stop promotions, preserve sanitized timestamps, audit logs and scope, and notify the lead immediately. Under incident authority revoke affected access, rotate at the issuer and recheck least privilege. Use [private deployer renewal](prod-deployer-access.md) or [DEV pull renewal](dev-ecr-access.md) for the affected identity. Never print a secret for verification.
3. Coordinate data-store credential changes with the matching Secret and clients. The sync script alone cannot change a password in a populated database. Rotate the workspace token with the owner, update its SecureString privately and verify broker access on an approved run. Confirm old access fails. Keep rotation and rollout separate from routine checks.
4. Before replacing a database digest, rescan and restore-test matching major versions on isolated copies. Verify data ownership, migration compatibility, backups, application reads and writes. Review all high findings separately and document approval before rollout.

### Credential rotation

**Incident or maintenance approval required.** Record affected version IDs, clients and a protected rollback point. Pause writers, exports and promotion. The [sync script](../scripts/sync-prod-kubernetes-secrets.ps1) updates Kubernetes from SSM. It cannot update an existing database, RabbitMQ user or running process environment.

1. With the store owner verify the recovery point and rotate at the issuer using the approved private channel. Coordinate PostgreSQL roles with User and Loan URLs, MongoDB users with Book and Notification URIs, and RabbitMQ with Loan and Notification URLs. Keep the internal token consistent across User, Book and Loan. Change the JWT signing and verification keys together and plan for affected sessions. Rotate the separate workspace token with its broker owner.
2. Verify expected parameter names, types and approved new versions using metadata only. Have the custodian validate the corresponding keys and client credentials privately. Use [PROD sync](#prod), then an authorized controlled restart of affected clients to reload environment values. Test new access, readiness, queue consumption and a synthetic transaction. Verify superseded access is revoked. A single-password change may invalidate previous access immediately.
3. If verification fails keep writers fenced. Reconcile issuer, SSM and clients as a set under owner control, repeat sync and retest. Never restore a compromised key or assume a Helm rollback changes the issuer.

## Rebuild from code

**Recovery changes, approval required.** [#663647](https://redmine.bjitgroup.com/issues/663647#change-1740834) reused Week 2 evidence. [#660753](https://redmine.bjitgroup.com/issues/660753#change-1740442) authorized a pod drill. Actual node replacement requires a separate recovery decision. Use these commands during an authorized recovery window. Record UTC start and finish, node readiness, migration results, the first successful application request, all-workload readiness and functional results. Capture the exact source, chart tree, approved values, tool versions, retained resources and release manifest checksum. Check the target before every command that writes to it.

### Prerequisites and recovery inputs

- Use a full checkout of the approved commit with provider lockfiles. The CI publisher and DEV ECR Terraform roots reference policy files under `jenkins/`. Use Vagrant 2.4.9, VirtualBox 7.2.16, Bento Ubuntu 24.04 amd64 box 202510.26.0 and the approved host-only IP for DEV. The verified VM uses 8 GiB RAM and four vCPUs. The Vagrantfile default is three vCPUs and accepts `LIBRAFLOW_CPUS`. K3s v1.35.10+k3s1 and Helm v3.22.1 are pinned by provisioning.
- Retain published Jenkins manifests and receipts, approved values, and all five immutable application references. Record the datastore digests separately because upstream tags can move. Record the exporter digest and settings independently. Preserve the approved Jenkins home, credential encryption material, identity configuration and publication state if rebuilding the controller. Use the existing `jenkins/bootstrap.sh` and protected access setup when restoring the controller.
- Preserve DEV disks, the three claim/PV identities and the matching root or user-only secrets. For PROD retain Terraform state, backend, ECR images, Parameter Store SecureStrings, four PVC identities, exact S3 backup versions, raw exports, exporter checkpoint and protected release records. The EC2 root disk survives stop/start and is deleted on termination. Off-node logical backups do not recover the K3s control plane or broker queue contents. [Backup and recovery](backup-recovery.md#recovery-and-retention)

For a new environment, follow the [five-root handoff](660719-aws-foundation.md#provision-the-five-roots). For a replacement, read [host enrollment](#replacement-host-enrollment) before changing state.

### DEV

Run in the authorized recovery checkout. Confirm the selected Vagrant machine, available host-only address, and disk before provisioning. Use the same Vagrant directory during source transfer. The approved CPU input reproduces the observed sizing.

```powershell
$commit = '<approved 40-character source commit>'
git switch --detach $commit
$env:LIBRAFLOW_DEV_IP = '<approved DEV host-only IPv4>'
$env:LIBRAFLOW_CPUS = '4'
vagrant validate
if ($LASTEXITCODE -ne 0) { throw 'Vagrant validation failed' }
vagrant up --provider=virtualbox
if ($LASTEXITCODE -ne 0) { throw 'DEV provisioning failed' }
vagrant ssh -c 'sudo k3s kubectl get nodes; cat /var/lib/libraflow/tool-versions.txt'
```

From the recovery checkout, package the approved Git source and send it through Vagrant's managed SSH connection. If the source and Vagrant directories differ, run the Vagrant commands from the recovery directory.

```powershell
$archive = Join-Path $env:TEMP "libraflow-$commit.tar.gz"
git archive --format=tar.gz --output=$archive $commit helm frontend scripts services
if ($LASTEXITCODE -ne 0) { throw 'Source archive failed' }
vagrant upload $archive "/home/vagrant/libraflow-$commit.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'Source transfer failed' }
vagrant ssh -c "mkdir -p /home/vagrant/libraflow-$commit && tar -xzf /home/vagrant/libraflow-$commit.tar.gz -C /home/vagrant/libraflow-$commit"
```

Verify K3s, Traefik and `local-path`. For the current ECR mode, recover or enroll the scoped pull identity and K3s node-side provider using the [DEV ECR procedure](https://github.com/talhasifat/libraflow/blob/44e1a9719474cab841e257351485480374bd5be5/docs/dev-ecr-access.md). Prepare a protected `dev-approved.json` from the accepted manifest. Set the assigned registry, `appImages.tag` to an empty string, `appImages.pullPolicy` to `IfNotPresent`, `imagePullSecrets` to an empty list, `config.corsOrigins` to the target browser origin, and `loanExport.enabled` to false. Set `applications.<name>.image.repository` and `.digest` for all five apps. [Stock DEV values generator](https://github.com/talhasifat/libraflow/blob/44e1a9719474cab841e257351485480374bd5be5/jenkins/dev_deploy.py)

Inside the guest set the Bash variable commit to the same approved SHA. Run `cd "/home/vagrant/libraflow-$commit"`. Confirm `kubectl get namespace libraflow-dev` and restore the protected DEV credential directory at `$HOME/.local/state/libraflow-dev/credentials` (or the matching XDG state path) before reusing data. The initializer uses its protected existing credential directory and verifies existing Secrets before reuse. [Local image import and existing Secret contract](https://redmine.bjitgroup.com/attachments/230909)

```bash
set -euo pipefail
export KUBECONFIG="$HOME/.kube/config" HELM_DRIVER=secret
chart=helm/libraflow
ns=libraflow-dev
bash scripts/create-dev-kubernetes-secrets.sh
values=(-f "$chart/values-dev.yaml" -f /protected/release/dev-approved.json)
helm lint "$chart" --strict -n "$ns" "${values[@]}"
helm template libraflow "$chart" -n "$ns" "${values[@]}" |
  kubectl apply --dry-run=server -n "$ns" -f -
helm upgrade --install libraflow "$chart" -n "$ns" "${values[@]}" --wait --timeout 20m
helm history libraflow -n "$ns"
```

Run the [health checks](#health-checks) and [synthetic workflow](dev-deployment.md#business-smoke-tests) against the approved origin. The [prior operator record](https://redmine.bjitgroup.com/attachments/230909) gives historical evidence. Confirm the five Deployments and three StatefulSets are Ready, three claims are Bound, the User Prisma and Loan Alembic init containers exited zero, and all app and migration images match the manifest. Check browser CORS, homepage and catalog, then complete one synthetic borrow and return. Verify the same loan ID and restored availability. After a data restore, compare counts and business relationships with the selected recovery point before releasing the environment.

For the controller use [Jenkins reconstruction](../jenkins/README.md#reconstruct-the-controller) with a separate full archive.

### Initial PROD credentials

**Credential owner only.** Use a private Bash shell at the reviewed repository root with Python 3.11+, an isolated virtual environment, AWS CLI and the assigned MFA profile. Disable tracing, debug logging and transcripts. Check `aws sts get-caller-identity --profile libraflow` against the assigned inventory. Require scoped SSM metadata, tag, parameter read and KMS access in us-east-2. Creation also requires approved tagged writes with `alias/aws/ssm`. Keep [project tags](../infra/terraform/aws/project-tags.json) in place.

```bash
set -euo pipefail
python -m pip install -r scripts/requirements-prod-credentials.txt
aws ssm describe-parameters --profile libraflow --region us-east-2 \
  --parameter-filters 'Key=Name,Option=BeginsWith,Values=/trainee-30260/libraflow/prod/kubernetes/' \
  --query 'Parameters[].[Name,Type,Version]' --output table
```

1. **First installation only.** Require a successful empty inventory, no retained store credentials or data, and explicit creation approval. Run `python -B scripts/init-prod-kubernetes-parameters.py --profile libraflow` once. The [initializer](../scripts/init-prod-kubernetes-parameters.py) generates matching values without overwrite. On failure preserve the inventory and stop. Only the owner may authorize resuming a verified interrupted initial write in script order.
2. **Existing installation or after creation.** Run `python -B scripts/init-prod-kubernetes-parameters.py --profile libraflow --verify-only`. Require exit 0, created 0, preserved 8, verified 8. Expect `libraflow-` plus `postgres-secret`, `mongodb-secret`, `rabbitmq-secret`, `user-service-secret`, `jwt-public`, `book-service-secret`, `loan-service-secret` and `notification-service-secret`. It verifies Standard SecureStrings, version 1, key alias, tags and internal consistency. Never paste decrypted results. This check is specific to the initial version. For rotated credentials use the [rotation checks](#credential-rotation) and the approved version record.
3. On unexpected, incomplete or mismatched state stop before sync. Recover matching versions with the custodian. Never initialize over existing data. Use the [PROD sync](#prod) only with the verified private context.

### Replacement host enrollment

**Recovery owner and security reviewer.** Fence the old writers and disable release activity through the approved maintenance process. Preserve the original state, signed manifest, known-good receipt, values, claim identities, CA fingerprints and latest verified backup. Record the replacement authorization and recovery point. Keep office ingress, exporter, polling and promotions closed.

1. Use the approved [PROD plan](#prod) through SSM node checks. Compare `prod_node`, EC2 identity and `cat /var/lib/cloud/data/instance-id` in the verified session. Reconcile attached storage, IAM, Scheduler targets and paired stops, monitoring dimensions, SSM connectivity and broker private IP. Verify the new K3s CA and guard host key independently through SSM before renewing private kubeconfigs, pinned trust and broker credentials. Reject stale endpoints.
2. The current [guard installer](../infra/k3s/install-prod-guard.sh), [backup installer](../infra/k3s/install-prod-backup.sh) and [guard](../jenkins/prod_node.py) bind to the original host. Review the [sender](../jenkins/prod_tunnel.py), [backup provenance](../scripts/prod-backup.py), [SLI exporter](../monitoring/prod/readiness-sli.py) and [access verifier](../scripts/verify-prod-access.py) together. **Stop at a changed binding.** Require a separately reviewed, tested release pinned to the new identity with updated hashes and rejection tests for the old target. Never spoof metadata, edit installed checks or relax verification.
3. Restore through the authorized recovery identity with the verified release inputs and closed ingress. Before enrolling Jenkins, independently reconcile actual Helm revision, canonical rendered and values hashes, five immutable digests, migration exits, claims, workload health and business checks against the signed recovery record. The verifier and missing-record seed assume historical revision 6. An intact protected record must match the live release exactly. A new baseline requires a separately approved seed and matching verifier bound to this independently checked release. No generic re-seed command exists. Never copy a stale pointer, manufacture `known-good.json` or accept an arbitrary live revision.
4. With the matching reviewed bundle follow [scoped installation](prod-deployment.md#reproduce-the-scoped-access-installation) on the clean target. Require passing before/after protected-state comparison, preview, renewal, expected policy and identity checks. Verify no pending writer, compare protected release again and check backup, monitoring and broker receipts. Record reviewer, target, SHA, fingerprints and outcomes privately before the release owner restores eligibility. On any failure preserve the isolated target and escalate.

### PROD

Check the native exit code after every Terraform and AWS command below. Stop on error and verify the displayed workspace and state inventory before planning. Use the named AWS profile in Ohio, the existing protected backend, and the approved `backend.hcl`, `terraform.tfvars`, and `schedule.tfvars` inputs. Use an independent recovery checkout. Load every approved overlay, including readiness.tfvars if separate. Omission can propose deletions. Keep the expected workspace and preserve the existing state owners for backend, raw data, CI publisher and DEV ECR pull. Follow [Terraform ownership and state guidance](../infra/terraform/aws/README.md) if state itself needs recovery.

```powershell
$env:AWS_PROFILE = 'libraflow'
$env:AWS_REGION = 'us-east-2'
$root = 'infra/terraform/aws/prod'
terraform "-chdir=$root" init -input=false -lockfile=readonly -backend-config=backend.hcl
terraform "-chdir=$root" workspace show
terraform "-chdir=$root" state list
terraform "-chdir=$root" validate
terraform "-chdir=$root" plan -input=false -var-file=terraform.tfvars -var-file=schedule.tfvars -out=rebuild.tfplan
terraform "-chdir=$root" show rebuild.tfplan
```

The example assumes all non-calendar values are in terraform.tfvars. Include any separate overlays in the plan command before approval. Review the plan against retained state, the approved backup recovery point and the one-instance limit. For an approved replacement, run `terraform "-chdir=$root" apply rebuild.tfplan` only after confirming the exact target and recovery window. Keep plan and state files private. Resolve the node from the reviewed Terraform state and confirm EC2 health before opening Session Manager.

```powershell
$node = terraform "-chdir=$root" output -json prod_node | ConvertFrom-Json
aws ec2 wait instance-status-ok --instance-ids $node.instance_id
aws ssm start-session --target $node.instance_id
```

In the authorized session run `sudo cloud-init status --wait`, check `/var/lib/libraflow/bootstrap-ready`, and run `sudo k3s kubectl get nodes` and `sudo k3s kubectl get storageclass libraflow-local-retain`. Verify encrypted retained storage, K3s Secret encryption and the approved office network rules. Open a private API forward from an authorized workstation.

```powershell
aws ssm start-session --target $node.instance_id --document-name AWS-StartPortForwardingSession --parameters 'portNumber=[6443],localPortNumber=[16443]'
```

Verify target bindings before reuse. A replacement instance can change its ID and CA. Stop until the owner reviews Scheduler, monitoring, guard, IAM, certificate, backup installer and export broker bindings. Check that bootstrap created `libraflow-prod`. For an existing host, verify the [scoped guard](prod-deployment.md). For lost state, the revision-6 verifier and fixed instance checks block blind reuse. Require owner-approved replacement bindings and a new protected baseline before re-enabling Jenkins. Never bypass guards. The operator identity is separate from Jenkins. Use the administrator steps and the [scoped kubeconfig](prod-deployer-access.md) with the pinned K3s CA. From a second authorized PowerShell session in the release checkout, confirm the [eight parameters](#initial-prod-credentials) match the store credentials before synchronization. For rotated values require the current custodian attestation instead of a version-1 check. Keep debug tracing disabled.

```powershell
$env:AWS_PROFILE = 'libraflow'
$kubeconfig = Join-Path $env:USERPROFILE '.kube\libraflow-prod.yaml'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\sync-prod-kubernetes-secrets.ps1 -Kubeconfig $kubeconfig -KubeContext 'libraflow-prod-private'
if ($LASTEXITCODE -ne 0) { throw 'PROD Secret synchronization failed' }
```

Require the sync result to report eight references. Check Secret names and types with `kubectl --kubeconfig $kubeconfig --context libraflow-prod-private -n libraflow-prod get secrets` without displaying data. On failure keep writers stopped and resolve identity, field ownership or version conflicts with the credential owner.

Restore retained stores with writers stopped and the exporter suspended. If K3s state or the storage volumes are missing, agree on the exact clean-target restore and storage ownership with the lead before installing the full chart. The chart starts app replicas and migration init containers during installation. Use the verified [PostgreSQL, MongoDB, broker and checkpoint restore procedure](backup-recovery.md#december-21-isolated-database-restore--660752) to stage and validate the restore before permitting application traffic. The isolated database exercise does not verify the full sequence on a replacement node.

**Stop before Helm** for unverified staged ownership, an unavailable historical checkpoint or unbound protected data. Check [store ownership](07-recovery.md#rebuild-and-restore-in-order) and the signed manifest. Prepare private `prod-approved.json` with all five immutable digests, retained storage class and approved replica counts. Keep ingress closed.

- **Recovery with history.** Merge the full exporter overlay, verified digest, broker and destination settings into that file. Stage and verify the [checkpoint](07-recovery.md#restore-the-exporter-checkpoint) before the full install. The chart defaults alone cannot restore it.
- **New deployment without history.** Install the base release with `loanExport.enabled=false`. Then follow the [initial suspended installation](loan-export.md#install-the-admission-controls-and-suspended-cronjob--ec2-bash) before checking the fourth claim. Do not apply that first-run workflow to recovered data.

Run only with recovery authorization. The following command assumes verified Helm ownership of staged objects. Resolve any mismatch with the recovery owner before running it. Normal Jenkins promotion still requires the [protected baseline](#replacement-host-enrollment) and signed approval.

```powershell
$env:HELM_DRIVER = 'configmap'
$ns = 'libraflow-prod'
$chart = 'helm/libraflow'
$kubeconfig = Join-Path $env:USERPROFILE '.kube\libraflow-prod.yaml'
$context = 'libraflow-prod-private'
$approved = Read-Host 'Absolute path of the approved private PROD values JSON'
if (!(Test-Path -LiteralPath $approved -PathType Leaf)) { throw 'Missing approved values' }
$values = @('-f', "$chart/values-prod.yaml", '-f', $approved,
  '--set', 'ingress.enabled=false,ingress.officeHttpEnabled=false,ingress.httpProbeEnabled=false,loanExport.suspend=true')
helm lint $chart --strict -n $ns @values
if ($LASTEXITCODE -ne 0) { throw 'PROD chart lint failed' }
$rendered = @(helm template libraflow $chart -n $ns @values)
if ($LASTEXITCODE -ne 0 -or -not $rendered) { throw 'PROD chart render failed' }
$rendered | kubectl --kubeconfig $kubeconfig --context $context -n $ns apply --dry-run=server -f -
if ($LASTEXITCODE -ne 0) { throw 'PROD chart admission failed' }
helm upgrade --install libraflow $chart --kubeconfig $kubeconfig --kube-context $context -n $ns @values --wait --timeout 20m
if ($LASTEXITCODE -ne 0) { throw 'PROD recovery deployment failed' }
helm history libraflow --kubeconfig $kubeconfig --kube-context $context -n $ns
kubectl --kubeconfig $kubeconfig --context $context -n $ns get deployments,statefulsets,pods,services,pvc,ingress
```

Restore the [node gateway, log and metric collectors, alarms and workstation](../monitoring/README.md#fresh-installation-from-git). Check the [installed backup calendar](07-recovery.md#backup-and-shutdown), storage role and exact receipt. On a new instance the old installer target check must fail closed. Restore private exporter access with the [export runbook](loan-export.md). Verify the five app readiness endpoints and digests, both migration exits, three stores, four Bound claims, CloudWatch alarms, the latest backup, and exporter checkpoint/broker identity. Verify recovered record counts and a single approved synthetic borrow and return. Use [approved cutover](#approved-cutover) for office HTTP and the separate export decision. If validation fails, keep ingress and export disabled. Preserve the failed target and return to the last intact environment only with an approved data reconciliation plan. The instructor prohibits office TLS certificates. Keep the HTTP allowlist and use the private API's trusted TLS separately.

### Approved cutover

1. With ingress closed, test the five endpoints via [loopback forwards](#health-checks). For the application workflow use `k port-forward --address 127.0.0.1 service/libraflow-frontend 18080:8080` and the approved test origin. Validate migrations, reconciled data and a synthetic borrow/return. Require a verified recovery point, no pending writer or release, healthy monitoring and the recovery owner's signed decision. Perform the exporter checks separately while suspended.
2. Review the same complete values and private context used above. In the closed recovery window replace the final ingress overrides with `ingress.enabled=true,ingress.officeHttpEnabled=true,ingress.httpProbeEnabled=false,loanExport.suspend=true`. Keep `ingress.tlsSecretName` empty. Check the [chart constraints](../helm/libraflow/templates/_helpers.tpl) and [office policy](adr/0025-restrict-prod-application-ingress-to-office.md). Verify the approved HTTP source ranges and TCP 80 in the security group with no public admin ports. A required network change needs a separate reviewed Terraform plan. Stop if access is broader than approved.
3. Review only the intended route diff. Repeat lint, render, server dry-run and the authorized Helm sequence through the release owner. Check `k get ingress`, Traefik endpoints, current address, browser origin, homepage and catalog from the office. Verify denial outside the allowlist using an authorized vantage point. If any check fails, close the route through the approved recovery process, keep export suspended and reconcile before retry. After a successful cutover, reconcile the final protected baseline before returning control to Jenkins. Authorize [scheduled export](loan-export.md#enable-the-schedule--ec2-bash) only after checkpoint and run verification.

### Troubleshooting, cleanup and evidence limits

- On failed provisioning, check host-only networking, kubeconfig, Helm driver, ECR provider and pull events. Week 2 image pulls exceeded the original ten-minute Helm wait. Inspect progress and migration exit codes before retrying. Use [DEV recovery guidance](dev-deployment.md#recovery-and-retry) for storage and migration issues.
- Return synthetic loans and remove only approved disposable test resources. Record retained disks, claims, ECR digests, backups and state. Helm retains the storage claims on uninstall. Namespace or claim deletion and VM/EC2 removal can cause data loss and require separate authorization.
- Week 2 evidence verifies the rebuilt DEV application, migrations and same-loan persistence and return. The **3m20s** catalog and **3m59s** all-ready measurements are from the later reboot. Provisioning retries and missing start, finish and first-request records leave the instructor-requested timed end-to-end rebuild outstanding. Historical app image source mapping is incomplete. Lead approval of this alternative is pending. [Week 2 evidence](https://redmine.bjitgroup.com/issues/660730) · [Validation evidence](../evidence/663647/reproducibility-validation.json)

## End of day

1. **Read.** Review active loans and outstanding writes with the operator. Check the 18:15 receipt and protected release, exporter completion and unresolved incidents before 18:30. If the receipt is missing or work is still active, escalate immediately. Scheduler does not wait for completion. Never edit the schedule as an incident shortcut.
2. **Change, DEV.** After Jenkins is idle and any DEV maintenance is complete, run `vagrant halt` in the original VM directory. Confirm `vagrant status` shows poweroff. Preserve the disk.
3. **PROD.** Normally allow the scheduled stop. Verify `aws ec2 wait instance-stopped --instance-ids $id` after the stop and check EC2 state. For a separately approved manual stop after all writers are idle and backups verified, run `aws ec2 stop-instances --instance-ids $id`. Stopping is reversible. Termination can delete the root disk.

## Presentation and final lifecycle controls

The official handover window is Dec 28 or 29. Confirm the assigned slot. An older Dec 30 assumption conflicts with the current guideline. After the holiday check the last sealed recovery point, dynamic address, service health, dashboard and alarm path before the review. A slot outside automatic coverage needs separate approval for start, protection and continued availability. The last scheduled stop is Dec 29 at 18:30. No subsequent start or backup is configured. Keep PROD available through review.

After the lead releases the environment, follow [cost and disposal controls](08-cost-report.md#final-cleanup) and [owner checks](08-cost-report.md#disposal-checks-by-owner). Retain authorized evidence and verify each billing resource separately. Cleanup proof belongs to presentation day.
