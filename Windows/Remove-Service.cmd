@echo off
cd /d "%~dp0"
runtime\python.exe -B setup.py --remove
pause
