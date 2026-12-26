@echo off
cd /d "%~dp0"
set /a PORT=8500+%RANDOM% %% 500
set PY=python
where python >nul 2>nul || set PY=py
echo Folder: %cd%
echo Address: http://127.0.0.1:%PORT%
start "" /min cmd /c "timeout /t 3 >nul & start http://127.0.0.1:%PORT%"
%PY% app.py
pause
