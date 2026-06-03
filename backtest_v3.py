"""
XAUUSD V3 回测 — 修好模型A + 原始B/C + 止损优化
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import timedelta

BACKTEST_DAYS = 90
TIME_STOP_BARS = 8

TRAILING_LADDER = [(0.5, None), (1.0, 0.5), (1.5, 0.3), (2.0, 0.2), (3.0, 0.1)]


def compute_indicators(df):
    h, l, c = df['high'], df['low'], df['close']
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
    # BB + RSI
    s20, std20 = c.rolling(20).mean(), c.rolling(20).std()
    df['bb_upper'] = s20 + 2 * std20; df['bb_lower'] = s20 - 2 * std20; df['bb_mid'] = s20
    for p in [20, 50, 200]:
        df[f'ema{p}'] = c.ewm(span=p, adjust=False).mean()
    delta = c.diff(); gain = delta.where(delta > 0, 0.0); loss = (-delta).where(delta < 0, 0.0)
    df['rsi7'] = 100 - 100 / (1 + gain.ewm(span=7, adjust=False).mean() /
                              (loss.ewm(span=7, adjust=False).mean() + 1e-10))
    return df


def ema_bull(r): return r['ema20'] > r['ema50'] > r['ema200']
def ema_bear(r): return r['ema20'] < r['ema50'] < r['ema200']


# ==================== 模型 A: 压缩突破 (BUG FIX) ====================
def signal_a(df, i, MAX_RISK_R):
    """
    压缩区间 = 前10根K线（i-10 ~ i-1），不包含当前K线
    突破 = 当前K线收盘突破区间边界
    """
    if i < 35: return None
    # 前10根（不含当前）作为压缩区间
    recent = df.iloc[i-10:i]      # ← bugfix: i-10:i 不是 i-9:i+1
    ref = df.iloc[i-30:i-10]
    if len(ref) < 10: return None
    ar = (recent['high'] - recent['low']).mean()
    arf = (ref['high'] - ref['low']).mean()
    if arf <= 0 or ar / arf >= 0.70: return None
    row = df.iloc[i]; ch, cl = recent['high'].max(), recent['low'].min()
    body = abs(row['close'] - row['open']); atr = row['atr14']
    if body <= atr * 0.3: return None
    # Long
    if row['close'] > ch:
        if ema_bear(row): return None
        return {"d": "LONG", "entry": row['close'], "sl": row['close'] - MAX_RISK_R,
                "tp": row['close'] + (ch - cl) * 1.5, "m": "A"}
    # Short
    if row['close'] < cl:
        if ema_bull(row): return None
        return {"d": "SHORT", "entry": row['close'], "sl": row['close'] + MAX_RISK_R,
                "tp": row['close'] - (ch - cl) * 1.5, "m": "A"}
    return None


# ==================== 模型 B: 动量回调 ====================
def signal_b(df, i, MAX_RISK_R):
    if i < 15: return None
    row = df.iloc[i]; atr = row['atr14']
    for j in range(i-5, i-1):
        if j < 0: continue
        bar = df.iloc[j]; body = abs(bar['close'] - bar['open'])
        if atr <= 0 or body < 1.2 * atr: continue  # V2放宽到1.2
        mh, ml = max(bar['close'], bar['open']), min(bar['close'], bar['open'])
        rh = mh - ml
        if bar['close'] > bar['open'] and ema_bull(row) and ml <= row['close'] <= mh \
           and row['close'] >= mh - rh * 0.5:
            sl = max(row['close'] - MAX_RISK_R, ml - rh * 0.1)
            return {"d": "LONG", "entry": row['close'], "sl": sl, "tp": mh + atr * 0.5, "m": "B"}
        if bar['close'] < bar['open'] and ema_bear(row) and ml <= row['close'] <= mh \
           and row['close'] <= ml + rh * 0.5:
            sl = min(row['close'] + MAX_RISK_R, mh + rh * 0.1)
            return {"d": "SHORT", "entry": row['close'], "sl": sl, "tp": ml - atr * 0.5, "m": "B"}
    return None


# ==================== 模型 C: RSI 极端反转 (原始逻辑) ====================
def signal_c(df, i, MAX_RISK_R):
    if i < 20: return None
    row = df.iloc[i]; prev = df.iloc[i-1]
    # Long: 超卖回弹 + 触及BB下轨
    if prev['rsi7'] < 15 and row['rsi7'] > 20 and row['low'] <= row['bb_lower'] * 1.002:
        sl = max(row['low'] - row['atr14'] * 0.5, row['close'] - MAX_RISK_R)
        return {"d": "LONG", "entry": row['close'], "sl": sl, "tp": row['bb_mid'], "m": "C"}
    # Short: 超买回落 + 触及BB上轨
    if prev['rsi7'] > 85 and row['rsi7'] < 80 and row['high'] >= row['bb_upper'] * 0.998:
        sl = min(row['high'] + row['atr14'] * 0.5, row['close'] + MAX_RISK_R)
        return {"d": "SHORT", "entry": row['close'], "sl": sl, "tp": row['bb_mid'], "m": "C"}
    return None


# ==================== 交易模拟 ====================
def simulate(sig, df, start):
    d, entry, sl, m = sig['d'], sig['entry'], sig['sl'], sig['m']
    risk_r = abs(entry - sl) or 1.0
    hpr, be, tdr, bars = 0.0, False, 999.0, 0
    for i in range(start, len(df)):
        r = df.iloc[i]; hi, lo, cl = r['high'], r['low'], r['close']; bars += 1
        if bars >= TIME_STOP_BARS:
            pnl = (cl - entry) if d == "LONG" else (entry - cl)
            if pnl <= 0: return {"exit": cl, "idx": i, "reason": "TIME", "pnl": round(pnl, 2)}
        if d == "LONG":
            if lo <= sl: return {"exit": sl, "idx": i, "reason": "SL", "pnl": round(sl - entry, 2)}
            hpr = max(hpr, (hi - entry) / risk_r)
            for th, tr in TRAILING_LADDER:
                if hpr < th: break
                if tr is None:
                    if not be: be = True; sl = max(sl, entry + risk_r * 0.1)
                else: tdr = min(tdr, tr); sl = max(sl, hi - risk_r * tdr)
        else:
            if hi >= sl: return {"exit": sl, "idx": i, "reason": "SL", "pnl": round(entry - sl, 2)}
            hpr = max(hpr, (entry - lo) / risk_r)
            for th, tr in TRAILING_LADDER:
                if hpr < th: break
                if tr is None:
                    if not be: be = True; sl = min(sl, entry - risk_r * 0.1)
                else: tdr = min(tdr, tr); sl = min(sl, lo + risk_r * tdr)
        if i == len(df) - 1: return {"exit": cl, "idx": i, "reason": "EOD", "pnl":
              round((cl - entry) if d == "LONG" else (entry - cl), 2)}
    return None


# ==================== 主回测 ====================
def run_test(max_sl):
    mt5.initialize()
    rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M5, 0, 50000)
    mt5.shutdown()
    if rates is None: return None
    df = pd.DataFrame(rates); df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    df = df[df.index >= df.index[-1] - timedelta(days=BACKTEST_DAYS)].copy()
    df = compute_indicators(df)

    trades, until = [], -1
    sigs = {"A": 0, "B": 0, "C": 0}

    for i in range(200, len(df)):
        if i <= until: continue
        hr = df.index[i].hour
        if 1 <= hr < 8: continue
        sig = signal_a(df, i, max_sl) or signal_b(df, i, max_sl) or signal_c(df, i, max_sl)
        if sig is None: continue
        sigs[sig['m']] += 1
        res = simulate(sig, df, i)
        if res:
            trades.append({"day": str(df.index[i])[:10], "m": sig['m'], "pnl": res['pnl'],
                           "dir": sig['d'], "reason": res['reason']})
            until = res['idx']

    if not trades: return None
    n = len(trades); wc = sum(1 for t in trades if t['pnl'] > 0)
    total = sum(t['pnl'] for t in trades)
    wins = sum(t['pnl'] for t in trades if t['pnl'] > 0)
    losses = abs(sum(t['pnl'] for t in trades if t['pnl'] < 0))
    aw = wins / max(wc, 1); al = -losses / max(n - wc, 1)
    pf = wins / max(losses, 1)
    mp = {"A": 0, "B": 0, "C": 0}; mc = {"A": 0, "B": 0, "C": 0}
    for t in trades:
        m = t['m']; mp[m] += t['pnl']; mc[m] += 1

    daily = {}
    for t in trades:
        d = t['day']
        if d not in daily: daily[d] = {"pnl": 0, "w": 0, "l": 0}
        daily[d]["pnl"] += t['pnl']
        if t['pnl'] > 0: daily[d]["w"] += 1
        else: daily[d]["l"] += 1
    pos_days = sum(1 for dd in daily.values() if dd['pnl'] > 0)

    return {"sl": max_sl, "trades": n, "wr": wc/n*100, "total": total,
            "aw": aw, "al": al, "pf": pf, "pos_days": f"{pos_days}/{len(daily)}",
            "sigs": sigs, "mp": mp, "mc": mc, "trades_data": trades, "daily": daily}


# ==================== 测试多个止损值 ====================
print("=" * 75)
print("XAUUSD V3 Backtest — Bug Fixed Model A + B + C")
print("=" * 75)

print("\nTesting stop loss values...\n")
SL_VALUES = [3.50, 4.60, 5.50, 6.50, 7.50]

results = []
for sl in SL_VALUES:
    r = run_test(sl)
    if r:
        results.append(r)
        print(f"  SL=${sl:.2f} | {r['trades']:>4} trades | WR={r['wr']:.0f}% | "
              f"PF={r['pf']:.2f} | Total=${r['total']:+.2f} | "
              f"A:{r['mc']['A']} B:{r['mc']['B']} C:{r['mc']['C']}")

# 选最优
best = max(results, key=lambda r: r['total'])
print(f"\n  >>> Best SL: ${best['sl']:.2f} (by total P&L)\n")

# 最优详细输出
print("=" * 75)
print(f"DETAILED REPORT — SL=${best['sl']:.2f}")
print("=" * 75)
print(f"  Total trades:     {best['trades']}")
print(f"  Win rate:         {best['wr']:.1f}%")
print(f"  Avg win/loss:     ${best['aw']:+.2f} / ${best['al']:+.2f}")
print(f"  Profit factor:    {best['pf']:.2f}")
print(f"  Total P&L:        ${best['total']:+.2f}")
print(f"  Positive days:    {best['pos_days']}")
for m in ["A", "B", "C"]:
    wr = sum(1 for t in best['trades_data'] if t['m']==m and t['pnl']>0) / max(best['mc'][m],1) * 100
    print(f"  Model {m}: {best['mc'][m]:>4} trades | {wr:5.0f}% WR | ${best['mp'][m]:+.2f} | "
          f"Signals: {best['sigs'][m]}")

# 日表（最优SL）
daily = best['daily']
print(f"\n{'Date':<12} {'#':>4} {'W':>3} {'L':>3} {'WR%':>5}  {'P&L':>8}  {'Cum':>9}  A/B/C")
print("-" * 82)
cum = 0
for d in sorted(daily):
    dd = daily[d]; cum += dd['pnl']; wl = dd['w']+dd['l']
    wr = dd['w']/wl*100 if wl else 0
    # calc per-model pnl for this day
    a_pnl = sum(t['pnl'] for t in best['trades_data'] if t['day']==d and t['m']=='A')
    b_pnl = sum(t['pnl'] for t in best['trades_data'] if t['day']==d and t['m']=='B')
    c_pnl = sum(t['pnl'] for t in best['trades_data'] if t['day']==d and t['m']=='C')
    print(f"{d:<12} {wl:>4} {dd['w']:>3} {dd['l']:>3} {wr:>4.0f}% "
          f"{dd['pnl']:>+8.2f} {cum:>+9.2f}  {a_pnl:+.0f}/{b_pnl:+.0f}/{c_pnl:+.0f}")
print("-" * 82)

# 最近10笔
print(f"\nLast 10 trades (SL=${best['sl']:.2f}):")
for t in best['trades_data'][-10:]:
    print(f"  {t['day']} | {t['dir']:>5} | {t['m']} | P&L=${t['pnl']:+.2f} | {t['reason']}")

print(f"\n{'='*75}")
print(f"RECOMMENDATION: SL=${best['sl']:.2f}")
print(f"This gives the highest total P&L (${best['total']:+.2f}) over {BACKTEST_DAYS} days.")
print(f"{'='*75}")
