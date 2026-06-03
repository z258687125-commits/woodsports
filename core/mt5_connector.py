"""
MT5 连接器 — 行情数据获取 & 账户信息
行情数据是每天都要记录的内容，每次更新都必须保存到数据库
"""

import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Tuple
import time
import pytz

from config.settings import (
    MT5_ACCOUNT, MT5_SERVER, MT5_SYMBOL,
    OHLC_CACHE_BARS, POLL_INTERVAL_SECONDS,
)

BJT = pytz.timezone("Asia/Shanghai")
UTC = pytz.UTC


class MT5Connector:
    """MT5 连接管理器"""

    def __init__(self):
        self.connected = False
        self._ohlc_cache: Dict[str, pd.DataFrame] = {}
        self._last_tick = None

    # ------------------------------------------------------------------
    # 连接管理
    # ------------------------------------------------------------------
    def connect(self) -> bool:
        """连接到MT5终端 — 不传参数，仅读取已登录账号，不会踢掉终端"""
        if self.connected:
            return True

        # 不传任何参数，仅连接到已在运行的MT5终端（不会触发重新登录）
        if not mt5.initialize():
            error = mt5.last_error()
            print(f"[MT5] 连接失败: {error}")
            print(f"[MT5] 请确保 MT5 终端已打开并登录")
            return False

        # 获取当前登录的账户信息
        account_info = mt5.account_info()
        if account_info is None:
            error = mt5.last_error()
            print(f"[MT5] 获取账户信息失败: {error}")
            mt5.shutdown()
            return False

        # 安全检查：必须是Demo账户（不允许实盘）
        if "demo" not in account_info.server.lower():
            print(f"[MT5] 安全警告: 检测到实盘服务器!")
            print(f"  服务器: {account_info.server}")
            print(f"  账号: {account_info.login}")
            print(f"[MT5] 已断开! 请切换到Demo账户!")
            mt5.shutdown()
            return False

        self.connected = True
        print(f"[MT5] 连接成功 | 账户: {account_info.login} | "
              f"余额: ${account_info.balance:.2f} | "
              f"服务器: {account_info.server}")
        return True

    def disconnect(self):
        """断开MT5连接"""
        if self.connected:
            mt5.shutdown()
            self.connected = False
            print("[MT5] 已断开连接")

    def ensure_connected(self) -> bool:
        """确保连接状态，否则重连"""
        if not self.connected:
            return self.connect()
        # 检查终端是否还活着
        try:
            info = mt5.account_info()
            if info is None:
                self.connected = False
                return self.connect()
        except Exception:
            self.connected = False
            return self.connect()
        return True

    # ------------------------------------------------------------------
    # 行情数据
    # ------------------------------------------------------------------
    def get_rates(self, timeframe: str, count: int = None) -> Optional[pd.DataFrame]:
        """
        获取指定周期的OHLC数据
        timeframe: 'M1', 'M5', 'M15', 'H1', 'H4', 'D1'
        """
        if not self.ensure_connected():
            return None

        tf_map = {
            "M1": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "H1": mt5.TIMEFRAME_H1,
            "H4": mt5.TIMEFRAME_H4,
            "D1": mt5.TIMEFRAME_D1,
        }

        mt5_tf = tf_map.get(timeframe)
        if mt5_tf is None:
            print(f"[MT5] 未知周期: {timeframe}")
            return None

        if count is None:
            count = OHLC_CACHE_BARS

        rates = mt5.copy_rates_from_pos(MT5_SYMBOL, mt5_tf, 0, count)
        if rates is None or len(rates) == 0:
            error = mt5.last_error()
            print(f"[MT5] 获取行情失败 ({timeframe}): {error}")
            return None

        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)
        # 统一列名
        df.rename(columns={
            'open': 'open', 'high': 'high', 'low': 'low', 'close': 'close',
            'tick_volume': 'tick_volume', 'spread': 'spread', 'real_volume': 'real_volume'
        }, inplace=True)

        self._ohlc_cache[timeframe] = df
        return df

    def get_current_tick(self) -> Optional[Dict]:
        """获取当前tick数据"""
        if not self.ensure_connected():
            return None

        tick = mt5.symbol_info_tick(MT5_SYMBOL)
        if tick is None:
            return None

        self._last_tick = {
            "time": datetime.now(BJT).isoformat(),
            "bid": tick.bid,
            "ask": tick.ask,
            "last": tick.last,
            "volume": tick.volume,
            "spread": tick.ask - tick.bid,  # 实际价差
        }
        return self._last_tick

    def get_spread(self) -> Optional[float]:
        """获取当前点差"""
        if not self.ensure_connected():
            return None
        info = mt5.symbol_info(MT5_SYMBOL)
        if info is None:
            return None
        return info.spread  # 点数

    def get_symbol_info(self) -> Optional[Dict]:
        """获取品种信息"""
        if not self.ensure_connected():
            return None
        info = mt5.symbol_info(MT5_SYMBOL)
        if info is None:
            return None
        return {
            "bid": info.bid,
            "ask": info.ask,
            "spread": info.spread,
            "digits": info.digits,
            "point": info.point,
            "contract_size": info.trade_contract_size,
            "volume_min": info.volume_min,
            "volume_step": info.volume_step,
            "swap_long": info.swap_long,
            "swap_short": info.swap_short,
        }

    # ------------------------------------------------------------------
    # 账户信息
    # ------------------------------------------------------------------
    def get_account_info(self) -> Optional[Dict]:
        """获取账户信息"""
        if not self.ensure_connected():
            return None
        info = mt5.account_info()
        if info is None:
            return None
        return {
            "login": info.login,
            "balance": info.balance,
            "equity": info.equity,
            "margin": info.margin,
            "margin_free": info.margin_free,
            "margin_level": info.margin_level,
            "profit": info.profit,
            "currency": info.currency,
            "leverage": info.leverage,
        }

    def get_positions(self) -> List[Dict]:
        """获取当前持仓"""
        if not self.ensure_connected():
            return []
        positions = mt5.positions_get(symbol=MT5_SYMBOL)
        if positions is None:
            return []

        result = []
        for pos in positions:
            result.append({
                "ticket": pos.ticket,
                "symbol": pos.symbol,
                "type": "BUY" if pos.type == mt5.ORDER_TYPE_BUY else "SELL",
                "volume": pos.volume,
                "open_price": pos.price_open,
                "current_price": pos.price_current,
                "sl": pos.sl,
                "tp": pos.tp,
                "profit": pos.profit,
                "swap": pos.swap,
                "open_time": datetime.fromtimestamp(pos.time, tz=BJT).isoformat(),
                "comment": pos.comment,
            })
        return result

    def position_count(self) -> int:
        """当前持仓数量"""
        if not self.ensure_connected():
            return 0
        positions = mt5.positions_get(symbol=MT5_SYMBOL)
        return len(positions) if positions else 0

    # ------------------------------------------------------------------
    # 便捷方法：获取最新K线数据
    # ------------------------------------------------------------------
    def get_latest_bar(self, timeframe: str) -> Optional[Dict]:
        """获取最新一根K线"""
        df = self.get_rates(timeframe, count=1)
        if df is None or len(df) == 0:
            return None
        row = df.iloc[-1]
        return {
            "time": row.name.isoformat() if hasattr(row.name, 'isoformat') else str(row.name),
            "open": float(row['open']),
            "high": float(row['high']),
            "low": float(row['low']),
            "close": float(row['close']),
            "tick_volume": int(row.get('tick_volume', 0)),
            "spread": int(row.get('spread', 0)),
        }

    def is_bar_closed(self, timeframe: str) -> bool:
        """
        检查当前K线是否刚收盘（新K线刚形成）
        M1: 每分钟的第0-1秒
        M5: 每5分钟的第0-1秒
        """
        now = datetime.now(BJT)
        if timeframe == "M1":
            return now.second <= 2
        elif timeframe == "M5":
            return now.minute % 5 == 0 and now.second <= 2
        elif timeframe == "M15":
            return now.minute % 15 == 0 and now.second <= 2
        elif timeframe == "H1":
            return now.minute == 0 and now.second <= 2
        return False


# 全局单例
mt5_connector = MT5Connector()
