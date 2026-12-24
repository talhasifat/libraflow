# Default is offline. Verification and rehearsal cannot invoke a deployment.
[CmdletBinding()]
param(
    [string]$Plan,
    [string]$Kubeconfig,
    [string]$ConfirmInstance,
    [switch]$Execute,
    [switch]$Check,
    [switch]$Rehearse,
    [string]$Report
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $python = (Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
}
if ($Check -or $Rehearse) {
    if (($Check -and $Rehearse) -or $Plan -or $Kubeconfig -or $ConfirmInstance -or $Execute) {
        throw 'Use exactly one verification mode without deployment arguments.'
    }
    $arguments = @('-B', (Join-Path $PSScriptRoot 'prod_readiness.py'))
    if ($Rehearse) { $arguments += '--rehearse' }
    if ($Report) { $arguments += @('--report', $Report) }
    $oldPath = $env:PATH
    $oldPy = $env:PYTHONPATH
    try {
        $deps = Join-Path $root '.cache\prod-readiness-26fcdc4\deps'
        if (Test-Path -LiteralPath "$deps\winpty" -PathType Container) { $env:PYTHONPATH = $deps }
        $helm = Join-Path $root '.cache\libraflow-helm\windows-amd64'
        if (Test-Path -LiteralPath "$helm\helm.exe" -PathType Leaf) { $env:PATH = "$helm;$oldPath" }
        & $python @arguments
        if ($LASTEXITCODE -ne 0) { throw 'Readiness checks did not pass. Review the report.' }
    } finally {
        $env:PATH = $oldPath
        $env:PYTHONPATH = $oldPy
    }
    return
}
if ($Report) { throw 'Use -Report with -Check or -Rehearse.' }
$arguments = @('-B', (Join-Path $PSScriptRoot 'rebuild_prod.py'))
if ($Plan -or $Kubeconfig -or $ConfirmInstance -or $Execute) {
    if (-not ($Plan -and $Kubeconfig -and $ConfirmInstance)) {
        throw 'Supply -Plan, -Kubeconfig and -ConfirmInstance together.'
    }
    $arguments += @('--plan', $Plan, '--kubeconfig', $Kubeconfig, '--confirm-instance', $ConfirmInstance)
    if ($Execute) { $arguments += '--execute' }
}
& $python @arguments
if ($LASTEXITCODE -ne 0) { throw 'LibraFlow recovery stopped. Review the failed gate before proceeding.' }
