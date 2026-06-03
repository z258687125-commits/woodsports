"""
XAUUSD B+T 策略 — 12个月回测 (按月汇总)
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import timedelta

SL = 7.50
TIME_STOP_BARS = 8
TRAILING_LADDER = [(0.5, None), (1.0, 0.5), (1.5, 0.3), (2.0, 0.2), (3.0, 0.1)]


def compute_indicators(df):
    h, l, c = df['high'], df['low'], df['close']
    tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()
    up = h - h.shift(1); dn = l.shift(1) - l
    p_dm = pd.Series(0.0, index=df.index); m_dm = pd.Series(0.0, index=df.index)
    p_dm[(up > dn) & (up > 0)] = up; m_dm[(dn > up) & (dn > 0)] = dn
    p_di = 100 * p_dm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    m_di = 100 * m_dm.ewm(span=14, adjust=False).mean() / (df['atr14'] + 1e-10)
    df['adx'] = (100 * abs(p_di - m_di) / (p_di + m_di + 1e-10)).ewm(span=14, adjust=False).mean()
    df['plus_di'] = p_di; df['minus_di'] = m_di
    for p in [10, 20, 50, 200]:
        df[f'ema{p}'] = c.ewm(span=p, adjust=False).mean()
    df['high20'] = h.rolling(20).max(); df['low20'] = l.rolling(20).min()
    return df


def ema_bull(r): return r['ema20'] > r['ema50'] > r['ema200']
def ema_bear(r): return r['ema20'] < r['ema50'] < r['ema200']


def sig_b(df, i):
    if i < 15: return None
    row = df.iloc[i]; atr = row['atr14']
    for j in range(i-5, i-1):
        if j < 0: continue
        bar = df.iloc[j]; body = abs(bar['close'] - bar['open'])
        if atr <= 0 or body < atr: continue  # threshold=1.0
        mh, ml = max(bar['close'], bar['open']), min(bar['close'], bar['open']); rh = mh - ml
        if bar['close'] > bar['open'] and ema_bull(row) and ml <= row['close'] <= mh \
           and row['close'] >= mh - rh * 0.5:
            sl = max(row['close'] - SL, ml - rh * 0.1)
            return {"d": "LONG", "entry": row['close'], "sl": sl, "tp": mh + atr * 0.5, "m": "B"}
        if bar['close'] < bar['open'] and ema_bear(row) and ml <= row['close'] <= mh \
           and row['close'] <= ml + rh * 0.5:
            sl = min(row['close'] + SL, mh + rh * 0.1)
            return {"d": "SHORT", "entry": row['close'], "sl": sl, "tp": ml - atr * 0.5, "m": "B"}
    return None


def sig_t(df, i):
    if i < 30: return None
    row = df.iloc[i]; prev = df.iloc[i-1]
    if row['adx'] < 25: return None
    atr = row['atr14']
    if ema_bull(row) and row['plus_di'] > row['minus_di']:
        ema_zone = (row['ema10'] + row['ema20']) / 2
        if abs(row['low'] - ema_zone) < atr * 0.6 and row['close'] > row['ema20']:
            p_lw = min(prev['close'], prev['open']) - prev['low']
            if p_lw > abs(prev['close'] - prev['open']) * 1.2:
                sl = max(row['close'] - SL, row['low'] - atr * 0.2)
                return {"d": "LONG", "entry": row['close'], "sl": sl,
                        "tp": row['high20'] + atr * 0.5, "m": "T"}
    if ema_bear(row) and row['minus_di'] > row['plus_di']:
        ema_zone = (row['ema10'] + row['ema20']) / 2
        if abs(row['high'] - ema_zone) < atr * 0.6 and row['close'] < row['ema20']:
            p_uw = prev['high'] - max(prev['close'], prev['open'])
            if p_uw > abs(prev['close'] - prev['open']) * 1.2:
                sl = min(row['close'] + SL, row['high'] + atr * 0.2)
                return {"d": "SHORT", "entry": row['close'], "sl": sl,
                        "tp": row['low20'] - atr * 0.5, "m": "T"}
    return None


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


# ====== 主流程 ======
print("=" * 70)
print("XAUUSD B+T Strategy — 12 Month Backtest")
print(f"SL=${SL:.2f} | TimeStop={TIME_STOP_BARS} bars")
print("=" * 70)

mt5.initialize()
print("Fetching max historical M5 data...")
rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M5, 0, 90000)
mt5.shutdown()

if rates is None or len(rates) == 0:
    print("No data!"); exit()

df = pd.DataFrame(rates); df['time'] = pd.to_datetime(df['time'], unit='s'); df.set_index('time', inplace=True)
print(f"Data: {len(df)} bars | {df.index[0]} ~ {df.index[-1]}\n")
df = compute_indicators(df)

# Run backtest
print("Running...")
until = -1; trades = []
for i in range(200, len(df)):
    if i <= until: continue
    if 1 <= df.index[i].hour < 8: continue
    sig = sig_b(df, i) or sig_t(df, i)
    if sig is None: continue
    res = simulate(sig, df, i)
    if res:
        trades.append({
            "month": str(df.index[i])[:7], "m": sig['m'], "d": sig['d'],
            "pnl": res['pnl'], "reason": res['reason'],
            "entry_time": str(df.index[i]), "entry": round(sig['entry'], 2),
            "exit": round(res['exit'], 2)
        })
        until = res['idx']

# Monthly summary
months = sorted(set(t['month'] for t in trades))
print(f"\n{'Month':<10} {'Trades':>6} {'W':>4} {'L':>4} {'Win%':>6} {'Avg$/T':>7}  "
      f"{'B':>8} {'T':>8}  {'Total':>9}  {'Cum':>9}")
print("-" * 90)

cum = 0; grand_total = 0; grand_n = 0; grand_w = 0
monthly_results = []

for m in months:
    mt = [t for t in trades if t['month'] == m]
    n = len(mt); w = sum(1 for t in mt if t['pnl'] > 0); l = n - w
    total = sum(t['pnl'] for t in mt)
    cum += total
    b_pnl = sum(t['pnl'] for t in mt if t['m'] == 'B')
    t_pnl = sum(t['pnl'] for t in mt if t['m'] == 'T')
    avg = total / n if n else 0
    wr = w / n * 100 if n else 0
    print(f"{m:<10} {n:>6} {w:>4} {l:>4} {wr:>5.0f}% ${avg:>+6.2f}  "
          f"${b_pnl:>+7.2f} ${t_pnl:>+7.2f}  ${total:>+8.2f}  ${cum:>+9.2f}")
    monthly_results.append({"month": m, "n": n, "w": w, "l": l, "total": total, "cum": cum})
    grand_total += total; grand_n += n; grand_w += w

print("-" * 90)
print(f"{'TOTAL':<10} {grand_n:>6} {grand_w:>4} {grand_n-grand_w:>4} "
      f"{grand_w/max(grand_n,1)*100:>5.0f}% "
      f"${grand_total/max(grand_n,1):>+6.2f}                      ${grand_total:>+8.2f}")

# Stats
b_total = sum(t['pnl'] for t in trades if t['m'] == 'B')
t_total = sum(t['pnl'] for t in trades if t['m'] == 'T')
b_n = sum(1 for t in trades if t['m'] == 'B')
t_n = sum(1 for t in trades if t['m'] == 'T')
b_w = sum(1 for t in trades if t['m'] == 'B' and t['pnl'] > 0)
t_w = sum(1 for t in trades if t['m'] == 'T' and t['pnl'] > 0)

print(f"\n{'='*60}")
print(f"  Model B: {b_n:>4} trades | {b_w/max(b_n,1)*100:.0f}% WR | ${b_total:+.2f}")
print(f"  Model T: {t_n:>4} trades | {t_w/max(t_n,1)*100:.0f}% WR | ${t_total:+.2f}")
print(f"  Total:   {grand_n:>4} trades | {grand_w/max(grand_n,1)*100:.0f}% WR | ${grand_total:+.2f}")
print(f"  Profit factor: {sum(t['pnl'] for t in trades if t['pnl']>0)/max(abs(sum(t['pnl'] for t in trades if t['pnl']<0)),1):.2f}")
print(f"  Months profitable: {sum(1 for r in monthly_results if r['total']>0)}/{len(monthly_results)}")

# Monthly bar chart
print(f"\n  Monthly P&L:")
max_pnl = max(abs(r['total']) for r in monthly_results) if monthly_results else 1
for r in monthly_results:
    bar_len = int(abs(r['total']) / max_pnl * 30)
    bar = "#" * bar_len
    sign = "+" if r['total'] >= 0 else "-"
    print(f"  {r['month']}  ${r['total']:>+8.2f}  {sign}{bar}")

# Exit reason breakdown
er = {}
for t in trades:
    r = t['reason']
    if r not in er: er[r] = {"n": 0, "pnl": 0}
    er[r]["n"] += 1; er[r]["pnl"] += t['pnl']
print(f"\n  Exit reasons:")
for r, v in er.items():
    print(f"    {r:<6}: {v['n']:>5} trades, ${v['pnl']:+.2f}")
print(f"{'='*60}")
