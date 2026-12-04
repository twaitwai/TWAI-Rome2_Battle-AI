@echo off
rem TWAI step 3: removes TWAI again (twai_mod\start\twai_uninstall.py).
rem Shows a list (pack and picture in the game, twai_ files, the desktop icon, this folder) and asks (j/y) first.
rem UNINST1: everything goes to the recycle bin. The console leaves this folder first (cd to %TEMP%). Python, pause and
rem the end of the batch stand on one line, so cmd has read it before the folder and this file are gone. The bare
rem (goto) ends the batch without reading this file again ("exit /b" would look for the deleted file and print an error).
setlocal
set "TWAIROOT=%~dp0"
cd /d "%TEMP%"
set "TWAIPY="
call :findpy
if not defined TWAIPY goto nopython
%TWAIPY% "%TWAIROOT%twai_mod\start\twai_uninstall.py" %* & pause & (goto) 2>nul
:findpy
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 3)" >nul 2>&1 && set "TWAIPY=python"
if defined TWAIPY exit /b 0
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 3)" >nul 2>&1 && set "TWAIPY=py -3"
if defined TWAIPY exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set TWAIPY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
exit /b 0
:nopython
echo.
echo DE: Python 3.10 oder neuer fehlt. So entfernst du TWAI von Hand:
echo     1. Im Mod-Manager TWAI_Claude_Rome2 abhaken.
echo     2. Im Ordner data des Spiels TWAI_Claude_Rome2.pack und TWAI_Claude_Rome2.png loeschen.
echo     3. Im Spielordner die Dateien loeschen, die mit twai_ beginnen (nur diese).
echo     4. Diesen Ordner und das Desktop-Symbol TWAI loeschen.
echo     Mehr: ANLEITUNG.md, Abschnitt "TWAI entfernen".
echo EN: Python 3.10 or newer is missing. This is how you remove TWAI by hand:
echo     1. Untick TWAI_Claude_Rome2 in the mod manager.
echo     2. Delete TWAI_Claude_Rome2.pack and TWAI_Claude_Rome2.png in the game's data folder.
echo     3. Delete the files in the game folder whose names start with twai_ (only these).
echo     4. Delete this folder and the TWAI desktop icon.
echo     More: GUIDE.md, section "Removing TWAI".
echo.
pause
