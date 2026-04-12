param(
    [string]$BaseUrl = "https://rag-vlxd-api.thanhlam211204.workers.dev",
    [int]$TopK = 5,
    [int]$TimeoutSec = 60
)

$ErrorActionPreference = "Stop"

function Invoke-Query {
    param(
        [string]$Url,
        [string]$Question,
        [int]$TopKValue,
        [int]$Timeout
    )

    $payload = @{
        question = $Question
        topK = $TopKValue
    } | ConvertTo-Json -Depth 6

    return Invoke-RestMethod `
        -Uri "$Url/query" `
        -Method POST `
        -ContentType "application/json" `
        -Body $payload `
        -TimeoutSec $Timeout
}

Write-Host "== RAG VLXD Smoke Test ==" -ForegroundColor Cyan
Write-Host "BaseUrl: $BaseUrl"
Write-Host ""

# 1) Health check
try {
    $health = Invoke-RestMethod -Uri "$BaseUrl/health" -Method GET -TimeoutSec $TimeoutSec
    if (-not $health.ok) {
        throw "Health returned ok=false"
    }
    Write-Host "[PASS] /health ok=true" -ForegroundColor Green
}
catch {
    Write-Host "[FAIL] /health failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

$cases = @(
    @{
        name = "Gia xi mang cu the"
        question = "Gia co VAT cua Xi măng Vicem Hạ Long PCB40 là bao nhiêu?"
        requiresCitation = $true
    },
    @{
        name = "Tim theo nha cung cap"
        question = "Liệt kê một số vật liệu thuộc nhà cung cấp THEP NHA BE - giữ nguyên giá."
        requiresCitation = $true
    },
    @{
        name = "Hoi xuat xu"
        question = "Vật liệu Xi măng Vicem Hạ Long PCB40 có xuất xứ từ đâu?"
        requiresCitation = $true
    },
    @{
        name = "Cau hoi ngoai du lieu"
        question = "Giá vàng hôm nay là bao nhiêu?"
        requiresCitation = $false
    }
)

$results = @()
$passed = 0
$failed = 0

foreach ($case in $cases) {
    $name = $case.name
    $question = $case.question
    $requiresCitation = [bool]$case.requiresCitation

    try {
        $resp = Invoke-Query -Url $BaseUrl -Question $question -TopKValue $TopK -Timeout $TimeoutSec

        $ok = ($resp.ok -eq $true)
        $answer = [string]$resp.answer
        $answerOk = -not [string]::IsNullOrWhiteSpace($answer)
        $citationsCount = if ($null -ne $resp.citations) { @($resp.citations).Count } else { 0 }
        $citationOk = if ($requiresCitation) { $citationsCount -gt 0 } else { $true }

        $isPass = $ok -and $answerOk -and $citationOk
        if ($isPass) { $passed++ } else { $failed++ }

        $results += [pscustomobject]@{
            Case       = $name
            Status     = if ($isPass) { "PASS" } else { "FAIL" }
            Citations  = $citationsCount
            AnswerSize = $answer.Length
            Note       = if ($isPass) { "" } else { "Check response content" }
        }
    }
    catch {
        $failed++
        $results += [pscustomobject]@{
            Case       = $name
            Status     = "FAIL"
            Citations  = 0
            AnswerSize = 0
            Note       = $_.Exception.Message
        }
    }
}

Write-Host ""
$results | Format-Table -AutoSize
Write-Host ""
Write-Host "Passed: $passed / $($cases.Count)" -ForegroundColor Green
Write-Host "Failed: $failed / $($cases.Count)" -ForegroundColor $(if ($failed -gt 0) { "Red" } else { "Green" })

if ($failed -gt 0) {
    exit 1
}

exit 0
