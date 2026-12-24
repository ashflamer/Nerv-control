@echo off
REM ============================================================
REM  Nerv Brain Setup — FREE offline AI on YOUR GPU (one-time)
REM  Installs Ollama (free) + best open model for your GPU.
REM  After this, Nerv's AI is 100% offline forever. No keys.
REM ============================================================
cd /d "%~dp0"
python download_model.py --brain
pause
