@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
python scripts\deploy_contract.py sales_log.wasm
pause
