@echo off
rem Drop your .lss file on this launcher, or double-click it to reuse the last one.
set PY=python
where py >nul 2>nul && set PY=py
%PY% "%~dp0livesplit_live.py" %*
pause
