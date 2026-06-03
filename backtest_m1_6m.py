"""
M1 多月24h回测 — 分批拉数据
"""
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone

TIME_STOP = 8
SL = 7.50
ADX_THRESH = 20
WICK_RATIO = 0.8
TRAILING_LADDER = [(0.5, None), (1.0, 0.5), (1.5, 0.3), (2.0, 0.2), (3.0, 0.1)]

def indicators(df):
    h,l,c = df['high'],df['low'],df['close']
    tr = pd.concat([h-l, abs(h-c.shift(1)), abs(l-c.shift(1))], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()
    up=h-h.shift(1); dn=l.shift(1)-l
    pm=pd.Series(0.0,index=df.index); mm=pd.Series(0.0,index=df.index)
    pm[(up>dn)&(up>0)]=up; mm[(dn>up)&(dn>0)]=dn
    pd_=100*pm.ewm(span=14,adjust=False).mean()/(df['atr14']+1e-10)
    md_=100*mm.ewm(span=14,adjust=False).mean()/(df['atr14']+1e-10)
    df['adx']=(100*abs(pd_-md_)/(pd_+md_+1e-10)).ewm(span=14,adjust=False).mean()
    df['pdi']=pd_; df['mdi']=md_
    for p in [10,20,50,200]: df[f'ema{p}']=c.ewm(span=p,adjust=False).mean()
    df['h20']=h.rolling(20).max(); df['l20']=l.rolling(20).min()
    return df

def ema_bull(r): return r['ema20']>r['ema50']>r['ema200']
def ema_bear(r): return r['ema20']<r['ema50']<r['ema200']

def signal_from_row(df, i):
    row=df.iloc[i]
    if i>=15:
        atr=row['atr14']
        if atr>0:
            for j in range(i-5,i-1):
                if j<0: continue
                bar=df.iloc[j]; body=abs(bar['close']-bar['open'])
                if body<atr: continue
                mh,ml=max(bar['close'],bar['open']),min(bar['close'],bar['open']); rh=mh-ml
                ema_b=row['ema20']>row['ema50']>row['ema200']
                ema_be=row['ema20']<row['ema50']<row['ema200']
                if bar['close']>bar['open'] and ema_b and ml<=row['close']<=mh and row['close']>=mh-rh*0.5:
                    sl=max(row['close']-SL, ml-rh*0.1)
                    return {'d':'LONG','entry':row['close'],'sl':sl,'tp':mh+atr*0.5,'m':'B'}
                if bar['close']<bar['open'] and ema_be and ml<=row['close']<=mh and row['close']<=ml+rh*0.5:
                    sl=min(row['close']+SL, mh+rh*0.1)
                    return {'d':'SHORT','entry':row['close'],'sl':sl,'tp':ml-atr*0.5,'m':'B'}
    if i>=30 and row['adx']>=20:
        prev=df.iloc[i-1]; atr=row['atr14']; ema_zone=(row['ema10']+row['ema20'])/2
        ema_b=row['ema20']>row['ema50']>row['ema200']
        ema_be=row['ema20']<row['ema50']<row['ema200']
        if ema_b and row['pdi']>row['mdi'] and abs(row['low']-ema_zone)<atr*0.6 and row['close']>row['ema20']:
            lw=min(prev['close'],prev['open'])-prev['low']
            if lw>abs(prev['close']-prev['open'])*0.8:
                sl=max(row['close']-SL,row['low']-atr*0.2)
                return {'d':'LONG','entry':row['close'],'sl':sl,'tp':row['h20']+atr*0.5,'m':'T'}
        if ema_be and row['mdi']>row['pdi'] and abs(row['high']-ema_zone)<atr*0.6 and row['close']<row['ema20']:
            uw=prev['high']-max(prev['close'],prev['open'])
            if uw>abs(prev['close']-prev['open'])*0.8:
                sl=min(row['close']+SL,row['high']+atr*0.2)
                return {'d':'SHORT','entry':row['close'],'sl':sl,'tp':row['l20']-atr*0.5,'m':'T'}
    return None

def simulate(sig,df,start):
    d,entry,sl=sig['d'],sig['entry'],sig['sl']
    risk=abs(entry-sl)or 1.0; hpr=0.0; be=False; tdr=999.0; bars=0
    for i in range(start,len(df)):
        r=df.iloc[i]; hi,lo,cl=r['high'],r['low'],r['close']; bars+=1
        if bars>=TIME_STOP:
            pnl=(cl-entry)if d=='LONG'else(entry-cl)
            if pnl<=0: return {'exit':cl,'idx':i,'r':'TIME','pnl':round(pnl,2)}
        if d=='LONG':
            if lo<=sl: return {'exit':sl,'idx':i,'r':'SL','pnl':round(sl-entry,2)}
            hpr=max(hpr,(hi-entry)/risk)
            for th,tr in TRAILING_LADDER:
                if hpr<th:break
                if tr is None:
                    if not be: be=True; sl=max(sl,entry+risk*0.1)
                else: tdr=min(tdr,tr); sl=max(sl,hi-risk*tdr)
        else:
            if hi>=sl: return {'exit':sl,'idx':i,'r':'SL','pnl':round(entry-sl,2)}
            hpr=max(hpr,(entry-lo)/risk)
            for th,tr in TRAILING_LADDER:
                if hpr<th:break
                if tr is None:
                    if not be: be=True; sl=min(sl,entry-risk*0.1)
                else: tdr=min(tdr,tr); sl=min(sl,lo+risk*tdr)
        if i==len(df)-1:
            pnl=(cl-entry)if d=='LONG' else(entry-cl)
            return {'exit':cl,'idx':i,'r':'EOD','pnl':round(pnl,2)}
    return None

# ===== Main =====
print("Fetching multi-month M1 data...")
mt5.initialize()

# Fetch month by month (MT5 limit ~100k bars per request)
months = []
base = datetime(2026, 6, 4)
for m in range(6):  # 6 months back
    end = base - timedelta(days=m*30)
    start = end - timedelta(days=32)  # extra buffer
    try:
        rates = mt5.copy_rates_range("XAUUSD", mt5.TIMEFRAME_M1, start, end)
        if rates is not None and len(rates) > 0:
            df_m = pd.DataFrame(rates)
            months.append(df_m)
            print(f"  {start.strftime('%Y-%m')}: {len(df_m)} bars")
    except Exception as e:
        print(f"  {start.strftime('%Y-%m')}: FAILED ({e})")

mt5.shutdown()

if not months:
    print("No data fetched!")
    exit()

df = pd.concat(months, ignore_index=True)
df = df.drop_duplicates(subset=['time'], keep='last')
df['time'] = pd.to_datetime(df['time'], unit='s')
df = df.sort_values('time').set_index('time')
print(f"\nTotal: {len(df)} bars | {df.index[0]} ~ {df.index[-1]}")

# Keep full range
df = indicators(df)
print(f"After indicators: {len(df)} bars")

# Run backtest
until = -1
trades = []
print("Running backtest...")
for i in range(200, len(df)):
    if i <= until:
        continue
    sig = signal_from_row(df, i)
    if sig is None:
        continue
    res = simulate(sig, df, i)
    if res:
        trades.append({
            "day": str(df.index[i])[:10], "m": sig['m'], "d": sig['d'],
            "pnl": res['pnl'], "r": res['r']
        })
        until = res['idx']

# Monthly summary
monthly = {}
for t in trades:
    mon = t['day'][:7]
    if mon not in monthly:
        monthly[mon] = {"pnl": 0, "n": 0, "w": 0, "l": 0}
    monthly[mon]["pnl"] += t['pnl']
    monthly[mon]["n"] += 1
    if t['pnl'] > 0:
        monthly[mon]["w"] += 1
    else:
        monthly[mon]["l"] += 1

print(f"\n{'Month':<9} {'#':>5} {'W':>4} {'L':>4} {'WR':>5}  {'PnL':>9}  {'Cum':>10}  {'B':>7}  {'T':>7}")
print("-" * 80)
cum = 0
b_total = 0
t_total = 0
b_cnt = 0
t_cnt = 0
for mon in sorted(monthly):
    m = monthly[mon]
    cum += m['pnl']
    wl = m['w'] + m['l']
    wr = m['w'] / wl * 100 if wl else 0
    b_pnl = sum(t['pnl'] for t in trades if t['day'][:7] == mon and t['m'] == 'B')
    t_pnl = sum(t['pnl'] for t in trades if t['day'][:7] == mon and t['m'] == 'T')
    b_total += b_pnl
    t_total += t_pnl
    print(f"{mon:<9} {wl:>5} {m['w']:>4} {m['l']:>4} {wr:>4.0f}% {m['pnl']:>+9.2f} {cum:>+10.2f} {b_pnl:>+7.0f} {t_pnl:>+7.0f}")

n = len(trades)
wc = sum(1 for t in trades if t['pnl'] > 0)
print("-" * 80)
print(f"{'TOTAL':<9} {n:>5} {wc:>4} {n - wc:>4} {wc / max(n, 1) * 100:>4.0f}% {sum(t['pnl'] for t in trades):>+9.2f} {cum:>+10.2f}")

print(f"\n  Total: {n}t | WR: {wc/max(n,1)*100:.0f}% | PF: {sum(t['pnl'] for t in trades if t['pnl']>0)/max(abs(sum(t['pnl'] for t in trades if t['pnl']<0)),1):.2f}")
print(f"  B: {sum(1 for t in trades if t['m']=='B')}t ${sum(t['pnl'] for t in trades if t['m']=='B'):+.2f}")
print(f"  T: {sum(1 for t in trades if t['m']=='T')}t ${sum(t['pnl'] for t in trades if t['m']=='T'):+.2f}")
months_up = sum(1 for mon in monthly if monthly[mon]['pnl'] > 0)
print(f"  Months up: {months_up}/{len(monthly)}")
