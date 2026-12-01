@echo off
rem Pulls the map data of the city maps out of the Rome 2 packs into twai_karten (changes nothing in the packs).
cd /d "%~dp0"
rem twai_paths.py is in twai_mod\code
set PYTHONPATH=%~dp0..\..\twai_mod\code;%PYTHONPATH%
python twai_mapdump.py
if errorlevel 1 py twai_mapdump.py
echo.
echo Done. Please tell Claude.
pause
