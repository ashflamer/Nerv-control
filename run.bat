@echo off
REM Nerv launcher — auto-elevates to Administrator (full Windows access)
net session >nul 2>&1 || (echo Elevating to Administrator... & powershell -Command "Start-Process '%~f0' -Verb RunAs" & exit)
cd /d %~dp0
python main.py
pause
