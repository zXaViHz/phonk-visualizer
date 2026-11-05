@echo off
setlocal
set PYTHONUTF8=1
set PYTHONNOUSERSITE=1
cd /d "%~dp0"
if not exist "%~dp0.runtime\python\python.exe" (
  echo Hay giai nen day du ban portable truoc khi nen ZIP.
  pause
  exit /b 1
)
"%~dp0.runtime\python\python.exe" -B "%~dp0zip_portable.py" %*
pause
