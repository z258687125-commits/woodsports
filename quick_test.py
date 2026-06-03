"""
快速测试：买入0.01手，1分钟后平仓
"""

import MetaTrader5 as mt5
import time
from datetime import datetime
import pytz

BJT = pytz.timezone("Asia/Shanghai")

# 连接MT5（不传参数，不踢终端）
if not mt5.initialize():
    print(f"MT5连接失败: {mt5.last_error()}")
    exit(1)

# 检查账户
info = mt5.account_info()
print(f"账户: {info.login} | 服务器: {info.server} | 余额: ${info.balance:.2f}")
print()

SYMBOL = "XAUUSD"
VOLUME = 0.01

# 获取当前报价
tick = mt5.symbol_info_tick(SYMBOL)
ask = tick.ask
bid = tick.bid
print(f"当前报价: Bid={bid:.2f}  Ask={ask:.2f}  点差={ask-bid:.2f}")
print()

# --- 下单 ---
request = {
    "action": mt5.TRADE_ACTION_DEAL,
    "symbol": SYMBOL,
    "volume": VOLUME,
    "type": mt5.ORDER_TYPE_BUY,
    "price": ask,
    "deviation": 30,
    "magic": 60071679,
    "comment": "quick_test_buy",
    "type_time": mt5.ORDER_TIME_GTC,
    "type_filling": mt5.ORDER_FILLING_IOC,
}

result = mt5.order_send(request)
print(f"[{datetime.now(BJT).strftime('%H:%M:%S')}] 下单结果: retcode={result.retcode} | {result.comment}")

if result.retcode != mt5.TRADE_RETCODE_DONE:
    print("下单失败!")
    print(f"  retcode={result.retcode}")
    print(f"  comment={result.comment}")
    mt5.shutdown()
    exit(1)

ticket = result.order
print(f"  ticket={ticket} | entry={result.price:.2f}")

# --- 等1分钟 ---
print()
for i in range(60, 0, -1):
    print(f"\r等待平仓... {i} 秒", end="", flush=True)
    time.sleep(1)
print()

# --- 平仓 ---
position = mt5.positions_get(ticket=ticket)
if position is None or len(position) == 0:
    # 可能order ticket和position ticket不同，通过comment查找
    positions = mt5.positions_get(symbol=SYMBOL)
    pos = None
    for p in positions:
        if p.comment == "quick_test_buy":
            pos = p
            break
    if pos is None:
        print("找不到持仓!")
        mt5.shutdown()
        exit(1)
else:
    pos = position[0]

current_bid = mt5.symbol_info_tick(SYMBOL).bid

close_request = {
    "action": mt5.TRADE_ACTION_DEAL,
    "symbol": SYMBOL,
    "volume": pos.volume,
    "type": mt5.ORDER_TYPE_SELL,
    "position": pos.ticket,
    "price": current_bid,
    "deviation": 30,
    "magic": 60071679,
    "comment": "quick_test_close",
    "type_time": mt5.ORDER_TIME_GTC,
    "type_filling": mt5.ORDER_FILLING_IOC,
}

close_result = mt5.order_send(close_request)
print(f"[{datetime.now(BJT).strftime('%H:%M:%S')}] 平仓结果: retcode={close_result.retcode} | {close_result.comment}")

if close_result.retcode == mt5.TRADE_RETCODE_DONE:
    pnl = close_result.price - result.price
    print()
    print("=" * 50)
    print(f"  入场价: {result.price:.2f}")
    print(f"  出场价: {close_result.price:.2f}")
    print(f"  盈亏:   ${pnl:.2f}")
    print(f"  手数:   {VOLUME}")
    print("=" * 50)
else:
    print(f"平仓失败: {close_result.comment}")

# 更新账户信息
info2 = mt5.account_info()
print(f"\n新余额: ${info2.balance:.2f} (变动: ${info2.balance - info.balance:+.2f})")

mt5.shutdown()
