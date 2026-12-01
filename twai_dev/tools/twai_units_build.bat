@echo off
rem Z18d: builds TWAI unit and ship data for the mods in used_mods.txt (start the game once with these mods first).
rem Usage: twai_units_build.bat NAME   (dei_naval, dei or vanilla). Run twai_packdump.bat first if a mod is new.
cd /d "%~dp0"
set GAME=%~dp0..\..\..
if "%~1"=="" (echo Usage: twai_units_build.bat NAME & pause & exit /b 1)
rem AB1: the tool lives in twai_mod\code (also used by twai_autobuild.py at battle start)
python "%~dp0..\..\twai_mod\code\twai_units_build.py" --dump "%~dp0..\data\twai_packdump" --schema "%~dp0..\data\schema_rom2.ron" --set %1 --used-mods "%GAME%\used_mods.txt" --ammo "%~dp0..\..\twai_mod\code\twai_ammo.json" --out "%~dp0..\..\twai_mod\data"
pause
