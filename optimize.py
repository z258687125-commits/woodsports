"""
策略优化 — 穷举搜索盈利组合
测试: 模型组合 + 止损值 + 参数变体
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import timedelta

BACKTEST_DAYS = 90; TIME_STOP_BARS = 8
TRAILING_LADDER = [(0.5, None), (1.0, 0.5), (1.5, 0.3), (2.0, 0.2), (3.0, 0.1)]


def compute_indicators(df):
    h, l, c = df['high'], df['low'], df['close']
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()
    df['atr50'] = tr.ewm(span=50, adjust=False).mean()
    up = h - h.shift(1); dn = l.shift(1) - l
    p_dm = pd.Series(0.0, index=df.index); m_dm = pd.Series(0.0, index=df.index)
    p_dm[(up > dn) & (up > 0)] = up; m_dm[(dn > up) & (dn > 0)] = dn
    p_di = 100 * p_dm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    m_di = 100 * m_dm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    df['adx'] = (100 * abs(p_di - m_di) / (p_di + m_di + 1e-10)).ewm(span=14, adjust=False).mean()
    df['plus_di'] = p_di; df['minus_di'] = m_di
    s20, std20 = c.rolling(20).mean(), c.rolling(20).std()
    df['bb_upper'] = s20 + 2 * std20; df['bb_lower'] = s20 - 2 * std20; df['bb_mid'] = s20
    for p in [10, 20, 50, 200]:
        df[f'ema{p}'] = c.ewm(span=p, adjust=False).mean()
    delta = c.diff(); gain = delta.where(delta > 0, 0.0); loss = (-delta).where(delta < 0, 0.0)
    df['rsi7'] = 100 - 100 / (1 + gain.ewm(span=7, adjust=False).mean() /
                              (loss.ewm(span=7, adjust=False).mean() + 1e-10))
    # 20-bar high/low
    df['high20'] = h.rolling(20).max(); df['low20'] = l.rolling(20).min()
    return df


def ema_bull(r): return r['ema20'] > r['ema50'] > r['ema200']
def ema_bear(r): return r['ema20'] < r['ema50'] < r['ema200']


# ====== Model B: 动量回调 (保持原版，最优) ======
def sig_b(df, i, max_sl, threshold):
    if i < 15: return None
    row = df.iloc[i]; atr = row['atr14']
    for j in range(i-5, i-1):
        if j < 0: continue
        bar = df.iloc[j]; body = abs(bar['close'] - bar['open'])
        if atr <= 0 or body < threshold * atr: continue
        mh, ml = max(bar['close'], bar['open']), min(bar['close'], bar['open']); rh = mh - ml
        if bar['close'] > bar['open'] and ema_bull(row) and ml <= row['close'] <= mh \
           and row['close'] >= mh - rh * 0.5:
            sl = max(row['close'] - max_sl, ml - rh * 0.1)
            return {"d": "LONG", "entry": row['close'], "sl": sl, "tp": mh + atr * 0.5, "m": "B"}
        if bar['close'] < bar['open'] and ema_bear(row) and ml <= row['close'] <= mh \
           and row['close'] <= ml + rh * 0.5:
            sl = min(row['close'] + max_sl, mh + rh * 0.1)
            return {"d": "SHORT", "entry": row['close'], "sl": sl, "tp": ml - atr * 0.5, "m": "B"}
    return None


# ====== Model A: 压缩突破 ======
def sig_a(df, i, max_sl, ratio):
    if i < 35: return None
    recent = df.iloc[i-10:i]; ref = df.iloc[i-30:i-10]
    if len(ref) < 10: return None
    ar = (recent['high'] - recent['low']).mean(); arf = (ref['high'] - ref['low']).mean()
    if arf <= 0 or ar / arf >= ratio: return None
    row = df.iloc[i]; ch, cl = recent['high'].max(), recent['low'].min()
    body = abs(row['close'] - row['open']); atr = row['atr14']
    if body <= atr * 0.2: return None
    if row['close'] > ch and not ema_bear(row):
        return {"d": "LONG", "entry": row['close'], "sl": row['close'] - max_sl,
                "tp": row['close'] + (ch - cl) * 1.5, "m": "A"}
    if row['close'] < cl and not ema_bull(row):
        return {"d": "SHORT", "entry": row['close'], "sl": row['close'] + max_sl,
                "tp": row['close'] - (ch - cl) * 1.5, "m": "A"}
    return None


# ====== Model T: 趋势延续 (替换C) ======
def sig_trend(df, i, max_sl):
    """ADX>25 强势趋势 + 回调到 EMA10/20 之间 + 反转K线确认"""
    if i < 30: return None
    row = df.iloc[i]; prev = df.iloc[i-1]
    if row['adx'] < 25: return None
    atr = row['atr14']
    # Long: uptrend, pullback to EMA zone
    if ema_bull(row) and row['plus_di'] > row['minus_di']:
        pullback_low = row['low']
        ema10_20_mid = (row['ema10'] + row['ema20']) / 2
        # 价格回调到 EMA10-EMA20 区域
        if abs(pullback_low - ema10_20_mid) < atr * 0.6 and row['close'] > row['ema20']:
            # 上一根有下影线确认
            p_lw = min(prev['close'], prev['open']) - prev['low']
            p_body = abs(prev['close'] - prev['open'])
            if p_lw > p_body * 1.2:
                sl = max(row['close'] - max_sl, row['low'] - atr * 0.2)
                return {"d": "LONG", "entry": row['close'], "sl": sl,
                        "tp": row['high20'] + atr * 0.5, "m": "T"}
    # Short: downtrend, rally to EMA zone
    if ema_bear(row) and row['minus_di'] > row['plus_di']:
        rally_high = row['high']
        ema10_20_mid = (row['ema10'] + row['ema20']) / 2
        if abs(rally_high - ema10_20_mid) < atr * 0.6 and row['close'] < row['ema20']:
            p_uw = prev['high'] - max(prev['close'], prev['open'])
            p_body = abs(prev['close'] - prev['open'])
            if p_uw > p_body * 1.2:
                sl = min(row['close'] + max_sl, row['high'] + atr * 0.2)
                return {"d": "SHORT", "entry": row['close'], "sl": sl,
                        "tp": row['low20'] - atr * 0.5, "m": "T"}
    return None


# ====== 交易模拟 ======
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


# ====== 单次回测 ======
def run(sl, model_configs):
    """
    model_configs = [("B", sig_b, {"threshold": 1.2}), ...]
    """
    mt5.initialize()
    rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M5, 0, 50000)
    mt5.shutdown()
    if rates is None: return None
    df = pd.DataFrame(rates); df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    df = df[df.index >= df.index[-1] - timedelta(days=BACKTEST_DAYS)].copy()
    df = compute_indicators(df)

    until = -1; trades = []
    for i in range(200, len(df)):
        if i <= until: continue
        if 1 <= df.index[i].hour < 8: continue
        sig = None
        for name, func, kwargs in model_configs:
            sig = func(df, i, sl, **kwargs)
            if sig: break
        if sig is None: continue
        res = simulate(sig, df, i)
        if res: trades.append({"pnl": res['pnl'], "m": sig['m'], "d": sig['d'], "reason": res['reason']}); until = res['idx']

    if not trades: return None
    n = len(trades); wc = sum(1 for t in trades if t['pnl'] > 0)
    total = sum(t['pnl'] for t in trades)
    wins = sum(t['pnl'] for t in trades if t['pnl'] > 0)
    losses = abs(sum(t['pnl'] for t in trades if t['pnl'] < 0))
    pf = wins / max(losses, 1)
    mp = {}; mc = {}; mw = {}
    for t in trades:
        m = t['m']; mp[m] = mp.get(m, 0) + t['pnl']; mc[m] = mc.get(m, 0) + 1
        if t['pnl'] > 0: mw[m] = mw.get(m, 0) + 1
    return {"sl": sl, "n": n, "wr": wc/n*100, "total": total, "pf": pf, "mc": mc, "mp": mp, "mw": mw}


# ====== 测试多个组合 ======
print("Fetching data...\n")

# 先快速跑一遍看各组合大概表现
SLS = [4.60, 5.50, 6.50, 7.50]

combos = [
    ("B only", [("B", sig_b, {"threshold": 1.2})]),
    ("A+B",    [("A", sig_a, {"ratio": 0.70}), ("B", sig_b, {"threshold": 1.2})]),
    ("B+T",    [("T", sig_trend, {}), ("B", sig_b, {"threshold": 1.2})]),
    ("A+B+T",  [("A", sig_a, {"ratio": 0.70}), ("B", sig_b, {"threshold": 1.2}), ("T", sig_trend, {})]),
    ("T only", [("T", sig_trend, {})]),
    ("A only", [("A", sig_a, {"ratio": 0.70})]),
]

print(f"{'Combo':<12} {'SL':>6} {'Trades':>6} {'WR%':>5} {'PF':>5} {'Total':>9}  Breakdown")
print("-" * 85)

best_combo = None; best_total = -99999

for name, cfg in combos:
    for sl in SLS:
        r = run(sl, cfg)
        if r is None: continue
        br = " | ".join(f"{m}:{r['mc'][m]}/${r['mp'][m]:+.0f}" for m in sorted(r['mc']))
        print(f"{name:<12} ${sl:<5.2f} {r['n']:>6} {r['wr']:>4.0f}% {r['pf']:>4.2f} ${r['total']:>+8.2f}  {br}")
        if r['total'] > best_total:
            best_total = r['total']; best_combo = (name, sl, cfg)

# ====== 最优组合调参 ======
print(f"\n{'='*70}")
print(f"Best: {best_combo[0]} SL=${best_combo[1]:.2f} Total=${best_total:+.2f}")
print(f"{'='*70}")

# B 单独调 momentul threshold
print("\nFine-tuning Model B momentum threshold...")
for th in [1.0, 1.1, 1.2, 1.3, 1.4, 1.5]:
    cfg = [("B", sig_b, {"threshold": th})]
    r = run(best_combo[1], cfg)
    if r:
        print(f"  B threshold={th:.1f} | {r['n']:>4} trades | WR={r['wr']:.0f}% | "
              f"PF={r['pf']:.2f} | ${r['total']:+.2f}")

# A 单独调 ratio
print("\nFine-tuning Model A compression ratio...")
for ratio in [0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85]:
    cfg = [("A", sig_a, {"ratio": ratio})]
    r = run(best_combo[1], cfg)
    if r:
        print(f"  A ratio={ratio:.2f} | {r['n']:>4} trades | WR={r['wr']:.0f}% | "
              f"PF={r['pf']:.2f} | ${r['total']:+.2f}")

# ====== 最优组合详细日表 ======
print(f"\n{'='*70}")
name, sl_opt, cfg_opt = best_combo
print(f"FINAL: {name} | SL=${sl_opt:.2f}")
print(f"{'='*70}")

r = run(sl_opt, cfg_opt)
daily = {}
for t_data in r:
    pass  # need trades data with dates

# Rerun with trade details
mt5.initialize(); rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M5, 0, 50000); mt5.shutdown()
df = pd.DataFrame(rates); df['time'] = pd.to_datetime(df['time'], unit='s'); df.set_index('time', inplace=True)
df = df[df.index >= df.index[-1] - timedelta(days=BACKTEST_DAYS)].copy(); df = compute_indicators(df)

until = -1; trades = []
for i in range(200, len(df)):
    if i <= until: continue
    if 1 <= df.index[i].hour < 8: continue
    sig = None
    for name_m, func, kwargs in cfg_opt:
        sig = func(df, i, sl_opt, **kwargs)
        if sig: break
    if sig is None: continue
    res = simulate(sig, df, i)
    if res:
        trades.append({"day": str(df.index[i])[:10], "m": sig['m'], "d": sig['d'],
                       "pnl": res['pnl'], "reason": res['reason']})
        until = res['idx']

daily = {}
for t in trades:
    d = t['day']
    if d not in daily: daily[d] = {"pnl": 0, "n": 0, "w": 0, "l": 0}
    daily[d]["pnl"] += t['pnl']; daily[d]["n"] += 1
    if t['pnl'] > 0: daily[d]["w"] += 1
    else: daily[d]["l"] += 1

print(f"\n{'Date':<12} {'#':>4} {'W':>3} {'L':>3} {'WR%':>5}  {'P&L':>8}  {'Cum':>9}")
print("-" * 65)
cum = 0
for d in sorted(daily):
    dd = daily[d]; cum += dd['pnl']; wl = dd['w']+dd['l']; wr = dd['w']/wl*100 if wl else 0
    print(f"{d:<12} {wl:>4} {dd['w']:>3} {dd['l']:>3} {wr:>4.0f}% "
          f"{dd['pnl']:>+8.2f} {cum:>+9.2f}")
print("-" * 65)

n = len(trades); wc = sum(1 for t in trades if t['pnl'] > 0)
aw = sum(t['pnl'] for t in trades if t['pnl']>0) / max(wc, 1)
al = sum(t['pnl'] for t in trades if t['pnl']<0) / max(n-wc, 1)
pos_days = sum(1 for dd in daily.values() if dd['pnl']>0)
mp = {}; mc = {}
for t in trades:
    m = t['m']; mp[m] = mp.get(m, 0) + t['pnl']; mc[m] = mc.get(m, 0) + 1

print(f"\n  Trades: {n} | WR: {wc/n*100:.0f}% | AW: ${aw:+.2f} | AL: ${al:+.2f}")
print(f"  Profit Factor: {sum(t['pnl'] for t in trades if t['pnl']>0)/max(abs(sum(t['pnl'] for t in trades if t['pnl']<0)),1):.2f}")
print(f"  Total: ${cum:+.2f} | Pos days: {pos_days}/{len(daily)}")
for m in sorted(mc):
    print(f"  Model {m}: {mc[m]} trades, ${mp[m]:+.2f}")
