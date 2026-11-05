@echo off
setlocal
set PYTHONUTF8=1
if exist "%~dp0run.local.cmd" call "%~dp0run.local.cmd"
if exist "%~dp0.tools\ffmpeg\ffmpeg.exe" set "FFMPEG_BINARY=%~dp0.tools\ffmpeg\ffmpeg.exe"
if exist "%~dp0.tools\ffmpeg\ffprobe.exe" set "FFPROBE_BINARY=%~dp0.tools\ffmpeg\ffprobe.exe"
set "U2NET_HOME=%~dp0.runtime\models"
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" "%~dp0main.py" %*
) else if exist "%~dp0.runtime\python\python.exe" (
  "%~dp0.runtime\python\python.exe" "%~dp0main.py" %*
) else (
  python "%~dp0main.py" %*
)
exit /b %errorlevel%
