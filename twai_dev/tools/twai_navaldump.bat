@echo off
cd /d "%~dp0"
rem twai_paths.py is in twai_mod\code
set PYTHONPATH=%~dp0..\..\twai_mod\code;%PYTHONPATH%
rem Dev outputs go to twai_dev\data (not part of twai_mod)
set TWAI_DATA=%~dp0..\data
python twai_navaldump.py %*
pause
