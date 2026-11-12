@echo off
chcp 65001 >nul
title MiniWorkBuddy 改完发版
cd /d "%~dp0"

rem 说明：这里刻意不用 if ( ... ) 括号块。
rem 在 UTF-8 + chcp 65001 下，括号里的中文偶尔会被 cmd 拆错，
rem 表现成 "'ine.exe' 不是内部或外部命令"。改用 goto 标签就没这个问题。

echo ==================================================
echo   改完代码 → 一键体检 + 自检 + 打包
echo ==================================================
echo.

echo [1/3] 环境体检
echo --------------------------------------------------
python minibuddy\doctor.py
if not errorlevel 1 goto step2
echo.
echo [X] 体检发现致命问题（上面标 ✗ 的项），先修完再发版。
echo     最常见原因：engine.exe 缺失，或者不是静态链接。先跑 cpp-engine\build.bat 重编。
pause
exit /b 1

:step2
echo.
echo [2/3] 回归自检（33 项，约十几秒）
echo --------------------------------------------------
pushd minibuddy
python self_check.py
set SC=%errorlevel%
popd
if "%SC%"=="0" goto step3
echo.
echo [!] 自检有失败项。可以继续打包，但这版发出去可能有问题。
echo     按任意键继续打包，或直接关窗口回去改。
pause

:step3
echo.
echo [3/3] 打包
echo --------------------------------------------------
python build_release.py %*
if not errorlevel 1 goto done
echo.
echo [X] 打包失败，看上面的提示。
pause
exit /b 1

:done
echo.
echo ==================================================
echo   完成。zip 在 dist\ 里，直接把那个 zip 发出去。
echo   改完代码请务必重新跑本脚本 —— 解压出去的目录不会自己更新。
echo ==================================================
start "" explorer "%~dp0dist"
pause
