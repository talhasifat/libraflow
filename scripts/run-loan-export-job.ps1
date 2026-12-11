[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Kubeconfig,
    [Parameter(Mandatory)] [string] $KubeContext,
    [Parameter(Mandatory)] [ValidateSet('extract', 'run', 'verify', 'catch-up', 'status')] [string] $Action,
    [ValidatePattern('^\d{4}-\d{2}-\d{2}$')] [string] $Date,
    [ValidatePattern('^\d{4}-\d{2}-\d{2}$')] [string] $Through,
    [ValidateRange(1, 14)] [int] $MaxDays = 4
)

$ErrorActionPreference = 'Stop'
$kube = @('--kubeconfig', $Kubeconfig, '--context', $KubeContext, '-n', 'libraflow-prod')
$arguments = @($Action.ToLowerInvariant())
if ($Action -in @('extract', 'run', 'verify')) {
    if (!$Date) { throw "Supply -Date for $Action." }
    $arguments += @('--date', $Date)
}
if ($Action -eq 'catch-up') {
    if ($Through) { $arguments += @('--through', $Through) }
    $arguments += @('--max-days', [string] $MaxDays)
}

$name = 'libraflow-loan-export-' + [Guid]::NewGuid().ToString('N').Substring(0, 10)
$rendered = kubectl @kube create job $name --from=cronjob/libraflow-loan-export --dry-run=client -o json
if ($LASTEXITCODE -ne 0) { throw 'Could not read the PROD exporter CronJob.' }
$job = $rendered | ConvertFrom-Json
$job.spec.template.spec.containers[0].args = $arguments
$job | ConvertTo-Json -Depth 45 -Compress | kubectl @kube create -f -
if ($LASTEXITCODE -ne 0) { throw "Could not create job $name." }

kubectl @kube wait "job/$name" --for=condition=complete --timeout=1560s
$waitExit = $LASTEXITCODE
kubectl @kube logs "job/$name" --all-pods=true --prefix=false
if ($waitExit -ne 0 -or $LASTEXITCODE -ne 0) { throw "Job $name did not complete. Review its pod logs and checkpoint." }
