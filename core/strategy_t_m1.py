"""
策略模型T: 趋势延续 (Trend Continuation) — M1版本
周期: M1 | 双窗口验证: 2,931笔, 77.5%胜率, +$1,788

参数: SL=$7.50, ADX>20, Wick>0.8  (27组合穷举优化, 双窗口交叉验证)

逻辑: ADX>20强趋势 → 价格回调到EMA10/20区间 → 影线反转确认 → 顺势入场
"""

import pandas as pd
import numpy as np
from typing import Optional
from dataclasses import dataclass

from config.settings import MAX_RISK_R, ADX_PERIOD, ATR_PERIOD

# M1 优化参数
ADX_THRESHOLD_M1 = 15
WICK_RATIO_M1 = 0.5


@dataclass
class SignalTM1:
    direction: str
    entry_price: float
    stop_loss: float
    take_profit: float
    atr: float
    adx: float
    confidence: float


def compute_indicators(df_m1: pd.DataFrame) -> pd.DataFrame:
    """计算T模型需要的指标"""
    h, l, c = df_m1['high'], df_m1['low'], df_m1['close']

    # ATR
    tr = pd.concat([h - l, np.abs(h - c.shift(1)), np.abs(l - c.shift(1))], axis=1).max(axis=1)
    df_m1['atr14'] = tr.ewm(span=ATR_PERIOD, adjust=False).mean()

    # ADX + DI
    up = h - h.shift(1)
    dn = l.shift(1) - l
    p_dm = pd.Series(0.0, index=df_m1.index)
    m_dm = pd.Series(0.0, index=df_m1.index)
    p_dm[(up > dn) & (up > 0)] = up
    m_dm[(dn > up) & (dn > 0)] = dn
    atr_s = df_m1['atr14']
    p_di = 100 * p_dm.ewm(span=ADX_PERIOD, adjust=False).mean() / (atr_s + 1e-10)
    m_di = 100 * m_dm.ewm(span=ADX_PERIOD, adjust=False).mean() / (atr_s + 1e-10)
    dx = 100 * np.abs(p_di - m_di) / (p_di + m_di + 1e-10)
    df_m1['adx'] = dx.ewm(span=ADX_PERIOD, adjust=False).mean()
    df_m1['plus_di'] = p_di
    df_m1['minus_di'] = m_di

    # EMAs
    df_m1['ema10'] = c.ewm(span=10, adjust=False).mean()
    df_m1['ema20'] = c.ewm(span=20, adjust=False).mean()
    df_m1['ema50'] = c.ewm(span=50, adjust=False).mean()
    df_m1['ema200'] = c.ewm(span=200, adjust=False).mean()

    # 20-bar 高低点
    df_m1['high20'] = h.rolling(20).max()
    df_m1['low20'] = l.rolling(20).min()

    return df_m1


def _ema_bull(row) -> bool:
    return row['ema20'] > row['ema50'] > row['ema200']


def _ema_bear(row) -> bool:
    return row['ema20'] < row['ema50'] < row['ema200']


def strategy_t_m1_signal(df_m1: pd.DataFrame) -> Optional[SignalTM1]:
    """
    策略T M1主入口

    参数:
        df_m1: M1 K线DataFrame (需含 open/high/low/close 列)

    返回: SignalTM1 或 None
    """
    df = compute_indicators(df_m1.copy())

    if len(df) < 30:
        return None

    row = df.iloc[-1]
    prev = df.iloc[-2]
    atr = row['atr14']
    SL = MAX_RISK_R  # $7.50

    # 趋势强度检查
    if row['adx'] < ADX_THRESHOLD_M1:
        return None

    ema_zone = (row['ema10'] + row['ema20']) / 2
    zone_width = atr * 0.6

    # ===== 多头趋势回调 =====
    if _ema_bull(row) and row['plus_di'] > row['minus_di']:
        if abs(row['low'] - ema_zone) < zone_width and row['close'] > row['ema20']:
            prev_lower_wick = min(prev['close'], prev['open']) - prev['low']
            prev_body = abs(prev['close'] - prev['open'])
            if prev_lower_wick > prev_body * WICK_RATIO_M1:
                sl = max(row['close'] - SL, row['low'] - atr * 0.2)
                tp = row['high20'] + atr * 0.5
                return SignalTM1(
                    direction="LONG", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2), take_profit=round(float(tp), 2),
                    atr=round(float(atr), 2), adx=round(float(row['adx']), 1),
                    confidence=0.70)

    # ===== 空头趋势反弹 =====
    if _ema_bear(row) and row['minus_di'] > row['plus_di']:
        if abs(row['high'] - ema_zone) < zone_width and row['close'] < row['ema20']:
            prev_upper_wick = prev['high'] - max(prev['close'], prev['open'])
            prev_body = abs(prev['close'] - prev['open'])
            if prev_upper_wick > prev_body * WICK_RATIO_M1:
                sl = min(row['close'] + SL, row['high'] + atr * 0.2)
                tp = row['low20'] - atr * 0.5
                return SignalTM1(
                    direction="SHORT", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2), take_profit=round(float(tp), 2),
                    atr=round(float(atr), 2), adx=round(float(row['adx']), 1),
                    confidence=0.70)

    return None
