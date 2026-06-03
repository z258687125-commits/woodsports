"""
环境检查脚本 — 启动前验证所有依赖和配置
用法: python check_env.py
"""

import sys


def main():
    print("=" * 50)
    print("XAUUSD Trading System - Environment Check")
    print("=" * 50)

    checks = []

    # 1. Python 版本
    py_ver = sys.version_info
    ok = py_ver >= (3, 9)
    checks.append(("Python version", f"{py_ver.major}.{py_ver.minor}.{py_ver.micro}",
                   "[OK]" if ok else "[FAIL] need >= 3.9"))

    # 2. 依赖包
    deps = ["MetaTrader5", "pandas", "numpy", "pytz"]
    for dep in deps:
        try:
            __import__(dep)
            checks.append((f"Package: {dep}", "installed", "[OK]"))
        except ImportError:
            checks.append((f"Package: {dep}", "missing", "[FAIL] pip install " + dep.lower()))

    # 3. MT5 连接
    try:
        from core.mt5_connector import mt5_connector
        if mt5_connector.connect():
            info = mt5_connector.get_account_info()
            if info:
                checks.append(("MT5 connect", f"Account {info['login']}, Balance ${info['balance']:.2f}", "[OK]"))
            else:
                checks.append(("MT5 account", "not logged in", "[WARN] Login to MT5 first"))
            mt5_connector.disconnect()
        else:
            checks.append(("MT5 init", "Failed - check account in MT5 terminal", "[FAIL]"))
    except Exception as e:
        checks.append(("MT5 connect", str(e), "[FAIL]"))

    # 4. 配置文件
    try:
        from config.settings import MT5_SYMBOL, VOLUME, MAX_CONSECUTIVE_LOSSES
        checks.append(("Config", f"symbol={MT5_SYMBOL}, lot={VOLUME}, max_loss={MAX_CONSECUTIVE_LOSSES}", "[OK]"))
    except Exception as e:
        checks.append(("Config", str(e), "[FAIL]"))

    # 5. 时区
    try:
        import pytz
        bjt = pytz.timezone("Asia/Shanghai")
        from datetime import datetime
        now = datetime.now(bjt)
        checks.append(("Timezone (BJT)", now.strftime("%Y-%m-%d %H:%M:%S"), "[OK]"))
    except Exception as e:
        checks.append(("Timezone", str(e), "[FAIL]"))

    # 6. 数据库
    try:
        from data.database import db
        db.connect()
        db.close()
        checks.append(("Database", "SQLite OK", "[OK]"))
    except Exception as e:
        checks.append(("Database", str(e), "[FAIL]"))

    # 输出
    print()
    for name, detail, status in checks:
        print(f"  {status:<7} {name:<22} {detail}")

    # 统计
    errors = sum(1 for _, _, s in checks if "FAIL" in s)
    warnings = sum(1 for _, _, s in checks if "WARN" in s)
    ok = sum(1 for _, _, s in checks if "OK" in s)

    print()
    print(f"  Result: {ok} OK, {warnings} warnings, {errors} errors")

    if errors > 0:
        print("\n[FAIL] Fix errors before starting.")
    elif warnings > 0:
        print("\n[WARN] Some features may be limited.")
    else:
        print("\n[OK] Ready. Run: python main.py --dry-run")

    print("=" * 50)


if __name__ == "__main__":
    main()
