@echo off
cd /d "%~dp0"
g++ -O2 -std=c++17 main.cpp -o engine.exe
if %errorlevel% == 0 (
    echo build OK: engine.exe
    exit /b 0
)
echo 首次编译被杀软拦截，重试...
type nul > engine.exe 2>nul
g++ -O2 -std=c++17 main.cpp -o engine.exe
if %errorlevel% == 0 (
    echo build OK on retry: engine.exe
    exit /b 0
)
echo build FAILED
exit /b 1