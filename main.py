"""
XAUUSD 量化交易系统 — 主循环

架构:
  1. MT5行情采集 (每1秒轮询)
  2. 市场状态识别 (每根新K线更新)
  3. 策略信号生成 (权重化选择模型)
  4. 风控检查
  5. 订单执行 + 移动止损管理
  6. 数据持久化

启动方式:
  python main.py
  python main.py --dry-run  (模拟运行，不下单)
  python main.py --once     (只跑一次信号扫描)
"""

import sys
import time
import signal
import argparse
from datetime import datetime
from typing import Optional, Dict

import pytz

from core.mt5_connector import mt5_connector
from core.regime_detector import (
    detect_regime, MarketRegime, get_strategy_weights, select_model_by_weight
)
from core.strategy_b_m1 import strategy_b_m1_signal
from core.strategy_t_m1 import strategy_t_m1_signal
from core.risk_manager import risk_manager, RiskStatus
from core.order_executor import order_executor, TrailAction
from core.logger import logger
from config.sessions import get_current_session, is_trading_allowed, apply_session_modifier, get_session_info
from data.database import db

BJT = pytz.timezone("Asia/Shanghai")

# 全局运行标志
running = True


def signal_handler(sig, frame):
    global running
    logger.info("收到退出信号，正在安全关闭...")
    running = False


signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)


def get_signal(strategy_model: str, df_m5, df_m1=None) -> Optional[dict]:
    """
    B+T 双模型信号 — M1版本
    返回: {"direction": "LONG"/"SHORT", "entry_price": xxx, "sl": xxx, "confidence": xxx}
    """
    df = df_m1 if df_m1 is not None else df_m5

    if strategy_model == "B":
        signal = strategy_b_m1_signal(df)
        if signal is None:
            return None
        return {
            "direction": signal.direction,
            "entry_price": signal.entry_price,
            "sl": signal.stop_loss,
            "confidence": signal.confidence,
            "signal_obj": signal,
        }
    elif strategy_model == "T":
        signal = strategy_t_m1_signal(df)
        if signal is None:
            return None
        return {
            "direction": signal.direction,
            "entry_price": signal.entry_price,
            "sl": signal.stop_loss,
            "confidence": signal.confidence,
            "signal_obj": signal,
        }
    return None


def execute_signal(signal_data: dict, strategy_model: str,
                   regime: MarketRegime, session_info: dict,
                   dry_run: bool = False) -> bool:
    """
    执行交易信号
    返回: True=成功开仓
    """
    direction = signal_data["direction"]
    entry_price = signal_data["entry_price"]
    sl_price = signal_data["sl"]
    confidence = signal_data["confidence"]

    # 最低置信度过滤
    if confidence < 0.5:
        logger.debug(f"信号置信度{confidence:.2f}<0.5，跳过")
        return False

    comment = f"XAUUSD_{strategy_model}_{direction}_{regime.value}"

    if dry_run:
        logger.info(f"[模拟] {direction} | model={strategy_model} | "
                     f"entry={entry_price} | sl={sl_price} | conf={confidence:.2f}")
        return True

    # 记录交易快照
    snapshots = {
        "regime": regime.value,
        "session": session_info,
        "confidence": confidence,
        "timestamp": datetime.now(BJT).isoformat(),
    }

    # 下单
    result = order_executor.place_order(
        direction=direction,
        entry_price=0,  # 市价
        sl_price=sl_price,
        comment=comment,
    )

    if result is None:
        return False

    # 记录到数据库（入场）
    db.insert_trade({
        "ticket": result["ticket"],
        "direction": direction,
        "strategy_model": strategy_model,
        "session_zone": session_info["session"],
        "market_regime": regime.value,
        "entry_time": result["time"],
        "entry_price": result["entry_price"],
        "volume": result["volume"],
        "stop_loss": sl_price,
        "atr_at_entry": getattr(signal_data.get("signal_obj"), "atr", 0),
        "consecutive_losses_before": risk_manager.consecutive_losses,
        "snapshots": snapshots,
    })

    return True


def monitor_exit_conditions():
    """
    检查已有持仓是否需要退出
    处理: 移动止损更新 / 策略止损触发
    返回: 已退出的持仓列表
    """
    # 获取行情数据用于移动止损更新
    tick = mt5_connector.get_current_tick()
    if tick is None:
        return []

    bid = tick["bid"]
    ask = tick["ask"]

    # 检查新闻收紧
    should_tighten, tighten_distance = risk_manager.should_tighten_trailing()
    if should_tighten:
        # 对所有活跃持仓收紧
        for ticket in order_executor.get_active_tickets():
            pos = order_executor.get_position(ticket)
            if pos:
                trail = order_executor.active_trailing_stops.get(ticket)
                if trail:
                    trail._current_trail_distance_r = tighten_distance

    # 更新移动止损
    updates = order_executor.update_trailing_stops(bid, ask)

    # 检查是否被MT5止损/止盈
    closed = []
    for ticket in order_executor.get_active_tickets():
        pos = order_executor.get_position(ticket)
        if pos is None:
            # 持仓已消失（被止损/止盈/手动平仓）
            closed.append(ticket)
            order_executor.active_trailing_stops.pop(ticket, None)

    # 记录已平仓的交易
    for ticket in closed:
        _record_closed_trade(ticket, "STOP_OUT")

    return updates


def _record_closed_trade(ticket: int, exit_reason: str = "UNKNOWN"):
    """更新数据库中的交易出场信息"""
    # 从最近交易中查找该ticket
    trades = db.get_recent_trades(50)
    for trade in trades:
        if trade["ticket"] == ticket and trade["exit_time"] is None:
            # 更新出场信息
            now = datetime.now(BJT).isoformat()
            entry_price = trade["entry_price"]
            # 这里我们从当前持仓历史中获取（如果仍有的话）
            # 实际平仓价从MT5历史订单中获取
            history = mt5_connector.get_positions()  # 活跃的
            # 如果是历史订单，用 history_orders
            import MetaTrader5 as mt5
            from datetime import timedelta
            history_orders = mt5.history_orders_get(
                ticket=ticket,
            )

            # 简化处理：标记已关闭
            db.conn.execute("""
                UPDATE trades SET exit_time = ?, exit_reason = ?
                WHERE ticket = ? AND exit_time IS NULL
            """, (now, exit_reason, ticket))
            db.conn.commit()
            break


def scan_and_trade(dry_run: bool = False) -> Dict:
    """
    单次扫描: 行情 → 状态识别 → 策略信号 → 风控 → 执行

    返回执行摘要
    """
    now = datetime.now(BJT)
    result = {
        "timestamp": now.isoformat(),
        "action": "NONE",
        "details": {},
    }

    # 1. 检查交易时间
    if not is_trading_allowed(now):
        result["action"] = "SKIP_TIME"
        result["details"]["reason"] = "非交易时间"
        return result

    # 2. 获取行情数据（dry-run 时用模拟数据）
    if dry_run and not mt5_connector.connected:
        from core.mock_data import mock_feed
        df_m1 = mock_feed.generate_m1(count=200)
        df_m5 = mock_feed.generate_m5(count=200, from_m1=df_m1)
    else:
        df_m5 = mt5_connector.get_rates("M5")
        df_m1 = mt5_connector.get_rates("M1")

    if df_m5 is None or df_m1 is None or len(df_m5) < 50 or len(df_m1) < 50:
        result["action"] = "SKIP_DATA"
        result["details"]["reason"] = "行情数据获取失败或数据不足"
        return result

    # 3. 保存OHLC到数据库（每天记录）
    latest_m5 = df_m5.iloc[-1]
    latest_m1 = df_m1.iloc[-1]
    db.insert_ohlc("XAUUSD", "M5", {
        "time": latest_m5.name.isoformat() if hasattr(latest_m5.name, 'isoformat') else str(latest_m5.name),
        "open": float(latest_m5['open']), "high": float(latest_m5['high']),
        "low": float(latest_m5['low']), "close": float(latest_m5['close']),
        "tick_volume": int(latest_m5.get('tick_volume', 0)),
        "spread": int(latest_m5.get('spread', 0)),
    })

    # 4. 市场状态识别
    regime, regime_details = detect_regime(df_m5)
    result["details"]["regime"] = regime.value
    result["details"]["regime_details"] = regime_details

    # 5. 获取时段信息
    session_info = get_session_info(now)
    result["details"]["session"] = session_info

    # 6. 风控检查
    can_trade, risk_status, risk_reason = risk_manager.can_trade()
    if not can_trade:
        result["action"] = "SKIP_RISK"
        result["details"]["risk_reason"] = risk_reason
        return result

    # 检查是否有持仓
    positions = mt5_connector.get_positions()
    if len(positions) > 0:
        can_open, reason = risk_manager.check_positions(len(positions))
        if not can_open:
            result["action"] = "SKIP_POSITION"
            result["details"]["reason"] = reason
            # 但仍然管理已有持仓
            monitor_exit_conditions()
            return result

    # 7. 选择策略模型（按权重随机）
    base_weights = get_strategy_weights(regime)
    adjusted_weights = apply_session_modifier(base_weights, session_info["session"])
    chosen_model = select_model_by_weight(adjusted_weights)

    result["details"]["base_weights"] = base_weights
    result["details"]["adjusted_weights"] = adjusted_weights
    result["details"]["chosen_model"] = chosen_model

    # 8. 获取信号
    signal_data = get_signal(chosen_model, df_m5)
    if signal_data is None:
        result["action"] = "NO_SIGNAL"
        result["details"]["reason"] = f"模型{chosen_model}无信号"
        return result

    result["details"]["signal"] = {
        "direction": signal_data["direction"],
        "entry": signal_data["entry_price"],
        "sl": signal_data["sl"],
        "confidence": signal_data["confidence"],
    }

    # 9. 执行交易
    success = execute_signal(
        signal_data, chosen_model, regime, session_info, dry_run
    )

    if success:
        result["action"] = "TRADE_OPENED"
    else:
        result["action"] = "TRADE_FAILED"

    return result


def main_loop(dry_run: bool = False):
    """主循环"""
    global running

    logger.info("═" * 50)
    logger.info("XAUUSD 量化交易系统 启动")
    logger.info(f"账户: {mt5_connector.MT5_ACCOUNT if hasattr(mt5_connector, 'MT5_ACCOUNT') else '?'}")
    logger.info(f"模式: {'模拟 (不下单)' if dry_run else '实盘'}")
    logger.info("═" * 50)

    # 连接数据库
    db.connect()

    # 连接MT5
    if not dry_run:
        if not mt5_connector.connect():
            logger.error("MT5连接失败，退出")
            return
    else:
        logger.info("模拟模式：跳过MT5连接")

    tick_count = 0
    scan_interval = 1  # 秒
    last_bar_time_m1 = None

    while running:
        try:
            tick_count += 1

            # 检查K线是否更新（新K线=重新扫描策略）
            is_new_bar = mt5_connector.is_bar_closed("M1") if not dry_run else (tick_count % 60 == 0)

            if is_new_bar or tick_count % 3 == 0:  # 每3秒扫描一次
                result = scan_and_trade(dry_run)

                # 打印状态
                action = result["action"]
                if action not in ("NONE",):
                    if action == "NO_SIGNAL":
                        if tick_count % 30 == 0:  # 每30秒报一次心跳
                            logger.info(f"[SCAN] {result.get('details', {}).get('regime', '?')} | "
                                        f"{result.get('details', {}).get('session', {}).get('session', '?')} | no signal")
                    else:
                        logger.info(f"[{action}] {result.get('details', {}).get('regime', '?')} | "
                                    f"{result.get('details', {}).get('session', {}).get('session', '?')}")

            # 管理已有持仓（每次循环都检查）
            if not dry_run and mt5_connector.connected:
                monitor_exit_conditions()

            time.sleep(scan_interval)

        except KeyboardInterrupt:
            break
        except Exception as e:
            logger.error(f"主循环异常: {e}", exc_info=True)
            time.sleep(5)

    # 清理
    logger.info("正在关闭...")
    db.generate_daily_summary()
    db.close()
    if not dry_run:
        mt5_connector.disconnect()
    logger.info("系统已安全退出")


def run_once(dry_run: bool = False):
    """单次扫描模式"""
    db.connect()
    if not dry_run:
        if not mt5_connector.connect():
            logger.error("MT5连接失败")
            return
    else:
        logger.info("模拟模式")

    result = scan_and_trade(dry_run)

    import json
    logger.info(f"扫描结果:\n{json.dumps(result, indent=2, ensure_ascii=False, default=str)}")

    db.close()
    if not dry_run:
        mt5_connector.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="XAUUSD 量化交易系统")
    parser.add_argument("--dry-run", action="store_true", help="模拟运行，不下单")
    parser.add_argument("--once", action="store_true", help="只执行一次信号扫描")
    args = parser.parse_args()

    if args.once:
        run_once(dry_run=args.dry_run)
    else:
        main_loop(dry_run=args.dry_run)
