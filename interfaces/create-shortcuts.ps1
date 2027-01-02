# Creates desktop shortcuts: Griga Chat, Griga Graph (admin), Griga Docs.
# ASCII-only on purpose: Windows PowerShell 5 reads .ps1 as ANSI.
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$pythonIcon = Join-Path $root '.venv\Scripts\python.exe'

function New-GrigaShortcut {
    param(
        [string]$Name,
        [string]$Script,
        [string]$Description
    )
    $path = Join-Path $desktop $Name
    $shortcut = $shell.CreateShortcut($path)
    $shortcut.TargetPath = $powershell
    $shortcut.Arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $root $Script) + '"'
    $shortcut.WorkingDirectory = $root
    $shortcut.Description = $Description
    if (Test-Path $pythonIcon) {
        $shortcut.IconLocation = $pythonIcon + ',0'
    }
    $shortcut.Save()
    Write-Host "Shortcut: $path"
}

# --- Griga Chat --------------------------------------------------------
New-GrigaShortcut -Name 'Griga Chat.lnk' `
    -Script 'interfaces\start-cli.ps1' `
    -Description 'Griga AGI - symbolic chat (realizer + Verifier)'

# --- Griga Graph (admin) -----------------------------------------------
New-GrigaShortcut -Name 'Griga Graph (admin).lnk' `
    -Script 'interfaces\start-graph.ps1' `
    -Description 'Griga AGI - general graph view (admin panel)'

# --- Griga Graph - All worlds (admin) ----------------------------------
New-GrigaShortcut -Name 'Griga Graph (all, admin).lnk' `
    -Script 'interfaces\start-graph-all.ps1' `
    -Description 'Griga AGI - all worlds graph (admin panel)'

# --- Griga Docs (Obsidian vault) --------------------------------------
$docs = Join-Path $root 'docs'
if (Test-Path $docs) {
    $encoded = [uri]::EscapeDataString($docs)
    $urlPath = Join-Path $desktop 'Griga Docs.url'
    $content = "[InternetShortcut]`r`nURL=obsidian://open?path=$encoded`r`nIconFile=$env:SystemRoot\System32\shell32.dll`r`nIconIndex=70`r`n"
    Set-Content -Path $urlPath -Value $content -Encoding ASCII
    Write-Host "Shortcut: $urlPath"
}

# --- Old names (v0.4.0 and earlier) ------------------------------------
foreach ($old in 'Griga CLI.lnk', 'Griga Graph.lnk') {
    $oldPath = Join-Path $desktop $old
    if (Test-Path $oldPath) {
        Remove-Item -LiteralPath $oldPath -Force
        Write-Host "Removed old shortcut: $oldPath"
    }
}

Write-Host 'Done.'
