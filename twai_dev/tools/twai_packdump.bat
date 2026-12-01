@echo off
rem Pulls database tables and texts out of the Rome 2 packs into the folder twai_packdump (for the general).
cd /d "%~dp0"
rem twai_paths.py is in twai_mod\code
set PYTHONPATH=%~dp0..\..\twai_mod\code;%PYTHONPATH%
rem Dev outputs go to twai_dev\data (not part of twai_mod)
set TWAI_DATA=%~dp0..\data
rem AB1: the tool lives in twai_mod\code (also used by twai_autobuild.py at battle start)
python "%~dp0..\..\twai_mod\code\twai_packdump.py"
if errorlevel 1 py "%~dp0..\..\twai_mod\code\twai_packdump.py"
echo.
echo Done. Please tell Claude.
pause
