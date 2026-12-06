# Creates a "Spark - Hand Gesture Control" shortcut on the Windows desktop.
# Run it once from the project folder, after creating .venv and installing
# requirements:  powershell -ExecutionPolicy Bypass -File scripts\create-desktop-shortcut.ps1
$ErrorActionPreference = 'Stop'

# The project folder is the parent of this script's folder, wherever it was cloned.
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Error "[spark] $python not found. Create the environment first: python -m venv .venv, then pip install -r requirements.txt"
}

$desktop = [Environment]::GetFolderPath('Desktop')  # also handles a OneDrive-redirected desktop
$link = Join-Path $desktop 'Spark - Hand Gesture Control.lnk'

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($link)
$shortcut.TargetPath = $python
$shortcut.Arguments = '-m spark'
# Start in the project folder so relative paths (e.g. --gestures, --audit-log) work.
$shortcut.WorkingDirectory = $project
$shortcut.Description = 'Control the mouse with one hand in front of the webcam'
# A standard Windows icon; Spark ships no icon file of its own.
$shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,43"
# 7 = start minimised: the console (Spark's messages) waits in the taskbar,
# and only the small camera preview shows on screen.
$shortcut.WindowStyle = 7
$shortcut.Save()

Write-Host "[spark] Shortcut created: $link"
