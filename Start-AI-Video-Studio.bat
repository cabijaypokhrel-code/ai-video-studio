@echo off
rem ===================================================================
rem  AI Video Studio - one-click start for Windows
rem  Double-click this file. First run installs everything (10-15 min),
rem  later runs start in about a minute. Keep this window open while
rem  you use the studio; close it to stop.
rem ===================================================================
setlocal
rem use UTF-8 everywhere (titles and captions can contain emoji)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
cd /d "%~dp0"
title AI Video Studio
echo.
echo   AI Video Studio is starting...
echo.

set NEED_RESTART=0

rem ---- Python ------------------------------------------------------
py -3 --version >nul 2>nul
if errorlevel 1 (
  echo   [1/4] Installing Python ^(one time^)...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  set NEED_RESTART=1
) else (
  echo   [1/4] Python found.
)

rem ---- FFmpeg (video encoder) ---------------------------------------
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo   [2/4] Installing FFmpeg ^(one time^)...
  winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
  set NEED_RESTART=1
) else (
  echo   [2/4] FFmpeg found.
)

if "%NEED_RESTART%"=="1" (
  echo.
  echo   Programs were installed. Windows needs a fresh window to see them.
  echo   Close this window and double-click Start-AI-Video-Studio.bat again.
  echo.
  pause
  exit /b
)

rem ---- Python packages ---------------------------------------------
if not exist ".venv\Scripts\python.exe" (
  echo   [3/4] Installing the studio ^(one time, several minutes^)...
  py -3 -m venv .venv
  if errorlevel 1 goto :fail
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto :fail
) else (
  echo   [3/4] Studio already installed.
)

rem ---- Voice model -------------------------------------------------
echo   [4/4] Checking the voice model...
".venv\Scripts\python.exe" setup_models.py
if errorlevel 1 goto :fail

echo.
echo   Opening http://127.0.0.1:7860 in your browser...
echo   Keep this window open while you use the studio. Close it to stop.
echo   Your videos are saved in the "outputs" folder next to this file.
echo.
start "" cmd /c "timeout /t 25 >nul & start http://127.0.0.1:7860"
".venv\Scripts\python.exe" app.py
pause
exit /b

:fail
echo.
echo   Something went wrong. Please take a screenshot of this window
echo   and send it to Claude.
echo.
pause
exit /b 1
