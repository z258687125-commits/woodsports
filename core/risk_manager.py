"""
风控管理器 — 连续亏损熔断、每日限制、持仓检查、新闻过滤
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, List
from enum import Enum

from config.settings import (
    MAX_CONSECUTIVE_LOSSES, COOLDOWN_MINUTES_1ST,
    MAX_TRADES_PER_DAY, MAX_POSITIONS,
)
from config.news_calendar import is_in_news_blackout, should_tighten_trailing


class RiskStatus(str, Enum):
    OK = "OK"
    COOLDOWN = "COOLDOWN"           # 第一次熔断
    DAILY_LOCKED = "DAILY_LOCKED"   # 全天锁死
    NEWS_BLACKOUT = "NEWS_BLACKOUT"


class RiskManager:
    """风控状态机"""

    def __init__(self):
        self.consecutive_losses = 0
        self.total_trades_today = 0
        self.today_date = None
        self.cooldown_until: Optional[datetime] = None
        self.daily_locked = False
        self.first_cooldown_triggered = False  # 今天是否已触发过第一次熔断
        self.trade_history: List[Dict] = []

    def _reset_daily(self, current_date: str):
        """每日重置"""
        self.consecutive_losses = 0
        self.total_trades_today = 0
        self.today_date = current_date
        self.cooldown_until = None
        self.daily_locked = False
        self.first_cooldown_triggered = False
        self.trade_history = []

    def check_new_day(self):
        """检查是否进入新交易日"""
        from datetime import datetime
        import pytz
        bjt = pytz.timezone("Asia/Shanghai")
        now = datetime.now(bjt)
        current_date = now.strftime("%Y-%m-%d")

        if self.today_date != current_date:
            self._reset_daily(current_date)

    def can_trade(self) -> tuple:
        """
        检查当前是否允许开仓
        返回: (allowed: bool, status: RiskStatus, reason: str)
        """
        import pytz
        from datetime import datetime
        bjt = pytz.timezone("Asia/Shanghai")
        now = datetime.now(bjt)

        self.check_new_day()

        # 1. 全天锁死
        if self.daily_locked:
            return False, RiskStatus.DAILY_LOCKED, "今日已被锁定（二次熔断触发）"

        # 2. 冷却期
        if self.cooldown_until and now < self.cooldown_until:
            remaining = (self.cooldown_until - now).seconds // 60
            return False, RiskStatus.COOLDOWN, f"冷却中，剩余 {remaining} 分钟"

        # 3. 冷却期结束，重置连续亏损计数（但不重置first_cooldown标记）
        if self.cooldown_until and now >= self.cooldown_until:
            self.cooldown_until = None
            self.consecutive_losses = 0
            print("[风控] 冷却期结束，恢复交易，重置连续亏损计数")

        # 4. 每日交易次数限制
        if self.total_trades_today >= MAX_TRADES_PER_DAY:
            return False, RiskStatus.DAILY_LOCKED, f"达到每日{MAX_TRADES_PER_DAY}单上限"

        # 5. 新闻黑名单
        is_blocked, event = is_in_news_blackout(now)
        if is_blocked:
            event_name = event.get('event', 'Unknown') if event else 'Unknown'
            return False, RiskStatus.NEWS_BLACKOUT, f"新闻封锁期: {event_name}"

        return True, RiskStatus.OK, "允许交易"

    def check_positions(self, position_count: int) -> tuple:
        """检查是否超过最大持仓"""
        if position_count >= MAX_POSITIONS:
            return False, f"持仓数已达上限 ({MAX_POSITIONS})"
        return True, "OK"

    def record_trade(self, profit_loss: float, strategy_model: str,
                     direction: str, entry_price: float, exit_price: float,
                     exit_reason: str, r_multiple: float = 0):
        """记录一笔已完成的交易"""
        self.check_new_day()

        trade = {
            "time": datetime.now().isoformat(),
            "strategy": strategy_model,
            "direction": direction,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "profit_loss": profit_loss,
            "r_multiple": r_multiple,
            "exit_reason": exit_reason,
        }
        self.trade_history.append(trade)
        self.total_trades_today += 1

        # 更新连续亏损
        if profit_loss < 0:
            self.consecutive_losses += 1

            # 检查熔断
            if self.consecutive_losses >= MAX_CONSECUTIVE_LOSSES:
                if not self.first_cooldown_triggered:
                    # 第一次熔断
                    self.first_cooldown_triggered = True
                    self.cooldown_until = datetime.now() + timedelta(minutes=COOLDOWN_MINUTES_1ST)
                    print(f"[风控] ⚠️ 连续亏损{self.consecutive_losses}单！"
                          f"进入冷却期 {COOLDOWN_MINUTES_1ST} 分钟")
                else:
                    # 第二次熔断：全天锁死
                    self.daily_locked = True
                    self.cooldown_until = None
                    print(f"[风控] 🚫 二次熔断！今日交易已锁定")
        else:
            self.consecutive_losses = 0  # 盈利重置计数

    def get_status(self) -> Dict:
        """获取当前风控状态"""
        import pytz
        from datetime import datetime
        bjt = pytz.timezone("Asia/Shanghai")
        now = datetime.now(bjt)

        self.check_new_day()

        return {
            "consecutive_losses": self.consecutive_losses,
            "total_trades_today": self.total_trades_today,
            "cooldown_until": self.cooldown_until.isoformat() if self.cooldown_until else None,
            "daily_locked": self.daily_locked,
            "first_cooldown_triggered": self.first_cooldown_triggered,
            "remaining_trades": MAX_TRADES_PER_DAY - self.total_trades_today,
            "timestamp": now.isoformat(),
        }

    def should_tighten_trailing(self) -> tuple:
        """检查是否应因新闻收紧移动止损"""
        import pytz
        from datetime import datetime
        bjt = pytz.timezone("Asia/Shanghai")
        now = datetime.now(bjt)
        return should_tighten_trailing(now)


# 全局单例
risk_manager = RiskManager()
