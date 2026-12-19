@echo off
rem TWAI step 2: starts the commander with the tactics core, map, display and Rome 2 (twai_mod\start\twai_start3.ps1).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0twai_mod\start\twai_start3.ps1" %*
rem END1: the window stays open only when the start ended with an error (exit code not 0)
if errorlevel 1 pause
