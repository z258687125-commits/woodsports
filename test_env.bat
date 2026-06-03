@echo off
set PYTHON=C:\Users\叉子\AppData\Local\Python\pythoncore-3.14-64\python.exe
echo Python path: %PYTHON%
echo.
if exist "%PYTHON%" (
    echo [OK] Python found
    %PYTHON% --version
) else (
    echo [FAIL] Python not found at %PYTHON%
)
echo.
cd /d E:\product\trade
echo Current dir: %cd%
echo.
%PYTHON% -c "import MetaTrader5; print('[OK] MT5 module')" 2>&1
%PYTHON% -c "import pandas; print('[OK] pandas')" 2>&1
%PYTHON% -c "import numpy; print('[OK] numpy')" 2>&1
%PYTHON% -c "import pytz; print('[OK] pytz')" 2>&1
pause
