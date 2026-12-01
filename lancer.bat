@echo off
if "%~1"=="" (
  echo Glisse ton fichier .lss sur lancer.bat
  pause
  exit /b
)
set PY=python
where py >nul 2>nul && set PY=py
%PY% "%~dp0livesplit_live.py" "%~1"
pause
