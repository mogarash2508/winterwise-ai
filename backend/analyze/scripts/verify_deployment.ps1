<#
.SYNOPSIS
    Verifies AnalyzeActivity Lambda deployment state, DynamoDB table, Gemini key
    presence (boolean only), and local-source vs. ZIP vs. deployed code drift.
#>
param(
    [string]$Profile = "winterwise-karthi",
    [string]$Region = "ap-south-1",
    [string]$FunctionName = "AnalyzeActivity",
    [string]$TableName = "WinterWiseData",
    [string]$ZipPath = (Join-Path $env:TEMP "WinterWiseLambdaBuild\analyze_activity.zip")
)

$ErrorActionPreference = "Stop"

function Resolve-AwsCli {
    $cmd = Get-Command aws -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($candidate in @(
        "C:\Program Files\Amazon\AWSCLIV2\aws.exe",
        "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe"
    )) {
        if (Test-Path $candidate) { return $candidate }
    }
    throw "AWS CLI executable not found."
}

$awsExe = Resolve-AwsCli
$failures = 0

function Check-Condition([bool]$Condition, [string]$Label, [string]$Detail) {
    if ($Condition) {
        Write-Host "[PASS] $Label - $Detail"
    } else {
        Write-Host "[FAIL] $Label - $Detail"
        $script:failures++
    }
}

Write-Host "=== Deployment Verification: $FunctionName ($Region) ==="

# 1. STS identity
$stsRaw = & $awsExe sts get-caller-identity --profile $Profile --region $Region --output json
if ($LASTEXITCODE -ne 0) { throw "AWS STS get-caller-identity failed." }
$sts = $stsRaw | ConvertFrom-Json
Check-Condition ($null -ne $sts.Account -and $sts.Account.Length -eq 12) "STS Identity" "Account=$($sts.Account) Arn=$($sts.Arn)"

# 2. Lambda configuration (never print env values!)
$cfgRaw = & $awsExe lambda get-function-configuration --function-name $FunctionName --profile $Profile --region $Region --output json
if ($LASTEXITCODE -ne 0) { throw "aws lambda get-function-configuration failed." }
$cfg = $cfgRaw | ConvertFrom-Json

$envVars = $null
if ($cfg.PSObject.Properties["Environment"] -and $cfg.Environment -and $cfg.Environment.PSObject.Properties["Variables"]) {
    $envVars = $cfg.Environment.Variables
}
$hasGeminiKey = $false
$envNames = @()
if ($envVars) {
    $envNames = @($envVars.PSObject.Properties.Name | Sort-Object)
    if ($envVars.PSObject.Properties["GEMINI_API_KEY"]) {
        $hasGeminiKey = -not [string]::IsNullOrWhiteSpace([string]$envVars.GEMINI_API_KEY)
    }
}

Check-Condition ($cfg.State -eq "Active") "Lambda State" "$($cfg.State)"
Check-Condition ($cfg.LastUpdateStatus -eq "Successful") "LastUpdateStatus" "$($cfg.LastUpdateStatus)"
Check-Condition ($cfg.Runtime -eq "python3.12") "Runtime" "$($cfg.Runtime)"
Check-Condition ($cfg.Architectures -contains "arm64") "Architecture" ($cfg.Architectures -join ",")
Check-Condition ($cfg.Handler -eq "lambda_function.lambda_handler") "Handler" "$($cfg.Handler)"
Check-Condition ($cfg.MemorySize -eq 256) "MemorySize" "$($cfg.MemorySize) MB"
Check-Condition ($cfg.Timeout -eq 25) "Timeout" "$($cfg.Timeout) s"
Check-Condition ($true) "EnvVarNames" ($envNames -join ", ")
Check-Condition $hasGeminiKey "GEMINI_API_KEY Present" "$hasGeminiKey (value never printed)"

# 3. DynamoDB table existence (read-only describe-table)
$ddbRaw = & $awsExe dynamodb describe-table --table-name $TableName --profile $Profile --region $Region --output json
if ($LASTEXITCODE -ne 0) {
    Check-Condition $false "DynamoDB Table" "Failed to describe $TableName"
} else {
    $ddb = ($ddbRaw | ConvertFrom-Json).Table
    Check-Condition ($ddb.TableStatus -eq "ACTIVE") "DynamoDB Table" "$($ddb.TableName) Status=$($ddb.TableStatus) Billing=$($ddb.BillingModeSummary.BillingMode)"
}

# 4. Local ZIP SHA-256 vs deployed CodeSha256 & local source drift
$analyzeRoot = Split-Path -Parent $PSScriptRoot
if (Test-Path $ZipPath) {
    $zipCheck = python -c @"
import base64, hashlib, json, pathlib, zipfile
zip_path = pathlib.Path(r'$ZipPath')
src_root = pathlib.Path(r'$analyzeRoot')
raw = zip_path.read_bytes()
sha_b64 = base64.b64encode(hashlib.sha256(raw).digest()).decode()
drifted = []
missing_in_zip = []
extra_in_zip = []
with zipfile.ZipFile(zip_path, 'r') as zf:
    bad = zf.testzip()
    names = set(zf.namelist())
    expected = {'lambda_function.py', 'config.py'}
    for d in ('engine', 'normalizers', 'repositories', 'services', 'validators'):
        for p in sorted((src_root / d).rglob('*.py')):
            if '__pycache__' not in p.parts:
                expected.add(p.relative_to(src_root).as_posix())
    missing_in_zip = sorted(expected - names)
    extra_in_zip = sorted(names - expected)
    for rel in sorted(expected & names):
        if zf.read(rel) != (src_root / rel).read_bytes():
            drifted.append(rel)
print(json.dumps({
    'sha_b64': sha_b64,
    'size_bytes': len(raw),
    'zip_count': len(names),
    'bad_entry': bad,
    'missing_in_zip': missing_in_zip,
    'extra_in_zip': extra_in_zip,
    'source_drift': drifted,
}))
"@
    $z = $zipCheck | ConvertFrom-Json
    Check-Condition ($null -eq $z.bad_entry) "ZIP Integrity" "Entries=$($z.zip_count) Size=$($z.size_bytes) bytes"
    Check-Condition ($z.sha_b64 -eq $cfg.CodeSha256) "Deployed CodeSha256 Match" "Local=$($z.sha_b64) Deployed=$($cfg.CodeSha256)"
    $hasSourceDrift = ($z.missing_in_zip.Count -gt 0 -or $z.extra_in_zip.Count -gt 0 -or $z.source_drift.Count -gt 0)
    $driftDetail = if ($hasSourceDrift) {
        "DRIFT detected (missing=$($z.missing_in_zip -join ',') extra=$($z.extra_in_zip -join ',') changed=$($z.source_drift -join ','))"
    } else {
        "Local runtime Python files match ZIP byte-for-byte"
    }
    Check-Condition (-not $hasSourceDrift) "Local Source vs ZIP Drift" $driftDetail
} else {
    Check-Condition $false "Local ZIP Exists" "Not found at $ZipPath"
}

Write-Host "=== Deployment Check Failures: $failures ==="
if ($failures -gt 0) { exit 1 }
exit 0
