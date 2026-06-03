"""
Debug Model A — 看压缩检测每一步的通过率
"""
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import timedelta

mt5.initialize()
rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M5, 0, 50000)
df = pd.DataFrame(rates)
df['time'] = pd.to_datetime(df['time'], unit='s')
df.set_index('time', inplace=True)
df = df[df.index >= df.index[-1] - timedelta(days=90)].copy()
mt5.shutdown()

# 指标
h, l, c = df['high'], df['low'], df['close']
tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
df['atr14'] = tr.ewm(span=14, adjust=False).mean()
df['vol_avg20'] = df['tick_volume'].rolling(20).mean()
df['vol_spike'] = df['tick_volume'] / (df['vol_spike'] if 'vol_spike' in df else df['vol_avg20'] + 1e-10)

# 扫描
checks = {"total_bars": 0, "compression_pass": 0, "volume_pass": 0, "body_pass": 0,
          "long_signal": 0, "short_signal": 0, "ema_ok_long": 0, "ema_ok_short": 0,
          "ratio_samples": []}

for i in range(35, len(df)):
    checks["total_bars"] += 1
    recent = df.iloc[i-9:i+1]; ref = df.iloc[i-29:i-9]
    if len(ref) < 10: continue
    ar = (recent['high'] - recent['low']).mean()
    arf = (ref['high'] - ref['low']).mean()
    if arf <= 0: continue
    ratio = ar / arf
    checks["ratio_samples"].append(ratio)

    if ratio >= 0.70: continue  # 卡1: 压缩比
    checks["compression_pass"] += 1

    row = df.iloc[i]
    if row['vol_spike'] < 0.8: continue  # 卡2: 成交量
    checks["volume_pass"] += 1

    body = abs(row['close'] - row['open'])
    if body <= row['atr14'] * 0.3: continue  # 卡3: K线实体
    checks["body_pass"] += 1

    ch, cl = recent['high'].max(), recent['low'].min()
    ema20, ema50 = row['ema20'] if 'ema20' in row else c.ewm(span=20, adjust=False).mean().iloc[i], \
                   row['ema50'] if 'ema50' in row else c.ewm(span=50, adjust=False).mean().iloc[i]

    # Long
    if row['close'] > ch:
        checks["long_signal"] += 1
    # Short
    if row['close'] < cl:
        checks["short_signal"] += 1

# 输出
print("=" * 60)
print(f"Model A Debug — {df.index[0]} ~ {df.index[-1]}")
print("=" * 60)
print(f"  Total M5 bars scanned:  {checks['total_bars']}")
print(f"  -> Compression (<0.70):  {checks['compression_pass']} ({checks['compression_pass']/max(checks['total_bars'],1)*100:.1f}%)")
print(f"  -> Volume spike (>0.8):  {checks['volume_pass']} ({checks['volume_pass']/max(checks['compression_pass'],1)*100:.1f}% of compressed)")
print(f"  -> Body > 0.3*ATR:       {checks['body_pass']} ({checks['body_pass']/max(checks['volume_pass'],1)*100:.1f}% of volume)")
print(f"  -> Long breakout:        {checks['long_signal']}")
print(f"  -> Short breakout:       {checks['short_signal']}")

if checks['ratio_samples']:
    ratios = pd.Series(checks['ratio_samples'])
    print(f"\n  Compression ratio distribution:")
    print(f"    Min:     {ratios.min():.3f}")
    print(f"    5%:      {ratios.quantile(0.05):.3f}")
    print(f"    25%:     {ratios.quantile(0.25):.3f}")
    print(f"    Median:  {ratios.median():.3f}")
    print(f"    75%:     {ratios.quantile(0.75):.3f}")
    print(f"    Max:     {ratios.max():.3f}")
    below_055 = (ratios < 0.55).sum()
    below_070 = (ratios < 0.70).sum()
    print(f"    < 0.55:  {below_055} ({below_055/len(ratios)*100:.1f}%)")
    print(f"    < 0.70:  {below_070} ({below_070/len(ratios)*100:.1f}%)")

# 看具体一个压缩信号的例子
print(f"\n  Recent 5 compression ratio values:")
for i in range(len(ratios)-5, len(ratios)):
    pass
recent_ratios = ratios.tail(10)
for idx, val in recent_ratios.items():
    print(f"    idx={idx}: ratio={val:.4f}")

print(f"\n  === DIAGNOSIS ===")
if checks['compression_pass'] == 0:
    print("  PROBLEM: 0 bars passed compression test (<0.70)")
    print("  FIX: Raise threshold from 0.70 to higher value")
elif checks['volume_pass'] == 0:
    print("  PROBLEM: Volume spike filter kills everything")
    print("  FIX: Remove or lower volume filter")
elif checks['body_pass'] == 0:
    print("  PROBLEM: Body > 0.3*ATR too strict")
    print("  FIX: Lower to 0.2 or 0.15")
elif checks['long_signal'] + checks['short_signal'] == 0:
    print("  PROBLEM: No breakouts detected despite passing all filters")
    print("  FIX: Check breakout detection logic")
else:
    print(f"  OK: {checks['long_signal']+checks['short_signal']} signals generated!")
    print(f"  They might be filtered by EMA/time constraints in backtest")
print("=" * 60)
