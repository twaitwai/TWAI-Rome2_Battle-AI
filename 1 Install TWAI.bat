@echo off
rem TWAI step 1: installs and checks everything TWAI needs (twai_mod\start\twai_install.py).
rem Python packages, pack, map data, Claude Code (optional, asks first), logo icons. Shows a list at the end.
rem INST1/INST2: Python 3.10+ from the PATH ("python"), else "py -3", else the per-user folder. None: asks (j/y) and installs with winget, else a clear hint.
cd /d "%~dp0twai_mod\start"
set "TWAIPY="
call :findpy
if defined TWAIPY goto run
echo.
set "ANS="
set /p "ANS=Python fehlt. Jetzt installieren? (j/n) / Python is missing. Install now? (y/n) "
if /i "%ANS%"=="j" goto doinstall
if /i "%ANS%"=="y" goto doinstall
goto nopython
:doinstall
where winget >nul 2>&1 || goto nopython
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
rem INST2: the new python is not on the PATH of this console yet: findpy also checks the per-user folder and "py -3".
call :findpy
if not defined TWAIPY goto nopython
:run
%TWAIPY% twai_install.py %*
goto end
:findpy
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 3)" >nul 2>&1 && set "TWAIPY=python"
if defined TWAIPY exit /b 0
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 3)" >nul 2>&1 && set "TWAIPY=py -3"
if defined TWAIPY exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set TWAIPY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
exit /b 0
:nopython
echo.
echo DE: Python 3.10 oder neuer fehlt.
echo     1. https://www.python.org/downloads/ oeffnen und Python 3 herunterladen.
echo     2. Beim Installieren unten den Haken bei "Add python.exe to PATH" setzen.
echo     3. Danach diese Datei noch einmal doppelklicken.
echo     Oder in PowerShell: winget install -e --id Python.Python.3.12
echo EN: Python 3.10 or newer is missing.
echo     1. Open https://www.python.org/downloads/ and download Python 3.
echo     2. During setup, tick "Add python.exe to PATH" at the bottom.
echo     3. Then double click this file again.
echo     Or in PowerShell: winget install -e --id Python.Python.3.12
:end
echo.
pause
