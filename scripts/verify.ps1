param([switch]$SkipModelEvaluation)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory -Force -Path 'artifacts' | Out-Null
& '.venv\Scripts\python.exe' -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Unit/API suite failed' }
$env:STATE_DB = 'state/browser-test.db'
$browserApp = Start-Process -FilePath '.venv\Scripts\python.exe' -ArgumentList '-m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8002' -WindowStyle Hidden -RedirectStandardOutput 'artifacts\browser-app.stdout.log' -RedirectStandardError 'artifacts\browser-app.stderr.log' -PassThru
try {
    $testReady = $false
    for ($probe = 0; $probe -lt 30; $probe++) {
        try { Invoke-RestMethod 'http://127.0.0.1:8002/health' -TimeoutSec 2 | Out-Null; $testReady = $true; break } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $testReady) { throw 'Browser test server did not start' }
    & '.venv\Scripts\python.exe' 'scripts/browser_check.py'
    if ($LASTEXITCODE -ne 0) { throw 'Browser regression failed' }
} finally {
    if (-not $browserApp.HasExited) { Stop-Process -Id $browserApp.Id }
    Remove-Item Env:STATE_DB -ErrorAction SilentlyContinue
}
docker compose --profile ai up --build -d
if ($LASTEXITCODE -ne 0) { throw 'Docker build/start failed' }
$appReady = $false
for ($probe = 0; $probe -lt 60; $probe++) {
    try { Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2 | Out-Null; $appReady = $true; break } catch { Start-Sleep -Seconds 1 }
}
if (-not $appReady) { throw 'Docker app did not become ready' }
& '.venv\Scripts\python.exe' 'scripts/docker_probe.py'
if ($LASTEXITCODE -ne 0) { throw 'Docker HTTP verification failed' }
if (-not $SkipModelEvaluation) {
    & '.venv\Scripts\python.exe' -m evaluation.run
    if ($LASTEXITCODE -ne 0) { throw 'Evaluation failed' }
}
Write-Host 'Verification finished. See artifacts/ and http://127.0.0.1:8000'
