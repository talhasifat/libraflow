param(
    [Parameter(Mandatory)]
    [string]$Sender,

    [Parameter(Mandatory)]
    [string]$Recipient,

    [string]$SmtpHost = 'smtp.gmail.com:587',

    [string]$SmtpUser = $Sender
)

$ErrorActionPreference = 'Stop'
foreach ($address in $Sender, $Recipient, $SmtpUser) {
    if ($address -notmatch '^[A-Za-z0-9_.+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$') {
        throw 'Use a complete email address for the sender, SMTP user, and recipient.'
    }
}
if ($SmtpHost -notmatch '^[A-Za-z0-9.-]+:(465|587)$') {
    throw 'Use an SMTP hostname with port 465 or 587.'
}

$directory = Join-Path $PSScriptRoot '.runtime\smtp'
$directoryInfo = New-Item -ItemType Directory -Force -Path $directory
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
$system = [Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$acl = $directoryInfo.GetAccessControl([Security.AccessControl.AccessControlSections]::Access)
$acl.SetAccessRuleProtection($true, $false)
foreach ($rule in @($acl.Access)) {
    $acl.RemoveAccessRuleSpecific($rule)
}
foreach ($sid in $identity, $system) {
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'
    )
    $acl.SetAccessRule($rule)
}
$directoryInfo.SetAccessControl($acl)
$secure = Read-Host 'Enter the SMTP app password' -AsSecureString
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    if ($SmtpHost -eq 'smtp.gmail.com:587' -or $SmtpHost -eq 'smtp.gmail.com:465') {
        $password = $password -replace '\s',''
    }
    if ([string]::IsNullOrWhiteSpace($password) -or $password -match '[\r\n]') {
        throw 'The app password must be a nonempty single line.'
    }
    $encoding = [Text.UTF8Encoding]::new($false)
    $temp = Join-Path $directory ('password-' + [Guid]::NewGuid().ToString('N'))
    try {
        [IO.File]::WriteAllText($temp, $password, $encoding)
        $destination = Join-Path $directory 'password'
        if ([IO.File]::Exists($destination)) {
            [IO.File]::Replace($temp, $destination, [NullString]::Value)
        } else {
            [IO.File]::Move($temp, $destination)
        }
    } finally {
        if (Test-Path -LiteralPath $temp) {
            Remove-Item -LiteralPath $temp
        }
    }
    $settings = [ordered]@{ host=$SmtpHost; user=$SmtpUser; sender=$Sender; recipient=$Recipient }
    [IO.File]::WriteAllText((Join-Path $directory 'settings.json'), ($settings | ConvertTo-Json -Compress), $encoding)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    $secure.Dispose()
}
Write-Output 'SMTP settings saved in the private local runtime directory.'
