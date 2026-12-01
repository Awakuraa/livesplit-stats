@echo off
rem Glisse ton fichier .lss sur ce lanceur, ou double-clique pour reprendre le dernier utilise.
set PY=python
where py >nul 2>nul && set PY=py
%PY% "%~dp0livesplit_live.py" %*
pause
