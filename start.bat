@echo off
chcp 65001 >nul
echo ========================================
echo   XAUUSD 量化交易系统
echo ========================================
echo.
echo 请先确保:
echo   1. MT5 终端已打开并登录 TMGM Demo
echo   2. Python 已安装 (python 可在命令行访问)
echo   3. 已安装依赖: pip install -r requirements.txt
echo.
echo ┌──────────────────────────────────────┐
echo │ 1. 模拟运行 (验证信号，不下单)        │
echo │ 2. 单次扫描                           │
echo │ 3. 实盘运行 ⚠️                       │
echo │ 4. 每日复盘                           │
echo │ 5. 检查环境                           │
echo └──────────────────────────────────────┘
echo.

set /p choice="请选择 (1/2/3/4/5): "

if "%choice%"=="1" (
    echo 启动模拟模式...
    python main.py --dry-run
) else if "%choice%"=="2" (
    echo 单次扫描...
    python main.py --once
) else if "%choice%"=="3" (
    echo ⚠️ 确认实盘交易? (y/n)
    set /p confirm=""
    if "%confirm%"=="y" python main.py
) else if "%choice%"=="4" (
    echo 生成复盘报告...
    python review_today.py
) else if "%choice%"=="5" (
    echo 检查环境...
    python --version
    pip list | findstr -i "MetaTrader5 pandas numpy pytz"
) else (
    echo 无效选择
)

pause
