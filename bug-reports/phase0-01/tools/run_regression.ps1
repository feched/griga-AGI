# Тонкая обёртка для воспроизведения прогонов блока Phase 0 — 0.1 (Ш4/В4).
# Запуск из корня репозитория: powershell -File bug-reports\phase0-01\tools\run_regression.ps1
# Не является прод-кодом; в 0.9 не нужна (хвоста не оставляет).
$ErrorActionPreference = "Continue"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"

Write-Host "== 1/3 pytest: регрессия 25 реплик =="
& $py -m pytest tests\test_m45_dialog_regression.py -q
Write-Host "pytest_exit=$LASTEXITCODE"

Write-Host "== 2/3 scripts.run_eval (через -m: иначе griga не в sys.path) =="
& $py -m scripts.run_eval
Write-Host "run_eval_exit=$LASTEXITCODE"

Write-Host "== 3/3 scripts.run_multi_turn (через -m) =="
& $py -m scripts.run_multi_turn
Write-Host "run_multi_turn_exit=$LASTEXITCODE"
