$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) { throw 'Run setup.ps1 first.' }
New-Item -ItemType Directory -Force -Path 'artifacts' | Out-Null
$modelReady = $false
try { $modelReady = (Invoke-RestMethod 'http://127.0.0.1:8081/health' -TimeoutSec 2).status -eq 'ok' } catch {}
if ($env:MODEL_PROVIDER -eq 'local' -and -not $modelReady -and (Test-Path '.runtime\llama\llama-server.exe') -and (Test-Path 'models\qwen2.5-1.5b-instruct-q4_k_m.gguf')) {
    $deviceArgs = if ($env:LLAMA_DEVICE) { " --device $env:LLAMA_DEVICE" } else { '' }
    Start-Process -FilePath '.runtime\llama\llama-server.exe' -ArgumentList ("-m models/qwen2.5-1.5b-instruct-q4_k_m.gguf --host 127.0.0.1 --port 8081 -c 8192 -ngl 99 --parallel 1 --alias qwen2.5-1.5b-instruct" + $deviceArgs) -WindowStyle Hidden -RedirectStandardOutput 'artifacts\model.stdout.log' -RedirectStandardError 'artifacts\model.stderr.log'
}
Write-Host 'Open http://127.0.0.1:8000 (Ctrl+C stops the app). Default: GLM API; set ZHIPU_API_KEY in .env.'
& '.venv\Scripts\python.exe' -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
