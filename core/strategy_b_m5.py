"""
策略模型B: 动量回调 (Momentum Pullback)
周期: M5 | 15个月回测: 1641笔, 75%胜率, +$1,390

逻辑: 动量K线爆发(实体>=ATR) -> 价格回调到K线实体50%以上 -> 顺势入场
"""

import pandas as pd
import numpy as np
from typing import Optional
from dataclasses import dataclass

from config.settings import STRATEGY_B, MAX_RISK_R, EMA_FAST, EMA_MEDIUM, EMA_SLOW


@dataclass
class SignalB:
    direction: str
    entry_price: float
    stop_loss: float
    take_profit: float
    atr: float
    confidence: float


def _ema_bull(row) -> bool:
    return row['ema20'] > row['ema50'] > row['ema200']


def _ema_bear(row) -> bool:
    return row['ema20'] < row['ema50'] < row['ema200']


def _compute_atr_ema(df: pd.DataFrame) -> pd.DataFrame:
    """计算B模型必需品标"""
    h, l, c = df['high'], df['low'], df['close']
    tr = pd.concat([h - l, np.abs(h - c.shift(1)), np.abs(l - c.shift(1))], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()
    df['ema20'] = c.ewm(span=EMA_FAST, adjust=False).mean()
    df['ema50'] = c.ewm(span=EMA_MEDIUM, adjust=False).mean()
    df['ema200'] = c.ewm(span=EMA_SLOW, adjust=False).mean()
    return df


def strategy_b_signal(df_m5: pd.DataFrame) -> Optional[SignalB]:
    """
    策略B主入口: 扫描最近5根K线中的动量爆发, 回调入场
    """
    threshold = STRATEGY_B["momentum_atr_ratio"]
    df = _compute_atr_ema(df_m5.copy())

    if len(df) < 15:
        return None

    row = df.iloc[-1]
    atr = row['atr14']
    if atr <= 0:
        return None

    for j in range(-5, -1):
        bar = df.iloc[j]
        body = abs(bar['close'] - bar['open'])
        if body < threshold * atr:
            continue

        mh, ml = max(bar['close'], bar['open']), min(bar['close'], bar['open'])
        rh = mh - ml

        # LONG: 阳线动量 + EMA多头 + 回调到实体50%以上
        if bar['close'] > bar['open'] and _ema_bull(row):
            if ml <= row['close'] <= mh and row['close'] >= mh - rh * 0.5:
                sl = max(row['close'] - MAX_RISK_R, ml - rh * 0.1)
                return SignalB(
                    direction="LONG", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2),
                    take_profit=round(float(mh + atr * 0.5), 2),
                    atr=round(float(atr), 2), confidence=0.75)

        # SHORT: 阴线动量 + EMA空头 + 反弹到实体50%以下
        if bar['close'] < bar['open'] and _ema_bear(row):
            if ml <= row['close'] <= mh and row['close'] <= ml + rh * 0.5:
                sl = min(row['close'] + MAX_RISK_R, mh + rh * 0.1)
                return SignalB(
                    direction="SHORT", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2),
                    take_profit=round(float(ml - atr * 0.5), 2),
                    atr=round(float(atr), 2), confidence=0.75)

    return None