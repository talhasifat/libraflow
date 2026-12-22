# LibraFlow operations runbook

Rebuild procedure for [#663647](https://redmine.bjitgroup.com/issues/663647), reviewed December 21, 2026. [Full operator reference](https://redmine.bjitgroup.com/attachments/230909)

## Rebuild from code

Use these commands during an authorized recovery window. Record UTC start and finish, node readiness, migration results, the first successful application request, all-workload readiness and functional results. Capture the exact source, chart tree, approved values, tool versions, retained resources and release manifest checksum. Check the target before every command that writes to it.

### Prerequisites and recovery inputs

- Use a full checkout of the approved commit with provider lockfiles. The CI publisher and DEV ECR Terraform roots reference policy files under `jenkins/`. Use Vagrant 2.4.9, VirtualBox 7.2.16, Bento Ubuntu 24.04 amd64 box 202510.26.0 and the approved host-only IP for DEV. The verified VM uses 8 GiB RAM and four vCPUs. The Vagrantfile default is three vCPUs and accepts `LIBRAFLOW_CPUS`. K3s v1.35.10+k3s1 and Helm v3.22.1 are pinned by provisioning.
- Retain published Jenkins manifests and receipts, approved values, and all five immutable application references. Record the datastore digests separately because upstream tags can move. Record the exporter digest and settings independently. Preserve the approved Jenkins home, credential encryption material, identity configuration and publication state if rebuilding the controller. Use the existing `jenkins/bootstrap.sh` and protected access setup when restoring the controller.
- Preserve DEV disks, the three claim/PV identities and the matching root or user-only secrets. For PROD retain Terraform state, backend, ECR images, Parameter Store SecureStrings, four PVC identities, exact S3 backup versions, raw exports, exporter checkpoint and protected release records. The EC2 root disk survives stop/start and is deleted on termination. Off-node logical backups do not recover the K3s control plane or broker queue contents. [Backup and recovery](backup-recovery.md#recovery-and-retention)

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

In the guest source directory, recover matching DEV secrets first if reusing data. The initializer uses its protected existing credential directory and verifies existing Secrets before reuse. [Local image import and existing Secret contract](https://redmine.bjitgroup.com/attachments/230909)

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

Run the [installation and synthetic workflow checks](https://redmine.bjitgroup.com/attachments/230909) against the approved origin. Confirm the five Deployments and three StatefulSets are Ready, three claims are Bound, the User Prisma and Loan Alembic init containers exited zero, and all app and migration images match the manifest. Check browser CORS, homepage and catalog, then complete one synthetic borrow and return. Verify the same loan ID and restored availability. After a data restore, compare counts and business relationships with the selected recovery point before releasing the environment.

### PROD

Use the named AWS profile in Ohio, the existing protected backend, and the approved `backend.hcl`, `terraform.tfvars`, and `schedule.tfvars` inputs. Keep the expected workspace and preserve the existing state owners for backend, raw data, CI publisher and DEV ECR pull. Follow [Terraform ownership and state guidance](../infra/terraform/aws/README.md) if state itself needs recovery.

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

Review the plan against retained state, the approved backup recovery point and the one-instance limit. For an approved replacement, run `terraform "-chdir=$root" apply rebuild.tfplan` only after confirming the exact target and recovery window. Keep plan and state files private. Resolve the node from the reviewed Terraform state and confirm EC2 health before opening Session Manager.

```powershell
$node = terraform "-chdir=$root" output -json prod_node | ConvertFrom-Json
aws ec2 wait instance-status-ok --instance-ids $node.instance_id
aws ssm start-session --target $node.instance_id
```

In the authorized session run `sudo cloud-init status --wait`, check `/var/lib/libraflow/bootstrap-ready`, and run `sudo k3s kubectl get nodes` and `sudo k3s kubectl get storageclass libraflow-local-retain`. Verify encrypted retained storage, K3s Secret encryption and the approved office network rules. Open a private API forward from an authorized workstation.

```powershell
aws ssm start-session --target $node.instance_id --document-name AWS-StartPortForwardingSession --parameters 'portNumber=[6443],localPortNumber=[16443]'
```

Use the [scoped kubeconfig](prod-deployer-access.md) with the pinned K3s CA. From a second authorized PowerShell session in the release checkout, sync the existing application SecureStrings with their matching store credentials. Keep debug tracing disabled.

```powershell
$env:AWS_PROFILE = 'libraflow'
$kubeconfig = Join-Path $env:USERPROFILE '.kube\libraflow-prod.yaml'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\sync-prod-kubernetes-secrets.ps1 -Kubeconfig $kubeconfig -KubeContext 'libraflow-prod-private'
if ($LASTEXITCODE -ne 0) { throw 'PROD Secret synchronization failed' }
```

Restore retained stores with writers stopped and the exporter suspended. If K3s state or the storage volumes are missing, agree on the exact clean-target restore and storage ownership with the lead before installing the full chart. The chart starts app replicas and migration init containers during installation. Use the verified [PostgreSQL, MongoDB, broker and checkpoint restore procedure](backup-recovery.md#december-21-isolated-database-restore--660752) to stage and validate the restore before permitting application traffic. The isolated database exercise does not verify the full sequence on a replacement node.

Use an approved `prod-approved.json` derived from the protected release values and manifest. Preserve all five digest references, storage class, replica and exporter settings. Start with private ingress and a suspended exporter. Run the install only after the recovery preconditions above are satisfied. The normal stock Jenkins pipeline retains signed approval. A new cluster with no matching guard state requires an approved recovery or re-enrollment of the protected release record before normal promotions. The current guard's initial seed is bound to historical revision 6.

```powershell
$env:HELM_DRIVER = 'configmap'
$ns = 'libraflow-prod'
$chart = 'helm/libraflow'
$kubeconfig = Join-Path $env:USERPROFILE '.kube\libraflow-prod.yaml'
$context = 'libraflow-prod-private'
$values = @('-f', "$chart/values-prod.yaml", '-f', '<protected-path>/prod-approved.json',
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

Verify the five app readiness endpoints and digests, both migration exits, three stores, four Bound claims, CloudWatch alarms, the latest backup, and exporter checkpoint/broker identity. Verify recovered record counts and a single approved synthetic borrow and return. Resume scheduled export and office HTTP only after approval and verification. The instructor prohibits office TLS certificates. Keep the HTTP allowlist and use the private API's trusted TLS separately.

### Troubleshooting, cleanup and evidence limits

- On failed provisioning, check host-only networking, kubeconfig, Helm driver, ECR provider and pull events. Week 2 image pulls exceeded the original ten-minute Helm wait. Inspect progress and migration exit codes before retrying. Use [DEV recovery guidance](dev-deployment.md#recovery-and-retry) for storage and migration issues.
- Return synthetic loans and remove only approved disposable test resources. Record retained disks, claims, ECR digests, backups and state. Helm retains the storage claims on uninstall. Namespace or claim deletion and VM/EC2 removal can cause data loss and require separate authorization.
- Week 2 evidence verifies the rebuilt DEV application, migrations and same-loan persistence and return. The **3m20s** catalog and **3m59s** all-ready measurements are from the later reboot. Provisioning retries and missing start, finish and first-request records leave the instructor-requested timed end-to-end rebuild outstanding. Historical app image source mapping is incomplete. Lead approval of this alternative is pending. [Week 2 evidence](https://redmine.bjitgroup.com/issues/660730) · [Validation evidence](../evidence/663647/reproducibility-validation.json)

## Presentation and final lifecycle controls

The December 30, 2026 presentation needs a manual restart. The final EventBridge stop is December 29 at 18:30 Dhaka. Only the 14:00 December 29 backup falls inside scheduled uptime that day. Confirm the actual last successful receipt and assess intervening writes. There is no presentation-day timer entry. Verify the sealed backup, start the same instance for the agreed review window, refresh the dynamic address and check the workload, monitoring and reporting evidence. Keep PROD available until review finishes.

Use the [presentation, shutdown and final cleanup checklist from before the hours change](https://github.com/talhasifat/libraflow/blob/64896d0/evidence/660758/final-cleanup-checklist.md) for approvals, resource ownership and final verification. Use the [revised calendar](660719-aws-foundation.md) and [backup guidance](07-recovery.md) for timing. Record the actual execution separately at handover. Review [current spend and monthly assumptions](cost-report.md) twice weekly and after the final cleanup charges settle.
