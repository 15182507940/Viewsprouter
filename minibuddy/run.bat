@echo off
chcp 65001 >nul
title MiniWorkBuddy 信息茧房检测 Agent

echo ============================================
echo   MiniWorkBuddy 信息茧房检测 Agent
echo   一键启动脚本
echo ============================================
echo.

cd /d "%~dp0"

if not exist "..\samples\demo_cocoon.csv" (
    echo [!] 样例数据不存在，正在生成...
    python ..\samples\gen_samples.py
    if errorlevel 1 (
        echo [X] 样例数据生成失败
        pause
        exit /b 1
    )
)

if not exist "..\cpp-engine\engine.exe" (
    echo [!] C++ 引擎未编译，正在编译...
    call ..\cpp-engine\build.bat
    if errorlevel 1 (
        echo [X] C++ 引擎编译失败
        pause
        exit /b 1
    )
)

if not exist ".env" (
    echo [!] 未找到 .env 文件，将使用 MOCK 模式演示
    echo     如需接入 DeepSeek API，请复制 .env.example 为 .env 并填入密钥
    set MOCK_MODE=true
    echo.
) else (
    echo [√] 已加载 .env 配置
)

echo.
echo 正在安装依赖...
pip install -q -r requirements.txt
if errorlevel 1 (
    echo [X] 依赖安装失败，请手动执行: pip install -r requirements.txt
    echo     常见原因：pip 版本过旧 / 网络不通 / Python 未加入 PATH
    pause
    exit /b 1
)

python -c "import flask, openai, dotenv, requests" 2>nul
if errorlevel 1 (
    echo [X] 关键依赖缺失（flask / openai / python-dotenv / requests）
    echo     请手动执行: pip install -r requirements.txt
    pause
    exit /b 1
)

echo.
echo ============================================
if defined MOCK_MODE (
    echo   启动模式: MOCK 演示模式（无需 API 密钥）
) else (
    echo   启动模式: DeepSeek API 模式
)
echo   访问地址: http://127.0.0.1:8000
echo   按 Ctrl+C 停止
echo ============================================
echo.

python app.py

pause