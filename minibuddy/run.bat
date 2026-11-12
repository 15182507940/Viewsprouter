@echo off
chcp 65001 >nul
title Viewsprouter 信息茧房检测 Agent

echo ============================================
echo   Viewsprouter 信息茧房检测 Agent
echo   一键启动脚本
echo ============================================
echo.

cd /d "%~dp0"
set PYTHONIOENCODING=utf-8

rem Mode: debug = foreground console; anything else = hidden background.
set "DEBUG_MODE="
if /i "%~1"=="debug" set "DEBUG_MODE=1"

rem Pick Python:
rem   1) bundled runtime (..\runtime\python\python.exe)
rem   2) py -3.14
rem   3) python on PATH
rem Never pause in hidden mode; :fail opens a visible console instead.
set "PY_EXE="
set "PY_ARGS="
if exist "%~dp0..\runtime\python\python.exe" (
    set "PY_EXE=%~dp0..\runtime\python\python.exe"
) else (
    py -3.14 -c "import sys" >nul 2>nul
    if not errorlevel 1 (
        set "PY_EXE=py"
        set "PY_ARGS=-3.14"
    )
)
if not defined PY_EXE (
    python -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY_EXE=python"
)
if not defined PY_EXE (
    call :fail "未找到可用的 Python。请安装 Python 3.14（勾选 Add Python to PATH），或使用带 runtime\python 的安装包。"
    exit /b 1
)

rem Diagnostic mode: run.bat check
if /i "%~1"=="check" (
    echo PY_EXE="%PY_EXE%"
    echo PY_ARGS=%PY_ARGS%
    "%PY_EXE%" %PY_ARGS% -c "import flask, openai, dotenv, requests; print('deps OK')"
    if errorlevel 1 exit /b 1
    exit /b 0
)

if not exist "..\samples\demo_cocoon.csv" (
    echo [!] 样例数据不存在，正在生成...
    "%PY_EXE%" %PY_ARGS% ..\samples\gen_samples.py
    if errorlevel 1 (
        call :fail "样例数据生成失败。"
        exit /b 1
    )
)

if not exist "..\cpp-engine\engine.exe" (
    echo [!] C++ 引擎未编译，正在编译...
    call ..\cpp-engine\build.bat
    if errorlevel 1 (
        call :fail "C++ 引擎编译失败。"
        exit /b 1
    )
)

rem Key is handled by the lock overlay (%APPDATA%\Viewsprouter\key.env).
rem Do not prompt here and do not write minibuddy\.env.

rem Install deps only when missing.
"%PY_EXE%" %PY_ARGS% -c "import flask, openai, dotenv, requests" 2>nul
if not errorlevel 1 goto deps_ok

echo.
echo 首次运行，正在安装依赖（约 1 分钟）...
rem Use "python -m pip", not bare pip: bare pip may belong to another Python.
"%PY_EXE%" %PY_ARGS% -m pip install -q -r requirements.txt
if errorlevel 1 goto deps_fail
"%PY_EXE%" %PY_ARGS% -c "import flask, openai, dotenv, requests" 2>nul
if errorlevel 1 goto deps_fail
echo [√] 依赖安装完成

:deps_ok
goto launch_info

:deps_fail
call :fail "依赖安装失败（flask / openai / python-dotenv / requests）。常见原因：pip 版本过旧 / 网络不通 / Python 未加入 PATH。手动重试：py -3.14 -m pip install -r requirements.txt"
exit /b 1

:launch_info

echo.
if /i "%~1"=="debug" goto print_banner
goto skip_banner
:print_banner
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
:skip_banner

if /i "%~1"=="debug" if exist "doctor.py" (
    "%PY_EXE%" %PY_ARGS% doctor.py --quiet
    echo.
)

if /i "%~1"=="debug" goto run_foreground

set PYTHONUNBUFFERED=1
echo.
echo [后台] 正在启动后端，这个窗口马上会自动关闭...
"%PY_EXE%" %PY_ARGS% start_background.py
if errorlevel 1 (
    call :fail "后端启动失败。请双击 调试启动.bat 查看具体报错。"
    exit /b 1
)
"%PY_EXE%" %PY_ARGS% wait_port.py
if errorlevel 1 goto bg_failed

echo [OK] 后端已在后台运行: http://127.0.0.1:8000
echo      日志: minibuddy\logs\backend.log
echo      停止: 双击 停止服务.bat
echo      想看实时打印: 双击 调试启动.bat
ping -n 4 127.0.0.1 >nul
exit /b 0

:bg_failed
call :fail "后端没能起来。常见原因: 端口被别的程序占用 / 依赖缺失 / 钥匙配置异常。想看具体报错: 双击 调试启动.bat。"
exit /b 1

:run_foreground
echo.
echo [调试模式] 控制台保持打开, 按 Ctrl+C 停止
echo.
set PYTHONUNBUFFERED=1
"%PY_EXE%" %PY_ARGS% app.py
pause
exit /b 0

:fail
set "ERRMSG=%~1"
echo.
echo [X] %ERRMSG%
if defined DEBUG_MODE (
    pause
) else (
    start "Viewsprouter 启动失败" cmd /k "echo [X] %ERRMSG% & echo. & pause"
)
exit /b 1
