@echo off
chcp 65001 >nul
title MiniWorkBuddy 调试启动
rem Foreground mode: console stays open, backend prints stay visible.
rem Use this when debugging; normally double-click run.bat (hidden).
cd /d "%~dp0"
call "%~dp0run.bat" debug
