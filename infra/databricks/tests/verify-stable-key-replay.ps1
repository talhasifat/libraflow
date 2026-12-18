param(
    [Parameter(Mandatory)] [ValidatePattern('^[a-f0-9]+$')] [string]$WarehouseId,
    [string]$Profile = 'libraflow',
    [string]$DatabricksCli = 'databricks',
    [Parameter(Mandatory)] [string]$EvidenceDirectory
)
$ErrorActionPreference = 'Stop'
$cli = $DatabricksCli
$stage = (New-Item -Path $EvidenceDirectory -ItemType Directory -Force).FullName
$table='workspace.default.libraflow_660745_verify_'+[guid]::NewGuid().ToString('N').Substring(0,12)
if($table -notmatch '^workspace\.default\.libraflow_660745_verify_[0-9a-f]{12}$'){throw 'Unexpected scratch table name.'}

function Invoke-VerificationSql([string]$Name,[string]$Statement){
    $payload=@{warehouse_id=$WarehouseId;statement=$Statement;wait_timeout='30s';row_limit=50}|ConvertTo-Json
    $request=Join-Path $stage "stable-$Name-request.json"
    [IO.File]::WriteAllText($request,$payload,[Text.UTF8Encoding]::new($false))
    $raw=& $cli api post /api/2.0/sql/statements --json "@$request" -p $Profile
    if($LASTEXITCODE -ne 0){throw "Request failed for $Name"}
    $result=($raw -join [char]10)|ConvertFrom-Json
    for($i=0;$i -lt 12 -and $result.status.state -in 'RUNNING','PENDING';$i++){
        Start-Sleep -Seconds 2
        $raw=& $cli api get "/api/2.0/sql/statements/$($result.statement_id)" -p $Profile
        if($LASTEXITCODE -ne 0){throw "Poll failed for $Name"}
        $result=($raw -join [char]10)|ConvertFrom-Json
    }
    [IO.File]::WriteAllText((Join-Path $stage "stable-$Name-result.json"),($raw -join [char]10),[Text.UTF8Encoding]::new($false))
    return $result
}
function Assert-Statement($Result,[string]$Name){
    if($Result.status.state -ne 'SUCCEEDED'){throw "$Name $($Result.status.state): $($Result.status.error.message)"}
}
$created=$false
try{
    $create=Invoke-VerificationSql 'create' "CREATE TABLE $table USING DELTA AS SELECT 'fixture-660745' AS loan_id, 'ACTIVE' AS status, CAST(NULL AS TIMESTAMP) AS returned_at, TIMESTAMP'2026-12-01 02:00:00' AS updated_at"
    Assert-Statement $create 'Create isolated synthetic table'
    $created=$true
    $select="SELECT count(*) AS rows, count(DISTINCT loan_id) AS unique_loans, max(status) AS status, count(returned_at) AS returns FROM $table"
    $before=Invoke-VerificationSql 'before' $select
    Assert-Statement $before 'Read before'
    $merge="MERGE INTO $table AS target USING (SELECT 'fixture-660745' AS loan_id, 'RETURNED' AS status, TIMESTAMP'2026-12-02 03:00:00' AS returned_at, TIMESTAMP'2026-12-02 03:00:00' AS updated_at) AS source ON target.loan_id = source.loan_id WHEN MATCHED AND source.updated_at > target.updated_at THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *"
    Assert-Statement (Invoke-VerificationSql 'merge' $merge) 'Update existing stable key'
    $after=Invoke-VerificationSql 'after' $select
    Assert-Statement $after 'Read after'
    Assert-Statement (Invoke-VerificationSql 'replay' $merge) 'Reapply identical update'
    $repeat=Invoke-VerificationSql 'repeat' $select
    Assert-Statement $repeat 'Read after replay'
    $b=$before.result.data_array[0] -join ','
    $a=$after.result.data_array[0] -join ','
    $r=$repeat.result.data_array[0] -join ','
    if($b -ne '1,1,ACTIVE,0' -or $a -ne '1,1,RETURNED,1' -or $r -ne $a){throw "Stable-key comparison failed: $b / $a / $r"}
    "Stable key before=$b after=$a after replay=$r"
}finally{
    if($created){
        Assert-Statement (Invoke-VerificationSql 'drop' "DROP TABLE $table") 'Clean up this verification table'
        $check=Invoke-VerificationSql 'check-absent' "SHOW TABLES IN workspace.default LIKE '$($table.Split('.')[-1])'"
        Assert-Statement $check 'Verify cleanup'
        if(@($check.result.data_array | Where-Object {$null -ne $_}).Count){throw 'Verification table is still listed.'}
        "Removed and verified absent: $table"
    }
}
