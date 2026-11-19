@echo off
chcp 65001 >nul
title Viewsprouter Agent
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUNBUFFERED=1"

rem ---------------------------------------------------------------------------
rem This script does two things: find Python, then hand everything to boot.py.
rem
rem Why it got short: it used to carry the whole startup chain (probe py, probe
rem deps, spawn backend, wait for port, then sleep 3 seconds). Every step cost a
rem fresh interpreter (0.29s minimum), so a double-click took ~6 seconds before
rem the page appeared. Now: find interpreter with "where" (0.02s) -> boot.py
rem handles liveness check / spawn / wait in a single process.
rem
rem NOTE: keep this file pure ASCII. cmd.exe re-reads the batch file byte by
rem byte and re-interprets the offset after "chcp 65001", so UTF-8 Chinese text
rem below this line gets sliced mid-character and one line executes as garbage.
rem ---------------------------------------------------------------------------

set "PYEXE="
set "PYARG="

if exist "%~dp0..\runtime\python\python.exe" (
    set "PYEXE=%~dp0..\runtime\python\python.exe"
    goto have_py
)
rem Use "where" instead of running "py -c import sys": the latter starts a real
rem interpreter and costs 0.45s just to answer yes/no.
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
goto no_py

:have_py
if /i "%~1"=="check" goto do_check
if /i "%~1"=="debug" goto run_foreground

rem First run only: sample data and the C++ engine (existence checks, few ms)
if not exist "..\samples\demo_cocoon.csv" (
    echo [!] sample data missing, generating...
    "%PYEXE%" %PYARG% ..\samples\gen_samples.py
    if errorlevel 1 goto sample_fail
)
if not exist "..\cpp-engine\engine.exe" (
    echo [!] C++ engine not built, compiling...
    call "..\cpp-engine\build.bat"
    if errorlevel 1 goto engine_fail
)

"%PYEXE%" %PYARG% boot.py
if errorlevel 1 goto boot_fail
exit /b 0

:do_check
echo PYEXE="%PYEXE%"
echo PYARG=%PYARG%
"%PYEXE%" %PYARG% -c "import flask, openai, dotenv, requests; print('deps OK')"
if errorlevel 1 exit /b 1
"%PYEXE%" %PYARG% boot.py --tail
exit /b 0

:run_foreground
echo.
echo [debug] console stays open, Ctrl+C to stop
echo.
"%PYEXE%" %PYARG% app.py
pause
exit /b 0

:no_py
echo.
echo [X] No usable Python found.
echo     Install Python 3.14 (check "Add Python to PATH"),
echo     or use a package that ships runtime\python.
start "Viewsprouter" cmd /k "echo [X] No usable Python found. Install Python 3.14 with PATH enabled. & echo. & pause"
exit /b 1

:sample_fail
echo.
echo [X] Failed to generate sample data.
exit /b 1

:engine_fail
echo.
echo [X] Failed to build the C++ engine.
exit /b 1

:boot_fail
rem boot.py already printed the reason (this window is hidden, so nobody sees it).
rem The outer vbs sees the non-zero exit code and offers to open backend.log.
exit /b 1
