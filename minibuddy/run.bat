@echo off
chcp 65001 >nul
title MiniWorkBuddy 信息茧房检测 Agent

echo ============================================
echo   MiniWorkBuddy 信息茧房检测 Agent
echo   一键启动脚本
echo ============================================
echo.

cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [X] 未找到 Python。请安装 Python 3.9+ 并勾选 "Add Python to PATH"，
    echo     然后重新运行本脚本。
    pause
    exit /b 1
)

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

if exist ".env" goto have_env
echo [!] 没找到 .env（大模型密钥）。现在可以填一次，直接回车就先用离线演示。
set /p DYKEY=请粘贴 DEEPSEEK_API_KEY:
if not defined DYKEY goto no_key
> .env echo DEEPSEEK_API_KEY=%DYKEY%
>> .env echo DEEPSEEK_BASE_URL=https://api.deepseek.com
>> .env echo DEEPSEEK_MODEL=deepseek-chat
>> .env echo PORT=8000
>> .env echo MOCK_MODE=false
echo [√] 已写入 .env，下次启动不用再填
goto have_env
:no_key
set MOCK_MODE=true
echo     已选择离线演示（MOCK）：流程/界面/报告都在，分析文字是模板数据
:have_env
if exist ".env" echo [√] 已加载 .env 配置

rem 依赖已经齐了就不装（每次双击都装一遍要等好几秒，还很依赖网速）。
python -c "import flask, openai, dotenv, requests" 2>nul
if not errorlevel 1 goto deps_ok

echo.
echo 首次运行，正在安装依赖（约 1 分钟）...
rem 必须用 "python -m pip" 而不是裸 pip：裸 pip 可能属于另一个 Python 版本，
rem 装到别处后 app.py 依旧 import 不到，脚本会误报"关键依赖缺失"。
python -m pip install -q -r requirements.txt
if errorlevel 1 goto deps_fail
python -c "import flask, openai, dotenv, requests" 2>nul
if errorlevel 1 goto deps_fail
echo [√] 依赖安装完成

:deps_ok
goto launch_info

:deps_fail
echo [X] 依赖安装失败（flask / openai / python-dotenv / requests）
echo     常见原因：pip 版本过旧 / 网络不通 / Python 未加入 PATH
echo     手动重试: python -m pip install -r requirements.txt
pause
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

rem Health check prints ~15 lines and costs ~2s.
rem Run it only in debug mode; hidden mode should flash and go.
if /i "%~1"=="debug" if exist "doctor.py" (
    python doctor.py --quiet
    echo.
)

rem ---------------------------------------------------------------
rem Two modes:
rem   double-click    -> start hidden, no console window, log to backend.log
rem   run.bat debug   -> foreground, prints stay visible (for debugging)
rem NOTE: keep rem lines ASCII-only. cmd splits long UTF-8 rem lines
rem       under chcp 65001 and then tries to RUN the tail of the comment.
rem ---------------------------------------------------------------
if /i "%~1"=="debug" goto run_foreground

set PYTHONUNBUFFERED=1
echo.
echo [后台] 正在启动后端，这个窗口马上会自动关闭...
python start_background.py
python wait_port.py
if errorlevel 1 goto bg_failed

echo [OK] 后端已在后台运行: http://127.0.0.1:8000
echo      日志: minibuddy\backend.log
echo      停止: 双击 停止服务.bat
echo      想看实时打印: 双击 调试启动.bat
ping -n 4 127.0.0.1 >nul
exit /b 0

:bg_failed
echo.
echo [X] 后端没能起来。常见原因: 端口被别的程序占用 / 依赖缺失 / .env 写错。
echo     想看具体报错: 双击 调试启动.bat
pause
exit /b 1

:run_foreground
echo.
echo [调试模式] 控制台保持打开, 按 Ctrl+C 停止
echo.
set PYTHONUNBUFFERED=1
python app.py
pause
exit /b 0
