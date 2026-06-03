@echo off
cd /d E:\product\trade
set PYTHON=C:\Users\叉子\AppData\Local\Python\pythoncore-3.14-64\python.exe

echo ===============================================
echo   XAUUSD Trading System - Demo 60071679
echo   0.1 lots | SL=$7.50 | M1+M5 | 24h
echo ===============================================
echo.
echo   1. Start Live Trading
echo   2. Dry Run Test
echo   3. Review Today
echo.

set /p choice="Choice (1/2/3): "

if "%choice%"=="1" (
    echo Starting live trading...
    %PYTHON% main.py
)
if "%choice%"=="2" (
    echo Testing signals...
    %PYTHON% main.py --dry-run --once
    pause
)
if "%choice%"=="3" (
    %PYTHON% review_today.py
    pause
)

if not "%choice%"=="2" if not "%choice%"=="3" pause
