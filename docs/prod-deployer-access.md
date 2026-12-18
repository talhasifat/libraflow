# Private PROD deployment access

The workstation kubeconfig is `%USERPROFILE%\.kube\libraflow-prod.yaml`, with context `libraflow-prod-private` and certificate identity `libraflow-prod-deployer-bjit`. It uses `https://127.0.0.1:16443` with the PROD server CA and TLS server name `127.0.0.1`. The local file grants access only to the Windows user who created it and `SYSTEM`.

The [RBAC and admission manifest](../scripts/prod-deployer-rbac.yaml) grants the chart operations and workload reads in `libraflow-prod`, plus `get` on that namespace object. It limits Secret writes to the eight application names and port forwarding to frontend pods. Use Helm's `configmap` storage driver for the private `libraflow` release. The release values must keep credentials in the existing Secret references.

For Task #660727, use the [exporter runbook](loan-export.md#prepare-approved-exporter-access). The existing SSM administrator shell handles exporter provisioning and manual Jobs on the node. Optional Windows verification uses `%USERPROFILE%\.kube\libraflow-prod-exporter.yaml` with context `libraflow-prod-exporter`, a separate four-hour certificate and read-only access to the named exporter resources.

## Issue or renew after approval

On the approved Windows workstation, generate the private key and a public CSR. The script writes the key directly to a protected pending file next to the kubeconfig. Pass only the public CSR JSON to the authorized cluster administrator through the approved Session Manager channel.

```powershell
Set-Location D:\LibraFlow
$csr = powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\prod-deployer-kubeconfig.ps1 -Request
if ($LASTEXITCODE -ne 0) { throw 'CSR generation failed' }
```

The administrator applies `scripts/prod-deployer-rbac.yaml` through the existing administrative Session Manager shell when first provisioning access or changing the policy. Server-dry-run it first. Submit the public CSR with `sudo k3s kubectl create -f -`. Verify that the CSR signature and subject match the approved request, with only `CN=libraflow-prod-deployer-bjit`. Verify the `kubernetes.io/kube-apiserver-client` signer, `digital signature` and `client auth` usages, and `14400`-second requested lifetime. Approve the exact CSR name with `sudo k3s kubectl certificate approve <csr-name>` only after those checks.

Return a public JSON bundle with `certificate` from that CSR's `.status.certificate` and `ca` from the base64-encoded `/var/lib/rancher/k3s/server/tls/server-ca.crt`. The administrator's kubeconfig and private keys stay on the node. Save the public bundle locally, then complete the workstation file. The script validates the signed certificate against the local private key, checks its lifetime and prints the actual expiry.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\prod-deployer-kubeconfig.ps1 `
  -PublicBundle .\public-deployer-bundle.json
if ($LASTEXITCODE -ne 0) { throw 'Kubeconfig completion failed' }
```

## Verify access

Open the [private SSM tunnel](prod-deployment.md). In another window, run the checks below. The admin can revoke deployment authorization early by removing both bindings for this username. Renewal requires a new public CSR and administrator approval.

```powershell
$config = Join-Path $env:USERPROFILE '.kube\libraflow-prod.yaml'
$kube = @('--kubeconfig', $config, '--context', 'libraflow-prod-private')
kubectl @kube auth whoami
kubectl @kube get namespace libraflow-prod -o name
kubectl @kube auth can-i list secrets -n libraflow-prod
kubectl @kube auth can-i list deployments -n kube-system
```

The first two checks identify the deployment user and its namespace. Both `can-i` checks return `no`. Run the handover's server dry run before the first release or following a chart change. [Private deployment steps](prod-deployment.md)
