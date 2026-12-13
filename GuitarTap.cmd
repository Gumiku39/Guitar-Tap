@echo off
cd /d "%~dp0"
if exist "runtime\python.exe" (
  "runtime\python.exe" "%~dp0guitartap.py"
) else (
  py -3 "%~dp0guitartap.py"
)
if errorlevel 1 pause
