"""
XAUUSD V2 回测 — 趋势跟踪三模型
A: 压缩突破 B: 动量回调 D: 趋势回调（替代原C）
止损 $4.60 封顶 | 时间止损 8 根 K 线
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List

# ======================== 参数 ========================
MAX_RISK_R = 4.60
BACKTEST_DAYS = 90
TIME_STOP_BARS = 8

TRAILING_LADDER = [(0.5, None), (1.0, 0.5), (1.5, 0.3), (2.0, 0.2), (3.0, 0.1)]


def compute_indicators(df):
    h, l, c = df['high'], df['low'], df['close']
    # ATR
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()
    df['atr50'] = tr.ewm(span=50, adjust=False).mean()
    # ADX
    up = h - h.shift(1); dn = l.shift(1) - l
    p_dm = pd.Series(0.0, index=df.index); m_dm = pd.Series(0.0, index=df.index)
    p_dm[(up > dn) & (up > 0)] = up; m_dm[(dn > up) & (dn > 0)] = dn
    p_di = 100 * p_dm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    m_di = 100 * m_dm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    dx = 100 * abs(p_di - m_di) / (p_di + m_di + 1e-10)
    df['adx'] = dx.ewm(span=14, adjust=False).mean()
    df['plus_di'] = p_di; df['minus_di'] = m_di
    # BB
    s20, std20 = c.rolling(20).mean(), c.rolling(20).std()
    df['bb_bandwidth'] = (2 * 2 * std20) / (s20 + 1e-10)
    s50, std50 = c.rolling(50).mean(), c.rolling(50).std()
    df['bb_bandwidth50'] = (2 * 2 * std50) / (s50 + 1e-10)
    # EMAs
    for p in [10, 20, 50, 200]:
        df[f'ema{p}'] = c.ewm(span=p, adjust=False).mean()
    # Volume
    if 'tick_volume' in df.columns:
        df['vol_avg20'] = df['tick_volume'].rolling(20).mean()
        df['vol_spike'] = df['tick_volume'] / (df['vol_avg20'] + 1e-10)
    else:
        df['vol_spike'] = 1.0
    return df


def ema_bull(r): return r['ema20'] > r['ema50'] > r['ema200']
def ema_bear(r): return r['ema20'] < r['ema50'] < r['ema200']


# ======================== 模型 A ========================
def signal_a(df, i):
    if i < 35: return None
    recent = df.iloc[i-9:i+1]; ref = df.iloc[i-29:i-9]
    if len(ref) < 10: return None
    ar = (recent['high'] - recent['low']).mean()
    arf = (ref['high'] - ref['low']).mean()
    if arf <= 0 or ar / arf >= 0.70: return None  # 放宽到 0.70
    row = df.iloc[i]; ch, cl = recent['high'].max(), recent['low'].min()
    body = abs(row['close'] - row['open']); atr = row['atr14']
    if row['vol_spike'] < 0.8: return None
    # Long
    if row['close'] > ch and body > atr * 0.3:
        if ema_bear(row) and row['close'] < row['ema20']: return None
        return {"d": "LONG", "entry": row['close'],
                "sl": row['close'] - MAX_RISK_R, "tp": row['close'] + (ch - cl) * 1.5, "m": "A"}
    # Short
    if row['close'] < cl and body > atr * 0.3:
        if ema_bull(row) and row['close'] > row['ema20']: return None
        return {"d": "SHORT", "entry": row['close'],
                "sl": row['close'] + MAX_RISK_R, "tp": row['close'] - (ch - cl) * 1.5, "m": "A"}
    return None


# ======================== 模型 B ========================
def signal_b(df, i):
    if i < 15: return None
    row = df.iloc[i]; atr = row['atr14']
    for j in range(i-5, i-1):
        if j < 0: continue
        bar = df.iloc[j]; body = abs(bar['close'] - bar['open'])
        if atr <= 0 or body < 1.2 * atr or row['vol_spike'] < 0.7: continue
        mh, ml = max(bar['close'], bar['open']), min(bar['close'], bar['open'])
        rh = mh - ml
        # Long
        if bar['close'] > bar['open'] and ema_bull(row):
            if ml <= row['close'] <= mh and row['close'] >= mh - rh * 0.5:
                sl = max(row['close'] - MAX_RISK_R, ml - rh * 0.1)
                return {"d": "LONG", "entry": row['close'], "sl": sl, "tp": mh + atr * 0.5, "m": "B"}
        # Short
        if bar['close'] < bar['open'] and ema_bear(row):
            if ml <= row['close'] <= mh and row['close'] <= ml + rh * 0.5:
                sl = min(row['close'] + MAX_RISK_R, mh + rh * 0.1)
                return {"d": "SHORT", "entry": row['close'], "sl": sl, "tp": ml - atr * 0.5, "m": "B"}
    return None


# ======================== 模型 D: 趋势回调 ========================
def signal_d(df, i):
    if i < 20: return None
    row = df.iloc[i]
    if row['adx'] < 25: return None
    atr = row['atr14']; ema20 = row['ema20']
    # Long
    if row['plus_di'] > row['minus_di'] and ema_bull(row):
        if abs(row['low'] - ema20) < atr * 0.5 and row['close'] > ema20:
            p = df.iloc[i-1]; lw = min(p['close'], p['open']) - p['low']
            if lw > abs(p['close'] - p['open']) * 1.5:
                return {"d": "LONG", "entry": row['close'], "sl": row['close'] - MAX_RISK_R,
                        "tp": df['high'].iloc[i-20:i].max() + atr * 0.3, "m": "D"}
    # Short
    if row['minus_di'] > row['plus_di'] and ema_bear(row):
        if abs(row['high'] - ema20) < atr * 0.5 and row['close'] < ema20:
            p = df.iloc[i-1]; uw = p['high'] - max(p['close'], p['open'])
            if uw > abs(p['close'] - p['open']) * 1.5:
                return {"d": "SHORT", "entry": row['close'], "sl": row['close'] + MAX_RISK_R,
                        "tp": df['low'].iloc[i-20:i].min() - atr * 0.3, "m": "D"}
    return None


# ======================== 交易模拟 ========================
def simulate(sig, df, start):
    d, entry, sl, m = sig['d'], sig['entry'], sig['sl'], sig['m']
    risk_r = abs(entry - sl) or 1.0
    hpr, be, tdr, bars = 0.0, False, 999.0, 0

    for i in range(start, len(df)):
        r = df.iloc[i]; hi, lo, cl = r['high'], r['low'], r['close']; bars += 1

        # Time stop
        if bars >= TIME_STOP_BARS:
            pnl = (cl - entry) if d == "LONG" else (entry - cl)
            if pnl <= 0:
                return {"exit": cl, "idx": i, "reason": "TIME", "pnl": round(pnl, 2)}

        if d == "LONG":
            if lo <= sl:
                return {"exit": sl, "idx": i, "reason": "SL", "pnl": round(sl - entry, 2)}
            hpr = max(hpr, (hi - entry) / risk_r)
            for th, tr in TRAILING_LADDER:
                if hpr < th: break
                if tr is None:
                    if not be: be = True; sl = max(sl, entry + risk_r * 0.1)
                else:
                    tdr = min(tdr, tr); sl = max(sl, hi - risk_r * tdr)
        else:
            if hi >= sl:
                return {"exit": sl, "idx": i, "reason": "SL", "pnl": round(entry - sl, 2)}
            hpr = max(hpr, (entry - lo) / risk_r)
            for th, tr in TRAILING_LADDER:
                if hpr < th: break
                if tr is None:
                    if not be: be = True; sl = min(sl, entry - risk_r * 0.1)
                else:
                    tdr = min(tdr, tr); sl = min(sl, lo + risk_r * tdr)

        if i == len(df) - 1:
            pnl = (cl - entry) if d == "LONG" else (entry - cl)
            return {"exit": cl, "idx": i, "reason": "EOD", "pnl": round(pnl, 2)}
    return None


# ======================== 主流程 ========================
def main():
    print("=" * 70)
    print(f"XAUUSD V2 Backtest | SL=${MAX_RISK_R} | TimeStop={TIME_STOP_BARS} bars | {BACKTEST_DAYS}d")
    print("=" * 70)

    if not mt5.initialize():
        print(f"MT5 failed: {mt5.last_error()}"); return
    print(f"Account: {mt5.account_info().login}\n")

    print("Fetching data...")
    rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M5, 0, 50000)
    if rates is None:
        print("No data"); mt5.shutdown(); return

    df = pd.DataFrame(rates); df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    df = df[df.index >= df.index[-1] - timedelta(days=BACKTEST_DAYS)].copy()
    print(f"{len(df)} bars | {df.index[0]} ~ {df.index[-1]}\nComputing indicators...")
    df = compute_indicators(df)

    print("Backtesting...\n")
    trades, until = [], -1
    sig_counts = {"A": 0, "B": 0, "D": 0}

    for i in range(200, len(df)):
        if i <= until: continue
        hr = df.index[i].hour
        if 1 <= hr < 8: continue
        sig = signal_a(df, i) or signal_b(df, i) or signal_d(df, i)
        if sig is None: continue
        sig_counts[sig['m']] += 1
        res = simulate(sig, df, i)
        if res:
            trades.append({"day": str(df.index[i])[:10], "dir": sig['d'], "m": sig['m'],
                           "in": round(sig['entry'], 2), "out": round(res['exit'], 2),
                           "pnl": res['pnl'], "reason": res['reason']})
            until = res['idx']

    # Daily P&L
    daily = {}
    for t in trades:
        d = t['day']
        if d not in daily: daily[d] = {"pnl": 0, "n": 0, "w": 0, "l": 0, "A": 0, "B": 0, "D": 0}
        daily[d]["pnl"] += t['pnl']; daily[d]["n"] += 1
        if t['pnl'] > 0: daily[d]["w"] += 1
        else: daily[d]["l"] += 1
        daily[d][t['m']] += t['pnl']

    print(f"{'Date':<12} {'#':>4} {'W':>3} {'L':>3} {'WR%':>5}  {'P&L':>8}  {'Cum':>9}  A/B/D")
    print("-" * 82)
    cum = 0
    for d in sorted(daily):
        dd = daily[d]; cum += dd['pnl']; wr = dd['w'] / dd['n'] * 100 if dd['n'] else 0
        abd = f"{dd['A']:+.0f}/{dd['B']:+.0f}/{dd['D']:+.0f}"
        print(f"{d:<12} {dd['n']:>4} {dd['w']:>3} {dd['l']:>3} {wr:>4.0f}% "
              f"{dd['pnl']:>+8.2f} {cum:>+9.2f}  {abd}")
    print("-" * 82)

    # Stats
    n = len(trades); wc = sum(1 for t in trades if t['pnl'] > 0)
    lc = sum(1 for t in trades if t['pnl'] < 0)
    aw = sum(t['pnl'] for t in trades if t['pnl'] > 0) / max(wc, 1)
    al = sum(t['pnl'] for t in trades if t['pnl'] < 0) / max(lc, 1)
    wp = sum(t['pnl'] for t in trades if t['pnl'] > 0)
    lp = abs(sum(t['pnl'] for t in trades if t['pnl'] < 0))
    pf = wp / max(lp, 1)

    mp = {"A": 0, "B": 0, "D": 0}; mc = {"A": 0, "B": 0, "D": 0}; mw = {"A": 0, "B": 0, "D": 0}
    for t in trades:
        m = t['m']; mp[m] += t['pnl']; mc[m] += 1
        if t['pnl'] > 0: mw[m] += 1

    er = {}
    for t in trades:
        r = t['reason']
        if r not in er: er[r] = {"n": 0, "pnl": 0}
        er[r]["n"] += 1; er[r]["pnl"] += t['pnl']

    print(f"\n{'='*55}")
    print(f"SUMMARY")
    print(f"{'='*55}")
    print(f"  Trades:            {n}")
    print(f"  Win rate:          {wc}/{n} ({wc/max(n,1)*100:.1f}%)")
    print(f"  Avg win / loss:    ${aw:+.2f} / ${al:+.2f}")
    print(f"  Profit factor:     {pf:.2f}")
    print(f"  Total P&L:         ${cum:+.2f}")
    print(f"  Best/Worst day:    ${max(dd['pnl'] for dd in daily.values()):+.2f} / "
          f"${min(dd['pnl'] for dd in daily.values()):+.2f}")
    pos_days = sum(1 for dd in daily.values() if dd['pnl'] > 0)
    print(f"  Positive days:     {pos_days}/{len(daily)}")
    print()
    for m in ["A", "B", "D"]:
        wr = mw[m] / max(mc[m], 1) * 100
        print(f"  Model {m}: {mc[m]:>4} trades | {wr:5.0f}% WR | ${mp[m]:+.2f} | "
              f"Signals: {sig_counts[m]}")
    print(f"\n  Exit breakdown:")
    for r, v in er.items():
        print(f"    {r:<6}: {v['n']:>4} | ${v['pnl']:+.2f}")
    print(f"{'='*55}")

    print(f"\nLast 10 trades:")
    for t in trades[-10:]:
        print(f"  {t['day']} | {t['dir']:>5} | {t['m']} | in={t['in']:.2f} out={t['out']:.2f} "
              f"| ${t['pnl']:+.2f} | {t['reason']}")

    mt5.shutdown()


if __name__ == "__main__":
    main()
