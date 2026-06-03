"""
XAUUSD 日频回测 — 过去3个月
基于 M5 数据，模拟三模型策略信号 + 移动止盈
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Tuple
import pytz
import json

BJT = pytz.timezone("Asia/Shanghai")

# ---------- 回测参数 ----------
VOLUME = 0.01
MARGIN = 4.60          # 约$4.60保证金
MAX_RISK_R = 4.60      # R值（价格距离）= 最大止损距离
BACKTEST_DAYS = 90     # 回测天数
TIMEFRAME = "M5"
MAX_LOSS_PCT = 1.00    # 最大亏损=100%本金（约$4.60）

# 移动止盈梯子
TRAILING_LADDER = [
    (0.5, None),
    (1.0, 0.5),
    (1.5, 0.3),
    (2.0, 0.2),
    (3.0, 0.1),
]


def compute_indicators(df: pd.DataFrame):
    """一次性计算所有技术指标"""
    # ATR(14) and ATR(50)
    high, low, close = df['high'], df['low'], df['close']
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()
    df['atr50'] = tr.ewm(span=50, adjust=False).mean()

    # ADX(14)
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low
    plus_dm = pd.Series(0.0, index=df.index)
    minus_dm = pd.Series(0.0, index=df.index)
    plus_dm[(up_move > down_move) & (up_move > 0)] = up_move
    minus_dm[(down_move > up_move) & (down_move > 0)] = down_move
    atr14 = df['atr14']
    plus_di = 100 * (plus_dm.ewm(span=14, adjust=False).mean() / atr14)
    minus_di = 100 * (minus_dm.ewm(span=14, adjust=False).mean() / atr14)
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
    df['adx'] = dx.ewm(span=14, adjust=False).mean()

    # BB(20,2)
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df['bb_upper'] = sma20 + 2 * std20
    df['bb_lower'] = sma20 - 2 * std20
    df['bb_mid'] = sma20
    df['bb_bandwidth'] = (df['bb_upper'] - df['bb_lower']) / (df['bb_mid'] + 1e-10)

    # BB(50,2)
    sma50 = close.rolling(50).mean()
    std50 = close.rolling(50).std()
    df['bb_bandwidth50'] = (2 * 2 * std50) / (sma50 + 1e-10)

    # EMAs
    df['ema20'] = close.ewm(span=20, adjust=False).mean()
    df['ema50'] = close.ewm(span=50, adjust=False).mean()
    df['ema200'] = close.ewm(span=200, adjust=False).mean()

    # RSI(7)
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    df['rsi7'] = 100 - (100 / (1 + gain.ewm(span=7, adjust=False).mean() /
                                       (loss.ewm(span=7, adjust=False).mean() + 1e-10)))

    return df


def detect_regime(row) -> str:
    """判断市场状态"""
    atr_ratio = row['atr14'] / (row['atr50'] + 1e-10) if row['atr50'] > 0 else 1.0
    bb_ratio = row['bb_bandwidth'] / (row['bb_bandwidth50'] + 1e-10) if row['bb_bandwidth50'] > 0 else 1.0
    adx = row['adx']
    ema_bull = row['ema20'] > row['ema50'] > row['ema200']
    ema_bear = row['ema20'] < row['ema50'] < row['ema200']

    if atr_ratio > 1.5:
        return "HIGH_VOL"
    elif bb_ratio < 0.55:
        return "COMPRESSION"
    elif adx > 25 and ema_bull:
        return "TRENDING_UP"
    elif adx > 25 and ema_bear:
        return "TRENDING_DOWN"
    else:
        return "RANGING"


def strategy_a_signal(df: pd.DataFrame, i: int) -> dict or None:
    """压缩突破信号 (M5)"""
    if i < 20:
        return None

    # 前8根K线压缩检测
    recent = df.iloc[i-7:i+1]
    ref = df.iloc[i-19:i-7]
    if len(ref) < 8:
        return None

    avg_recent = (recent['high'] - recent['low']).mean()
    avg_ref = (ref['high'] - ref['low']).mean()
    if avg_ref <= 0:
        return None

    ratio = avg_recent / avg_ref
    if ratio >= 0.55:
        return None

    comp_high = recent['high'].max()
    comp_low = recent['low'].min()
    comp_height = comp_high - comp_low

    row = df.iloc[i]
    atr = row['atr14']

    # 突破检测
    ema_dir = "UP" if row['ema50'] > df.iloc[i-5]['ema50'] else "DOWN"

    # 做多突破
    if row['close'] > comp_high and i > 0 and (row['close'] - df.iloc[i-1]['close']) > atr * 0.1:
        if ema_dir == "DOWN":
            return None
        sl = comp_low - atr * 0.2
        sl = max(sl, row['close'] - MAX_RISK_R)  # 硬封顶：最多亏$4.60
        tp = row['close'] + comp_height * 1.5
        return {"direction": "LONG", "entry": row['close'], "sl": sl, "tp_ref": tp, "model": "A"}

    # 做空突破
    if row['close'] < comp_low and i > 0 and (df.iloc[i-1]['close'] - row['close']) > atr * 0.1:
        if ema_dir == "UP":
            return None
        sl = comp_high + atr * 0.2
        sl = min(sl, row['close'] + MAX_RISK_R)  # 硬封顶：最多亏$4.60
        tp = row['close'] - comp_height * 1.5
        return {"direction": "SHORT", "entry": row['close'], "sl": sl, "tp_ref": tp, "model": "A"}

    return None


def strategy_b_signal(df: pd.DataFrame, i: int) -> dict or None:
    """动量回调信号 (M5 模拟)"""
    if i < 20:
        return None

    row = df.iloc[i]
    atr = row['atr14']

    # 找动量K线（前2-5根）
    for j in range(i-5, i-1):
        if j < 0:
            continue
        bar = df.iloc[j]
        body = abs(bar['close'] - bar['open'])
        if atr > 0 and body >= 1.5 * atr:
            # 动量K线方向
            if bar['close'] > bar['open']:  # 阳线
                if row['ema20'] < row['ema50']:  # EMA不对齐
                    continue
                # 等回调到38.2%-50%
                momentum_high = max(bar['close'], bar['open'])
                momentum_low = min(bar['close'], bar['open'])
                range_h = momentum_high - momentum_low
                fib_382 = momentum_high - range_h * 0.382
                fib_50 = momentum_high - range_h * 0.50
                if fib_50 <= row['close'] <= fib_382:
                    sl = momentum_low - range_h * 0.1
                    sl = max(sl, row['close'] - MAX_RISK_R)  # 硬封顶
                    return {"direction": "LONG", "entry": row['close'], "sl": sl,
                            "tp_ref": momentum_high + atr * 0.5, "model": "B"}
            else:  # 阴线
                if row['ema20'] > row['ema50']:
                    continue
                momentum_high = max(bar['close'], bar['open'])
                momentum_low = min(bar['close'], bar['open'])
                range_h = momentum_high - momentum_low
                fib_382 = momentum_low + range_h * 0.382
                fib_50 = momentum_low + range_h * 0.50
                if fib_382 <= row['close'] <= fib_50:
                    sl = momentum_high + range_h * 0.1
                    sl = min(sl, row['close'] + MAX_RISK_R)  # 硬封顶
                    return {"direction": "SHORT", "entry": row['close'], "sl": sl,
                            "tp_ref": momentum_low - atr * 0.5, "model": "B"}

    return None


def strategy_c_signal(df: pd.DataFrame, i: int) -> dict or None:
    """RSI极端反转信号 (M5 模拟)"""
    if i < 20:
        return None

    row = df.iloc[i]
    prev = df.iloc[i-1]

    # EMA平坦检查
    ema_slope = abs(row['ema20'] - df.iloc[i-5]['ema20']) / (df.iloc[i-5]['ema20'] + 1e-10)

    # RSI极端 + 回归
    if prev['rsi7'] < 15 and row['rsi7'] > 20 and row['low'] <= row['bb_lower'] * 1.002:
        sl = row['low'] - row['atr14'] * 0.5
        sl = max(sl, row['close'] - MAX_RISK_R)  # 硬封顶：最多亏$4.60
        return {"direction": "LONG", "entry": row['close'], "sl": sl,
                "tp_ref": row['bb_mid'], "model": "C"}

    if prev['rsi7'] > 85 and row['rsi7'] < 80 and row['high'] >= row['bb_upper'] * 0.998:
        sl = row['high'] + row['atr14'] * 0.5
        sl = min(sl, row['close'] + MAX_RISK_R)  # 硬封顶：最多亏$4.60
        return {"direction": "SHORT", "entry": row['close'], "sl": sl,
                "tp_ref": row['bb_mid'], "model": "C"}

    return None


def simulate_trade(signal: dict, df: pd.DataFrame, start_idx: int) -> dict:
    """模拟一笔交易：入场 → 移动止损 → 出场"""
    direction = signal['direction']
    entry = signal['entry']
    sl = signal['sl']
    model = signal['model']

    risk_r = abs(entry - sl)
    if risk_r <= 0:
        risk_r = 1.0

    highest_profit_r = 0
    be_moved = False
    trail_active = False
    trail_distance_r = 999

    for i in range(start_idx, len(df)):
        row = df.iloc[i]
        high = row['high']
        low = row['low']
        close = row['close']

        if direction == "LONG":
            # 检查止损（盘中低点触发）
            if low <= sl:
                return {"exit_price": sl, "exit_idx": i, "exit_reason": "SL", "pnl": sl - entry}

            # 浮盈
            profit = high - entry  # 最高浮盈
            profit_r = profit / risk_r if risk_r > 0 else 0
            highest_profit_r = max(highest_profit_r, profit_r)

            # 移动止盈
            for threshold_r, trail_r in TRAILING_LADDER:
                if highest_profit_r < threshold_r:
                    break
                if trail_r is None:
                    if not be_moved:
                        be_moved = True
                        sl = max(sl, entry + risk_r * 0.1)
                else:
                    if not trail_active:
                        trail_active = True
                    trail_distance_r = min(trail_distance_r, trail_r)
                    new_sl = high - risk_r * trail_distance_r
                    sl = max(sl, new_sl)

        else:  # SHORT
            if high >= sl:
                return {"exit_price": sl, "exit_idx": i, "exit_reason": "SL", "pnl": entry - sl}

            profit = entry - low
            profit_r = profit / risk_r if risk_r > 0 else 0
            highest_profit_r = max(highest_profit_r, profit_r)

            for threshold_r, trail_r in TRAILING_LADDER:
                if highest_profit_r < threshold_r:
                    break
                if trail_r is None:
                    if not be_moved:
                        be_moved = True
                        sl = min(sl, entry - risk_r * 0.1)
                else:
                    if not trail_active:
                        trail_active = True
                    trail_distance_r = min(trail_distance_r, trail_r)
                    new_sl = low + risk_r * trail_distance_r
                    sl = min(sl, new_sl)

        # 到达回测数据末尾，按最后一个close平仓
        if i == len(df) - 1:
            return {"exit_price": close, "exit_idx": i, "exit_reason": "EOD", "pnl":
                    (close - entry) if direction == "LONG" else (entry - close)}

    return None


def run_backtest(df: pd.DataFrame) -> List[dict]:
    """运行回测"""
    trades = []
    in_trade_until = -1  # 当前持仓到哪根K线

    for i in range(200, len(df)):  # 从第200根开始（指标需要预热）
        if i <= in_trade_until:
            continue  # 还在持仓中

        # 检测当前时段（用 bar 时间估算）
        bar_time = df.index[i]
        hour = bar_time.hour
        if hour < 8 or hour >= 1:  # 非交易时间跳过（简化）
            if hour >= 1 and hour < 8:
                continue

        # 获取信号
        signal = strategy_a_signal(df, i) or strategy_b_signal(df, i) or strategy_c_signal(df, i)
        if signal is None:
            continue

        # 模拟交易
        result = simulate_trade(signal, df, i)
        if result:
            trade = {
                "entry_time": str(df.index[i]),
                "exit_time": str(df.index[result['exit_idx']]),
                "direction": signal['direction'],
                "model": signal['model'],
                "entry": round(signal['entry'], 2),
                "exit": round(result['exit_price'], 2),
                "pnl": round(result['pnl'], 2),
                "exit_reason": result['exit_reason'],
            }
            trades.append(trade)
            in_trade_until = result['exit_idx']

    return trades


def main():
    print("=" * 60)
    print("XAUUSD Backtest - Past 3 Months (Daily)")
    print("=" * 60)

    # 连接MT5
    if not mt5.initialize():
        print(f"MT5 connect failed: {mt5.last_error()}")
        return

    info = mt5.account_info()
    print(f"Account: {info.login} | Server: {info.server}")
    print()

    # 获取历史M5数据（尽可能多）
    print("Fetching historical M5 data...")
    rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M5, 0, 50000)
    if rates is None or len(rates) == 0:
        print("Failed to fetch data")
        mt5.shutdown()
        return

    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)

    # 限制为最近90天
    cutoff = df.index[-1] - timedelta(days=BACKTEST_DAYS)
    df = df[df.index >= cutoff].copy()

    print(f"Data: {len(df)} M5 bars, {df.index[0]} ~ {df.index[-1]}")
    print()

    # 计算指标
    print("Computing indicators...")
    df = compute_indicators(df)
    print("Done.")
    print()

    # 运行回测
    print("Running backtest...")
    trades = run_backtest(df)
    print(f"Total trades: {len(trades)}")
    print()

    # 按日汇总
    daily_pnl = {}
    for t in trades:
        day = t['entry_time'][:10]
        if day not in daily_pnl:
            daily_pnl[day] = {"pnl": 0, "trades": 0, "wins": 0, "losses": 0, "models": {"A": 0, "B": 0, "C": 0}}
        daily_pnl[day]["pnl"] += t['pnl']
        daily_pnl[day]["trades"] += 1
        if t['pnl'] > 0:
            daily_pnl[day]["wins"] += 1
        else:
            daily_pnl[day]["losses"] += 1
        daily_pnl[day]["models"][t['model']] += t['pnl']

    # 输出每日报表
    print("=" * 80)
    print(f"{'Date':<12} {'Trades':>6} {'W':>4} {'L':>4} {'Win%':>6} {'P&L($)':>10} {'Cum($)':>10}")
    print("-" * 80)

    cumulative = 0
    total_trades = 0
    total_wins = 0
    all_days = sorted(daily_pnl.keys())

    for day in all_days:
        d = daily_pnl[day]
        cumulative += d['pnl']
        total_trades += d['trades']
        total_wins += d['wins']
        wr = d['wins'] / d['trades'] * 100 if d['trades'] > 0 else 0
        print(f"{day:<12} {d['trades']:>6} {d['wins']:>4} {d['losses']:>4} {wr:>5.0f}% "
              f"{d['pnl']:>+9.2f} {cumulative:>+9.2f}")

    print("-" * 80)

    # 总体统计
    total_losses = total_trades - total_wins
    avg_win = sum(t['pnl'] for t in trades if t['pnl'] > 0) / max(total_wins, 1)
    avg_loss = sum(t['pnl'] for t in trades if t['pnl'] < 0) / max(total_losses, 1)
    model_pnl = {"A": 0, "B": 0, "C": 0}
    model_trades = {"A": 0, "B": 0, "C": 0}
    for t in trades:
        model_pnl[t['model']] += t['pnl']
        model_trades[t['model']] += 1

    print(f"\n{'='*60}")
    print(f"SUMMARY (Past {BACKTEST_DAYS} days)")
    print(f"{'='*60}")
    print(f"  Total days traded:  {len(all_days)}")
    print(f"  Total trades:       {total_trades}")
    print(f"  Win rate:           {total_wins}/{total_trades} ({total_wins/max(total_trades,1)*100:.1f}%)")
    print(f"  Avg win:            ${avg_win:+.2f}")
    print(f"  Avg loss:           ${avg_loss:+.2f}")
    print(f"  Total P&L:          ${cumulative:+.2f}")
    print(f"  Max daily P&L:      ${max(d['pnl'] for d in daily_pnl.values()):+.2f}")
    print(f"  Min daily P&L:      ${min(d['pnl'] for d in daily_pnl.values()):+.2f}")
    print(f"  Profit factor:      {sum(t['pnl'] for t in trades if t['pnl']>0)/max(abs(sum(t['pnl'] for t in trades if t['pnl']<0)),1):.2f}")
    print(f"\n  Model A (Breakout):  {model_trades['A']:>3} trades, ${model_pnl['A']:+.2f}")
    print(f"  Model B (Momentum):  {model_trades['B']:>3} trades, ${model_pnl['B']:+.2f}")
    print(f"  Model C (RSI Rev):   {model_trades['C']:>3} trades, ${model_pnl['C']:+.2f}")
    print(f"{'='*60}")

    # 最近10笔交易明细
    print(f"\nLast 10 trades:")
    for t in trades[-10:]:
        print(f"  {t['entry_time'][:19]} | {t['direction']:>5} | {t['model']} | "
              f"entry={t['entry']:.2f} exit={t['exit']:.2f} | ${t['pnl']:+.2f} | {t['exit_reason']}")

    mt5.shutdown()


if __name__ == "__main__":
    main()
