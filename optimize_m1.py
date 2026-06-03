"""
M1 参数穷举优化 — 30-60天样本外窗口
"""
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import timedelta
from itertools import product

TIME_STOP = 8
TRAILING_LADDER = [(0.5, None), (1.0, 0.5), (1.5, 0.3), (2.0, 0.2), (3.0, 0.1)]

SL_LIST    = [3.50, 5.00, 7.50]
ADX_LIST   = [20, 22, 25]
WICK_LIST  = [0.8, 1.0, 1.2]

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

def sig_b(df, i, SL):
    if i<15: return None
    row=df.iloc[i]; atr=row['atr14']
    for j in range(i-5,i-1):
        if j<0: continue
        bar=df.iloc[j]; body=abs(bar['close']-bar['open'])
        if atr<=0 or body<atr: continue
        mh,ml=max(bar['close'],bar['open']),min(bar['close'],bar['open']); rh=mh-ml
        if bar['close']>bar['open'] and ema_bull(row) and ml<=row['close']<=mh and row['close']>=mh-rh*0.5:
            sl=max(row['close']-SL, ml-rh*0.1)
            return {"d":"LONG","entry":row['close'],"sl":sl,"tp":mh+atr*0.5,"m":"B"}
        if bar['close']<bar['open'] and ema_bear(row) and ml<=row['close']<=mh and row['close']<=ml+rh*0.5:
            sl=min(row['close']+SL, mh+rh*0.1)
            return {"d":"SHORT","entry":row['close'],"sl":sl,"tp":ml-atr*0.5,"m":"B"}
    return None

def sig_t(df, i, SL, ADX_THRESH, WICK_RATIO):
    if i<30: return None
    row=df.iloc[i]; prev=df.iloc[i-1]
    if row['adx']<ADX_THRESH: return None
    atr=row['atr14']; ema_zone=(row['ema10']+row['ema20'])/2
    if ema_bull(row) and row['pdi']>row['mdi'] and abs(row['low']-ema_zone)<atr*0.6 and row['close']>row['ema20']:
        lw=min(prev['close'],prev['open'])-prev['low']
        if lw>abs(prev['close']-prev['open'])*WICK_RATIO:
            return {"d":"LONG","entry":row['close'],"sl":max(row['close']-SL,row['low']-atr*0.2),
                    "tp":row['h20']+atr*0.5,"m":"T"}
    if ema_bear(row) and row['mdi']>row['pdi'] and abs(row['high']-ema_zone)<atr*0.6 and row['close']<row['ema20']:
        uw=prev['high']-max(prev['close'],prev['open'])
        if uw>abs(prev['close']-prev['open'])*WICK_RATIO:
            return {"d":"SHORT","entry":row['close'],"sl":min(row['close']+SL,row['high']+atr*0.2),
                    "tp":row['l20']-atr*0.5,"m":"T"}
    return None

def sim(sig, df, start):
    d,entry,sl,m=sig['d'],sig['entry'],sig['sl'],sig['m']
    risk=abs(entry-sl) or 1.0; hpr=0.0; be=False; tdr=999.0; bars=0
    for i in range(start,len(df)):
        r=df.iloc[i]; hi,lo,cl=r['high'],r['low'],r['close']; bars+=1
        if bars>=TIME_STOP:
            pnl=(cl-entry) if d=="LONG" else (entry-cl)
            if pnl<=0: return {"exit":cl,"idx":i,"r":"TIME","pnl":round(pnl,2)}
        if d=="LONG":
            if lo<=sl: return {"exit":sl,"idx":i,"r":"SL","pnl":round(sl-entry,2)}
            hpr=max(hpr,(hi-entry)/risk)
            for th,tr in TRAILING_LADDER:
                if hpr<th: break
                if tr is None:
                    if not be: be=True; sl=max(sl,entry+risk*0.1)
                else: tdr=min(tdr,tr); sl=max(sl,hi-risk*tdr)
        else:
            if hi>=sl: return {"exit":sl,"idx":i,"r":"SL","pnl":round(entry-sl,2)}
            hpr=max(hpr,(entry-lo)/risk)
            for th,tr in TRAILING_LADDER:
                if hpr<th: break
                if tr is None:
                    if not be: be=True; sl=min(sl,entry-risk*0.1)
                else: tdr=min(tdr,tr); sl=min(sl,lo+risk*tdr)
        if i==len(df)-1: return {"exit":cl,"idx":i,"r":"EOD","pnl":round((cl-entry)if d=="LONG" else(entry-cl),2)}
    return None

def backtest(df, SL, ADX_THRESH, WICK_RATIO):
    until=-1; trades=[]
    for i in range(200,len(df)):
        if i<=until: continue
        if 1<=df.index[i].hour<8: continue
        sig=sig_b(df,i,SL) or sig_t(df,i,SL,ADX_THRESH,WICK_RATIO)
        if sig is None: continue
        res=sim(sig,df,i)
        if res:
            trades.append({"day":str(df.index[i])[:10],"m":sig['m'],"d":sig['d'],
                           "pnl":res['pnl'],"r":res['r']})
            until=res['idx']

    if not trades: return (0,0,0,0,0,0,0,0,0)

    n=len(trades); wc=sum(1 for t in trades if t['pnl']>0)
    total=sum(t['pnl'] for t in trades)
    win_sum=sum(t['pnl'] for t in trades if t['pnl']>0)
    loss_sum=abs(sum(t['pnl'] for t in trades if t['pnl']<0))
    pf=win_sum/max(loss_sum,1)

    daily={}
    for t in trades:
        d=t['day']
        if d not in daily: daily[d]={"pnl":0}
        daily[d]["pnl"]+=t['pnl']
    days_up=sum(1 for dd in daily.values() if dd['pnl']>0)
    worst_day=min(dd['pnl'] for dd in daily.values())
    best_day=max(dd['pnl'] for dd in daily.values())
    n_days=len(daily)

    b_pnl=sum(t['pnl'] for t in trades if t['m']=='B')
    t_pnl=sum(t['pnl'] for t in trades if t['m']=='T')
    b_cnt=sum(1 for t in trades if t['m']=='B')
    t_cnt=sum(1 for t in trades if t['m']=='T')

    return (n,wc,total,pf,days_up,n_days,worst_day,b_pnl+b_cnt*0,t_pnl+t_cnt*0)  # return raw values, format elsewhere

# ===== Main =====
print("M1 Param Optimization — fetching data...")
mt5.initialize()
rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M1, 0, 90000)
mt5.shutdown()

df=pd.DataFrame(rates); df['time']=pd.to_datetime(df['time'],unit='s'); df.set_index('time',inplace=True)
cutoff_end = df.index[-1] - timedelta(days=30)
cutoff_start = df.index[-1] - timedelta(days=60)
df = df[(df.index >= cutoff_start) & (df.index < cutoff_end)].copy()
print(f"Window: {len(df)} bars | {df.index[0]}~{df.index[-1]}")
df = indicators(df)

combos = list(product(SL_LIST, ADX_LIST, WICK_LIST))
print(f"\nTesting {len(combos)} combinations...\n")
print(f"{'SL':>6} {'ADX':>4} {'Wick':>5} {'#':>5} {'WR':>5} {'Total':>9} {'PF':>6} {'Days':>8} {'Worst':>8} {'B_pnl':>8} {'T_pnl':>8}")
print("-"*95)

results = []
for SL, ADX, WICK in combos:
    n, wc, total, pf, days_up, n_days, worst, b_pnl, t_pnl = 0,0,0,0,0,0,0,0,0
    # Run inline
    until=-1; trades=[]
    for i in range(200,len(df)):
        if i<=until: continue
        if 1<=df.index[i].hour<8: continue
        sig=sig_b(df,i,SL) or sig_t(df,i,SL,ADX,WICK)
        if sig is None: continue
        res=sim(sig,df,i)
        if res:
            trades.append({"pnl":res['pnl'],"m":sig['m'],"day":str(df.index[i])[:10]})
            until=res['idx']

    if not trades:
        print(f"{SL:>6.2f} {ADX:>4} {WICK:>5.1f}  {'NO TRADES':^60}")
        results.append((SL,ADX,WICK,0,0,0,0,0,0,0,0,0))
        continue

    n=len(trades); wc=sum(1 for t in trades if t['pnl']>0)
    total=sum(t['pnl'] for t in trades)
    win_sum=sum(t['pnl'] for t in trades if t['pnl']>0)
    loss_sum=abs(sum(t['pnl'] for t in trades if t['pnl']<0))
    pf=win_sum/max(loss_sum,1)

    daily={}
    for t in trades:
        d=t['day']
        if d not in daily: daily[d]={"pnl":0,"n":0}
        daily[d]["pnl"]+=t['pnl']; daily[d]["n"]+=1
    days_up=sum(1 for dd in daily.values() if dd['pnl']>0)
    n_days=len(daily)
    worst=min(dd['pnl'] for dd in daily.values())
    best=max(dd['pnl'] for dd in daily.values())

    b_pnl=sum(t['pnl'] for t in trades if t['m']=='B')
    t_pnl=sum(t['pnl'] for t in trades if t['m']=='T')
    b_cnt=sum(1 for t in trades if t['m']=='B')
    t_cnt=sum(1 for t in trades if t['m']=='T')

    print(f"{SL:>6.2f} {ADX:>4} {WICK:>5.1f} {n:>5} {wc/max(n,1)*100:>4.0f}% {total:>+9.2f} {pf:>6.2f} {days_up:>4}/{n_days:<3} {worst:>+8.2f} {b_pnl:>+8.2f} {t_pnl:>+8.2f}")

    results.append((SL,ADX,WICK,n,wc,total,pf,days_up,n_days,worst,b_pnl,t_pnl,b_cnt,t_cnt))

# Rank by total PnL
results.sort(key=lambda x: x[5], reverse=True)
print(f"\n{'='*95}")
print("TOP 5 by Total PnL:")
print(f"{'SL':>6} {'ADX':>4} {'Wick':>5} {'#':>5} {'WR':>5} {'Total':>9} {'PF':>6} {'Days':>8} {'Worst':>8} {'B_pnl':>8} {'T_pnl':>8}")
print("-"*95)
for r in results[:5]:
    SL,ADX,WICK,n,wc,total,pf,days_up,n_days,worst,b_pnl,t_pnl,b_cnt,t_cnt = r
    print(f"{SL:>6.2f} {ADX:>4} {WICK:>5.1f} {n:>5} {wc/max(n,1)*100:>4.0f}% {total:>+9.2f} {pf:>6.2f} {days_up:>4}/{n_days:<3} {worst:>+8.2f} {b_pnl:>+8.2f} {t_pnl:>+8.2f}")

# Rank by PF
results_pf = sorted(results, key=lambda x: x[6], reverse=True)
print(f"\nTOP 5 by Profit Factor:")
print(f"{'SL':>6} {'ADX':>4} {'Wick':>5} {'#':>5} {'WR':>5} {'Total':>9} {'PF':>6} {'Days':>8} {'Worst':>8}")
print("-"*95)
for r in results_pf[:5]:
    SL,ADX,WICK,n,wc,total,pf,days_up,n_days,worst,b_pnl,t_pnl,b_cnt,t_cnt = r
    print(f"{SL:>6.2f} {ADX:>4} {WICK:>5.1f} {n:>5} {wc/max(n,1)*100:>4.0f}% {total:>+9.2f} {pf:>6.2f} {days_up:>4}/{n_days:<3} {worst:>+8.2f}")

# Rank by worst day (best risk control)
results_risk = sorted(results, key=lambda x: x[9], reverse=True)
print(f"\nTOP 5 by Best Worst-Day:")
print(f"{'SL':>6} {'ADX':>4} {'Wick':>5} {'#':>5} {'WR':>5} {'Total':>9} {'PF':>6} {'Days':>8} {'Worst':>8}")
print("-"*95)
for r in results_risk[:5]:
    SL,ADX,WICK,n,wc,total,pf,days_up,n_days,worst,b_pnl,t_pnl,b_cnt,t_cnt = r
    print(f"{SL:>6.2f} {ADX:>4} {WICK:>5.1f} {n:>5} {wc/max(n,1)*100:>4.0f}% {total:>+9.2f} {pf:>6.2f} {days_up:>4}/{n_days:<3} {worst:>+8.2f}")
