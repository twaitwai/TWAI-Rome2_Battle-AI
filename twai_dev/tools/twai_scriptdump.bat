@echo off
rem Copies the game's battle scripts and the siege tech files out of the Rome 2 packs into twai_dev\data\twai_scripts.zip (changes nothing in the packs).
cd /d "%~dp0"
rem twai_paths.py is in twai_mod\code
set PYTHONPATH=%~dp0..\..\twai_mod\code;%PYTHONPATH%
rem Dev outputs go to twai_dev\data (not part of twai_mod)
set TWAI_DATA=%~dp0..\data
python twai_scriptdump.py
if errorlevel 1 py twai_scriptdump.py
echo.
echo Done. Please tell Claude.
pause
