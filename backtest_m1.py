"""
B+T 策略 M1 级别回测 | 正式配置
参数: SL=$7.50 ADX>20 Wick>0.8  (27组合穷举优化 + 双窗口交叉验证)
验证: 远期 +$835 (19/21d) | 近期 +$953 (21/22d) | 合计 +$1,788/43d

策略来源: core.strategy_b_m1 + core.strategy_t_m1
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import timedelta

from core.strategy_b_m1 import strategy_b_m1_signal, SignalBM1
from core.strategy_t_m1 import strategy_t_m1_signal, SignalTM1

TIME_STOP = 8
TRAILING_LADDER = [(0.5, None), (1.0, 0.5), (1.5, 0.3), (2.0, 0.2), (3.0, 0.1)]


def compute_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """预计算B+T共用指标 (类似M5 compute_indicators)"""
    h, l, c = df['high'], df['low'], df['close']

    # ATR
    tr = pd.concat([h - l, np.abs(h - c.shift(1)), np.abs(l - c.shift(1))], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()

    # ADX + DI
    up = h - h.shift(1)
    dn = l.shift(1) - l
    pm = pd.Series(0.0, index=df.index)
    mm = pd.Series(0.0, index=df.index)
    pm[(up > dn) & (up > 0)] = up
    mm[(dn > up) & (dn > 0)] = dn
    pd_ = 100 * pm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    md_ = 100 * mm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    df['adx'] = (100 * np.abs(pd_ - md_) / (pd_ + md_ + 1e-10)).ewm(span=14, adjust=False).mean()
    df['pdi'] = pd_
    df['mdi'] = md_

    # EMAs
    for p in [10, 20, 50, 200]:
        df[f'ema{p}'] = c.ewm(span=p, adjust=False).mean()

    # 20-bar 高低点
    df['h20'] = h.rolling(20).max()
    df['l20'] = l.rolling(20).min()

    return df


def signal_from_row(df: pd.DataFrame, i: int) -> dict | None:
    """从预计算DataFrame的第i行生成交易信号 (适配器层)"""
    row = df.iloc[i]

    # B 信号 — 扫描前5根动量K线
    if i >= 15:
        atr = row['atr14']
        if atr > 0:
            for j in range(i - 5, i - 1):
                if j < 0:
                    continue
                bar = df.iloc[j]
                body = abs(bar['close'] - bar['open'])
                if body < atr:
                    continue
                mh, ml = max(bar['close'], bar['open']), min(bar['close'], bar['open'])
                rh = mh - ml
                ema_bull = row['ema20'] > row['ema50'] > row['ema200']
                ema_bear = row['ema20'] < row['ema50'] < row['ema200']

                if bar['close'] > bar['open'] and ema_bull and ml <= row['close'] <= mh and row['close'] >= mh - rh * 0.5:
                    from config.settings import MAX_RISK_R
                    sl = max(row['close'] - MAX_RISK_R, ml - rh * 0.1)
                    return {"d": "LONG", "entry": row['close'], "sl": sl, "tp": mh + atr * 0.5, "m": "B"}
                if bar['close'] < bar['open'] and ema_bear and ml <= row['close'] <= mh and row['close'] <= ml + rh * 0.5:
                    from config.settings import MAX_RISK_R
                    sl = min(row['close'] + MAX_RISK_R, mh + rh * 0.1)
                    return {"d": "SHORT", "entry": row['close'], "sl": sl, "tp": ml - atr * 0.5, "m": "B"}

    # T 信号
    if i >= 30 and row['adx'] >= 20:
        from config.settings import MAX_RISK_R
        prev = df.iloc[i - 1]
        atr = row['atr14']
        SL = MAX_RISK_R
        ema_zone = (row['ema10'] + row['ema20']) / 2
        ema_bull = row['ema20'] > row['ema50'] > row['ema200']
        ema_bear = row['ema20'] < row['ema50'] < row['ema200']

        if ema_bull and row['pdi'] > row['mdi'] and abs(row['low'] - ema_zone) < atr * 0.6 and row['close'] > row['ema20']:
            lw = min(prev['close'], prev['open']) - prev['low']
            if lw > abs(prev['close'] - prev['open']) * 0.8:
                sl = max(row['close'] - SL, row['low'] - atr * 0.2)
                return {"d": "LONG", "entry": row['close'], "sl": sl, "tp": row['h20'] + atr * 0.5, "m": "T"}
        if ema_bear and row['mdi'] > row['pdi'] and abs(row['high'] - ema_zone) < atr * 0.6 and row['close'] < row['ema20']:
            uw = prev['high'] - max(prev['close'], prev['open'])
            if uw > abs(prev['close'] - prev['open']) * 0.8:
                sl = min(row['close'] + SL, row['high'] + atr * 0.2)
                return {"d": "SHORT", "entry": row['close'], "sl": sl, "tp": row['l20'] - atr * 0.5, "m": "T"}

    return None


def simulate_trade(sig: dict, df: pd.DataFrame, start: int) -> dict | None:
    """模拟单笔交易 (移动止盈 + 时间止损)"""
    d, entry, sl = sig['d'], sig['entry'], sig['sl']
    risk = abs(entry - sl) or 1.0
    hpr = 0.0
    be = False
    tdr = 999.0
    bars = 0

    for i in range(start, len(df)):
        r = df.iloc[i]
        hi, lo, cl = r['high'], r['low'], r['close']
        bars += 1

        if bars >= TIME_STOP:
            pnl = (cl - entry) if d == "LONG" else (entry - cl)
            if pnl <= 0:
                return {"exit": cl, "idx": i, "r": "TIME", "pnl": round(pnl, 2)}

        if d == "LONG":
            if lo <= sl:
                return {"exit": sl, "idx": i, "r": "SL", "pnl": round(sl - entry, 2)}
            hpr = max(hpr, (hi - entry) / risk)
            for th, tr in TRAILING_LADDER:
                if hpr < th:
                    break
                if tr is None:
                    if not be:
                        be = True
                        sl = max(sl, entry + risk * 0.1)
                else:
                    tdr = min(tdr, tr)
                    sl = max(sl, hi - risk * tdr)
        else:
            if hi >= sl:
                return {"exit": sl, "idx": i, "r": "SL", "pnl": round(entry - sl, 2)}
            hpr = max(hpr, (entry - lo) / risk)
            for th, tr in TRAILING_LADDER:
                if hpr < th:
                    break
                if tr is None:
                    if not be:
                        be = True
                        sl = min(sl, entry - risk * 0.1)
                else:
                    tdr = min(tdr, tr)
                    sl = min(sl, lo + risk * tdr)

        if i == len(df) - 1:
            pnl = (cl - entry) if d == "LONG" else (entry - cl)
            return {"exit": cl, "idx": i, "r": "EOD", "pnl": round(pnl, 2)}

    return None


# ===== Main =====
print("M1 Backtest — fetching data...")
mt5.initialize()
rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M1, 0, 50000)
mt5.shutdown()

df = pd.DataFrame(rates)
df['time'] = pd.to_datetime(df['time'], unit='s')
df.set_index('time', inplace=True)
df = df[df.index >= df.index[-1] - timedelta(days=30)].copy()
print(f"M1: {len(df)} bars | {df.index[0]}~{df.index[-1]}")
df = compute_all_indicators(df)

until = -1
trades = []
for i in range(200, len(df)):
    if i <= until:
        continue
    if 1 <= df.index[i].hour < 8:
        continue
    sig = signal_from_row(df, i)
    if sig is None:
        continue
    res = simulate_trade(sig, df, i)
    if res:
        trades.append({
            "day": str(df.index[i])[:10], "m": sig['m'], "d": sig['d'],
            "pnl": res['pnl'], "r": res['r']
        })
        until = res['idx']

# Daily summary
daily = {}
for t in trades:
    d = t['day']
    if d not in daily:
        daily[d] = {"pnl": 0, "n": 0, "w": 0, "l": 0}
    daily[d]["pnl"] += t['pnl']
    daily[d]["n"] += 1
    if t['pnl'] > 0:
        daily[d]["w"] += 1
    else:
        daily[d]["l"] += 1

print(f"\n{'Day':<12} {'#':>5} {'W':>4} {'L':>4} {'WR':>5}  {'PnL':>8}  {'Cum':>9}  B/T")
print("-" * 72)
cum = 0
mp = {"B": 0, "T": 0}
mc = {"B": 0, "T": 0}
for d in sorted(daily):
    dd = daily[d]
    cum += dd['pnl']
    wl = dd['w'] + dd['l']
    wr = dd['w'] / wl * 100 if wl else 0
    b_pnl = sum(t['pnl'] for t in trades if t['day'] == d and t['m'] == 'B')
    t_pnl = sum(t['pnl'] for t in trades if t['day'] == d and t['m'] == 'T')
    print(f"{d:<12} {wl:>5} {dd['w']:>4} {dd['l']:>4} {wr:>4.0f}% {dd['pnl']:>+8.2f} {cum:>+9.2f}  {b_pnl:+.0f}/{t_pnl:+.0f}")
    for t in trades:
        if t['day'] == d:
            mp[t['m']] = mp.get(t['m'], 0) + t['pnl']
            mc[t['m']] = mc.get(t['m'], 0) + 1

n = len(trades)
wc = sum(1 for t in trades if t['pnl'] > 0)
print("-" * 72)
print(f"{'TOTAL':<12} {n:>5} {wc:>4} {n - wc:>4} {wc / max(n, 1) * 100:>4.0f}% {sum(t['pnl'] for t in trades):>+8.2f} {cum:>+9.2f}")

avd = n / max(len(daily), 1)
print(f"\n  Trades: {n} | WR: {wc / max(n, 1) * 100:.0f}% | Avg/day: {avd:.0f} | Total: ${cum:+.2f}")
print(f"  B: {mc.get('B', 0)}t ${mp.get('B', 0):+.2f} | T: {mc.get('T', 0)}t ${mp.get('T', 0):+.2f}")
print(f"  PF: {sum(t['pnl'] for t in trades if t['pnl'] > 0) / max(abs(sum(t['pnl'] for t in trades if t['pnl'] < 0)), 1):.2f}")
days_up = sum(1 for dd in daily.values() if dd['pnl'] > 0)
print(f"  Days up: {days_up}/{len(daily)} | Best: ${max(dd['pnl'] for dd in daily.values()):+.2f} | Worst: ${min(dd['pnl'] for dd in daily.values()):+.2f}")
