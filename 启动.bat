@echo off
chcp 65001 >nul
title MiniWorkBuddy 一键启动
cd /d "%~dp0minibuddy"
call run.bat
