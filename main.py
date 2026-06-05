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
    返回: {"direction": "LONG"/"SHORT", "entry_price": xxx, "sl": xxx, "tp": xxx, "confidence": xxx}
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
            "tp": getattr(signal, 'take_profit', 0) or 0,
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
            "tp": getattr(signal, 'take_profit', 0) or 0,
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
    tp_price = signal_data.get("tp", 0) or 0
    confidence = signal_data["confidence"]

    # 实盘滑点缓冲：技术止损位外扩
    from config.settings import SL_SLIPPAGE
    if direction.upper() == "LONG":
        sl_price = round(sl_price - SL_SLIPPAGE, 2)
    else:
        sl_price = round(sl_price + SL_SLIPPAGE, 2)

    # 最低置信度过滤
    if confidence < 0.5:
        logger.debug(f"信号置信度{confidence:.2f}<0.5，跳过")
        return False

    # 震荡市提高门槛
    if regime == MarketRegime.RANGING and confidence < 0.65:
        logger.debug(f"震荡市置信度{confidence:.2f}<0.65，跳过")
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
        tp_price=tp_price,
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


# 时间止损追踪: ticket → {"open_time": datetime, "bars_held": int}
_position_open_times: Dict[int, Dict] = {}
# 最近平仓信息: 用于避免同向秒开，但允许反手
_last_close_info = None  # {"direction": "LONG"/"SHORT", "bar_time": xxx}


def monitor_exit_conditions():
    """
    检查已有持仓是否需要退出
    处理: 移动止损更新 / 时间止损 / 检测MT5止损止盈
    返回: 已退出的持仓列表
    """
    tick = mt5_connector.get_current_tick()
    if tick is None:
        return []

    bid = tick["bid"]
    ask = tick["ask"]

    # 检查新闻收紧
    should_tighten, tighten_distance = risk_manager.should_tighten_trailing()
    if should_tighten:
        for ticket in order_executor.get_active_tickets():
            pos = order_executor.get_position(ticket)
            if pos:
                trail = order_executor.active_trailing_stops.get(ticket)
                if trail:
                    trail._current_trail_distance_r = tighten_distance

    # 更新移动止损
    updates = order_executor.update_trailing_stops(bid, ask)

    # ---- 时间止损检查（按M1 K线计数 + 市场状态动态阈值）----
    from config.settings import TIME_STOP_BARS, TIME_STOP_BARS_TREND, TIME_STOP_BARS_RANGE
    global _last_close_info

    # 只取一次M1数据，复用给所有持仓
    df_m1_for_ts = mt5_connector.get_rates("M1")
    latest_bar_time = df_m1_for_ts.index[-1] if df_m1_for_ts is not None and len(df_m1_for_ts) > 0 else None

    for ticket in list(order_executor.get_active_tickets()):
        pos = order_executor.get_position(ticket)
        if pos is None:
            continue

        if ticket not in _position_open_times:
            _position_open_times[ticket] = {"open_time": datetime.now(BJT), "last_bar_time": None}

        last = _position_open_times[ticket].get("last_bar_time")
        if latest_bar_time is not None and last is not None and latest_bar_time != last:
            _position_open_times[ticket]["bars_held"] = _position_open_times[ticket].get("bars_held", 0) + 1
        _position_open_times[ticket]["last_bar_time"] = latest_bar_time

        bars_held = _position_open_times[ticket].get("bars_held", 0)

        # 按市场状态选时间止损阈值
        current_regime = getattr(mt5_connector, '_last_regime', 'RANGING') or 'RANGING'
        if current_regime in ("TRENDING_UP", "TRENDING_DOWN"):
            ts_bars = TIME_STOP_BARS_TREND
        elif current_regime == "RANGING":
            ts_bars = TIME_STOP_BARS_RANGE
        else:
            ts_bars = TIME_STOP_BARS

        # 时间止损: 持仓超过N根M1 K线且未盈利 → 退出
        if bars_held >= ts_bars and pos["profit"] <= 0:
            logger.info(f"[时间止损] ticket={ticket} | 持仓{bars_held}根K线未盈利 | 强制平仓")
            closed_dir = pos.get("direction", "")
            success = order_executor.close_position(ticket)
            if success:
                _last_close_info = {"direction": closed_dir, "bar_time": latest_bar_time}
                _record_closed_trade(ticket, "TIME_STOP")
                _position_open_times.pop(ticket, None)
                order_executor.active_trailing_stops.pop(ticket, None)

    # 检查是否被MT5止损/止盈
    closed = []
    for ticket in order_executor.get_active_tickets():
        pos = order_executor.get_position(ticket)
        if pos is None:
            # 从 trailing stop 取方向（position 已消失但 trail 还在）
            trail = order_executor.active_trailing_stops.get(ticket)
            closed_dir = trail.direction if trail else ""
            closed.append((ticket, closed_dir))
            order_executor.active_trailing_stops.pop(ticket, None)
            _position_open_times.pop(ticket, None)

    for ticket, closed_dir in closed:
        _last_close_info = {"direction": closed_dir, "bar_time": latest_bar_time}
        _record_closed_trade(ticket, "STOP_OUT")

    return updates


def _record_closed_trade(ticket: int, exit_reason: str = "UNKNOWN"):
    """更新数据库中的交易出场信息（含成交价和盈亏）"""
    try:
        import MetaTrader5 as mt5
        from datetime import timedelta

        # 从历史成交获取实际平仓价（用position=不是ticket=）
        history = mt5.history_deals_get(position=ticket)
        exit_price = None
        profit = None
        if history and len(history) > 0:
            for deal in history:
                if deal.entry == 1:  # entry=1 means exit deal
                    exit_price = deal.price
                    profit = deal.profit
                    break
            # 如果没找到entry=1，用最后一笔
            if exit_price is None:
                exit_price = history[-1].price
                profit = history[-1].profit

        now = datetime.now(BJT).isoformat()
        if exit_price is not None:
            db.conn.execute("""
                UPDATE trades SET exit_time = ?, exit_price = ?, profit_loss = ?, exit_reason = ?
                WHERE ticket = ? AND exit_time IS NULL
            """, (now, exit_price, profit, exit_reason, ticket))
        else:
            db.conn.execute("""
                UPDATE trades SET exit_time = ?, exit_reason = ?
                WHERE ticket = ? AND exit_time IS NULL
            """, (now, exit_reason, ticket))
        db.conn.commit()
    except Exception as e:
        logger.warning(f"记录平仓失败 ticket={ticket}: {e}")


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

    # 4. 市场状态识别（用闭合K线，与回测一致）
    # 去掉当前未闭合的最后一根K线
    df_m5_closed = df_m5.iloc[:-1] if len(df_m5) > 1 else df_m5
    df_m1_closed = df_m1.iloc[:-1] if len(df_m1) > 1 else df_m1
    regime, regime_details = detect_regime(df_m5_closed)
    mt5_connector._last_regime = regime.value  # 共享给止损逻辑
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

    # 8. 平仓后过滤: 同一K线内禁止同向重开，但反手放行
    global _last_close_info
    if _last_close_info is not None and df_m1 is not None and len(df_m1) > 0:
        current_bar = df_m1.index[-1]
        if current_bar != _last_close_info["bar_time"]:
            _last_close_info = None

    signal_data = get_signal(chosen_model, df_m5_closed, df_m1_closed)

    if signal_data is not None and _last_close_info is not None:
        if signal_data["direction"] == _last_close_info["direction"]:
            result["action"] = "SKIP_REENTRY"
            result["details"]["reason"] = f"同向{signal_data['direction']}刚平仓，等待新确认"
            return result
        else:
            logger.info(f"[反手] {_last_close_info['direction']} → {signal_data['direction']} 趋势可能反转")
            _last_close_info = None
    if signal_data is None:
        result["action"] = "NO_SIGNAL"
        result["details"]["reason"] = f"模型{chosen_model}无信号"
        return result

    result["details"]["signal"] = {
        "direction": signal_data["direction"],
        "entry": signal_data["entry_price"],
        "sl": signal_data["sl"],
        "tp": signal_data.get("tp", 0),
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

    # 防止重复启动
    import tempfile, os as _os
    lock_file = _os.path.join(tempfile.gettempdir(), "xauusd_trading.lock")
    if _os.path.exists(lock_file):
        try:
            with open(lock_file) as f:
                old_pid = f.read().strip()
            # 检查旧进程是否还活着
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x0400, False, int(old_pid))
            if handle:
                kernel32.CloseHandle(handle)
                # 进程还在跑，拒绝重复启动
                print(f"[提示] B+T 交易系统已在运行中，无需重复启动")
                print(f"        两个模型同时工作，一个窗口就够了")
                return
            else:
                # 进程已死，清理锁文件
                _os.remove(lock_file)
        except Exception:
            try:
                _os.remove(lock_file)
            except Exception:
                pass
    with open(lock_file, "w") as f:
        f.write(str(_os.getpid()))

    try:
        _main_loop_inner(dry_run)
    finally:
        try:
            _os.remove(lock_file)
        except Exception:
            pass


def _main_loop_inner(dry_run: bool = False):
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
    scan_interval = 0.5  # 秒（高频轮询K线闭合时刻）
    last_bar_time_m1 = None  # 避免同一根K线重复扫描
    scan_count = 0  # 心跳计数器

    while running:
        try:
            tick_count += 1

            # 只在K线闭合瞬间扫描（新K线第0-2秒 = 上一根刚闭合）
            is_new_bar = mt5_connector.is_bar_closed("M1") if not dry_run else (tick_count % 60 == 0)

            if is_new_bar:
                # 防止同一闭合瞬间重复扫描
                current_bar_time = mt5_connector.get_rates("M1") if not dry_run else None
                current_bar_time = current_bar_time.index[-1] if current_bar_time is not None and len(current_bar_time) > 0 else tick_count

                if last_bar_time_m1 is None or current_bar_time != last_bar_time_m1:
                    last_bar_time_m1 = current_bar_time
                    result = scan_and_trade(dry_run)
                    scan_count += 1

                    action = result["action"]
                    if action not in ("NONE",):
                        if action == "NO_SIGNAL":
                            if scan_count % 5 == 0:  # 每5根K线报一次心跳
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
