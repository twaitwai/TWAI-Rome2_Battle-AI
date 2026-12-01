@echo off
rem Lists the file names of all Rome 2 packs (changes nothing). Result in the game folder: twai_packindex.txt and twai_packindex_karten.txt
cd /d "%~dp0"
rem twai_paths.py is in twai_mod\code
set PYTHONPATH=%~dp0..\..\twai_mod\code;%PYTHONPATH%
rem Dev outputs go to twai_dev\data (not part of twai_mod)
set TWAI_DATA=%~dp0..\data
python twai_packindex.py
if errorlevel 1 py twai_packindex.py
echo.
echo Done. Please tell Claude.
pause
