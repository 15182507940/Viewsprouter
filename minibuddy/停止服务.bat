@echo off
chcp 65001 >nul
title 停止 MiniWorkBuddy 后端
rem Background mode has no console to press Ctrl+C in, so here is a stop entry.
cd /d "%~dp0"

set PID=
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000" ^| findstr "LISTENING"') do set PID=%%a

if not defined PID goto not_running

taskkill /PID %PID% /F >nul 2>&1
if errorlevel 1 goto kill_failed
echo [OK] 已停止后端（PID %PID%）。
echo      再启动：双击 run.bat
ping -n 4 127.0.0.1 >nul
exit /b 0

:not_running
echo [i] 后端没有在运行（8000 端口没有监听）。
ping -n 3 127.0.0.1 >nul
exit /b 0

:kill_failed
echo [X] 停止失败，可能权限不足。请打开任务管理器结束 python.exe。
pause
exit /b 1
