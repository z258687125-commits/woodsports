"""
移动止盈梯子 — 根据浮盈R倍数动态调整止损
核心理念: 浮盈越大，追踪越紧，锁死利润
"""

from typing import Optional, Dict, Tuple
from enum import Enum

from config.settings import TRAILING_LADDER, MARGIN_PER_TRADE


class TrailAction(str, Enum):
    HOLD = "HOLD"              # 什么都不做
    MOVE_TO_BE = "MOVE_TO_BE"  # 移到保本+微利
    ACTIVATE = "ACTIVATE"      # 激活移动止损
    TIGHTEN = "TIGHTEN"        # 收紧追踪距离
    LOCK = "LOCK"              # 锁死利润


class TrailingStop:
    """
    移动止盈管理器

    每个持仓实例化一个对象，根据浮盈进度调整止损策略。

    使用方式:
        trail = TrailingStop(entry_price=4520.0, direction="LONG", risk_r=4.60)
        action, new_sl = trail.update(current_price=4525.0)
        if action != TrailAction.HOLD:
            # 修改MT5订单的止损价
            modify_position_sl(new_sl)
    """

    def __init__(self, entry_price: float, direction: str, risk_r: float):
        """
        entry_price: 入场价
        direction: "LONG" 或 "SHORT"
        risk_r: 单笔风险金额（R值，单位：价格距离）
        """
        self.entry_price = entry_price
        self.direction = direction.upper()
        self.risk_r = risk_r  # R值（价格距离，如$4.60）

        self._current_sl: Optional[float] = None
        self._highest_profit_r: float = 0.0  # 达到的最高R倍数
        self._current_trail_distance_r: float = 999  # 当前追踪距离（R倍数）
        self._trail_active = False
        self._be_moved = False
        self._locked = False

    def set_initial_sl(self, sl_price: float):
        """设置初始止损"""
        self._current_sl = sl_price

    def update(self, current_price: float, current_sl: float = None) -> Tuple[TrailAction, Optional[float]]:
        """
        根据当前价格更新移动止损

        参数:
            current_price: 当前bid/ask（做多看bid，做空看ask）
            current_sl: 当前MT5订单的止损价（首次更新时需要）

        返回: (action, new_sl_price)
            action: 当前执行的动作
            new_sl_price: 新的止损价（如果是HOLD则为None）
        """
        if self._locked:
            return TrailAction.HOLD, None

        if current_sl is not None:
            self._current_sl = current_sl

        # 计算当前浮盈R倍数
        if self.direction == "LONG":
            profit = current_price - self.entry_price
        else:
            profit = self.entry_price - current_price

        if self.risk_r <= 0:
            return TrailAction.HOLD, None

        profit_r = profit / self.risk_r
        self._highest_profit_r = max(self._highest_profit_r, profit_r)

        # 遍历梯子
        action = TrailAction.HOLD
        new_sl = None

        for threshold_r, trail_distance_r in TRAILING_LADDER:
            if self._highest_profit_r < threshold_r:
                break

            if trail_distance_r is None:
                # 特殊处理：移到保本
                if not self._be_moved:
                    self._be_moved = True
                    if self.direction == "LONG":
                        new_sl = self.entry_price + self.risk_r * 0.1
                    else:
                        new_sl = self.entry_price - self.risk_r * 0.1
                    action = TrailAction.MOVE_TO_BE
            else:
                if not self._trail_active:
                    self._trail_active = True
                    action = TrailAction.ACTIVATE
                elif trail_distance_r < self._current_trail_distance_r:
                    action = TrailAction.TIGHTEN

                self._current_trail_distance_r = trail_distance_r

                # 计算新的止损价
                if self.direction == "LONG":
                    new_sl = current_price - self.risk_r * trail_distance_r
                    # 止损只能上移
                    if self._current_sl and new_sl <= self._current_sl:
                        new_sl = self._current_sl
                        action = TrailAction.HOLD
                else:
                    new_sl = current_price + self.risk_r * trail_distance_r
                    # 止损只能下移
                    if self._current_sl and new_sl >= self._current_sl:
                        new_sl = self._current_sl
                        action = TrailAction.HOLD

        # 检查是否锁死
        if self._highest_profit_r >= TRAILING_LADDER[-1][0]:
            if not self._locked:
                self._locked = True
                action = TrailAction.LOCK

        if new_sl is not None:
            self._current_sl = new_sl

        return action, new_sl

    def get_status(self) -> Dict:
        """获取当前追踪状态"""
        return {
            "entry_price": self.entry_price,
            "direction": self.direction,
            "risk_r": self.risk_r,
            "current_sl": self._current_sl,
            "highest_profit_r": round(self._highest_profit_r, 3),
            "trail_distance_r": self._current_trail_distance_r,
            "trail_active": self._trail_active,
            "be_moved": self._be_moved,
            "locked": self._locked,
        }


def calculate_risk_r_from_sl(entry_price: float, sl_price: float, direction: str) -> float:
    """
    从入场价和止损价计算R值（价格距离）
    R = |entry - sl|
    """
    return abs(entry_price - sl_price)
