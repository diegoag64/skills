@echo off
setlocal
set "PYTHONPATH="
"%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" -I -B "%USERPROFILE%\.codex\skills\exact-windows\scripts\exact_win.py" %*
exit /b %errorlevel%
