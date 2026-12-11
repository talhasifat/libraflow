[CmdletBinding(DefaultParameterSetName = 'Prepare')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Prepare')] [switch] $Prepare,
    [Parameter(Mandatory, ParameterSetName = 'Send')] [switch] $Send,
    [Parameter(Mandatory, ParameterSetName = 'Send')] [string] $BundlePath,
    [Parameter(Mandatory, ParameterSetName = 'Send')]
    [ValidatePattern('^[0-9a-fA-F]{64}$')] [string] $Sha256,
    [Parameter(ParameterSetName = 'Send')]
    [ValidateRange(1024, 65535)] [int] $LocalPort = 16627
)

$ErrorActionPreference = 'Stop'
$maximumBytes = 1MB

if ($Send) {
    $bundle = Get-Item -LiteralPath $BundlePath
    if ($bundle.PSIsContainer -or $bundle.Length -lt 1 -or $bundle.Length -gt $maximumBytes) {
        throw 'The deployment bundle must be a file between 1 byte and 1 MiB.'
    }
    $payload = [IO.File]::ReadAllBytes($bundle.FullName)
    $expected = $Sha256.ToLowerInvariant()
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        $actual = [BitConverter]::ToString($algorithm.ComputeHash($payload)).Replace('-', '').ToLowerInvariant()
    } finally {
        $algorithm.Dispose()
    }
    if ($actual -cne $expected) { throw 'Local bundle checksum differs from Prepare. Prepare a new bundle.' }

    $client = [Net.Sockets.TcpClient]::new()
    try {
        $connection = $client.ConnectAsync([Net.IPAddress]::Loopback, $LocalPort)
        if (!$connection.Wait(5000)) { throw 'Timed out connecting to the local SSM forwarding port.' }
        $stream = $client.GetStream()
        $stream.WriteTimeout = 10000
        $stream.ReadTimeout = 35000
        $stream.Write($payload, 0, $payload.Length)
        # Fixed-length response avoids relying on TCP half-close across the tunnel.
        $expectedReply = [Text.Encoding]::ASCII.GetBytes("OK $expected`n")
        foreach ($value in $expectedReply) {
            if ($stream.ReadByte() -ne $value) { throw 'The EC2 receiver did not acknowledge the expected checksum.' }
        }
        Write-Host "EC2 acknowledged bundle SHA-256 $expected."
    } catch {
        throw "Transfer failed. Check the receiver and tunnel before retrying. $($_.Exception.Message)"
    } finally {
        $client.Dispose()
    }
    return
}

$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$chartFiles = @(
    '.helmignore'
    'Chart.yaml'
    'values.yaml'
    'values.schema.json'
    'values-prod.yaml'
    'values-loan-export-prod.yaml'
    'values-dev.yaml'
    'files/init-mongo.js'
    'files/init-postgres.sql'
    'templates/NOTES.txt'
    'templates/_helpers.tpl'
    'templates/applications.yaml'
    'templates/ingress.yaml'
    'templates/loan-export.yaml'
    'templates/network-policies.yaml'
    'templates/stores.yaml'
)
$supportFiles = @(
    'scripts/run-loan-export-job.sh'
    'services/loan-export/create-reader.sql'
    'infra/k3s/loan-export-broker-access.yaml'
    'infra/k3s/install-loan-export-broker.sh'
    'infra/k3s/loan-export-broker.py'
)

# Keep this list explicit so new local files cannot enter the deployment bundle.
$entries = [ordered]@{}
foreach ($relative in $chartFiles) { $entries["libraflow/$relative"] = "helm/libraflow/$relative" }
foreach ($relative in $supportFiles) { $entries[(Split-Path -Leaf $relative)] = $relative }
$sources = @{}
foreach ($destination in $entries.Keys) {
    $source = $entries[$destination]
    $file = Get-Item -LiteralPath (Join-Path $repo $source) -Force
    if ($file.PSIsContainer) { throw "Expected a deployment file at $source." }
    for ($item = $file; $item.FullName -ne $repo; ) {
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked deployment path: $source." }
        $item = if ($item -is [IO.FileInfo]) { $item.Directory } else { $item.Parent }
    }
    $sources[$destination] = $file.FullName
}

Add-Type -AssemblyName System.IO.Compression
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$algorithm = [Security.Cryptography.SHA256]::Create()
$bundleName = 'libraflow-660727-' + [Guid]::NewGuid().ToString('N') + '.zip'
$path = Join-Path ([IO.Path]::GetTempPath()) $bundleName

function Write-BundleEntry([IO.Compression.ZipArchive] $Archive, [string] $Name, [byte[]] $Bytes) {
    $entry = $Archive.CreateEntry($Name)
    $entry.LastWriteTime = [DateTimeOffset]::new(1980, 1, 1, 0, 0, 0, [TimeSpan]::Zero)
    $entryStream = $entry.Open()
    try {
        $entryStream.Write($Bytes, 0, $Bytes.Length)
    } finally {
        $entryStream.Dispose()
    }
}

$created = $false
try {
    $fileStream = [IO.File]::Open($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    $created = $true
    try {
        $archive = [IO.Compression.ZipArchive]::new($fileStream, [IO.Compression.ZipArchiveMode]::Create, $true)
        try {
            $manifest = foreach ($destination in $entries.Keys) {
                $text = [IO.File]::ReadAllText($sources[$destination], $utf8).Replace("`r`n", "`n")
                $content = $utf8.GetBytes($text)
                Write-BundleEntry $archive $destination $content
                $digest = [BitConverter]::ToString($algorithm.ComputeHash($content)).Replace('-', '').ToLowerInvariant()
                "$digest  $destination"
            }
            Write-BundleEntry $archive 'SHA256SUMS' ($utf8.GetBytes(($manifest -join "`n") + "`n"))
        } finally {
            $archive.Dispose()
        }
    } finally {
        $fileStream.Dispose()
    }
    $bundle = Get-Item -LiteralPath $path
    if ($bundle.Length -gt $maximumBytes) { throw 'The deployment bundle exceeds the 1 MiB transfer limit.' }
    $digest = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    [pscustomobject]@{ Path = $path; Bytes = $bundle.Length; Sha256 = $digest }
} catch {
    if ($created) { Remove-Item -LiteralPath $path }
    throw
} finally {
    $algorithm.Dispose()
}
