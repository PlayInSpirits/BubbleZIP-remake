@echo off
cd /d "%~dp0"
start "" "%ProgramFiles%\BubbleZip\runtime\pythonw.exe" -B "%ProgramFiles%\BubbleZip\gui.py"
