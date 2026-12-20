<#
.SYNOPSIS
    Runs concise end-to-end verification tests against the live AnalyzeActivity
    Lambda Function URL and checks DynamoDB immutability during simulateStale.
#>
param(
    [string]$FunctionUrl = "https://w444z7mxvdorokzszayyeadxom0cmbwf.lambda-url.ap-south-1.on.aws/",
    [string]$AllowedOrigin = "http://localhost:5173",
    [string]$DisallowedOrigin = "https://unapproved.example.com",
    [string]$Profile = "winterwise-karthi",
    [string]$Region = "ap-south-1",
    [string]$TableName = "WinterWiseData"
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

function Invoke-ApiPost([string]$JsonBody, [string]$Origin = $AllowedOrigin) {
    try {
        $resp = Invoke-WebRequest -Uri $FunctionUrl -Method Post -ContentType "application/json" -Headers @{ "Origin" = $Origin } -Body $JsonBody -UseBasicParsing -TimeoutSec 30
        return @{
            StatusCode = [int]$resp.StatusCode
            Acao = [string]$resp.Headers["Access-Control-Allow-Origin"]
            Body = ($resp.Content | ConvertFrom-Json)
        }
    } catch {
        $httpResp = $_.Exception.Response
        if ($httpResp) {
            $errText = ""
            if ($_.ErrorDetails -and $_.ErrorDetails.Message) {
                $errText = [string]$_.ErrorDetails.Message
            } else {
                $stream = $httpResp.GetResponseStream()
                if ($stream) {
                    if ($stream.CanSeek) { $stream.Position = 0 }
                    $reader = New-Object System.IO.StreamReader($stream)
                    $errText = $reader.ReadToEnd()
                    $reader.Close()
                }
            }
            $parsed = $null
            try { $parsed = $errText | ConvertFrom-Json } catch {}
            return @{
                StatusCode = [int]$httpResp.StatusCode
                Acao = [string]$httpResp.Headers["Access-Control-Allow-Origin"]
                Body = $parsed
            }
        }
        throw
    }
}

function Get-LatestDdbTimestamp([string]$AwsExe, [string]$GroundId) {
    $keyCond = "groundId = :g"
    $tmpVals = [System.IO.Path]::GetTempFileName()
    $tmpNames = [System.IO.Path]::GetTempFileName()
    try {
        $jsonVals = @{ ":g" = @{ S = $GroundId } } | ConvertTo-Json -Compress -Depth 4
        $jsonNames = @{ "#ts" = "timestamp" } | ConvertTo-Json -Compress -Depth 2
        [System.IO.File]::WriteAllText($tmpVals, $jsonVals, [System.Text.Encoding]::ASCII)
        [System.IO.File]::WriteAllText($tmpNames, $jsonNames, [System.Text.Encoding]::ASCII)
        $out = & $AwsExe dynamodb query `
            --table-name $TableName `
            --key-condition-expression $keyCond `
            --expression-attribute-values ("file://" + ($tmpVals -replace '\\', '/')) `
            --no-scan-index-forward `
            --limit 1 `
            --projection-expression "#ts, airQualityValidTime" `
            --expression-attribute-names ("file://" + ($tmpNames -replace '\\', '/')) `
            --profile $Profile `
            --region $Region `
            --output json
        if ($LASTEXITCODE -ne 0) { throw "DynamoDB query failed." }
        $parsed = $out | ConvertFrom-Json
        if ($parsed.Items.Count -eq 0) { return $null }
        return @{
            timestamp = $parsed.Items[0].timestamp.S
            airQualityValidTime = $parsed.Items[0].airQualityValidTime.S
        }
    } finally {
        if (Test-Path $tmpVals) { Remove-Item $tmpVals -Force }
        if (Test-Path $tmpNames) { Remove-Item $tmpNames -Force }
    }
}

$awsExe = Resolve-AwsCli
$rows = New-Object System.Collections.Generic.List[object]
$failures = 0

function Add-Result([string]$Test, [int]$Http, [string]$ProfileUsed, [string]$Decision, [string]$Conf, [string]$Ai, [string]$Fallback, [bool]$Pass, [string]$Note = "") {
    if (-not $Pass) { $script:failures++ }
    $script:rows.Add([PSCustomObject]@{
        Test = $Test
        HTTP = $Http
        Profile = $ProfileUsed
        Decision = $Decision
        Conf = $Conf
        AI = $Ai
        Fallback = $Fallback
        Result = if ($Pass) { "PASS" } else { "FAIL" }
        Note = $Note
    })
}

# 1. All six frontend activity IDs on GROUND_EAST
$activities = @("walking", "cycling", "travelling", "outdoor_sports", "college_commute", "outdoor_events")
foreach ($act in $activities) {
    $payload = @{ groundId = "GROUND_EAST"; activity = $act; simulateStale = $false } | ConvertTo-Json -Compress
    $r = Invoke-ApiPost -JsonBody $payload
    $b = $r.Body
    $defWarn = $false
    if ($b -and $b.warnings) {
        $defWarn = @($b.warnings | Where-Object { $_ -match "default weight profile" }).Count -gt 0
    }
    $ok = ($r.StatusCode -eq 200) -and ($b.activity -eq $act) -and ($b.scores.winterRisk.profileUsed -eq $act) -and (-not $defWarn) -and ($r.Acao -eq $AllowedOrigin)
    Add-Result "act:$act" $r.StatusCode ([string]$b.scores.winterRisk.profileUsed) ([string]$b.decision.status) ([string]$b.scores.confidence.value) "$($b.ai.provider)/$($b.ai.status)" ([string]$b.ai.fallbackUsed) $ok
}

# 2. Other grounds
foreach ($gid in @("GROUND_WEST", "GROUND_CITY", "GROUND_STALE")) {
    $payload = @{ groundId = $gid; activity = "walking"; simulateStale = $false } | ConvertTo-Json -Compress
    $r = Invoke-ApiPost -JsonBody $payload
    $b = $r.Body
    $ok = ($r.StatusCode -eq 200) -and ($b.location.groundId -eq $gid)
    if ($gid -eq "GROUND_STALE") {
        $ok = $ok -and ($b.location.isSimulatedGround -eq $true) -and ($b.decision.status -ne "GO")
    }
    Add-Result "ground:$gid" $r.StatusCode ([string]$b.scores.winterRisk.profileUsed) ([string]$b.decision.status) ([string]$b.scores.confidence.value) "$($b.ai.provider)/$($b.ai.status)" ([string]$b.ai.fallbackUsed) $ok
}

# 3. Real chatbot request with userQuestion (Gemini verification)
$chatPayload = @{
    groundId = "GROUND_EAST"
    activity = "outdoor_sports"
    simulateStale = $false
    userQuestion = "Is the air quality suitable for a short outdoor run right now?"
} | ConvertTo-Json -Compress
$chat = Invoke-ApiPost -JsonBody $chatPayload
$cb = $chat.Body
$chatOk = ($chat.StatusCode -eq 200) -and ($cb.ai.answer.Length -gt 0) -and ($cb.ai.canOverrideDecision -eq $false) -and ($cb.ai.status -eq "ok")
Add-Result "chatbot:gemini" $chat.StatusCode ([string]$cb.scores.winterRisk.profileUsed) ([string]$cb.decision.status) ([string]$cb.scores.confidence.value) "$($cb.ai.provider)/$($cb.ai.status)" ([string]$cb.ai.fallbackUsed) $chatOk ("answerLen=$($cb.ai.answer.Length)")

# 4. simulateStale non-mutation verification via DynamoDB read-only before/after
$ddbBefore = Get-LatestDdbTimestamp -AwsExe $awsExe -GroundId "GROUND_EAST"
$stalePayload = @{ groundId = "GROUND_EAST"; activity = "walking"; simulateStale = $true } | ConvertTo-Json -Compress
$stale = Invoke-ApiPost -JsonBody $stalePayload
$ddbAfter = Get-LatestDdbTimestamp -AwsExe $awsExe -GroundId "GROUND_EAST"
$sb = $stale.Body
$ddbUnchanged = ($ddbBefore.timestamp -eq $ddbAfter.timestamp) -and ($ddbBefore.airQualityValidTime -eq $ddbAfter.airQualityValidTime)
$effShifted = ($sb.airQuality.timestamps.original.validTime -ne $sb.airQuality.timestamps.effective.validTime) -and ($sb.simulation.agedDomains -contains "air_quality")
$staleOk = ($stale.StatusCode -eq 200) -and $ddbUnchanged -and $effShifted -and ($sb.simulation.simulateStale -eq $true)
Add-Result "simulateStale" $stale.StatusCode ([string]$sb.scores.winterRisk.profileUsed) ([string]$sb.decision.status) ([string]$sb.scores.confidence.value) "$($sb.ai.provider)/$($sb.ai.status)" ([string]$sb.ai.fallbackUsed) $staleOk ("ddbUnchanged=$ddbUnchanged effShifted=$effShifted")

# 5. Negative validation tests
$missAct = Invoke-ApiPost -JsonBody '{"groundId":"GROUND_EAST"}'
Add-Result "neg:missing_activity" $missAct.StatusCode "-" "-" "-" "-" "-" (($missAct.StatusCode -eq 400) -and ($missAct.Body.error.code -eq "INVALID_REQUEST"))

$badGround = Invoke-ApiPost -JsonBody '{"groundId":"GROUND_UNKNOWN","activity":"walking"}'
Add-Result "neg:unsupported_ground" $badGround.StatusCode "-" "-" "-" "-" "-" (($badGround.StatusCode -eq 400) -and ($badGround.Body.error.code -eq "INVALID_REQUEST"))

# 6. GET -> 405
try {
    $getResp = Invoke-WebRequest -Uri $FunctionUrl -Method Get -UseBasicParsing -TimeoutSec 15
    $getCode = [int]$getResp.StatusCode
} catch {
    $getCode = [int]$_.Exception.Response.StatusCode
}
Add-Result "http:GET_405" $getCode "-" "-" "-" "-" "-" ($getCode -eq 405)

# 7. CORS preflight (allowed & disallowed origin)
$optAllowed = Invoke-WebRequest -Uri $FunctionUrl -Method Options -Headers @{
    "Origin" = $AllowedOrigin
    "Access-Control-Request-Method" = "POST"
    "Access-Control-Request-Headers" = "content-type"
} -UseBasicParsing -TimeoutSec 15
$optAcao = [string]$optAllowed.Headers["Access-Control-Allow-Origin"]
Add-Result "cors:allowed_origin" ([int]$optAllowed.StatusCode) "-" "-" "-" "-" "-" (($optAllowed.StatusCode -eq 200) -and ($optAcao -eq $AllowedOrigin)) ("ACAO=$optAcao")

$optDisallowed = Invoke-WebRequest -Uri $FunctionUrl -Method Options -Headers @{
    "Origin" = $DisallowedOrigin
    "Access-Control-Request-Method" = "POST"
    "Access-Control-Request-Headers" = "content-type"
} -UseBasicParsing -TimeoutSec 15
$optBadAcao = [string]$optDisallowed.Headers["Access-Control-Allow-Origin"]
Add-Result "cors:disallowed_origin" ([int]$optDisallowed.StatusCode) "-" "-" "-" "-" "-" (($optDisallowed.StatusCode -eq 200) -and ([string]::IsNullOrEmpty($optBadAcao))) ("ACAO='$optBadAcao'")

$rows | Format-Table -AutoSize
Write-Host "=== Live API Failures: $failures ==="
if ($failures -gt 0) { exit 1 }
exit 0
