[CmdletBinding(DefaultParameterSetName = 'Request')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Request')] [switch] $Request,
    [Parameter(Mandatory, ParameterSetName = 'Complete')] [string] $PublicBundle,
    [ValidateSet('Application', 'Exporter')] [string] $Access = 'Application',
    [string] $Kubeconfig,
    [string] $Python
)

$ErrorActionPreference = 'Stop'
if (!$Python) { $Python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe' }
if (!$Kubeconfig) {
    $filename = if ($Access -eq 'Exporter') { 'libraflow-prod-exporter.yaml' } else { 'libraflow-prod.yaml' }
    $Kubeconfig = Join-Path (Join-Path $env:USERPROFILE '.kube') $filename
}
$Kubeconfig = [IO.Path]::GetFullPath($Kubeconfig)
if ($Access -eq 'Exporter' -and $Kubeconfig -ieq (Join-Path $env:USERPROFILE '.kube\libraflow-prod.yaml')) {
    throw 'Use a separate kubeconfig for the exporter identity.'
}
$folder = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Kubeconfig))
if ($folder.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'The kubeconfig directory must reside directly on the local filesystem.'
}
$pendingKey = "$Kubeconfig.key.pending"
$helper = Join-Path $PSScriptRoot 'prod-deployer-credential.py'

# Restrict the file before it receives any private key data.
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
$fileSecurity = [Security.AccessControl.FileSecurity]::new()
$fileSecurity.SetOwner($owner)
$fileSecurity.SetAccessRuleProtection($true, $false)
foreach ($sid in @($owner, [Security.Principal.SecurityIdentifier]::new('S-1-5-18'))) {
    $rule = [Security.AccessControl.FileSystemAccessRule]::new($sid, 'FullControl', 'Allow')
    $fileSecurity.AddAccessRule($rule)
}

function New-PrivateFile([string] $Path) {
    $stream = [IO.FileStream]::new(
        $Path, [IO.FileMode]::CreateNew, [Security.AccessControl.FileSystemRights]::Write,
        [IO.FileShare]::None, 4096, [IO.FileOptions]::None, $fileSecurity
    )
    $stream.Dispose()
}

if ($Request) {
    New-PrivateFile $pendingKey
    try {
        & $Python $helper request $Access $pendingKey
        if ($LASTEXITCODE -ne 0) { throw 'Could not generate the deployment CSR.' }
    } catch {
        Remove-Item -LiteralPath $pendingKey
        throw
    }
    return
}

$pendingAcl = Get-Acl -LiteralPath $pendingKey
$allowed = @($owner.Value, 'S-1-5-18')
if (!(Test-Path -LiteralPath $pendingKey -PathType Leaf) -or
    ((Get-Item -LiteralPath $pendingKey -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
    !$pendingAcl.AreAccessRulesProtected -or
    $pendingAcl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $owner.Value -or
    @($pendingAcl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]) |
        Where-Object { $_.IdentityReference.Value -notin $allowed }).Count) {
    throw 'The pending key does not have the expected Windows permissions.'
}
$staging = "$Kubeconfig.$([Guid]::NewGuid().ToString('N')).pending"
New-PrivateFile $staging
try {
    & $Python $helper complete $Access $pendingKey $PublicBundle $staging $Kubeconfig
    if ($LASTEXITCODE -ne 0) { throw 'Could not complete the scoped kubeconfig.' }
    Remove-Item -LiteralPath $pendingKey
} finally {
    if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging }
}
