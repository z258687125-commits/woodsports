"""
策略模型B: 动量回调 (Momentum Pullback) — M1版本
周期: M1 | 双窗口验证: 2,931笔, 77.5%胜率, +$1,788

参数: SL=$7.50  (27组合穷举优化, 双窗口交叉验证)

逻辑: 动量K线爆发(实体>=ATR) -> 价格回调到K线实体50%以上 -> EMA排列确认 -> 顺势入场
"""

import pandas as pd
import numpy as np
from typing import Optional
from dataclasses import dataclass

from config.settings import MAX_RISK_R, EMA_FAST, EMA_MEDIUM, EMA_SLOW


@dataclass
class SignalBM1:
    direction: str
    entry_price: float
    stop_loss: float
    take_profit: float
    atr: float
    confidence: float


def _compute_atr_ema(df: pd.DataFrame) -> pd.DataFrame:
    """计算B模型所需指标"""
    h, l, c = df['high'], df['low'], df['close']
    tr = pd.concat([h - l, np.abs(h - c.shift(1)), np.abs(l - c.shift(1))], axis=1).max(axis=1)
    df['atr14'] = tr.ewm(span=14, adjust=False).mean()
    df['ema20'] = c.ewm(span=EMA_FAST, adjust=False).mean()
    df['ema50'] = c.ewm(span=EMA_MEDIUM, adjust=False).mean()
    df['ema200'] = c.ewm(span=EMA_SLOW, adjust=False).mean()
    return df


def _ema_bull(row) -> bool:
    return row['ema20'] > row['ema50'] > row['ema200']


def _ema_bear(row) -> bool:
    return row['ema20'] < row['ema50'] < row['ema200']


def strategy_b_m1_signal(df_m1: pd.DataFrame) -> Optional[SignalBM1]:
    """
    策略B M1主入口: 扫描最近5根K线中的动量爆发, 回调入场

    参数:
        df_m1: M1 K线DataFrame (需含 open/high/low/close 列)

    返回: SignalBM1 或 None
    """
    df = _compute_atr_ema(df_m1.copy())

    if len(df) < 15:
        return None

    row = df.iloc[-1]
    atr = row['atr14']
    if atr <= 0:
        return None

    SL = MAX_RISK_R  # $7.50

    for j in range(-5, -1):
        bar = df.iloc[j]
        body = abs(bar['close'] - bar['open'])
        if body < 1.0 * atr:
            continue

        mh, ml = max(bar['close'], bar['open']), min(bar['close'], bar['open'])
        rh = mh - ml

        # LONG: 阳线动量 + EMA多头 + 回调到实体50%以上
        if bar['close'] > bar['open'] and _ema_bull(row):
            if ml <= row['close'] <= mh and row['close'] >= mh - rh * 0.5:
                sl = max(row['close'] - SL, ml - rh * 0.1)
                return SignalBM1(
                    direction="LONG", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2),
                    take_profit=round(float(mh + atr * 0.5), 2),
                    atr=round(float(atr), 2), confidence=0.75)

        # SHORT: 阴线动量 + EMA空头 + 反弹到实体50%以下
        if bar['close'] < bar['open'] and _ema_bear(row):
            if ml <= row['close'] <= mh and row['close'] <= ml + rh * 0.5:
                sl = min(row['close'] + SL, mh + rh * 0.1)
                return SignalBM1(
                    direction="SHORT", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2),
                    take_profit=round(float(ml - atr * 0.5), 2),
                    atr=round(float(atr), 2), confidence=0.75)

    return None
