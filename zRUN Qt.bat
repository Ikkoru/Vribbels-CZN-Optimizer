@echo off
cd /d "%~dp0"
rem The Qt shell (plan_qt_port.md). Marks a working copy, as zRUN.bat
rem does: the capture's wire catalogue runs only when this is set.
set VRIBBELS_DEV=1
python Vribbels\czn_optimizer_qt.py %*
