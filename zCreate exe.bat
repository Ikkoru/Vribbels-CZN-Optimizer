@echo off
REM Builds the Qt exe into Vribbels\dist. The steps and what it holds
REM are Vribbels\build_tools\build_exe.py and exe_contents.py; this only
REM runs them and keeps the window open. Arguments pass through
REM (--tk for the old UI's exe, --bundle-only, --dist DIR, --work DIR).
cd /d "%~dp0Vribbels" || (echo CANNOT FIND Vribbels NEXT TO THIS FILE & pause & exit /b 1)
python build_tools\build_exe.py %*
pause
