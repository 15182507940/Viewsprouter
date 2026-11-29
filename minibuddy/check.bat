@echo off
chcp 65001 >nul
title Viewsprouter Quality Check
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"
set "MOCK_MODE=true"

rem Keep this file pure ASCII: cmd.exe re-reads the batch file byte by byte
rem after "chcp 65001", so UTF-8 Chinese below gets sliced mid-character.

set "PYEXE="
set "PYARG="
if exist "%~dp0..\runtime\python\python.exe" (
    set "PYEXE=%~dp0..\runtime\python\python.exe"
    goto have_py
)
where py >nul 2>nul
if not errorlevel 1 (
    set "PYEXE=py"
    set "PYARG=-3.14"
    goto have_py
)
where python >nul 2>nul
if not errorlevel 1 (
    set "PYEXE=python"
    goto have_py
)
echo [X] No usable Python found. Install Python 3.14 with PATH enabled.
exit /b 1

:have_py
"%PYEXE%" %PYARG% check.py %*
exit /b %errorlevel%
