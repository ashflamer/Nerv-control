@echo off
REM Nerv installer — run as Administrator for full system access
net session >nul 2>&1 || (echo Requesting Administrator... & powershell -Command "Start-Process '%~f0' -Verb RunAs" & exit)
echo [1/4] Installing Python packages...
pip install -r requirements.txt
echo [2/4] Downloading offline speech model (one-time, ~40 MB)...
python download_model.py
echo [3/4] Creating desktop shortcut (Run as Administrator)...
powershell -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Nerv.lnk'); $s.TargetPath='%~dp0run.bat'; $s.WorkingDirectory='%~dp0'; $s.Save()"
echo [4/4] Done! Double-click the Nerv shortcut on your Desktop.
pause
