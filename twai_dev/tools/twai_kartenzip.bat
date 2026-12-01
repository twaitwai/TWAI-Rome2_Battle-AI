@echo off
rem Packs twai_karten into twai_karten.zip in the game folder so that Claude can fetch the city maps.
cd /d "%~dp0"
rem twai_paths.py is in twai_mod\code
set PYTHONPATH=%~dp0..\..\twai_mod\code;%PYTHONPATH%
python twai_kartenzip.py
if errorlevel 1 py twai_kartenzip.py
echo.
echo Done. Please tell Claude.
pause
