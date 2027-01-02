# Griga graph launcher: opens the D3 visualizer next to the CLI window.
# ASCII-only: Windows PowerShell 5 reads this file as ANSI.
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    $python = 'python'
}

if (-not (Test-Path (Join-Path $root '.env'))) {
    Write-Host 'No .env found. Copy .env.example to .env and set PostgreSQL DSN.' -ForegroundColor Yellow
}

$env:PYTHONIOENCODING = 'utf-8'
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
    # Older console hosts may not allow changing the encoding.
}
try {
    $Host.UI.RawUI.WindowTitle = 'Griga Graph (admin) - close this window to stop'
} catch {
    # Some hosts have no writable title.
}

$url = 'http://127.0.0.1:8765/'
$adminUrl = "$url" + '?admin=true&owner_id=global'
$health = "$url" + 'api/health'

# The graph window is often opened again: reuse a running server instead of
# failing on "address already in use".
try {
    $response = Invoke-WebRequest -UseBasicParsing -Uri $health -TimeoutSec 2
    if ($response.StatusCode -eq 200) {
        Write-Host "Graph is already running: $adminUrl"
        Start-Process $adminUrl
        Start-Sleep -Seconds 1
        exit 0
    }
} catch {
    # Not running yet: start it below.
}

$code = 0
try {
    & $python -m griga visualize --admin @args
    $code = $LASTEXITCODE
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    $code = 1
}

if ($code -ne 0) {
    Write-Host 'Graph did not start. Check .env, PostgreSQL and that port 8765 is free.' -ForegroundColor Yellow
    Read-Host 'Press Enter to close'
}
exit $code
