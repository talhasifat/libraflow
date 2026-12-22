# LibraFlow recovery plan and test report

Version 0.3 · 2026-12-18 · Asia/Dhaka · Redmine #660748 · MH06

## Scope and recovery objectives

PROD runs the `libraflow` Helm release in namespace `libraflow-prod` on the assigned Ubuntu/K3s EC2 instance `i-0f1a37f32f9de0575` in `us-east-2`. PostgreSQL 17 protects `users_db`, `loans_db` and role definitions. MongoDB 8 protects `books_db` and `notifications_db`. RabbitMQ 4.2 protects durable topology and permissions through its definitions export. The fourth archive data store is the SQLite state of the Loan Exporter. Workload, image, configuration and PVC references are in `recovery.json`.

The BRD proposes RTO ≤30 minutes and RPO ≤6 hours, subject to lead agreement and measurement. These are targets for the full business service and its data. Logical copies are taken over an interval. PostgreSQL dumps are consistent per database, MongoDB standalone dumps are not a point-in-time replica-set snapshot, and the stores have no common transaction boundary. Minimize writes before a scheduled shutdown and quiesce them before a drill. RabbitMQ definitions exclude queued, in-flight and dead-letter message bodies. The PostgreSQL outbox remains in `loans_db`. Reconcile unconfirmed events, recover missing events only with approved replay, and verify consumer deduplication. Broker topology recovery does not establish message recovery.

## Backup and shutdown

The collector uses `pg_dump` and `pg_restore --list` for PostgreSQL, `mongodump --archive --gzip` for MongoDB, an allowlisted RabbitMQ definitions export, and the online SQLite backup API with `PRAGMA integrity_check`. It produces eight artifacts, a manifest and a timestamped archive. It shares the release guard's lock and checks exporter activity before collection. Staging is private and removed on exit.

The non-persistent timer lists 08:00, 14:00, 20:00 and 23:45 Dhaka on the dates in [the unit](../infra/k3s/libraflow-backup.timer). From December 22 the 18:30 stop prevents both evening attempts. On December 23, 24, 28 and 29 only 14:00 falls inside scheduled uptime. Missed slots do not catch up. The EC2 stop is independent of backup success. Verify the latest receipt before maintenance and escalate the RPO risk. A timer change or an extra backup requires separate approval.

The existing EC2 role uses narrowly scoped `s3:PutObject` and `s3:GetObject` under `s3://trainee-30260-libraflow-s3-backup/prod/libraflow/`. A checksum-bound conditional PUT prevents overwriting. The current-object GET must return the same version ID as the PUT, the expected checksum, byte length and SSE-S3. The collector hashes the downloaded bytes before logging a receipt. Operators can independently fetch that exact version with their existing profile. The dedicated bucket retains its existing private, versioned, TLS-only configuration. Lifecycle expiration remains disabled pending approval. [Collector and manual verification](backup-recovery.md)

## Installation and isolated verification

For the assigned host only, retain `enable_backup_bucket` and `enable_backup_host_s3_access` in approved Terraform inputs. Stage `infra/k3s/` and `scripts/prod-backup.py` together with their relative paths intact. After approval run `sudo bash infra/k3s/install-prod-backup.sh` from the staged root. Inspect `systemctl list-timers libraflow-backup.timer --all` and `journalctl -u libraflow-backup.service`. The installer restarts the timer. Keep the manual procedure as a fallback.

After the exact-version download below, use Python 3.11+ with assertions enabled on a private machine. Run `python -B scripts/isolated_restore.py "$ARCHIVE" --sha256 "$TRUSTED_HEX_DIGEST"`. This validates the sealed tar and SQLite without restoring. For a separately authorized disposable drill add `--restore-isolated`. Preload trusted `postgres:17-alpine`, `mongo:8.0` and `rabbitmq:4.2-alpine` images on a local Docker host with sufficient memory. The helper uses isolated containers without networking, pulls or host data mounts. Confirm no labeled probe containers remain after interruption. Keep all input and output outside Git.

For loss measurement add `--baseline` with a private JSON file containing `capture_lower_bound_utc` and `reference_start_utc` in UTC and `data_collections` keyed by `users`, `loans`, `outbox_events`, `books` and `notifications`. For each include `total`, `latest_created`, `latest_change`, `created_since_capture` and `changed_since_capture` from a trusted source snapshot. Without that reference data loss is unmeasured. The helper times store recovery and consistency checks only. Time the entire service drill separately.

## Select and verify a recovery point

1. Record incident start, last known good write, required recovery point, and operator approval. Compare the current and prior archive versions through `aws s3api list-object-versions --bucket trainee-30260-libraflow-s3-backup --prefix prod/libraflow/ --region us-east-2 --profile libraflow`. Prefer the newest independently verified version predating corruption. Check backup collection time, exporter ledger and recovery metadata. Keep the backup receipt, selected version and SHA-256 with the incident record.
2. In a private local directory with no shared access, download the exact version using `aws s3api get-object --bucket trainee-30260-libraflow-s3-backup --key "$KEY" --version-id "$VERSION" --checksum-mode ENABLED --expected-bucket-owner 072262450408 --region us-east-2 --profile libraflow "$ARCHIVE"`. Compare the returned `VersionId`, `ContentLength`, `ChecksumSHA256`, `ServerSideEncryption` and local `sha256sum "$ARCHIVE"` against the trusted systemd journal or manual operator receipt.
3. Before extracting, inspect `tar -tvf "$ARCHIVE"`. Accept only the eight flat regular artifact files listed in the manifest plus `manifest.json`. Reject directories, links, duplicate names, absolute paths and traversal. Extract as an unprivileged user into an empty mode-0700 directory, disabling restoration of owner and mode. Verify each file's nonzero size and SHA-256 against `manifest.json`. Use PostgreSQL `pg_restore --list`, MongoDB `gzip -t` and `mongorestore --dryRun`, and SQLite `PRAGMA integrity_check` on a copy. Keep archives, stdout containing data and temporary credentials out of Git, Redmine and shared logs.

## Rebuild and restore in order

1. **Infrastructure.** For the Week 4 rehearsal use an approved disposable local host or isolated DEV K3s context and distinct namespace `libraflow-recovery`. Keep PROD out of the kubeconfig and check `kubectl config current-context`, cloud account and host before restore commands. No second AWS node is permitted. An authorized node-loss recovery uses the existing protected Terraform backend and `infra/terraform/aws/prod`, followed by the pinned cloud-init K3s/Helm bootstrap, scoped Session Manager access and the retained StorageClass. Restore the existing assigned footprint only. Before approving a plan, inspect the actual encrypted 30 GiB root volume and retained PV situation. A `Retain` PVC policy cannot recover local data from a lost node disk. Attach or recover a surviving volume only under a reviewed storage procedure. Prefer new claims and logical restore when storage is lost. Avoid destructive changes to any surviving production claims. See [PROD deployment](prod-deployment.md) and [private operator access](prod-deployer-access.md).
2. **Secrets, chart and recovery isolation.** Use the chart revision and immutable digests from the selected `recovery.json`. Check ECR permissions and image availability before starting. Recreate referenced ConfigMaps and keys using the approved protected sources. The production parameter namespace is `/trainee-30260/libraflow/prod/kubernetes/`, with the separate Databricks credential at `/trainee-30260/libraflow/databricks-token`. Restore role passwords, RabbitMQ identities and signing keys from protected recovery inputs or approved rotation. Populate new rehearsal Secrets with separate credentials and isolate SMTP, external egress and public ingress. Do not reuse the live report destinations or queue consumers. Leave `loanExporter.enabled=false` for the restore, then require it suspended with distinct approved credentials/destinations before any exporter drill.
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

Review the definitions for users referenced in permissions. Create or reconcile them with isolated credentials before import. Restore topology while the consumers are stopped. Import only the allowlisted topology archive.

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

Restore `exporter-checkpoint.sqlite3` to a fresh dedicated Loan Exporter claim only under the separate exporter procedure, with its CronJob suspended or absent and no Jobs using the PVC. Restore correct ownership and the configured state database location. Verify `PRAGMA integrity_check`, first and next date, incomplete entries, staged bytes and tracked run IDs. A rehearsal clone with production destination identity needs an explicit isolation plan. Verify broker readiness and compare queue/binding counts against the archive. Record queue content loss separately and reconcile outbox-driven notifications with controlled business checks.

## Start services and verify recovery

After stores and topology pass, allow database init/migration containers to complete, bring up User and Book, then Loan and Notification, then Frontend. Verify deploy/rollout readiness for each and check five Service endpoints and the approved Frontend route. For a production recovery, reuse the signed release inputs and authorized process before exposing ingress. Verify that the notification endpoint and a controlled event work with harmless recipients. Exercise synthetic registration, catalog, borrow, same-idempotency-key retry, exactly-one loan, return and inventory restoration. Compare critical data counts and latest business event dates with the incident baseline. Require scoped roles, fresh keys where needed, and no stale exporter or writer credentials before cutover.

## Week 4 checklist and measurements

- [ ] Confirm the approved RTO/RPO targets and restore scenario with the lead. Use a disposable environment with no live integrations.
- [ ] Capture a fresh verified backup plus baseline counts, latest committed transaction time and sample business keys in protected evidence.
- [ ] Rehearse the infrastructure rebuild and Kubernetes restore in the order above. Capture UTC timestamps for detection, start, stores ready, app ready, and first verified business workflow.
- [ ] Measure RTO from detection or declared outage to the first verified recovered business transaction. Record both recovery elapsed time and provisioning/restore substeps. Measure data loss by comparing the last committed business watermark at the simulated failure against the last recovered watermark and by counting missing records/events. Treat backup-collection duration and off-hours gaps explicitly. Record RabbitMQ loss separately.
- [ ] Verify export ledger continuity while suspended, then test only using isolated destinations after authorization. Confirm notification deduplication and rollback path before authorizing cutover.
- [ ] Capture only sanitized checksums, counts and timings. Remove the disposable restore environment and retain agreed evidence.

The December 11 object matched its S3 version, size and archive SHA-256. On December 18 the isolated Docker validation restored both PostgreSQL databases and both MongoDB databases, imported RabbitMQ definitions and matched three queues, and verified the SQLite checkpoint. The fixture took 21.09 seconds including startup and cleanup. These timings exclude infrastructure rebuild, application recovery and queue-message recovery. See the [later recovery notes](backup-recovery.md) for measurement scope.
