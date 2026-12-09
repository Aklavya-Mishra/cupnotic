@echo off
rem Daily lucky draw: export the Zorcha audience first, then double-click this.
cd /d "%~dp0"
python scripts\run_draw.py %*
pause
