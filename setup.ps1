param([switch]$WithModel)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) { python -m venv .venv }
& '.venv\Scripts\python.exe' -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
if ($WithModel) {
    New-Item -ItemType Directory -Force -Path '.runtime','models' | Out-Null
    if (-not (Test-Path '.runtime\llama\llama-server.exe')) {
        Invoke-WebRequest 'https://github.com/ggml-org/llama.cpp/releases/download/b12935/llama-b12935-bin-win-vulkan-x64.zip' -OutFile '.runtime\llama.zip'
        Expand-Archive -LiteralPath '.runtime\llama.zip' -DestinationPath '.runtime\llama' -Force
    }
    $modelPath = 'models\qwen2.5-1.5b-instruct-q4_k_m.gguf'
    if (-not (Test-Path $modelPath)) {
        Invoke-WebRequest 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf' -OutFile $modelPath
    }
    $modelHash = (Get-FileHash -LiteralPath $modelPath -Algorithm SHA256).Hash
    if ($modelHash -ne '6A1A2EB6D15622BF3C96857206351BA97E1AF16C30D7A74EE38970E434E9407E') { throw 'Model checksum mismatch; do not start inference.' }
}
Write-Host 'Setup complete. Add ZHIPU_API_KEY to .env, then run .\start.ps1 or docker compose up --build -d app. Qwen requires explicit MODEL_PROVIDER=local.'
