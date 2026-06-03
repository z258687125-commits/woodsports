"""
每日复盘脚本 — Claude 调用此脚本分析当天交易表现
用法: python review_today.py
"""

import sys
sys.path.insert(0, '.')

from data.database import db
from datetime import datetime
import json


def review_today():
    """复盘今天交易"""
    db.connect()

    trade_date = datetime.now().strftime("%Y-%m-%d")

    # 生成每日汇总
    summary = db.generate_daily_summary(trade_date)

    # 获取今日交易记录
    trades = db.get_trades_today()

    # 获取最近7天汇总
    weekly = db.get_summary(7)

    print("=" * 60)
    print(f"📊 XAUUSD 每日复盘 — {trade_date}")
    print("=" * 60)

    if summary is None:
        print("\n⚠️ 今天暂无交易记录")
    else:
        print(f"\n📈 交易统计:")
        print(f"  总交易: {summary.get('total_trades', 0)} 单")
        print(f"  盈利: {summary.get('winning_trades', 0)} | "
              f"亏损: {summary.get('losing_trades', 0)}")
        print(f"  胜率: {summary.get('win_rate', 0):.1f}%")
        print(f"  总盈亏: ${summary.get('total_pnl', 0):.2f}")
        print(f"  盈亏比: {summary.get('profit_factor', 0):.2f}")
        print(f"  平均R: {summary.get('avg_r_per_trade', 0):.3f}")

        print(f"\n📊 各模型表现:")
        print(f"  模型A (压缩突破): ${summary.get('model_a_pnl', 0):.2f}")
        print(f"  模型B (动量回调): ${summary.get('model_b_pnl', 0):.2f}")
        print(f"  模型C (RSI反转):  ${summary.get('model_c_pnl', 0):.2f}")

    print(f"\n📋 今日交易明细:")
    for i, t in enumerate(trades, 1):
        direction_emoji = "🟢" if t['direction'] == 'LONG' else "🔴"
        pnl_emoji = "✅" if (t['profit_loss'] or 0) > 0 else "❌"
        print(f"  {i}. {direction_emoji} {t['strategy_model']} | "
              f"entry={t['entry_price']} | "
              f"pnl=${t['profit_loss'] or 'N/A'} | "
              f"R={t['profit_loss_r'] or 'N/A'} | "
              f"{t['exit_reason'] or 'OPEN'} {pnl_emoji}")

    # 近7天趋势
    if weekly:
        print(f"\n📅 近7日趋势:")
        for w in weekly:
            print(f"  {w['trade_date']} | {w['total_trades']}单 | "
                  f"胜率{w['win_rate']:.0f}% | "
                  f"盈亏${w['total_pnl']:+.2f}")

    print("\n" + "=" * 60)

    db.close()


if __name__ == "__main__":
    review_today()
