"""
每日复盘脚本 — B+T M1 24h
用法: python review_today.py
"""
import sys
sys.path.insert(0, '.')
from data.database import db
from datetime import datetime

def review_today():
    db.connect()
    today = datetime.now().strftime("%Y-%m-%d")
    summary = db.generate_daily_summary(today)
    trades = db.get_trades_today()
    weekly = db.get_summary(7)

    print("=" * 60)
    print(f"  XAUUSD B+T M1  -  {today}")
    print("=" * 60)

    if summary is None:
        print("\n  Today: No trades yet")
    else:
        print(f"""
  Trades: {summary.get('total_trades', 0)}
  Wins:   {summary.get('winning_trades', 0)}  |  Losses: {summary.get('losing_trades', 0)}
  WR:     {summary.get('win_rate', 0):.1f}%
  PnL:    ${summary.get('total_pnl', 0):.2f}
  PF:     {summary.get('profit_factor', 0):.2f}
  Avg R:  {summary.get('avg_r_per_trade', 0):.3f}
""")
        b_pnl = summary.get('model_b_pnl', 0) or 0
        t_pnl = summary.get('model_c_pnl', 0) or 0  # C column used for T
        print(f"  Model B: ${b_pnl:+.2f}  |  Model T: ${t_pnl:+.2f}")

    print(f"\n  Trade Details:")
    if not trades:
        print("  (none)")
    for i, t in enumerate(trades, 1):
        d = "LONG " if t.get('direction') == 'LONG' else "SHORT"
        pnl = t.get('profit_loss') or 0
        e = "WIN " if pnl > 0 else "LOSS"
        print(f"  {i}. {d} {t.get('strategy_model','?')} | "
              f"entry={t.get('entry_price','?')} | "
              f"pnl=${pnl:+.2f} | {t.get('exit_reason','OPEN')} | {e}")

    if weekly:
        print(f"\n  Last 7 Days:")
        for w in weekly:
            print(f"  {w.get('trade_date','?')} | {w.get('total_trades',0)}t | "
                  f"WR={w.get('win_rate',0):.0f}% | PnL=${w.get('total_pnl',0):+.2f}")

    print("\n" + "=" * 60)
    db.close()

if __name__ == "__main__":
    review_today()
