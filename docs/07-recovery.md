# LibraFlow recovery plan and test report

**Version 2.0 | 23 December 2026 | Asia/Dhaka | MH06 and MH10**

[Runbook](06-runbook.md#backup-operations) | [Test results](#recovery-tests) | [Backup decision](adr/0028-scheduled-backups.md)

## Scope and recovery objectives

PROD runs the `libraflow` Helm release in namespace `libraflow-prod` on the assigned Ubuntu/K3s EC2 instance identified by the protected Terraform output `prod_node` in `us-east-2`. PostgreSQL 17 protects `users_db`, `loans_db` and role definitions. MongoDB 8 protects `books_db` and `notifications_db`. RabbitMQ 4.2 protects durable topology and permissions through its definitions export. The fourth archive data store is the SQLite state of the Loan Exporter. Workload, image, configuration and PVC references are in `recovery.json`.

The BRD proposes RTO ≤30 minutes and RPO ≤6 hours, subject to lead agreement and measurement. These are targets for the full business service and its data. Logical copies are taken over an interval. PostgreSQL dumps are consistent per database, MongoDB standalone dumps are not a point-in-time replica-set snapshot, and the stores have no common transaction boundary. Minimize writes before a scheduled shutdown and quiesce them before a drill. RabbitMQ definitions exclude queued, in-flight and dead-letter message bodies. The PostgreSQL outbox remains in `loans_db`. Reconcile unconfirmed events, recover missing events only with approved replay, and verify consumer deduplication. Broker topology recovery does not establish message recovery.

## Backup and shutdown

The collector uses `pg_dump` and `pg_restore --list` for PostgreSQL, `mongodump --archive --gzip` for MongoDB, an allowlisted RabbitMQ definitions export, and the online SQLite backup API with `PRAGMA integrity_check`. It produces eight artifacts, a manifest and a timestamped archive. It shares the release guard's lock and checks exporter activity before collection. Staging is private and removed on exit.

**Live calendar, Asia/Dhaka.** The previous 08:00, 14:00, 20:00 and 23:45 times left only 14:00 inside the new hours. On Dec 23 [#660760](https://redmine.bjitgroup.com/issues/660760) changed only the timer, retaining the workday list, one-second accuracy, nonpersistent behavior, service, 12-minute timeout, storage and retention. The separate isolated source patch matches the installed timer. The [unit on this branch](../infra/k3s/libraflow-backup.timer) still contains the previous schedule.

**Installation gate.** Do not install the timer from this documentation checkout. Obtain the reviewed timer patch from the release owner before any rebuild. In the staged Linux checkout check `sha256sum infra/k3s/libraflow-backup.timer` against the approved live SHA-256 `0ca4bdf2756672126bd36cf1c78b953a30384d33bf8d833c87bae9bd5e4e8359`. Compare it with `sudo sha256sum /etc/systemd/system/libraflow-backup.timer` on the assigned host. Expect these three entries with LF line endings.

```ini
OnCalendar=2026-12-18,21..24,28..29 09:15:00 Asia/Dhaka
OnCalendar=2026-12-18,21..24,28..29 14:00:00 Asia/Dhaka
OnCalendar=2026-12-18,21..24,28..29 18:15:00 Asia/Dhaka
```

The installed collector and source differ only in a comment on line 376. Preserve the authorized executable. Reload triggered a separate run at 10:55:17 Dhaka on Dec 23. Service exit 0 at 10:55:34, 17 seconds elapsed. The pinned encrypted S3 object and eight member checksums matched. **14:00 scheduled proof pending** at this review. The follow-up is due at 14:01. Match the actual trigger, service exit and S3 version. The earlier run cannot establish any scheduled result.

| Exposure | Interpretation |
|---|---|
| Operating hours 09:00–18:30 | 15 minutes for boot. Starts 4 h 45 min and 4 h 15 min apart. An on-time last run reaches timeout at 18:27 with three minutes left. Delays reduce the margin. |
| Overnight | 18:15 to 09:15 spans 15 hours. The previous point can already exceed six hours when the service opens. |
| Holiday | The enabled calendar has no Dec 25–27 actions. Dec 24 at 18:15 to Dec 28 at 09:15 spans 87 hours. The last configured day is Dec 29. |
| Potential loss | No normal transactions while stopped. Writes after the last snapshot up to shutdown are exposed, roughly 15 minutes for an on-time final snapshot. Failed, missed or partial runs and new morning writes increase exposure. |

**No continuous six-hour RPO guarantee.** Scheduler stops independently. Check the last receipt, preserve the previous known-good version and escalate before shutdown if a slot is missed. Check the journal after any timer reload.

The existing EC2 role uses narrowly scoped `s3:PutObject` and `s3:GetObject` under `s3://trainee-30260-libraflow-s3-backup/prod/libraflow/`. A checksum-bound conditional PUT prevents overwriting. The current-object GET must return the same version ID as the PUT, the expected checksum, byte length and SSE-S3. The collector hashes the downloaded bytes before logging a receipt. Operators can independently fetch that exact version with their existing profile. The dedicated bucket retains its existing private, versioned, TLS-only configuration. Lifecycle expiration remains disabled pending approval. [Collector and manual verification](backup-recovery.md)

## Installation and isolated verification

For the assigned host only, retain `enable_backup_bucket` and `enable_backup_host_s3_access` in approved Terraform inputs. Stage `infra/k3s/` and `scripts/prod-backup.py` together with their relative paths intact. Only after the installation gate above and specific approval for both timer and collector, run `sudo bash infra/k3s/install-prod-backup.sh` from the staged root. Inspect `systemctl list-timers libraflow-backup.timer --all` and `journalctl -u libraflow-backup.service`. The installer replaces the collector as well as restarting the timer. Never use it to inspect or to change only timing. Keep the manual procedure as a fallback.

After the exact-version download below, use Python 3.11+ with assertions enabled on a private machine. Run `python -B scripts/isolated_restore.py "$ARCHIVE" --sha256 "$TRUSTED_HEX_DIGEST"`. Expect exit 0 and the archive verification message. This checks the sealed tar and SQLite without restoring. Reject any mismatch before extraction. For a separately authorized disposable drill add `--restore-isolated`. Preload trusted `postgres:17-alpine`, `mongo:8.0` and `rabbitmq:4.2-alpine` images on a local Docker host with sufficient memory. The helper uses isolated containers without networking, pulls or host data mounts. Confirm no labeled probe containers remain after interruption. Keep all input and output outside Git.

For loss measurement add `--baseline` with a private JSON file containing `capture_lower_bound_utc` and `reference_start_utc` in UTC and `data_collections` keyed by `users`, `loans`, `outbox_events`, `books` and `notifications`. For each include `total`, `latest_created`, `latest_change`, `created_since_capture` and `changed_since_capture` from a trusted source snapshot. Without that reference data loss is unmeasured. The helper times store recovery and consistency checks only. Time the entire service drill separately.

## Select and verify a recovery point

1. Record incident start, last known good write, required recovery point, and operator approval. Compare the current and prior archive versions through `aws s3api list-object-versions --bucket trainee-30260-libraflow-s3-backup --prefix prod/libraflow/ --region us-east-2 --profile libraflow`. Prefer the newest independently verified version predating corruption. Check backup collection time, exporter ledger and recovery metadata. Keep the backup receipt, selected version and SHA-256 with the incident record.
2. In private Linux Bash set ACCOUNT to the independently verified bucket owner ID. Set KEY and VERSION from the selected object and ARCHIVE to an unused private path. Set TRUSTED_HEX_DIGEST to the lowercase SHA-256 from a trusted receipt. The S3 checksum is base64. Compare it with `openssl dgst -sha256 -binary "$ARCHIVE" | openssl base64 -A` after retrieval. In a private local directory with no shared access, download the exact version using `aws s3api get-object --bucket trainee-30260-libraflow-s3-backup --key "$KEY" --version-id "$VERSION" --checksum-mode ENABLED --expected-bucket-owner "$ACCOUNT" --region us-east-2 --profile libraflow "$ARCHIVE"`. Compare the returned `VersionId`, `ContentLength`, `ChecksumSHA256`, `ServerSideEncryption` and local `sha256sum "$ARCHIVE"` against the trusted systemd journal or manual operator receipt.
3. Before extracting, inspect `tar -tvf "$ARCHIVE"`. Accept only the eight flat regular artifact files listed in the manifest plus `manifest.json`. Reject directories, links, duplicate names, absolute paths and traversal. Extract as an unprivileged user into an empty mode-0700 directory, disabling restoration of owner and mode. Verify each file's nonzero size and SHA-256 against `manifest.json`. Use PostgreSQL `pg_restore --list`, MongoDB `gzip -t` and `mongorestore --dryRun`, and SQLite `PRAGMA integrity_check` on a copy. Keep archives, stdout containing data and temporary credentials out of Git, Redmine and shared logs.

## Rebuild and restore in order

**Recovery changes.** Run the restore blocks from the verified extraction directory. Set REVIEWED_RECOVERY_VALUES to a protected absolute path and render the chart separately from the checkout root. Work only on verified empty targets. In Bash set DR_CONTEXT and NS to the approved isolated context and namespace. Use a dedicated kubeconfig, a private artifact directory and fail-fast shell settings. If a restore step fails, block traffic, preserve diagnostics, correct its cause and restart on fresh isolated volumes. Escalate to the data and platform owners before any cutover.

1. **Infrastructure.** For a future rehearsal use an approved disposable local host or isolated DEV K3s context and distinct namespace `libraflow-recovery`. Keep PROD out of the kubeconfig and check `kubectl config current-context`, cloud account and host before restore commands. No second AWS node is permitted. An authorized node-loss recovery uses the existing protected Terraform backend and `infra/terraform/aws/prod`, followed by the pinned cloud-init K3s/Helm bootstrap, scoped Session Manager access and the retained StorageClass. Restore the existing assigned footprint only. Before approving a plan, inspect the actual encrypted 30 GiB root volume and retained PV situation. A `Retain` PVC policy cannot recover local data from a lost node disk. Attach or recover a surviving volume only under a reviewed storage procedure. Prefer new claims and logical restore when storage is lost. Avoid destructive changes to any surviving production claims. See [PROD deployment](prod-deployment.md) and [private operator access](prod-deployer-access.md).
2. **Secrets, chart and recovery isolation.** Use recovery.json to identify workloads and images. Recover the matching chart and approved digests from the protected release manifest. Check ECR permissions and image availability before starting. Recreate referenced ConfigMaps and keys using the approved protected sources. The production parameter namespace is `/trainee-30260/libraflow/prod/kubernetes/`, with the separate Databricks credential at `/trainee-30260/libraflow/databricks-token`. Restore role passwords, RabbitMQ identities and signing keys from protected recovery inputs or approved rotation. Populate new rehearsal Secrets with separate credentials and isolate SMTP, external egress and public ingress. Do not reuse the live report destinations or queue consumers. Leave `loanExport.enabled=false` for the restore, then require it suspended with distinct approved credentials/destinations before any exporter drill.
3. **Stores first.** Render `helm template libraflow helm/libraflow --namespace "$NS" -f helm/libraflow/values-prod.yaml -f "$REVIEWED_RECOVERY_VALUES" --show-only templates/stores.yaml`; review the three StatefulSets, their claims and Secret references. Apply only the reviewed store manifests to the isolated namespace. Wait for `statefulset/libraflow-postgres`, `statefulset/libraflow-mongodb` and `statefulset/libraflow-rabbitmq`. Verify new PVC UIDs, bound volumes and capacity. During a full Helm recovery the pinned Helm 3.22 supports `--take-ownership` for the store resources created in this staged procedure. Use it only after independently matching every target to the isolated namespace and this recovery release. Install the full chart after the stores pass validation. Keep the exporter disabled and ingress closed until the relevant checks pass.

### PostgreSQL

The chart seeds `libra_users` and `libra_loans` from protected inputs. Review `postgres-roles.sql` before applying any global DDL, because bootstrap roles already exist and the archive contains no passwords. Reconcile missing non-superuser roles and grants, including the exporter identity when it is needed. Verify that both target databases exist and have no application tables and that the resource is the fresh restore pod. Preserve object owner and grant semantics. These commands use local pod access as PostgreSQL superuser and do not clean a populated database.

```bash
for db in users_db loans_db; do
  kubectl --context "$DR_CONTEXT" -n "$NS" exec -i libraflow-postgres-0 -c postgres -- \
    pg_restore --list < "postgres-${db}.dump" >/dev/null
  kubectl --context "$DR_CONTEXT" -n "$NS" exec -i libraflow-postgres-0 -c postgres -- \
    pg_restore --exit-on-error -w -U postgres -d "$db" < "postgres-${db}.dump"
done
```

Read schema version and table/record counts from Prisma and Alembic and test the application-scoped credentials. Compare loans, member relationships and outbox state with the selected baseline. Inspect grants and sequence values before enabling client writes.

### MongoDB

The fresh chart bootstraps administrator and application accounts through Secrets. Restore the two names independently without dropping data. Use `mongorestore --archive --gzip --stopOnError --nsInclude "${db}.*"` against loopback with a mode-0600 temporary config containing only the isolated password. The exact pattern used by the repository avoids exposing credentials in command arguments.

```bash
for db in books_db notifications_db; do
  kubectl --context "$DR_CONTEXT" -n "$NS" exec -i libraflow-mongodb-0 -c mongodb -- sh -c '
    set -eu
    umask 077
    config=$(mktemp /dev/shm/libraflow-restore.XXXXXX)
    trap '\''rm -f -- "$config"'\'' EXIT
    mongosh --quiet --nodb --eval '\''print(JSON.stringify({password:process.env.MONGO_INITDB_ROOT_PASSWORD}));'\'' > "$config"
    mongorestore --config "$config" --host 127.0.0.1 --username "$MONGO_INITDB_ROOT_USERNAME" \
      --authenticationDatabase admin --archive --gzip --stopOnError --nsInclude "$1.*"
  ' restore "$db" < "mongo-${db}.archive.gz"
done
```

Compare counts, collections and indexes, and verify the scoped database users with normal application reads.

### RabbitMQ and exporter state

Check the target cluster and account first. Review the definitions for users referenced in permissions. Create or reconcile them with isolated credentials before import. Restore topology while the consumers are stopped. Import only the allowlisted topology archive.

```bash
kubectl --context "$DR_CONTEXT" -n "$NS" exec -i libraflow-rabbitmq-0 -c rabbitmq -- sh -c '
  set -eu
  umask 077
  file=$(mktemp)
  trap '\''rm -f -- "$file"'\'' EXIT
  cat > "$file"
  rabbitmqctl --quiet import_definitions "$file"
' < rabbitmq-definitions.json
kubectl --context "$DR_CONTEXT" -n "$NS" exec libraflow-rabbitmq-0 -c rabbitmq -- \
  rabbitmqctl list_queues name durable messages messages_unacknowledged
```

Verify broker readiness and compare queue/binding counts against the archive. Record queue content loss separately and reconcile outbox-driven notifications with controlled business checks.

### Restore the exporter checkpoint

**Only for a verified archive and fresh claim.** Freeze exporters on both sides. Require no active Jobs or other mounts and an absent or suspended CronJob. Keep existing claims intact. Do not run the normal first manual export to bind an empty recovery volume. A rehearsal needs an isolated cluster and no production credentials or connectivity.

1. In the approved recovery context render the [exporter template](../helm/libraflow/templates/loan-export.yaml) with the final private values, exporter enabled and suspended. The chart requires release `libraflow` and namespace `libraflow-prod`. For an isolated namespace use only a separately reviewed PVC equivalent. Use `helm template libraflow helm/libraflow -n libraflow-prod -f helm/libraflow/values-prod.yaml -f "$REVIEWED_RECOVERY_VALUES" --set loanExport.suspend=true --show-only templates/loan-export.yaml` in the private checkout. Stage **only** the new `libraflow-loan-export-state` PVC (1 GiB, ReadWriteOnce, approved retained class, keep policy) with label `app.kubernetes.io/managed-by=Helm` and annotations `meta.helm.sh/release-name=libraflow` and `meta.helm.sh/release-namespace` set to the target namespace for the actual recovery release. Review this single document, then use `kubectl --context "$DR_CONTEXT" -n "$NS" create -f "$PVC_FILE"`. Check `kubectl --context "$DR_CONTEXT" -n "$NS" get pvc libraflow-loan-export-state -o wide` and confirm a new UID with `-o jsonpath='{.metadata.uid}'` instead of `-o wide`. Do not adopt an existing claim. Verify [admission controls](../infra/k3s/loan-export-broker-access.yaml) before installing the exporter.
2. For `WaitForFirstConsumer` use an authorized temporary Pod named `checkpoint-restore` as the first consumer. Use the approved [exporter image digest](../services/loan-export/Dockerfile), override its entrypoint with `["python","-c","import time; time.sleep(1800)"]`, restart policy Never, UID/GID and fsGroup 10001. Mount only this claim at `/data`. Require denied ingress/egress, no broker, no exporter account or token automount, no privilege escalation and no capabilities. Review the private manifest with `kubectl --context "$DR_CONTEXT" -n "$NS" apply --dry-run=server -f "$POD_FILE"`, then create it once with `kubectl --context "$DR_CONTEXT" -n "$NS" create -f "$POD_FILE"`. Check the Pod is Ready, the correct new PV is Bound and writable, and the directory is fresh. Stop on any uncertainty.
3. In Bash with a binary-safe stdin stream and Python 3.11+ in the Pod, from the verified extraction directory set `CHECKPOINT_SHA` from the validated manifest. This single-use copy creates a new directory, checks the transferred bytes before opening SQLite and refuses overwrite. Use an approved short-lived Pod only. Never stream through a terminal or log the database.

```bash
set -euo pipefail
: "${DR_CONTEXT:?}" "${NS:?}" "${CHECKPOINT_SHA:?}"
kubectl --context "$DR_CONTEXT" -n "$NS" exec -i checkpoint-restore -- python -B -c '
import hashlib, os, pathlib, sqlite3, sys
os.umask(0o077)
d = pathlib.Path("/data/state")
d.mkdir(mode=0o700)
p = d / "checkpoint.sqlite3"
tmp = d / "incoming"
with tmp.open("xb") as f:
    while chunk := sys.stdin.buffer.read(1048576):
        f.write(chunk)
    f.flush()
    os.fsync(f.fileno())
if hashlib.file_digest(tmp.open("rb"), "sha256").hexdigest() != sys.argv[1]:
    sys.exit("Transfer mismatch")
with sqlite3.connect(tmp.as_uri() + "?mode=ro&immutable=1", uri=True) as db:
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        sys.exit("Integrity failure")
    keys = dict(db.execute("SELECT key,value FROM settings"))
    if not all(keys.get(k) for k in ("first_date", "next_date", "destination")):
        sys.exit("Missing checkpoint settings")
    print("Pending", db.execute("SELECT count(*) FROM runs WHERE complete=0").fetchone()[0])
db.close()
os.link(tmp, p)
tmp.unlink()
s = p.stat()
if (s.st_uid, s.st_gid, s.st_mode & 0o777) != (10001, 10001, 0o600):
    sys.exit("Unexpected ownership or permissions")
print("Verified", hashlib.file_digest(p.open("rb"), "sha256").hexdigest())
' "$CHECKPOINT_SHA" < exporter-checkpoint.sqlite3
```

4. Match the printed digest to the receipt. Privately inspect the verified source read-only. Compare `settings` first/next dates and destination tuple with the [runtime configuration](../services/loan-export/loan_export/__main__.py). Check `runs` by day against [checkpoint logic](../services/loan-export/loan_export/checkpoint.py), manifest size and SHA-256 of staged bytes, S3 versions and Databricks IDs. Require an unbroken completed sequence through the day before `next_date`. Reconcile any pending day or newer remote success before resuming. Never clear a run ID, reset the date, overwrite a raw object or edit the database to force progress.
5. On failure keep scheduling suspended, quarantine the target and retain the verified source. On success have the owner remove only the temporary Pod, verify unmount and retained claim UID, then attach that claim with the exporter suspended. Verify broker identity and the [controlled workflow](loan-export.md#manually-verify-the-workflow--ec2-bash) against the reconciled next closed date. Confirm one expected run, next-date advancement and matching totals before enabling the schedule.

## Start services and verify recovery

After stores and topology pass, install the approved release in isolation. Helm can start workloads together. Verify migration containers first, then User and Book, Loan and Notification, and finally Frontend. Verify deploy/rollout readiness for each and check five Service endpoints and the approved Frontend route. For a production recovery, reuse the signed release inputs and authorized process before exposing ingress. Verify that the notification endpoint and a controlled event work with harmless recipients. Exercise synthetic registration, catalog, borrow, same-idempotency-key retry, exactly-one loan, return and inventory restoration. Compare critical data counts and latest business event dates with the incident baseline. Require scoped roles, fresh keys where needed, and no stale exporter or writer credentials before cutover.

## Checklist for future drills

- [ ] Confirm the approved RTO/RPO targets and restore scenario with the lead. Use a disposable environment with no live integrations.
- [ ] Capture a fresh verified backup plus baseline counts, latest committed transaction time and sample business keys in protected evidence.
- [ ] Rehearse the infrastructure rebuild and Kubernetes restore in the order above. Capture UTC timestamps for detection, start, stores ready, app ready, and first verified business workflow.
- [ ] Measure RTO from detection or declared outage to the first verified recovered business transaction. Record both recovery elapsed time and provisioning/restore substeps. Measure data loss by comparing the last committed business watermark at the simulated failure against the last recovered watermark and by counting missing records/events. Treat backup-collection duration and off-hours gaps explicitly. Record RabbitMQ loss separately.
- [ ] Verify export ledger continuity while suspended, then test only using isolated destinations after authorization. Confirm notification deduplication and rollback path before authorizing cutover.
- [ ] Capture only sanitized checksums, counts and timings. Remove the disposable restore environment and retain agreed evidence.

## Recovery tests

**Evidence boundaries.** Dates below are in December 2026, Asia/Dhaka. Durations cover only the indicated phases. “Unmeasured” means no defensible elapsed time or lost-record count for that scope. HTTP success does not prove write durability.

| Date and scenario | Starting condition, fault and recovery | Timing and validation | Loss assessment and limit |
|---|---|---|---|
| Dec 11–14 · [DEV rebuild and power cycle](https://redmine.bjitgroup.com/issues/660730#change-1734922) | Rebuilt DEV with ECR images and migrations. Rebooted and rechecked the existing loan and return. | On the later reboot, catalog at 3m20s and all eight ready at 3m59s. | Sample loan persisted. Clean provision-to-transaction time and wider loss unmeasured. |
| Dec 15 / [DEV CD-06](06_Decision_Records.md) | Same-image candidate 3 failed a deliberate GET with 404. Restored 2 as 4. | 430/430 HTTP 200 across 86 rounds, five matching digests, 15 checks passed. Duration unmeasured. | Original pods retained. No image replacement or data loss measurement. |
| Dec 17 · [DEV Build 17](../evidence/660743/rb02-rb03/build-17-dev-recovery.json) | Frontend revision 8 failed smoke before login. Handler restored 7 as 9. | All five prior digests and 15 checks passed. Rollback duration unmeasured. | No whole-store comparison. This was a failed candidate. |
| Dec 17 · [PROD CD-10](../evidence/660739/prod-rollback/metrics.json) | Deliberate same-image verification failure at 12. Guard restored 11 as 13. | 30.657 s failure to verified recovery in metrics. 224/224 HTTP 200. [Later result record](../evidence/660739/prod-rollback/phase-timeline.json) was written separately. | Four PVCs and digest set retained. Row loss unmeasured. |
| Dec 18 · [isolated restore](https://redmine.bjitgroup.com/issues/660748) | Used verified Dec 11 archive and empty local Docker stores. Restored PostgreSQL, MongoDB, broker definitions and SQLite. | 21.09 s including startup and cleanup. Three queues matched. | No paired business watermark. Message and app recovery unmeasured. |
| Dec 18 / [report recovery](../evidence/660745/README.md) | Replayed Dec 14 twice on 15 loans, then recovered Dec 4 and replayed that input. Invalid checksum and invalid synthetic record failed validation. | Four dates, 16 borrows and nine returns after recovery. Replays changed zero Bronze or Silver rows. Duration unmeasured. | No duplicate detected. Failed inputs skipped downstream tasks. No source-wide loss assessment. |
| Dec 21 · [PROD Notification](https://redmine.bjitgroup.com/issues/660744#change-1739807) | Workstation forward disconnected. Controlled outage produced 503. Recovery started after the operator polling timeout. | 09:16:00 first 503 to 09:21:37 HTTP 200, 5m37s. ALARM 09:19:47, OK 09:25:47. Both emails confirmed. | No message-loss test. Inbox times unavailable. |
| Dec 21 · [PROD Build 29](https://redmine.bjitgroup.com/issues/660747#change-1740040) | Revision 21 startup rejection. Wrapper timed out with pending upgrade. Authorized manual rollback restored 20 as 22 after checking for writers. | 5,544/5,544 HTTP 200. 330 s was a wrapper timeout. Full recovery duration unmeasured here. | Five digests and four PVCs checked. Row loss unmeasured. |
| Dec 21 · [PROD Build 35](https://redmine.bjitgroup.com/issues/660747#change-1740142) | Revision 28 rejected the Frontend. Unsupported exporter interval blocked rollback preflight. Operator restored 27 as 29. | 14:19:49 rejection to 14:27:41 protected recovery, 7m52s. 4,312/4,312 samples succeeded. | Manual recovery. No complete data comparison. |
| Dec 21 · [PROD Build 39](https://redmine.bjitgroup.com/issues/660747#change-1740243) | Changed Frontend failed at 35. Guard restored 34 as 36 automatically. | 15:25:15 to 15:30:56, 5m41s. 3,556/3,556 HTTP 200. | Two same-key requests during rollback produced one loan, then returned. No duplicate observed. No full DB comparison. |
| Dec 21 · [isolated Build 40 backup](https://redmine.bjitgroup.com/attachments/230802) | Exact S3 version restored into disposable stores. Compared five datasets to read-only PROD. | 17.12 s including retrieval, checks and teardown. Point was 34m50s old at reference. | No loss detected in compared counts, latest timestamps and change checks. No row-level guarantee or measured service RTO. |
| Dec 21 · [PROD Book pod](https://redmine.bjitgroup.com/attachments/230810) | Two ready replicas. Deleted one stateless pod by UID. Same ReplicaSet replaced it. | 10.98 s request to replacement Ready. 102/103 valid catalog responses, one 502. Neighboring successful probes 0.501 s apart. | 11 book and 17 loan fingerprints matched. No loss detected there. External traffic, writes and host rebuild excluded. |
| Dec 22 · [quality controls](../evidence/660756/README.md) | Row-count mismatch, missing file and Gold mismatch. Replayed a valid input. | All four tasks passed on recovery. Elapsed recovery unmeasured. | Failed runs preserved report rows and refresh times. No generic transactional rollback assumed. |
| Dec 22 · [isolated analytics rebuild](https://redmine.bjitgroup.com/issues/660757#change-1741317) | Dropped only three isolated tables, replayed 15 staged inputs in order, tested stale updates separately. | 20m46.10s from first drop to last success, excluding staging, comparison and cleanup. | Zero differences in nine Silver business fields, 18 unique loans, six dates and 18/11 totals. Limited to retained coverage. |

[Revised scope](adr/0029-rebuild-scope.md) limits production fault injection. Build 27 on Dec 21 stopped before PROD changes when controller startup replaced manually enrolled credentials. Recovery used protected startup inputs and matched public pins. Build 29 bound credentials successfully. Credential repair time was unmeasured. The Dec 23 DEV networking and CPU recovery was incident response. DEV returned to 8/8 with MongoDB storage preserved. Its total outage and loss were unmeasured. Never extrapolate a pod, reboot or isolated database time to a full server recovery.
