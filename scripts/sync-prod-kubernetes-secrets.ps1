[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Kubeconfig,
    [Parameter(Mandatory)] [string] $KubeContext,
    [string] $AwsProfile = 'libraflow'
)

$ErrorActionPreference = 'Stop'
$namespace = 'libraflow-prod'
$prefix = '/trainee-30260/libraflow/prod/kubernetes/'
$requiredKeys = [ordered]@{
    'libraflow-jwt-public'                  = @('public.pem')
    'libraflow-user-service-secret'         = @('DATABASE_URL', 'INTERNAL_SERVICE_TOKEN', 'private.pem')
    'libraflow-book-service-secret'         = @('MONGODB_URI', 'INTERNAL_SERVICE_TOKEN')
    'libraflow-loan-service-secret'         = @('DATABASE_URL', 'RABBITMQ_URL', 'INTERNAL_SERVICE_TOKEN')
    'libraflow-notification-service-secret' = @('MONGODB_URI', 'RABBITMQ_URL')
    'libraflow-postgres-secret'             = @('POSTGRES_PASSWORD', 'LIBRA_USERS_DB_PASSWORD', 'LIBRA_LOANS_DB_PASSWORD')
    'libraflow-mongodb-secret'              = @('MONGO_INITDB_ROOT_PASSWORD', 'LIBRA_BOOKS_DB_PASSWORD', 'LIBRA_NOTIFICATIONS_DB_PASSWORD')
    'libraflow-rabbitmq-secret'             = @('RABBITMQ_DEFAULT_PASS')
}

$awsOptions = @('--profile', $AwsProfile, '--region', 'us-east-2', '--no-cli-pager')
$account = aws sts get-caller-identity @awsOptions --query Account --output text
if ($LASTEXITCODE -ne 0 -or $account -ne '072262450408') {
    throw 'Use the authorized LibraFlow production AWS account.'
}

$kubeOptions = @('--kubeconfig', $Kubeconfig, '--context', $KubeContext, '--namespace', $namespace)
kubectl @kubeOptions get namespace $namespace -o name | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'The production namespace is unavailable in the selected context.' }

$paths = @($requiredKeys.Keys | ForEach-Object { "$prefix$_" })
$response = aws ssm get-parameters @awsOptions --names $paths --with-decryption --output json
if ($LASTEXITCODE -ne 0) { throw 'Could not read the production SecureStrings.' }
$parameters = ($response | ConvertFrom-Json).Parameters

$secrets = foreach ($name in $requiredKeys.Keys) {
    $parameter = $parameters | Where-Object { $_.Name -ceq "$prefix$name" }
    if ($null -eq $parameter -or $parameter.Type -ne 'SecureString') {
        throw "Missing SecureString for $name."
    }
    try {
        $values = $parameter.Value | ConvertFrom-Json
    } catch {
        throw "Invalid JSON in SecureString for $name."
    }
    $data = [ordered]@{}
    foreach ($key in $requiredKeys[$name]) {
        $value = $values.PSObject.Properties[$key].Value
        if ($value -isnot [string] -or [string]::IsNullOrWhiteSpace($value)) {
            throw "Missing or empty key $key in $name."
        }
        $data[$key] = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($value))
    }
    @{
        apiVersion = 'v1'
        kind = 'Secret'
        metadata = @{ name = $name; namespace = $namespace }
        type = 'Opaque'
        data = $data
    }
}

$manifest = @{ apiVersion = 'v1'; kind = 'List'; items = @($secrets) } | ConvertTo-Json -Depth 7 -Compress
$applyOptions = @('apply', '--server-side', '--field-manager=libraflow-prod-secrets', '-f', '-')
$manifest | kubectl @kubeOptions @applyOptions --dry-run=server 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Kubernetes refused the Secret preflight. Check authorization and field ownership.' }
$manifest | kubectl @kubeOptions @applyOptions 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Secret sync failed. Review access and retry with the same Parameter Store values.' }
Write-Output "Synced $($requiredKeys.Count) existing Secret references in $namespace."
