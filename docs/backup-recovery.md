# LibraFlow PROD backup and recovery inputs

**Version 2.0 | 23 December 2026 | Approved manual fallback**

Task #660728 produces a timestamped logical backup for the `libraflow` release on EC2 `i-0f1a37f32f9de0575`, namespace `libraflow-prod`. Run it manually during an approved operating window after the daily loan export finishes. At the December 11 inspection Helm revision 4 was deployed, all four claims were bound, and the main, retry, and dead-letter queues were durable and empty. The first approved backup and independent encrypted S3 readback succeeded on December 11. Keep detailed verification artifacts in a private directory outside the checkout.

See [scheduled backups and isolated recovery](07-recovery.md) for the current procedure. The manual workflow below is an approved fallback only.

## Scope

| Artifact | Capture and validation |
| --- | --- |
| `postgres-users_db.dump`, `postgres-loans_db.dump` | Logical custom-format dumps from the existing PostgreSQL container using read-only sessions, low compression, and a 5-second lock wait. `pg_restore --list` checks each archive's table of contents. |
| `postgres-roles.sql` | Role definitions and memberships from `pg_dumpall --roles-only --no-role-passwords`. Reapply authorized passwords from recovery inputs. |
| `mongo-books_db.archive.gz`, `mongo-notifications_db.archive.gz` | Authenticated database-specific BSON archives with one collection worker. The admin password stays in a mode-0600 temporary file in the container's memory filesystem and is removed on exit. The collector validates the archive header and complete gzip stream. |
| `rabbitmq-definitions.json` | Existing vhosts, permissions, durable queues, exchanges, and bindings. User password hashes and runtime parameters are excluded. Unreviewed policies or topology arguments cause an explicit failure. |
| `exporter-checkpoint.sqlite3` | Online SQLite snapshot of the bound exporter checkpoint, sealed as a single file and validated with `PRAGMA integrity_check`. Includes staged export bytes and run IDs if a date is incomplete. |
| `recovery.json`, `manifest.json` | Release revision, requested images, runtime image IDs, ConfigMap and Secret references, PVC information, repo and Parameter Store paths, checkpoint status, and per-artifact sizes and SHA-256. |

The archive contains application rows and exporter state. Keep it in protected storage. Share the manifest, verification metadata, and health readings as evidence. Configuration references are recorded without copying kubeconfigs, Kubernetes Secret contents, private keys, or Terraform state into the archive.

## Access and storage

- Use the existing `libraflow` AWS profile and authorized SSM shell. On EC2 use root through the existing administrative channel and the local K3s kubeconfig. The AWS instance role needs no new permissions.
- The dedicated destination is `s3://trainee-30260-libraflow-s3-backup/prod/libraflow/` in `us-east-2`. The optional Terraform configuration uses the existing protected PROD backend. Review the plan and obtain approval before applying it. The raw data and Terraform state buckets stay dedicated to their existing purposes.
- The operator profile needs bucket metadata access and scoped `s3:PutObject`, `s3:GetObject`, and `s3:GetObjectVersion` for the backup prefix. `HeadBucket` also requires bucket access such as `s3:ListBucket`. The verifier reads the Block Public Access, ownership, versioning, default encryption, and bucket policy settings. If IAM or BJIT ownership rules deny an action, obtain the approved scoped access before proceeding.
- Root-only staging and sealed archives live on the existing encrypted EC2 disk at `/var/lib/libraflow/backups/`. The archive limit is 512 MiB with a free-space check before collection. A lock prevents concurrent backups. A temporary collection directory is cleaned up after each attempt. Keep the sealed file until encrypted S3 readback succeeds.

## Local test and Terraform review

Run the backup suite from Windows with the repository Python environment and cached PostgreSQL 17, MongoDB 8, and RabbitMQ 4.2 images in local Docker Desktop. Fixtures use no published TCP ports. S3 signing is tested locally and AWS responses are stubbed.

```powershell
# Start at the checked-out repository root.
$env:LIBRAFLOW_BACKUP_DOCKER_TEST = '1'
& .\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider scripts/test_prod_backup.py
```

Use the protected backend and existing enabled schedule inputs when reviewing the optional bucket. Keep `enable_backup_bucket=true` in the approved deployment configuration if the bucket is created. Verify any detected drift and require a plan limited to one bucket, its ownership, Block Public Access, SSE-S3 default encryption, versioning, and TLS policy. Account-specific settings stay with the existing protected Terraform inputs.

```powershell
$env:AWS_PROFILE = 'libraflow'
$env:AWS_REGION = 'us-east-2'
terraform '-chdir=infra/terraform/aws/prod' fmt -check
terraform '-chdir=infra/terraform/aws/prod' validate
terraform '-chdir=infra/terraform/aws/prod' plan -input=false -lock=false `
  '-var-file=schedule.tfvars' '-var=enable_loan_export_iam=true' '-var=enable_backup_bucket=true' `
  '-out=backup-660728-review.tfplan'
```

## One approved PROD backup

Open the approved SSM loopback tunnel in one PowerShell tab. Reuse this tunnel for the script transfer and the later upload grant.

```powershell
aws ssm start-session --profile libraflow --region us-east-2 --target i-0f1a37f32f9de0575 `
  --document-name AWS-StartPortForwardingSession --parameters 'portNumber=16628,localPortNumber=16628'
```

Open a normal SSM session in a second tab.

```powershell
# Start at the checked-out repository root.
aws ssm start-session --profile libraflow --region us-east-2 --target i-0f1a37f32f9de0575
```

In a third PowerShell tab, measure the script and show its exact size and SHA-256. Keep those variables for the transfer.

```powershell
# Start at the checked-out repository root.
$script = Get-Item -LiteralPath .\scripts\prod-backup.py
$digest = (Get-FileHash -LiteralPath $script.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$($script.Length) $digest"
```

In the EC2 terminal, start the one-shot script receiver. At its prompt paste the size and SHA-256 from Windows. The receiver listens only on localhost, validates every byte, and writes the source to a root-only directory.

```bash
sudo -n bash
umask 077
stage=$(mktemp -d /run/libraflow-660728.XXXXXXXX)
printf '%s\n' "$stage"
read -r -p 'Expected bytes and SHA-256: ' size checksum
python3 - "$stage" "$size" "$checksum" <<'PY'
import hashlib, pathlib, re, socket, sys

stage, size, digest = sys.argv[1], int(sys.argv[2]), sys.argv[3]
if not 0 < size <= 65536 or not re.fullmatch(r"[a-f0-9]{64}", digest):
    raise SystemExit("Invalid source measurement")
with socket.socket() as server:
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 16628))
    server.listen(1)
    server.settimeout(60)
    print("Ready for the verified script transfer", flush=True)
    connection, _ = server.accept()
    with connection, connection.makefile("rb") as stream:
        connection.settimeout(10)
        source = stream.read(size)
        if len(source) != size or hashlib.sha256(source).hexdigest() != digest:
            raise SystemExit("Script integrity check failed")
        with (pathlib.Path(stage) / "prod-backup.py").open("xb") as output:
            output.write(source)
        connection.sendall(f"OK {digest}\n".encode("ascii"))
PY
```

Transfer the source from the third PowerShell tab. The sender below uses the existing Python environment and the checksum acknowledgement protocol. It works when Windows policy disables `.ps1` execution.

```powershell
$env:LIBRAFLOW_BACKUP_SOURCE = $script.FullName
$env:LIBRAFLOW_BACKUP_SOURCE_SHA = $digest
@'
import hashlib, os, pathlib, socket
source = pathlib.Path(os.environ["LIBRAFLOW_BACKUP_SOURCE"]).read_bytes()
expected = os.environ["LIBRAFLOW_BACKUP_SOURCE_SHA"]
if hashlib.sha256(source).hexdigest() != expected:
    raise SystemExit("Local source checksum changed")
with socket.create_connection(("127.0.0.1", 16628), timeout=10) as connection:
    connection.sendall(source)
    with connection.makefile("rb") as reply:
        if reply.readline(100) != f"OK {expected}\n".encode("ascii"):
            raise SystemExit("EC2 did not acknowledge the source checksum")
print("EC2 acknowledged source SHA-256 " + expected)
'@ | & .\.venv\Scripts\python.exe -B -
if ($LASTEXITCODE -ne 0) { throw 'Backup source transfer failed.' }
```

In EC2 Bash, collect after the hashes match. Check exporter Job status, application pod readiness, and CPU/memory before and after. The script also checks the time window and active export Jobs before expensive reads and before snapshotting the checkpoint.

```bash
sha256sum "$stage/prod-backup.py"
k=(kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml -n libraflow-prod)
"${k[@]}" get deployment,statefulset
"${k[@]}" top nodes --no-headers
nice -n 10 python3 "$stage/prod-backup.py" collect
```

In PowerShell set the environment variable LIBRAFLOW_PRIVATE_EVIDENCE to an existing access-restricted directory outside the checkout. Save the single JSON receipt line printed by collect there as `prod-archive-receipt.json`. It contains checksum and manifest metadata, and its `archive` property is the sealed filename. Keep the SSM forwarding session open. For a newly versioned bucket, allow 15 minutes from versioning enablement before the first object write. [AWS S3 versioning propagation](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutBucketVersioning.html)

In the EC2 Bash session, start the upload receiver with the exact archive name from the receipt. This listener accepts one request on loopback and closes within 60 seconds if unused.

```bash
read -r -p 'Archive name from receipt: ' archive
python3 "$stage/prod-backup.py" upload "$archive"
```

In the Windows tab, send the short-lived, length- and checksum-bound PUT permission directly through the tunnel. The URL stays in memory. After the EC2 uploader reports success, stream the stored object version to verify SHA-256 and length, server-side encryption, and bucket controls. Save the result as sanitized evidence.

```powershell
$receipt = Join-Path $env:LIBRAFLOW_PRIVATE_EVIDENCE 'prod-archive-receipt.json'
& .\.venv\Scripts\python.exe -B .\scripts\prod-backup.py send-grant $receipt
if ($LASTEXITCODE -ne 0) { throw 'Upload grant failed.' }
# Run the following after the EC2 upload reports success.
$verification = & .\.venv\Scripts\python.exe -B .\scripts\prod-backup.py verify $receipt
if ($LASTEXITCODE -ne 0) { throw 'Independent S3 verification failed.' }
$verification | Set-Content -Encoding utf8 -LiteralPath (Join-Path $env:LIBRAFLOW_PRIVATE_EVIDENCE 'prod-s3-readback.json')
```

If a transfer times out, run `verify` first. A verified object means the original upload succeeded. If S3 confirms no object exists, open a fresh one-time receiver and send a new grant for the same sealed archive. Conditional PUT protects the key from replacement. After verification save the pod and resource readings, close both SSM sessions, and remove only the identified staging script or the exact local archive when approved.

## Recovery and retention

The approved timer is described in [ADR 0028](adr/0028-scheduled-backups.md). Automatic expiration remains disabled. The proposed 14-day retention needs separate approval.

Future recovery testing should use an isolated namespace or host with its own credentials and a compatible K3s, Helm, PostgreSQL, MongoDB, and RabbitMQ version. Verify the selected S3 version against the archive receipt and each extracted member against `manifest.json`. Use the recorded chart, image references, and infrastructure configuration. An authorized operator must regenerate or recover Secrets and tokens separately from their protected sources. Review PostgreSQL role SQL against existing bootstrap roles, then restore each custom-format database and compare application counts and relationships. Run `mongorestore` against the isolated destination and compare records and indexes. Recreate RabbitMQ users with isolated credentials before importing definitions. Restore the checkpoint while the isolated exporter is suspended, and validate dates and recorded destination identity before any exporter starts.

Each PostgreSQL dump is consistent for its own database. MongoDB is a standalone server, so its logical archives and the separate PostgreSQL backups do not share a cluster-wide point in time. Use a quiet window for operational backups. RabbitMQ definitions restore topology and permissions but contain no queued or in-flight messages. The PostgreSQL outbox preserves rows, but already-confirmed events require an approved replay procedure and consumer deduplication. The archive does not recover the K3s control plane, a deleted Parameter Store value, historical row versions, or a lost broker queue. Tests validate backup formats and checksums. An isolated end-to-end application restore and RTO/RPO measurements remain separate work.

## December 21 isolated database restore · #660752

Restored the latest sealed PROD Build 40 backup available at the verification point. Collection started at **15:43:33 Dhaka** and the archive was sealed at **15:43:45**. The scheduled backup's existing publisher copied those bytes to the private versioned S3 bucket with SSE-S3 and verified the new version. The restore independently read that exact S3 version, matched the 102,400-byte object and archive SHA-256, and verified all eight artifact checksums. [Backup and source readback](https://redmine.bjitgroup.com/attachments/230802)

The restore reused the local Docker Desktop procedure and cached PostgreSQL 17, MongoDB 8 and RabbitMQ 4.2 images. Each disposable container had networking disabled. PostgreSQL created empty `users_db` and `loans_db` databases, checked the custom archives with `pg_restore --list`, and loaded them with `pg_restore --exit-on-error --no-owner --no-privileges`. MongoDB used `mongorestore --archive --gzip --stopOnError --nsInclude` separately for `books_db` and `notifications_db`. The isolated broker used `rabbitmqctl --quiet import_definitions`. The exporter SQLite checkpoint passed an in-memory `PRAGMA integrity_check`, with next date December 21 and zero incomplete runs. [Measured restore and checks](https://redmine.bjitgroup.com/attachments/230803)

| Dataset | Restored | Verification |
| --- | ---: | --- |
| Users | 21 | Archive count, migration, member references and uniqueness checks passed |
| Books | 11 | Unique ISBN index present. Of 29 copies, 22 were available and seven matched active loan reservations |
| Loans | 17 | Seven active and ten returned. Borrower, book, timestamps and idempotency checks passed |
| Outbox events | 27 | Published events matched the restored loans and notifications |
| Notifications | 27 | Unique event index present. Owner, loan and outbox references matched |
| RabbitMQ | 3 queues | Two exchanges, three bindings and one permission matched the archive |

The complete measured drill took **17.12 seconds**, including exact-version S3 retrieval, archive verification, local store startup, restore, checks and teardown. Store startup, restore, verification and teardown accounted for **15.079 seconds**. The slower database worker reached verified state in **8.004 seconds**. The broker reached verified state in **14.854 seconds**. These are isolated data-recovery measurements. Application startup, ingress and a recovered business transaction were outside this drill, so full-service RTO remains unmeasured.

The read-only PROD reference began at **16:18:23 Dhaka**. The recovery point was **34 minutes 50 seconds** old at that reference, using collection start as the conservative bound. All five business dataset counts and latest record timestamps matched, and the source queries found no business rows created or changed since capture. No data loss was detected within those checks. The archive captures the stores separately, and the comparisons are aggregate rather than a row-by-row proof. RabbitMQ recovery covered topology and permissions. Queued and in-flight message bodies are outside the archive.

All three temporary containers and their anonymous broker volume were removed. The archive was processed in memory. A final readback confirmed active and protected PROD revision **37**, with the same known-good checksum. #660752 is ready for owner review. [Cleanup and PROD readback](https://redmine.bjitgroup.com/attachments/230804)

## December 21 controlled workload recovery · #660753

At 16:33:37.313 Dhaka, a single normal Kubernetes delete request targeted a Book Service pod using its exact UID. The deployment had two Ready replicas, no persistent-volume mount and a healthy peer. The existing deployment and backup locks were held. Kubernetes acknowledged the deletion at 16:33:37.539. The same ReplicaSet's replacement was first observed Ready at 16:33:48.293, **10.98 seconds** after the delete request. Both replicas were Ready after recovery, and the healthy peer stayed Ready at every observed Kubernetes poll.

Loopback requests through PROD ingress sampled the Book Service catalog about every 250 ms. Of 103 requests, 102 returned HTTP 200 with a valid catalog body. One returned **HTTP 502** during replacement, about 0.340 seconds after the delete request. The preceding and following samples returned HTTP 200 and their start times were **0.501 seconds** apart. This brackets the observed failure between successful probes. Probe timing does not establish an exact continuous interruption duration.

Catalog list and book detail checks returned HTTP 200 after recovery. The list matched the baseline of 10 active books. Read-only fingerprints for the full 11-book catalog collection and the 17 loan records matched before and after. Inventory remained 29 total copies, 22 available and seven active reservations matching seven active loans. No data loss was detected in those records. All five services were ready with their expected runtime digests, the same four PVCs were Bound, and all 17 CloudWatch alarms were OK. Active and protected PROD revision **37** matched the preflight known-good checksum.

This result covers one stateless Book Service pod, sampled node-local ingress and read-only catalog functionality and persistent record comparisons. External client paths, write transactions, broker messages and full-node recovery were outside the drill scope. [Measured recovery evidence](https://redmine.bjitgroup.com/attachments/230810)
