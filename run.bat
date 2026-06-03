@echo off
chcp 65001 >nul
set PYTHON=C:\Users\叉子\AppData\Local\Python\pythoncore-3.14-64\python.exe

echo ========================================
echo   XAUUSD Trading System
echo ========================================
echo.
echo   [1] Dry-run (test signals, no orders)
echo   [2] Single scan (connect MT5)
echo   [3] Live trading (!)
echo   [4] Daily review
echo   [5] Check environment
echo.

set /p choice="Select (1-5): "

if "%choice%"=="1"  %PYTHON% main.py --dry-run
if "%choice%"=="2"  %PYTHON% main.py --once
if "%choice%"=="3"  %PYTHON% main.py
if "%choice%"=="4"  %PYTHON% review_today.py
if "%choice%"=="5"  %PYTHON% check_env.py

pause
