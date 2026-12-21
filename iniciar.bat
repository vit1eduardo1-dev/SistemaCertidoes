@echo off
cd /d "%~dp0"
py -3.14 main_pyside.py
if errorlevel 1 pause
