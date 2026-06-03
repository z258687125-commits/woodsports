"""
订单执行器 — MT5下单、改单、平仓
封装MT5的订单操作，提供简洁接口
"""

import MetaTrader5 as mt5
from typing import Optional, Dict, Tuple
from datetime import datetime
import pytz

from config.settings import MT5_SYMBOL, VOLUME
from core.trailing_stop import TrailingStop, TrailAction, calculate_risk_r_from_sl

BJT = pytz.timezone("Asia/Shanghai")


class OrderExecutor:
    """MT5订单执行器"""

    def __init__(self):
        self.active_trailing_stops: Dict[int, TrailingStop] = {}  # ticket → TrailingStop

    # ------------------------------------------------------------------
    # 下单
    # ------------------------------------------------------------------
    def place_order(self, direction: str, entry_price: float,
                    sl_price: float, tp_price: float = 0.0,
                    comment: str = "") -> Optional[Dict]:
        """
        下单

        参数:
            direction: "LONG" (买入) 或 "SHORT" (卖出)
            entry_price: 入场价（市价单填0）
            sl_price: 止损价
            tp_price: 止盈价（0=不设，由移动止损管理）
            comment: 订单备注

        返回: 订单信息字典 或 None
        """
        # 构建请求
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": MT5_SYMBOL,
            "volume": VOLUME,
            "type": mt5.ORDER_TYPE_BUY if direction.upper() == "LONG" else mt5.ORDER_TYPE_SELL,
            "price": mt5.symbol_info_tick(MT5_SYMBOL).ask if direction.upper() == "LONG"
                     else mt5.symbol_info_tick(MT5_SYMBOL).bid,
            "sl": sl_price,
            "tp": tp_price if tp_price > 0 else 0.0,
            "deviation": 20,  # 允许滑点（点数）
            "magic": 60100684,  # 魔术号
            "comment": comment or f"XAUUSD_{direction}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        # 发送订单
        result = mt5.order_send(request)

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"[下单] ❌ 失败 | {direction} | retcode={result.retcode} | {result.comment}")
            return None

        # 获取订单详情
        orders = mt5.orders_get(order=result.order)
        if orders and len(orders) > 0:
            order = orders[0]
            result_dict = {
                "ticket": order.ticket,
                "direction": direction.upper(),
                "entry_price": order.price_open,
                "volume": order.volume_current,
                "sl": order.sl,
                "tp": order.tp,
                "time": datetime.fromtimestamp(order.time_setup, tz=BJT).isoformat(),
                "comment": order.comment,
            }
        else:
            # 查持仓（市价单成交后直接进持仓，不走订单）
            positions = mt5.positions_get(order=result.order)
            if positions and len(positions) > 0:
                position = positions[0]
                result_dict = {
                    "ticket": position.ticket,
                    "direction": direction.upper(),
                    "entry_price": position.price_open,
                    "volume": position.volume,
                    "sl": position.sl,
                    "tp": position.tp,
                    "time": datetime.fromtimestamp(position.time, tz=BJT).isoformat(),
                    "comment": position.comment,
                }
            else:
                # 兜底：用下单返回的原始信息
                result_dict = {
                    "ticket": result.order,
                    "direction": direction.upper(),
                    "entry_price": result.price,
                    "volume": result.volume,
                    "sl": sl_price,
                    "tp": tp_price,
                    "time": datetime.now(BJT).isoformat(),
                    "comment": comment,
                }

        print(f"[下单] ✅ {direction} | ticket={result_dict['ticket']} | "
              f"entry={result_dict['entry_price']} | sl={sl_price}")

        # 初始化移动止损追踪
        actual_entry = result_dict['entry_price']
        risk_r = calculate_risk_r_from_sl(actual_entry, sl_price, direction)
        trail = TrailingStop(actual_entry, direction, risk_r)
        trail.set_initial_sl(sl_price)
        self.active_trailing_stops[result_dict['ticket']] = trail

        return result_dict

    # ------------------------------------------------------------------
    # 修改订单（止损/止盈）
    # ------------------------------------------------------------------
    def modify_sl_tp(self, ticket: int, sl_price: float, tp_price: float = 0.0) -> bool:
        """修改持仓的止损止盈"""
        position = mt5.positions_get(ticket=ticket)
        if position is None or len(position) == 0:
            print(f"[改单] 未找到持仓 ticket={ticket}")
            return False

        position = position[0]

        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": MT5_SYMBOL,
            "position": ticket,
            "sl": sl_price,
            "tp": tp_price if tp_price > 0 else position.tp,
        }

        result = mt5.order_send(request)
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"[改单] ❌ 失败 ticket={ticket} | {result.comment}")
            return False

        print(f"[改单] ✅ ticket={ticket} | sl={sl_price:.2f} | tp={tp_price:.2f}")
        return True

    # ------------------------------------------------------------------
    # 平仓
    # ------------------------------------------------------------------
    def close_position(self, ticket: int) -> bool:
        """平仓指定持仓"""
        position = mt5.positions_get(ticket=ticket)
        if position is None or len(position) == 0:
            print(f"[平仓] 未找到持仓 ticket={ticket}")
            return False

        position = position[0]

        # 反向操作
        if position.type == mt5.ORDER_TYPE_BUY:
            order_type = mt5.ORDER_TYPE_SELL
            price = mt5.symbol_info_tick(MT5_SYMBOL).bid
        else:
            order_type = mt5.ORDER_TYPE_BUY
            price = mt5.symbol_info_tick(MT5_SYMBOL).ask

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": MT5_SYMBOL,
            "volume": position.volume,
            "type": order_type,
            "position": ticket,
            "price": price,
            "deviation": 20,
            "magic": 60100684,
            "comment": "manual_close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"[平仓] ❌ 失败 ticket={ticket} | {result.comment}")
            return False

        print(f"[平仓] ✅ ticket={ticket} | 成交价={result.price}")
        # 清理移动止损
        self.active_trailing_stops.pop(ticket, None)
        return True

    # ------------------------------------------------------------------
    # 移动止损更新
    # ------------------------------------------------------------------
    def update_trailing_stops(self, current_bid: float, current_ask: float) -> list:
        """
        更新所有活跃持仓的移动止损
        返回: [(ticket, action, old_sl, new_sl), ...]
        """
        updates = []

        for ticket, trail in list(self.active_trailing_stops.items()):
            # 检查持仓是否仍然存在
            position = mt5.positions_get(ticket=ticket)
            if position is None or len(position) == 0:
                self.active_trailing_stops.pop(ticket, None)
                continue

            position = position[0]

            # 用当前价更新（做多看bid，做空看ask）
            if trail.direction == "LONG":
                current_price = current_bid
            else:
                current_price = current_ask

            action, new_sl = trail.update(current_price, float(position.sl))

            if action != TrailAction.HOLD and new_sl is not None:
                old_sl = float(position.sl)

                # 执行止损修改
                success = self.modify_sl_tp(ticket, new_sl)
                if success:
                    updates.append({
                        "ticket": ticket,
                        "action": action.value,
                        "old_sl": round(old_sl, 2),
                        "new_sl": round(new_sl, 2),
                        "highest_profit_r": trail._highest_profit_r,
                    })

        return updates

    # ------------------------------------------------------------------
    # 持仓信息
    # ------------------------------------------------------------------
    def get_position(self, ticket: int) -> Optional[Dict]:
        """获取指定持仓"""
        position = mt5.positions_get(ticket=ticket)
        if position is None or len(position) == 0:
            return None
        p = position[0]
        return {
            "ticket": p.ticket,
            "direction": "LONG" if p.type == mt5.ORDER_TYPE_BUY else "SHORT",
            "entry_price": p.price_open,
            "current_price": p.price_current,
            "sl": p.sl,
            "tp": p.tp,
            "profit": p.profit,
            "volume": p.volume,
        }

    def get_active_tickets(self) -> list:
        """获取所有活跃持仓的ticket列表"""
        return list(self.active_trailing_stops.keys())


# 全局单例
order_executor = OrderExecutor()
