@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
set /p MEMO=Nhap ma don (SP...): 
python scripts\pay.py %MEMO%
pause
