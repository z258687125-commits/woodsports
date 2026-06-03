"""
模拟数据生成器 — 用于 --dry-run 模式下生成合成行情数据
让 dry-run 模式在没有 MT5 连接时也能测试信号逻辑
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict
import random


class MockDataFeed:
    """
    生成模拟 XAUUSD M1/M5 数据
    内置几种市场状态模式：震荡、趋势、压缩突破、高波动
    """

    def __init__(self, seed: int = None):
        if seed is not None:
            np.random.seed(seed)
            random.seed(seed)
        self._base_price = random.uniform(4400, 4600)
        self._mode = "RANGING"
        self._mode_counter = 0
        self._m1_data: list = []
        self._m5_data: list = []

    def _generate_bar(self, volatility: float = 1.0, bias: float = 0.0) -> dict:
        """生成一根K线"""
        change = np.random.normal(bias, volatility)
        open_p = self._base_price
        close_p = open_p + change
        high_p = max(open_p, close_p) + abs(np.random.normal(0, volatility * 0.3))
        low_p = min(open_p, close_p) - abs(np.random.normal(0, volatility * 0.3))
        self._base_price = close_p
        return {
            "time": None,  # 由调用者设置
            "open": round(open_p, 2),
            "high": round(high_p, 2),
            "low": round(low_p, 2),
            "close": round(close_p, 2),
            "tick_volume": int(random.uniform(100, 500)),
            "spread": int(random.uniform(20, 50)),
        }

    def generate_m1(self, count: int = 200) -> pd.DataFrame:
        """生成M1数据"""
        self._mode_counter += 1

        # 每200根K线切换一次市场模式
        if self._mode_counter % 200 == 0:
            self._switch_mode()

        bars = []
        now = datetime.now()

        for i in range(count):
            t = now - timedelta(minutes=count - i)
            vol, bias = self._get_mode_params()
            bar = self._generate_bar(volatility=vol, bias=bias)
            bar["time"] = t.isoformat()
            bars.append(bar)

        df = pd.DataFrame(bars)
        df['time'] = pd.to_datetime(df['time'])
        df.set_index('time', inplace=True)
        return df

    def generate_m5(self, count: int = 200, from_m1: pd.DataFrame = None) -> pd.DataFrame:
        """生成M5数据（从M1聚合或独立生成）"""
        if from_m1 is not None and len(from_m1) >= count * 5:
            # 从M1聚合
            df = from_m1.resample('5min').agg({
                'open': 'first',
                'high': 'max',
                'low': 'min',
                'close': 'last',
                'tick_volume': 'sum',
                'spread': 'mean',
            }).dropna()
            return df.tail(count)

        # 独立生成
        bars = []
        now = datetime.now()
        for i in range(count):
            t = now - timedelta(minutes=(count - i) * 5)
            vol, bias = self._get_mode_params()
            bar = self._generate_bar(volatility=vol * 2.2, bias=bias * 2.2)  # M5波幅更大
            bar["time"] = t.isoformat()
            bars.append(bar)

        df = pd.DataFrame(bars)
        df['time'] = pd.to_datetime(df['time'])
        df.set_index('time', inplace=True)
        return df

    def _switch_mode(self):
        """随机切换市场模式"""
        modes = ["RANGING", "TRENDING_UP", "TRENDING_DOWN", "COMPRESSION", "HIGH_VOLATILITY"]
        weights = [0.3, 0.2, 0.2, 0.15, 0.15]
        self._mode = random.choices(modes, weights=weights, k=1)[0]
        print(f"[Mock] 切换到模式: {self._mode}")

    def _get_mode_params(self) -> tuple:
        """获取当前模式的波动率和偏差"""
        if self._mode == "RANGING":
            return 1.0, 0.0
        elif self._mode == "TRENDING_UP":
            return 1.5, 0.03
        elif self._mode == "TRENDING_DOWN":
            return 1.5, -0.03
        elif self._mode == "COMPRESSION":
            return 0.3, 0.0  # 低波动
        elif self._mode == "HIGH_VOLATILITY":
            return 3.0, 0.0
        return 1.0, 0.0


# 全局单例
mock_feed = MockDataFeed(seed=42)
