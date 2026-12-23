# Deploy and operate the daily loan exporter

**Version 2.0 | 23 December 2026 | Recovery and operation**

> Start with the [current job checks and replay steps](06-runbook.md#reporting-operations). Preserve successful parameters and verify the last completed closed date before retry. The original installation and test record follows.

For a new workspace or historical replay, follow the [workspace and recovery guide](../infra/databricks/README.md) first. The assigned deployment values below describe the existing environment.

The exporter reads `loans_db.public.loans` in a read-only PostgreSQL snapshot. For date `D` it selects the current rows with `updated_at` in `[D 00:00, D+1 00:00)` Asia/Dhaka, sends UTC bounds to PostgreSQL, and orders by `updated_at, id`. It exports the primary key as `loan_id`, omits member IDs and idempotency keys, and counts all source rows with `borrowed_at` or `returned_at` inside the same window. These business counts can include a loan whose latest update belongs to a later day.

S3 and the Unity Catalog volume both receive `loans/date=YYYY-MM-DD/loans-daily.jsonl`. Empty windows produce zero-byte files with a SHA-256 digest. The exporter stages immutable bytes and counts on the retained volume, writes S3 with `If-None-Match: *`, verifies its stored checksum, and uploads to Databricks with `overwrite=false`. It downloads and hashes the Databricks file before triggering job `1027691409186832` with an idempotency token. The checkpoint advances only after the existing validation task returns success for the staged date, checksum and counts. [S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) · [Databricks Files API](https://docs.databricks.com/aws/en/volumes/files-api/) · [Databricks job idempotency](https://docs.databricks.com/api/jobs/v2/run-now)

## Prepare approved exporter access

The exporter IAM role and Databricks SecureString are already provisioned. Use the authorized SSM administrator shell on `i-0f1a37f32f9de0575` for the remaining privileged operations. The private Kubernetes API is accessed from the node using the existing K3s kubeconfig. The transfer uses Session Manager port forwarding to a temporary listener on EC2 loopback. It works with the AWS CLI and Session Manager plugin on Windows and Python 3 on EC2. [AWS Session Manager port forwarding](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html#sessions-start-port-forwarding)

### Windows PowerShell — prepare the bundle and tunnel

Prepare the ZIP in the first PowerShell window. If Windows PowerShell restricts local scripts, start a shell with `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned` and run the block in that shell. The helper includes only the chart files and the five required supporting files. It checks for missing files, normalizes line endings for Linux, and creates a per-file SHA-256 manifest. Save the path and hash if you need to reopen PowerShell.

```powershell
# Start at the checked-out repository root.
$bundle = .\scripts\stage-loan-export.ps1 -Prepare
$bundle | Format-List Path, Bytes, Sha256
'{0} {1}' -f $bundle.Bytes, $bundle.Sha256
```

In a second PowerShell window, open the tunnel. Keep it open until EC2 prints the verified staging directory. Start the listener in the EC2 Bash step before running the sender in the first window.

```powershell
aws ssm start-session --profile libraflow --region us-east-2 --target i-0f1a37f32f9de0575 --document-name AWS-StartPortForwardingSession --parameters 'portNumber=16627,localPortNumber=16627'
```

To open the administrative shell if it is closed, use a separate window.

```powershell
aws ssm start-session --profile libraflow --region us-east-2 --target i-0f1a37f32f9de0575
```

### EC2 Bash — receive the bundle

Enter `bash` in the authorized administrative SSM session. At the prompt below, paste only the single line containing the byte count and SHA-256 from PowerShell, separated by a space.

```bash
unset stage
read -r -p 'Paste bundle byte count and SHA-256: ' bytes sha
incoming=$(mktemp -d /tmp/libraflow-660727.XXXXXXXX)
```

Run the following as one command. It accepts one connection on EC2 loopback and exits after 180 seconds at the latest. Wait for `Receiver ready` before sending.

```bash
(umask 077; timeout 180s python3 -u -c '
import hashlib
import re
import socket
import sys

size = int(sys.argv[1])
digest = sys.argv[2]
if not 0 < size <= 1048576 or not re.fullmatch(r"[0-9a-f]{64}", digest):
    sys.exit("Expected a valid bundle length and lowercase SHA-256")

with socket.create_server(("127.0.0.1", 16627), backlog=1) as listener:
    print("Receiver ready on EC2 loopback port 16627")
    connection, _ = listener.accept()
    with connection, connection.makefile("rb") as source:
        connection.settimeout(30)
        payload = source.read(size)
        if len(payload) != size or hashlib.sha256(payload).hexdigest() != digest:
            sys.exit("Incomplete or corrupt deployment bundle")
        with open(sys.argv[3], "xb") as output:
            output.write(payload)
        connection.sendall(("OK " + digest + "\n").encode("ascii"))
' "$bytes" "$sha" "${incoming:?Create the incoming directory first}/bundle.zip")
```

### Windows PowerShell — send through the tunnel

From the first PowerShell window, send the ZIP to local loopback. The helper checks the local ZIP against the prepared checksum and waits for EC2 to acknowledge the same digest.

```powershell
.\scripts\stage-loan-export.ps1 -Send -BundlePath $bundle.Path -Sha256 $bundle.Sha256
```

In a new PowerShell window, you can use the printed path and SHA-256 as literal values for `-BundlePath` and `-Sha256`.

### EC2 Bash — verify and retain the staging path

Run this after the sender reports that EC2 acknowledged the SHA-256. EC2 checks the received ZIP again, verifies every extracted file, and publishes the protected `verified` directory only after the checks pass.

```bash
(
  umask 077
  set -o pipefail
  cd -- "${incoming:?Receive the bundle first}" &&
  printf '%s  bundle.zip\n' "$sha" | sha256sum --check --strict &&
  mkdir -- payload &&
  python3 -m zipfile -e bundle.zip payload &&
  (cd payload && sha256sum --check --strict SHA256SUMS) &&
  mv -T -- payload verified &&
  printf 'Staging directory: %s/verified\n' "$PWD"
) && stage="$incoming/verified"
```

Copy the printed staging path and close the port-forward window with Ctrl+C. If the transfer is interrupted, stop the receiver with Ctrl+C or let it time out. Start the receiver again using a fresh `incoming` directory and resend the same prepared ZIP and hash. If the local ZIP changed or a required file failed verification, fix the file or prepare a fresh bundle before retrying. Continue only with a path printed as `Staging directory`.

### EC2 Bash — resume or validate bootstrap access

In a new Bash session, restore `stage` from the printed path. If the original session is still open, it already has `stage`.

```bash
read -r -p 'Paste the verified staging directory: ' stage
(cd -- "${stage:?Enter the verified staging directory}" && sha256sum --check --strict SHA256SUMS)
```

In either session, run the preflight after the checks pass. AWS CLI v2 is installed on EC2 during the later credential broker step.

```bash
set -o pipefail
kube=(sudo kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml -n libraflow-prod)
"${kube[@]}" auth whoami &&
"${kube[@]}" get namespace libraflow-prod -o name &&
sudo helm version --short &&
"${kube[@]}" apply --dry-run=server -f "$stage/loan-export-broker-access.yaml"
```

## Provision the database reader — EC2 Bash

Check whether the reader and its Secret already exist. The first-time operations below are create-only. If SQL committed and Secret creation failed, verify the existing reader and supply its existing password to the Secret step. The SQL limits SELECT to the exported columns and defaults to read-only transactions.

```bash
"${kube[@]}" get secret libraflow-loan-export-db --ignore-not-found -o name
"${kube[@]}" exec libraflow-postgres-0 -- psql -U postgres -d loans_db -Atc \
  "SELECT rolname FROM pg_roles WHERE rolname='libra_loan_export';"
```

For first-time provisioning, use the same new password at the masked `psql` prompt and the masked Python prompt. Continue to the Secret block after `psql` succeeds.

```bash
"${kube[@]}" cp "$stage/create-reader.sql" libraflow-postgres-0:/tmp/libraflow-create-export-reader.sql &&
"${kube[@]}" exec -it libraflow-postgres-0 -- psql -U postgres -d loans_db -f /tmp/libraflow-create-export-reader.sql
```

```bash
python3 - <<'PY' | "${kube[@]}" create -f -
import getpass
import json
import warnings
from urllib.parse import quote

warnings.simplefilter("error", getpass.GetPassWarning)
password = getpass.getpass("Password for the existing exporter reader: ")
if not password:
    raise SystemExit("Empty reader password")
print(json.dumps({
    "apiVersion": "v1",
    "kind": "Secret",
    "type": "Opaque",
    "metadata": {"name": "libraflow-loan-export-db", "namespace": "libraflow-prod"},
    "stringData": {"DATABASE_URL": f"postgresql://libra_loan_export:{quote(password, safe='')}@libraflow-postgres:5432/loans_db"},
}))
PY
```

Expect `secret/libraflow-loan-export-db created`.

## Update the existing Databricks validator — Windows PowerShell

If the daily validator notebook is already installed, continue to image publishing. Otherwise, import the updated notebook into the existing task’s notebook path with the approved workspace profile. The job ID, task key and job settings stay in place. Run parameters select the exact daily file and Databricks verifies its bytes and row count. [Job parameter pushdown](https://docs.databricks.com/aws/en/jobs/job-parameters)

```powershell
$dbx = (Get-Command databricks -CommandType Application -ErrorAction Stop).Source
$job = & $dbx jobs get 1027691409186832 --profile libraflow --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the existing job' }
$task = @($job.settings.tasks | Where-Object task_key -EQ 'validate_loan_export')
if ($task.Count -ne 1 -or $task[0].notebook_task.source -ne 'WORKSPACE') { throw 'Unexpected Databricks task' }
& $dbx workspace import $task[0].notebook_task.notebook_path --profile libraflow --format SOURCE `
  --language PYTHON --file .\infra\databricks\validate-daily-loan-export.py --overwrite
if ($LASTEXITCODE -ne 0) { throw 'Notebook update failed' }
```

## Publish the image — Windows PowerShell

Use the existing immutable loan-service ECR repository and an `exporter-` tag. Record the ECR image digest for the EC2 shell.

```powershell
$registry = '072262450408.dkr.ecr.us-east-2.amazonaws.com'
$repo = 'trainee-30260-libraflow-ecr-loan-service'
$tag = 'exporter-660727-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
$image = "$registry/${repo}:$tag"
docker build --platform linux/amd64 -t $image .\services\loan-export
if ($LASTEXITCODE -ne 0) { throw 'Exporter image build failed' }
aws ecr get-login-password --profile libraflow --region us-east-2 | docker login --username AWS --password-stdin $registry
if ($LASTEXITCODE -ne 0) { throw 'ECR login failed' }
docker push $image
if ($LASTEXITCODE -ne 0) { throw 'Exporter image push failed' }
$digest = aws ecr describe-images --profile libraflow --region us-east-2 --repository-name $repo `
  --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text
if ($LASTEXITCODE -ne 0 -or $digest -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Exporter digest unavailable' }
$digest
```

## Install the admission controls and suspended CronJob — EC2 Bash

Use the existing ConfigMap Helm release driver and retain the deployed application's values. Apply the isolation policy before creating a workload that can use the exporter identity. Choose the approved first export date once for this checkpoint. Use a closed date for an immediate demonstration.

```bash
"${kube[@]}" apply --dry-run=server -f "$stage/loan-export-broker-access.yaml" &&
"${kube[@]}" apply -f "$stage/loan-export-broker-access.yaml"
```

After the previous block succeeds, enter the exact ECR image digest and the approved first export date. Review the dry run before proceeding with the upgrade.

```bash
read -rp 'Exporter image digest: ' digest
read -rp 'Approved first export date (YYYY-MM-DD): ' first_date
node_ip=$("${kube[@]}" get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
role='arn:aws:iam::072262450408:role/trainee-30260-libraflow-role-loan-export'
[[ $digest =~ ^sha256:[0-9a-f]{64}$ && $first_date =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ && -n $node_ip ]] &&
release=(sudo env HELM_DRIVER=configmap helm upgrade libraflow "$stage/libraflow"
  --kubeconfig /etc/rancher/k3s/k3s.yaml -n libraflow-prod --reset-then-reuse-values
  -f "$stage/libraflow/values-loan-export-prod.yaml"
  --set-string "loanExport.imageDigest=$digest" --set-string "loanExport.roleArn=$role"
  --set-string "loanExport.nodePrivateIp=$node_ip" --set-string "loanExport.firstDate=$first_date") &&
"${release[@]}" --dry-run=server --hide-secret
```

```bash
"${release[@]}" --timeout 10m &&
"${kube[@]}" get cronjob libraflow-loan-export -o 'jsonpath={.spec.suspend}{"\n"}'
```

Expect `true`. The initial upgrade omits `--wait` because the `WaitForFirstConsumer` PVC binds when the first manual Job uses it. The CronJob runs weekdays at 10:30 Asia/Dhaka after unsuspension. Scheduled invocations skip December 16 and 25 if the node is running. Each run covers up to four closed dates in order, including idle days.

## Install the private credential broker — EC2 Bash

The broker listens only on the EC2 private interface at TCP 9443. Keep that port closed in the EC2 security group. It accepts a 10-minute, Pod-bound Kubernetes token for the broker audience over TLS. K3s TokenReview checks the audience, service account and Pod identity. The admission policy reserves that identity for authorized jobs and their controller-created Pods. The service stores the scoped 30-minute STS session in memory. The exporter SDK refreshes it using the current projected token. No AWS credentials are stored in Kubernetes, on disk or in Helm values. The broker runs as an unprivileged host user with a separate client certificate that can create only TokenReviews. [Kubernetes projected tokens](https://kubernetes.io/docs/tasks/configure-pod-container/configure-service-account/) · [TokenReview API](https://kubernetes.io/docs/reference/kubernetes-api/authentication-resources/token-review-v1/)

Run after the suspended Helm release is installed. The host needs AWS CLI v2, Python, OpenSSL and the staged installer. If AWS CLI v2 is missing, use the signed Linux x86_64 installer from AWS. Run the following with approval for the host installation. If `gpg` or `unzip` is missing, install it from the approved Ubuntu package source first. [AWS CLI installation and signing key](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)

```bash
(
  set -o pipefail
  umask 077
  work=$(mktemp -d /tmp/libraflow-awscli.XXXXXXXX) &&
  cd -- "$work" &&
  mkdir -- gnupg &&
  fingerprint=FB5DB77FD5C118B80511ADA8A6310ACC4672475C &&
  url=https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip &&
  curl -fsS --proto '=https' -o awscliv2.zip "$url" &&
  curl -fsS --proto '=https' -o awscliv2.zip.sig "$url.sig" &&
  curl -fsS --proto '=https' -o aws-doc.html https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html &&
  python3 - <<'PY' > signer.asc &&
from html import unescape
from pathlib import Path
import re

text = unescape(re.sub(r"<[^>]+>", "", Path("aws-doc.html").read_text()))
key = re.search(r"-----BEGIN PGP PUBLIC KEY BLOCK-----.*?-----END PGP PUBLIC KEY BLOCK-----", text, re.S)
if not key:
    raise SystemExit("Could not find the public signing key in the AWS documentation")
print(key.group())
PY
  gpg --batch --homedir "$work/gnupg" --import signer.asc &&
  gpg --batch --homedir "$work/gnupg" --status-fd 1 --verify awscliv2.zip.sig awscliv2.zip > signature-status &&
  grep -F "[GNUPG:] VALIDSIG $fingerprint " signature-status &&
  ! grep -Eq '^\[GNUPG:\] (EXPKEYSIG|EXPSIG|KEYEXPIRED|REVKEYSIG|BADSIG|ERRSIG)' signature-status &&
  unzip -q awscliv2.zip &&
  sudo ./aws/install
) && aws --version
```

Proceed when signature verification succeeds and `aws --version` reports `aws-cli/2.`. The broker installer probes the admission guard before issuing the broker's TokenReview-only certificate and starting the service.

```bash
sudo bash "$stage/install-loan-export-broker.sh" "$node_ip" "$stage/loan-export-broker.py" &&
sudo systemctl is-active libraflow-loan-export-broker &&
sudo ss -ltn '( sport = :9443 )' &&
"${kube[@]}" auth can-i create tokenreviews.authentication.k8s.io --as=libraflow-loan-export-broker
"${kube[@]}" auth can-i get secrets --as=libraflow-loan-export-broker
```

Expect `active`, the node private IP on port 9443, `yes` for TokenReview and `no` for Secrets. Keep EC2 TCP 9443 closed in the security group.

## Manually verify the workflow — EC2 Bash

Begin with the first configured date and select a later, already closed date for catch-up. Run each command in order and stop if one fails. `run` and `catch-up` upload data and invoke the Databricks job.

```bash
read -rp 'Last closed date for catch-up (YYYY-MM-DD): ' until
sudo bash "$stage/run-loan-export-job.sh" status
sudo bash "$stage/run-loan-export-job.sh" extract --date "$first_date"
sudo bash "$stage/run-loan-export-job.sh" run --date "$first_date"
sudo bash "$stage/run-loan-export-job.sh" verify --date "$first_date"
sudo bash "$stage/run-loan-export-job.sh" run --date "$first_date"
sudo bash "$stage/run-loan-export-job.sh" catch-up --through "$until" --max-days 4
sudo bash "$stage/run-loan-export-job.sh" status
```

`extracted` reports the source window, row count, business counts and digest. `run` reports S3 and Databricks readback, Databricks run ID and the committed checkpoint. `verify` reports the stored manifest and both SHA-256 values. The second `run` prints `already_complete` for the same file and run ID. A partially uploaded day keeps its staged bytes. To recover a failed Databricks run, repair the recorded run with the original `job_parameters` for `export_path`, `export_date`, `sha256`, `expected_rows`, `borrows` and `returns`. Use the latest repair ID for a subsequent repair. Rerun the same export date so the exporter can verify the successful attempt and advance the checkpoint. [Databricks job repair](https://docs.databricks.com/aws/en/jobs/repair-job-failures)

## Verify storage and processing — Windows PowerShell

Independently check the two destination paths and the completed job output. The S3 checksum from HEAD is base64 encoded; convert it to hex and compare it with `verify`. The validation task's `records`, `borrows`, `returns` and `sha256` must agree with `run` for that date.

```powershell
$aws = @('--profile', 'libraflow', '--region', 'us-east-2', '--no-cli-pager')
$dbx = (Get-Command databricks -CommandType Application -ErrorAction Stop).Source
$firstDate = Read-Host 'Export date to verify, YYYY-MM-DD'
$key = "loans/date=$firstDate/loans-daily.jsonl"
$metadata = aws s3api head-object @aws --bucket trainee-30260-libraflow-s3-data-raw --key $key `
  --expected-bucket-owner 072262450408 --checksum-mode ENABLED `
  --query '{Bytes:ContentLength,SHA256:ChecksumSHA256}' --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$metadata.SHA256) { throw 'S3 checksum metadata unavailable' }
[pscustomobject]@{Bytes=$metadata.Bytes; SHA256=([BitConverter]::ToString([Convert]::FromBase64String($metadata.SHA256))).Replace('-','').ToLowerInvariant()}
& $dbx fs ls "dbfs:/Volumes/workspace/default/libraflow_checkpoint1/loans/date=$firstDate" --profile libraflow -l
$runId = [long](Read-Host 'Databricks run_id from the completed export log')
$run = & $dbx jobs get-run $runId --profile libraflow --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $run.state.result_state -ne 'SUCCESS') { throw 'Databricks run did not succeed' }
$task = @($run.tasks | Where-Object { $_.task_key -eq 'validate_loan_export' -and $_.state.result_state -eq 'SUCCESS' } |
  Sort-Object attempt_number -Descending | Select-Object -First 1)
if ($task.Count -ne 1) { throw 'Missing Databricks validation task' }
$output = & $dbx jobs get-run-output $task[0].run_id --profile libraflow --output json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Could not read the validation result' }
$output.notebook_output.result | ConvertFrom-Json | Select-Object date, records, borrows, returns, sha256
```

## Enable the schedule — EC2 Bash

After the manual run succeeds and schedule enablement is approved, use the same `release` command with `suspend=false`.

```bash
"${release[@]}" --set loanExport.suspend=false --wait --timeout 10m &&
"${kube[@]}" get cronjob libraflow-loan-export -o 'custom-columns=NAME:.metadata.name,SCHEDULE:.spec.schedule,ZONE:.spec.timeZone,SUSPEND:.spec.suspend,CONCURRENCY:.spec.concurrencyPolicy,LAST_SUCCESS:.status.lastSuccessfulTime'
"${kube[@]}" get jobs -o wide
```

Expect `30 10 * * 1-5`, `Asia/Dhaka`, `false` and `Forbid`. Check `lastSuccessfulTime` and the Job logs after the next working-day invocation. From the optional Windows kubeconfig, `kubectl @observer get cronjob libraflow-loan-export -o wide` reads the same CronJob.

Credential issuance needs K3s TokenReview, the private TLS broker, and AWS STS. Renew the broker and reviewer certificates before their displayed expiry using the approved installer. On revocation, already issued AWS sessions can last up to 30 minutes.

The source table stores the latest loan row. Catch-up recovers closed dates it can query by `updated_at`, while prior row versions and hard deletions require CDC or an audit history. The staged bytes protect a date once extraction completes. Preserve the PVC across upgrades and stop/start. The application rejects a checksum conflict after checkpoint loss and requires an operator to recover the original checkpoint. A single day is limited to 8 MiB. A processing failure blocks later dates until the original run validates successfully.

## Checkpoint 2 verification

The first automatic non-empty PROD export completed December 11, 2026 at 10:30:49 AM Asia/Dhaka. S3 and Databricks each contained 10 records and 3,569 bytes with matching SHA-256. Databricks validation, retry, catch-up, and checkpoint advancement were verified. The local exporter suite passed all 25 cases, including the Helm render and isolated PostgreSQL test.

The Windows Databricks CLI OAuth profile could not refresh during independent verification. That readback used the existing scoped Parameter Store credential in memory. The PROD exporter uses the broker and Parameter Store flow. Reauthenticate the Windows profile before relying on its OAuth commands. Keep detailed live evidence in the local evidence folder.

## Rerun a closed date or rebuild reporting from retained raw

Use the historical checkpoint manifest or successful run parameters for each closed Asia/Dhaka date. The manifest's borrow and return totals cover the source snapshot for that date and can differ from events present in the incremental file. Preserve the retained S3 version ID, key, size, SHA-256, expected rows and business totals. Include zero-byte files. December 4 uses an older hash-suffixed S3 key. Inspect the inventory before constructing any paths.

For a same-date rerun, submit the six original parameters to the existing job. Use a fresh run request for each intentional rerun and reuse its idempotency token only to retry that request. Set `verify_complete_date=true` for a date known to have complete event coverage. Before and after each run, compare Silver business columns and distinct loan IDs, daily Gold figures and dashboard totals. Delta history gives the affected row counts. Gold's `refreshed_at` can advance on a successful replay.

For a historical backfill or a rehearsal of a full rebuild, use a distinct schema named `recovery_` followed by 6 to 48 lowercase letters, digits or underscores. Use the exact pinned object version and count. The current database can have later changes.


1. On the authorized external workstation, list S3 versions under `loans/` and read each selected version with `GetObject(Bucket, Key, VersionId, ExpectedBucketOwner)`. Check file size, row count and SHA-256 against its manifest. Push the original bytes with the Databricks Files API to a dedicated Unity Catalog volume using `PUT /api/2.0/fs/files{path}?overwrite=false`. Read the uploaded file back and compare the bytes. Use the canonical relative path `loans/date=YYYY-MM-DD/loans-daily.jsonl` even when the original S3 key is hash-suffixed.
2. Create a new recovery schema and managed volume. Export the deployed validator, Bronze/Silver notebook and Gold notebook as SOURCE and compare them with the reviewed repository commit. Make recovery copies under a separate workspace directory. Change the validator and Bronze/Silver expected volume path and the three qualified table destinations in the copies. Keep the checksum, privacy, MERGE and Gold checks intact. Create a temporary job with the same task keys and upstream-success dependencies. Point its tasks only at the copies and omit the live dashboard refresh.
3. To demonstrate recreation, first verify that the rehearsal tables belong to this isolated schema. Drop its Gold, Silver and Bronze in that order and verify that `SHOW TABLES` returns no tables. Keep the staged volume. For each retained date in ascending order, submit the temporary job with the explicit date, the staged path and the original manifest. Wait for the three tasks to succeed before advancing. Save the run ID and task results.
4. Query the rebuilt Gold table as a report. Compare each daily row and the grand totals with the captured baseline. Compare all nine Silver business columns in both directions with `EXCEPT ALL`, then compare row count with distinct loan IDs. Ingestion time, source path and Gold refresh time describe processing and are excluded from the business comparison.
5. Re-list versioned raw objects and delete markers. After saving the results, remove only the job, notebook copies, tables and volume created for this rehearsal. Drop the isolated schema with `RESTRICT` so unexpected objects prevent removal. Read back the live report and verify the exporter CronJob.

The [December 22 rehearsal](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660757/README.md) records the manifests, byte comparisons, job parameters and runs for each date. The measured duration covers recreation from already staged inputs and is specific to that run. Coverage begins with the available retained inputs. Dates before exporter coverage require separate source evidence.
