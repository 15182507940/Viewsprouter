@echo off
cd /d "%~dp0"
rem -static / -static-libgcc / -static-libstdc++：把 MinGW 运行库打进 exe。
rem 不加这三个参数，engine.exe 依赖 libstdc++-6.dll / libgcc_s_seh-1.dll，
rem 拷到没装 MinGW 的电脑上直接无法启动 —— 对方只会看到「检测一跑就失败」。
g++ -O2 -std=c++17 -static -static-libgcc -static-libstdc++ main.cpp -o engine.exe
if %errorlevel% == 0 (
    echo build OK: engine.exe ^(static^)
    exit /b 0
)
echo 首次编译被杀软拦截，重试...
type nul > engine.exe 2>nul
g++ -O2 -std=c++17 -static -static-libgcc -static-libstdc++ main.cpp -o engine.exe
if %errorlevel% == 0 (
    echo build OK on retry: engine.exe ^(static^)
    exit /b 0
)
echo build FAILED
exit /b 1
