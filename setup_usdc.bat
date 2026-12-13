@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
python scripts\setup_usdc.py
pause
