@echo off
REM ============================================================
REM  Nerv installer — run as ADMINISTRATOR for full access
REM ============================================================
cd /d "%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Requesting administrator rights for full system access...
  powershell -Command "Start-Process '%~f0' -Verb RunAs"
  exit /b
)
echo ============================================================
echo   NERV — Installing (full access, no API keys, offline)
echo ============================================================
echo [1/4] Installing Python packages...
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r requirements.txt || (echo Package install failed. Install Python 3.10+ from python.org and retry. & pause & exit /b 1)
echo [2/4] Downloading offline speech model (~40 MB, one-time)...
python download_model.py
echo [3/4] Creating Desktop shortcut (runs as Administrator)...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Nerv.lnk'); $s.TargetPath='%~dp0run.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='shell32.dll,172'; $s.Save()"
echo [4/4] Optional — FREE offline AI brain on your GPU (for 'do <any task>' computer use)...
set /p BRAIN="Install the free offline AI model now? (Y/N, recommended): "
if /i "%BRAIN%"=="Y" python download_model.py --brain
echo.
echo ============================================================
echo   DONE! Double-click the "Nerv" shortcut on your Desktop.
echo   Say:  "Hey Nerv, open Notepad"   or   "Hey Nerv, help"
echo ============================================================
pause
