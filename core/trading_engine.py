"""
交易引擎 — 可嵌入GUI的主循环
不依赖main.py的全局变量，线程安全
"""

import time
import threading
from datetime import datetime
from typing import Optional, Dict, Callable

import pytz
import pandas as pd

from core.mt5_connector import mt5_connector
from core.regime_detector import detect_regime, MarketRegime, get_strategy_weights, select_model_by_weight
from core.strategy_b_m1 import strategy_b_m1_signal
from core.strategy_t_m1 import strategy_t_m1_signal
from core.risk_manager import risk_manager
from core.order_executor import order_executor
from core.logger import logger
from config.sessions import is_trading_allowed, apply_session_modifier, get_session_info
from config.settings import TIME_STOP_BARS, TIME_STOP_BARS_TREND, TIME_STOP_BARS_RANGE
from data.database import db

BJT = pytz.timezone("Asia/Shanghai")


class TradingEngine:
    """嵌入式交易引擎 — 在后台线程运行，回调到GUI"""

    def __init__(self):
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._log_callback: Optional[Callable] = None
        self._state_callback: Optional[Callable] = None

        # 时间止损追踪
        self._position_open_times: Dict[int, Dict] = {}
        self._last_close_info = None
        self.regime = "RANGING"  # 当前市场状态，默认震荡
        self._last_bar_time = None

    def set_callbacks(self, log: Callable = None, state: Callable = None):
        self._log_callback = log
        self._state_callback = state

    def _log(self, msg: str):
        if self._log_callback:
            self._log_callback(msg)
        logger.info(msg)

    def _emit_state(self, **kwargs):
        if self._state_callback:
            self._state_callback(kwargs)

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------
    def start(self, dry_run: bool = False) -> bool:
        if self.running:
            return False
        self.running = True
        db.connect()
        self._thread = threading.Thread(target=self._loop, args=(dry_run,), daemon=True)
        self._thread.start()
        return True

    def stop(self):
        self.running = False
        self._log("交易引擎已停止")
        try:
            db.generate_daily_summary()
            db.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------
    def _loop(self, dry_run: bool):
        # 每个线程必须独立初始化MT5
        import MetaTrader5 as mt5
        if not mt5.initialize():
            self._log("引擎线程MT5初始化失败")
            self.running = False
            return

        self._log("交易引擎已启动 — M1 B+T 策略运行中")
        scan_count = 0

        try:
            self._loop_inner(dry_run)
        finally:
            self.running = False
            self._log("交易引擎已停止")

    def _loop_inner(self, dry_run: bool):
        scan_count = 0
        self._guard_tick = 0

        while self.running:
            try:
                # 仅在K线闭合瞬间扫描（新K线前2秒）
                is_new_bar = mt5_connector.is_bar_closed("M1")

                if is_new_bar:
                    df_m1 = mt5_connector.get_rates("M1")
                    if df_m1 is not None and len(df_m1) > 0:
                        current_bar_time = df_m1.index[-1]
                        if self._last_bar_time is None or current_bar_time != self._last_bar_time:
                            self._last_bar_time = current_bar_time
                            result = self._scan_and_trade(dry_run)
                            scan_count += 1

                            action = result.get("action", "?")
                            details = result.get("details", {})
                            if action not in ("NONE",):
                                regime = details.get("regime", "?")
                                if action == "NO_SIGNAL":
                                    if scan_count % 5 == 0:
                                        self._log(f"[扫描] {regime} | 无信号")
                                else:
                                    self._log(f"[{action}] {regime} | {details.get('reason', '')}")

                # 持续管理持仓
                if not dry_run and mt5_connector.connected:
                    self._monitor_exits()

                time.sleep(0.5)

            except Exception as e:
                self._log(f"引擎异常: {e}")
                time.sleep(5)

    # ------------------------------------------------------------------
    # 信号 & 开仓
    # ------------------------------------------------------------------
    def _scan_and_trade(self, dry_run: bool = False) -> Dict:
        now = datetime.now(BJT)
        result = {"timestamp": now.isoformat(), "action": "NONE", "details": {}}

        if not is_trading_allowed(now):
            result["action"] = "SKIP_TIME"
            return result

        df_m5 = mt5_connector.get_rates("M5")
        df_m1 = mt5_connector.get_rates("M1")
        if df_m5 is None or df_m1 is None or len(df_m5) < 50 or len(df_m1) < 50:
            result["action"] = "SKIP_DATA"
            return result

        # 用闭合K线（去掉最后一根未完成）
        df_m5_c = df_m5.iloc[:-1] if len(df_m5) > 1 else df_m5
        df_m1_c = df_m1.iloc[:-1] if len(df_m1) > 1 else df_m1

        regime, regime_details = detect_regime(df_m5_c)
        self.regime = regime.value
        result["details"]["regime"] = regime.value
        session_info = get_session_info(now)
        result["details"]["session"] = session_info

        can_trade, _, reason = risk_manager.can_trade()
        if not can_trade:
            result["action"] = "SKIP_RISK"
            result["details"]["reason"] = reason
            return result

        positions = mt5_connector.get_positions()
        if len(positions) > 0:
            can_open, reason = risk_manager.check_positions(len(positions))
            if not can_open:
                result["action"] = "SKIP_POSITION"
                result["details"]["reason"] = reason
                return result

        # 平仓后过滤：同一K线禁止同向重开，反手放行
        if self._last_close_info is not None and len(df_m1) > 0:
            current_bar = df_m1.index[-1]
            if current_bar != self._last_close_info["bar_time"]:
                self._last_close_info = None

        base_weights = get_strategy_weights(regime)
        adjusted = apply_session_modifier(base_weights, session_info["session"])
        model = select_model_by_weight(adjusted)
        result["details"]["chosen_model"] = model

        signal_data = self._get_signal(model, df_m1_c)
        if signal_data is None:
            result["action"] = "NO_SIGNAL"
            result["details"]["reason"] = f"模型{model}无信号"
            return result

        if self._last_close_info is not None:
            if signal_data["direction"] == self._last_close_info["direction"]:
                result["action"] = "SKIP_REENTRY"
                result["details"]["reason"] = f"同向{signal_data['direction']}刚平仓，等待新确认"
                return result
            else:
                self._log(f"[反手] {self._last_close_info['direction']} → {signal_data['direction']}")
                self._last_close_info = None

        # 震荡市过滤：置信度门槛提高到0.65
        if regime == MarketRegime.RANGING and signal_data["confidence"] < 0.65:
            result["action"] = "SKIP_RANGE"
            result["details"]["reason"] = f"震荡市置信度{signal_data['confidence']:.2f}<0.65"
            return result

        if dry_run:
            result["action"] = "TRADE_OPENED"
            self._log(f"[模拟] {signal_data['direction']} | {model} | conf={signal_data['confidence']:.2f}")
            return result

        result_data = self._execute_signal(signal_data, model, regime, session_info)
        result["action"] = "TRADE_OPENED" if result_data else "TRADE_FAILED"
        return result

    @staticmethod
    def _get_signal(model: str, df_m1):
        if model == "B":
            sig = strategy_b_m1_signal(df_m1)
        else:
            sig = strategy_t_m1_signal(df_m1)
        if sig is None:
            return None
        return {
            "direction": sig.direction,
            "entry_price": sig.entry_price,
            "sl": sig.stop_loss,
            "tp": getattr(sig, 'take_profit', 0) or 0,
            "confidence": sig.confidence,
            "signal_obj": sig,
        }

    @staticmethod
    def _execute_signal(signal_data, model, regime, session_info) -> Optional[Dict]:
        direction = signal_data["direction"]
        sl = signal_data["sl"]
        tp = signal_data.get("tp", 0) or 0

        # 实盘滑点缓冲
        from config.settings import SL_SLIPPAGE
        if direction.upper() == "LONG":
            sl = round(sl - SL_SLIPPAGE, 2)
        else:
            sl = round(sl + SL_SLIPPAGE, 2)

        result = order_executor.place_order(
            direction=direction, entry_price=0,
            sl_price=sl, tp_price=tp,
            comment=f"XAUUSD_{model}_{direction}_{regime.value}"
        )
        if result is None:
            return None

        try:
            db.connect()
            db.insert_trade({
                "ticket": result["ticket"],
                "direction": direction,
                "strategy_model": model,
                "session_zone": session_info["session"],
                "market_regime": regime.value,
                "entry_time": result["time"],
                "entry_price": result["entry_price"],
                "volume": result["volume"],
                "stop_loss": sl,
                "atr_at_entry": getattr(signal_data.get("signal_obj"), "atr", 0),
                "consecutive_losses_before": risk_manager.consecutive_losses,
            })
        except Exception:
            pass

        return result

    # ------------------------------------------------------------------
    # 持仓管理
    # ------------------------------------------------------------------
    def _monitor_exits(self):
        self._guard_tick += 1

        # 每30秒检查：DB里标记为持仓中但MT5已平仓的，补写入库
        if self._guard_tick % 60 == 0:
            self._reconcile_db()

        tick = mt5_connector.get_current_tick()
        if tick is None:
            return
        bid, ask = tick["bid"], tick["ask"]

        order_executor.update_trailing_stops(bid, ask)

        # 时间止损
        df_m1 = mt5_connector.get_rates("M1")
        latest_bar = df_m1.index[-1] if df_m1 is not None and len(df_m1) > 0 else None

        for ticket in list(order_executor.get_active_tickets()):
            pos = order_executor.get_position(ticket)
            if pos is None:
                continue

            if ticket not in self._position_open_times:
                self._position_open_times[ticket] = {"bars_held": 0, "last_bar": None}

            rec = self._position_open_times[ticket]
            if latest_bar is not None and rec["last_bar"] is not None and latest_bar != rec["last_bar"]:
                rec["bars_held"] += 1
            rec["last_bar"] = latest_bar

            # 按市场状态选时间止损阈值
            if self.regime in ("TRENDING_UP", "TRENDING_DOWN"):
                ts_bars = TIME_STOP_BARS_TREND  # 趋势放长
            elif self.regime == "RANGING":
                ts_bars = TIME_STOP_BARS_RANGE   # 震荡缩短
            else:
                ts_bars = TIME_STOP_BARS          # 默认

            if rec["bars_held"] >= ts_bars and pos.get("profit", 0) <= 0:
                closed_dir = pos.get("direction", "")
                if order_executor.close_position(ticket):
                    self._log(f"[时间止损] ticket={ticket} | {rec['bars_held']}根K线未盈利")
                    self._record_close(ticket, closed_dir, "TIME_STOP", latest_bar)
                    self._position_open_times.pop(ticket, None)
                    order_executor.active_trailing_stops.pop(ticket, None)

        # 检测MT5止损/止盈
        for ticket in list(order_executor.get_active_tickets()):
            if order_executor.get_position(ticket) is None:
                trail = order_executor.active_trailing_stops.get(ticket)
                closed_dir = trail.direction if trail else ""
                self._record_close(ticket, closed_dir, "STOP_OUT", latest_bar)
                order_executor.active_trailing_stops.pop(ticket, None)
                self._position_open_times.pop(ticket, None)

    def _reconcile_db(self):
        """同步DB：查出MT5已平仓但DB显示持仓中的记录，补全盈亏"""
        try:
            import MetaTrader5 as mt5
            positions = mt5.positions_get(symbol="XAUUSD")
            open_tickets = {p.ticket for p in positions} if positions else set()
            db.connect()
            db_open = db.conn.execute('SELECT ticket FROM trades WHERE exit_time IS NULL').fetchall()
            fixed = 0
            for row in db_open:
                if row['ticket'] not in open_tickets:
                    # 从MT5历史查盈亏
                    exit_price = None
                    profit = None
                    deals = mt5.history_deals_get(position=row['ticket'])
                    if deals:
                        for d in deals:
                            if d.entry == 1:
                                exit_price = d.price
                                profit = d.profit
                                break
                    db.conn.execute('''
                        UPDATE trades SET exit_time=?, exit_price=?, profit_loss=?, exit_reason=?
                        WHERE ticket=? AND exit_time IS NULL
                    ''', (datetime.now(BJT).isoformat(), exit_price or 0, profit or 0, '补录', row['ticket']))
                    db.conn.commit()
                    fixed += 1
            if fixed:
                self._log(f"[DB同步] 补录 {fixed} 笔已平仓记录")
        except Exception:
            pass

    def _record_close(self, ticket, direction, reason, bar_time):
        try:
            import MetaTrader5 as mt5
            deals = mt5.history_deals_get(position=ticket)
            exit_price = None
            profit = None
            if deals:
                for d in deals:
                    if d.entry == 1:
                        exit_price = d.price
                        profit = d.profit
                        break
            now = datetime.now(BJT).isoformat()
            db.connect()
            db.conn.execute("""
                UPDATE trades SET exit_time = ?, exit_price = ?, profit_loss = ?, exit_reason = ?
                WHERE ticket = ? AND exit_time IS NULL
            """, (now, exit_price or 0, profit or 0, reason, ticket))
            db.conn.commit()
        except Exception:
            pass

        if direction and bar_time:
            self._last_close_info = {"direction": direction, "bar_time": bar_time}

    # ------------------------------------------------------------------
    # 快捷交易（GUI直接调用）
    # ------------------------------------------------------------------
    def quick_trade(self, direction: str) -> Optional[Dict]:
        """市价单，返回结果或None"""
        import MetaTrader5 as mt5
        tick = mt5.symbol_info_tick("XAUUSD")
        if tick is None:
            return None

        bid, ask = tick.bid, tick.ask
        rates = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_M1, 0, 100)
        atr = 1.5
        if rates is not None and len(rates) >= 14:
            df = pd.DataFrame(rates)
            h, l, c = df['high'], df['low'], df['close']
            tr = pd.concat([h - l, abs(h - c.shift(1)), abs(l - c.shift(1))], axis=1).max(axis=1)
            atr = float(tr.rolling(14).mean().iloc[-1])

        from config.settings import SL_SLIPPAGE
        sl_dist = max(atr * 1.5, 2.0) + SL_SLIPPAGE
        if direction.upper() == "LONG":
            entry, sl = ask, round(ask - sl_dist, 2)
            otype = mt5.ORDER_TYPE_BUY
        else:
            entry, sl = bid, round(bid + sl_dist, 2)
            otype = mt5.ORDER_TYPE_SELL

        request = {
            "action": mt5.TRADE_ACTION_DEAL, "symbol": "XAUUSD",
            "volume": 0.10, "type": otype, "price": entry,
            "sl": sl, "tp": 0.0, "deviation": 30, "magic": 60100684,
            "comment": f"XAUUSD_{direction}_手动",
            "type_time": mt5.ORDER_TIME_GTC, "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            try:
                db.connect()
                db.insert_trade({
                    "ticket": result.order, "direction": direction,
                    "strategy_model": "手动", "session_zone": "手动",
                    "market_regime": "手动", "entry_time": datetime.now(BJT).isoformat(),
                    "entry_price": result.price if result.price else entry,
                    "volume": 0.10, "stop_loss": sl, "atr_at_entry": atr,
                    "consecutive_losses_before": 0,
                })
                db.close()
            except Exception:
                pass
            return {"ticket": result.order, "price": result.price, "sl": sl}
        return None

    def close_all(self) -> int:
        """平掉所有持仓，返回平仓数"""
        import MetaTrader5 as mt5
        positions = mt5.positions_get(symbol="XAUUSD")
        if not positions:
            return 0
        closed = 0
        for p in positions:
            tick = mt5.symbol_info_tick("XAUUSD")
            if tick is None:
                continue
            if p.type == 0:
                otype, price = mt5.ORDER_TYPE_SELL, tick.bid
            else:
                otype, price = mt5.ORDER_TYPE_BUY, tick.ask
            request = {
                "action": mt5.TRADE_ACTION_DEAL, "symbol": "XAUUSD",
                "volume": p.volume, "type": otype, "position": p.ticket,
                "price": price, "deviation": 30, "magic": 60100684,
                "comment": "平仓", "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            result = mt5.order_send(request)
            if result.retcode == mt5.TRADE_RETCODE_DONE:
                closed += 1
                try:
                    db.connect()
                    db.conn.execute("""
                        UPDATE trades SET exit_time = ?, exit_price = ?,
                        profit_loss = ?, exit_reason = ?
                        WHERE ticket = ? AND exit_time IS NULL
                    """, (datetime.now(BJT).isoformat(), result.price,
                          p.profit, "手动平仓", p.ticket))
                    db.conn.commit()
                    db.close()
                except Exception:
                    pass
        return closed
