<#
.SYNOPSIS
    Master verification runner for backend/analyze:
      1. Offline Python unittest suite
      2. Python syntax/compile checks
      3. AWS deployment verification (read-only)
      4. Live Function URL API, Gemini chatbot, stale non-mutation, and CORS tests
#>
param(
    [string]$Profile = "winterwise-karthi",
    [string]$Region = "ap-south-1"
)

$ErrorActionPreference = "Stop"
$scriptDir = $PSScriptRoot
$analyzeDir = Split-Path -Parent $scriptDir
$results = New-Object System.Collections.Generic.List[object]

function Run-Stage([string]$Name, [scriptblock]$Block) {
    Write-Host "`n================ $Name ================"
    $global:LASTEXITCODE = 0
    $ok = $false
    try {
        & $Block
        $ok = ($LASTEXITCODE -eq 0)
    } catch {
        Write-Host "[ERROR] $_"
        $ok = $false
    }
    $results.Add([PSCustomObject]@{ Stage = $Name; Status = if ($ok) { "PASS" } else { "FAIL" } })
}

Run-Stage "1. Offline Unit Tests" {
    Push-Location $analyzeDir
    try {
        python -m unittest discover -s tests
    } finally {
        Pop-Location
    }
}

Run-Stage "2. Python Compile Checks" {
    python -m compileall -q $analyzeDir
}

Run-Stage "3. AWS Deployment Verification" {
    & (Join-Path $scriptDir "verify_deployment.ps1") -Profile $Profile -Region $Region
}

Run-Stage "4. Live API Verification" {
    & (Join-Path $scriptDir "verify_live_api.ps1") -Profile $Profile -Region $Region
}

Write-Host "`n================ MASTER SUMMARY ================"
$results | Format-Table -AutoSize
$failedCount = @($results | Where-Object { $_.Status -ne "PASS" }).Count
if ($failedCount -gt 0) {
    Write-Host "FAILED STAGES: $failedCount"
    exit 1
}
Write-Host "ALL CHECKS PASSED."
exit 0
