param(
    [int]$BackendPort = 8001,
    [int]$FrontendPort = 5173,
    [string]$Python = 'C:\Program Files\PostgreSQL\17\pgAdmin 4\python\python.exe'
)
$ErrorActionPreference = 'Stop'
$projectPath = $PSScriptRoot
$backendPath = Join-Path $projectPath 'backend'
$logPath = Join-Path $projectPath '.local'
New-Item -ItemType Directory -Path $logPath -Force | Out-Null
if (!(Test-Path -LiteralPath $Python)) {
    throw 'Python not found. Pass -Python with the path to Python 3.13 and install backend requirements.'
}
$nodePath = (Get-Command node.exe -ErrorAction Stop).Source
$pythonEntry = Join-Path $projectPath 'tools/python_entry.py'
$frontendEntry = Join-Path $projectPath 'tools/serve-local.mjs'
$env:PYTHONIOENCODING = 'utf-8'
$env:UPLOAD_DIR = Join-Path $backendPath 'uploads'
$env:API_PROXY_TARGET = "http://127.0.0.1:$BackendPort"
$env:FRONTEND_PORT = [string]$FrontendPort

function Test-Http($address) {
    try { return (Invoke-WebRequest -Uri $address -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 }
    catch { return $false }
}
function Wait-Http($address) {
    for ($attempt = 0; $attempt -lt 25; $attempt++) {
        if (Test-Http $address) { return }
        Start-Sleep -Milliseconds 500
    }
    throw "Service did not become ready: $address. See logs in $logPath"
}
$state = [ordered]@{ backend_url = "http://127.0.0.1:$BackendPort"; frontend_url = "http://127.0.0.1:$FrontendPort" }
if (!(Test-Http ($state.backend_url + '/api/health'))) {
    $backend = Start-Process -FilePath $Python -ArgumentList ('"' + $pythonEntry + '" -m uvicorn app.main:app --host 127.0.0.1 --port ' + $BackendPort) -WorkingDirectory $backendPath -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logPath 'backend.out.log') -RedirectStandardError (Join-Path $logPath 'backend.err.log')
    $state.backend_pid = $backend.Id
}
Wait-Http ($state.backend_url + '/api/health')
if (!(Test-Http $state.frontend_url)) {
    $frontend = Start-Process -FilePath $nodePath -ArgumentList ('"' + $frontendEntry + '"') -WorkingDirectory $projectPath -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logPath 'frontend.out.log') -RedirectStandardError (Join-Path $logPath 'frontend.err.log')
    $state.frontend_pid = $frontend.Id
}
Wait-Http $state.frontend_url
Wait-Http ($state.frontend_url + '/api/health')
$state | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logPath 'processes.json') -Encoding UTF8
Write-Output ("Website: " + $state.frontend_url)
Write-Output ("API docs: " + $state.backend_url + '/docs')
Write-Output 'Database connection is read from backend/.env (local PostgreSQL 17, tenders).'
