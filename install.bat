@echo off
rem Spark installer for Windows: double-click this file.
rem Creates a private Python environment in this folder, installs Spark's
rem requirements and puts a "Spark - Hand Gesture Control" shortcut on the desktop.
setlocal
cd /d "%~dp0"
echo.
echo  [spark] Installing Spark. This takes a few minutes the first time.
echo.

rem Find a supported 64-bit Python (3.10 - 3.13), newest first.
set "PY="
for %%V in (3.13 3.12 3.11 3.10) do (
    if not defined PY (
        py -%%V -c "import struct,sys; sys.exit(struct.calcsize('P')!=8)" >nul 2>&1 && set "PY=py -%%V"
    )
)
if not defined PY (
    python -c "import struct,sys; sys.exit(not ((3,10)<=sys.version_info[:2]<=(3,13) and struct.calcsize('P')==8))" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo  [spark] Python 3.10 - 3.13 ^(64-bit^) was not found.
    echo          Install Python 3.12 from https://www.python.org/downloads/
    echo          and tick "Add python.exe to PATH" in the installer.
    echo          Then double-click install.bat again.
    echo.
    pause
    exit /b 1
)
echo  [spark] Using %PY%

if not exist ".venv\Scripts\python.exe" (
    echo  [spark] Creating the environment...
    %PY% -m venv .venv || goto :failed
)

echo  [spark] Installing requirements...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :failed

echo  [spark] Creating the desktop shortcut...
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\create-desktop-shortcut.ps1" || goto :failed

echo.
echo  [spark] Done! Double-click "Spark - Hand Gesture Control" on your desktop.
echo          Use "Spark Settings" on your desktop to customise gestures.
echo          Spark starts LOCKED: hold an open palm to the camera for 1 second.
echo.
pause
exit /b 0

:failed
echo.
echo  [spark] Installation failed. Read the message above, fix it, and run install.bat again.
echo.
pause
exit /b 1
