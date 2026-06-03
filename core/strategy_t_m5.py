"""
策略模型T: 趋势延续 (Trend Continuation)
周期: M5 | 回测验证: 15个月, 2250笔, 76%胜率, +$2,305

逻辑: ADX>25强趋势 → 价格回调到EMA10/20区间 → 反转K线确认 → 顺势入场
"""

import pandas as pd
import numpy as np
from typing import Optional
from dataclasses import dataclass

from config.settings import STRATEGY_T, MAX_RISK_R, ADX_PERIOD, ATR_PERIOD


@dataclass
class SignalT:
    direction: str
    entry_price: float
    stop_loss: float
    take_profit: float
    atr: float
    adx: float
    confidence: float


def compute_indicators(df_m5: pd.DataFrame) -> pd.DataFrame:
    """计算T模型需要的指标"""
    h, l, c = df_m5['high'], df_m5['low'], df_m5['close']

    # ATR
    tr = pd.concat([h - l, np.abs(h - c.shift(1)), np.abs(l - c.shift(1))], axis=1).max(axis=1)
    df_m5['atr14'] = tr.ewm(span=ATR_PERIOD, adjust=False).mean()

    # ADX + DI
    up = h - h.shift(1)
    dn = l.shift(1) - l
    p_dm = pd.Series(0.0, index=df_m5.index)
    m_dm = pd.Series(0.0, index=df_m5.index)
    p_dm[(up > dn) & (up > 0)] = up
    m_dm[(dn > up) & (dn > 0)] = dn
    atr_s = df_m5['atr14']
    p_di = 100 * p_dm.ewm(span=ADX_PERIOD, adjust=False).mean() / (atr_s + 1e-10)
    m_di = 100 * m_dm.ewm(span=ADX_PERIOD, adjust=False).mean() / (atr_s + 1e-10)
    dx = 100 * np.abs(p_di - m_di) / (p_di + m_di + 1e-10)
    df_m5['adx'] = dx.ewm(span=ADX_PERIOD, adjust=False).mean()
    df_m5['plus_di'] = p_di
    df_m5['minus_di'] = m_di

    # EMAs
    df_m5['ema10'] = c.ewm(span=10, adjust=False).mean()
    df_m5['ema20'] = c.ewm(span=20, adjust=False).mean()
    df_m5['ema50'] = c.ewm(span=50, adjust=False).mean()
    df_m5['ema200'] = c.ewm(span=200, adjust=False).mean()

    # 20-bar 高低点
    df_m5['high20'] = h.rolling(20).max()
    df_m5['low20'] = l.rolling(20).min()

    return df_m5


def _ema_bull(row) -> bool:
    return row['ema20'] > row['ema50'] > row['ema200']


def _ema_bear(row) -> bool:
    return row['ema20'] < row['ema50'] < row['ema200']


def strategy_t_signal(df_m5: pd.DataFrame) -> Optional[SignalT]:
    """
    策略T主入口

    返回: SignalT 或 None
    """
    cfg = STRATEGY_T
    df = compute_indicators(df_m5.copy())

    if len(df) < 30:
        return None

    row = df.iloc[-1]
    prev = df.iloc[-2]
    atr = row['atr14']

    # 趋势强度检查
    if row['adx'] < cfg["adx_threshold"]:
        return None

    ema_zone = (row['ema10'] + row['ema20']) / 2
    zone_width = atr * cfg["ema_zone_width"]

    # ===== 多头趋势回调 =====
    if _ema_bull(row) and row['plus_di'] > row['minus_di']:
        # 价格回调到EMA10/20区域
        if abs(row['low'] - ema_zone) < zone_width and row['close'] > row['ema20']:
            # 上一根有下影线确认（拒绝更低）
            prev_lower_wick = min(prev['close'], prev['open']) - prev['low']
            prev_body = abs(prev['close'] - prev['open'])
            if prev_lower_wick > prev_body * cfg["wick_ratio"]:
                sl = max(row['close'] - MAX_RISK_R, row['low'] - atr * 0.2)
                tp = row['high20'] + atr * 0.5
                return SignalT(
                    direction="LONG", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2), take_profit=round(float(tp), 2),
                    atr=round(float(atr), 2), adx=round(float(row['adx']), 1),
                    confidence=0.70)

    # ===== 空头趋势反弹 =====
    if _ema_bear(row) and row['minus_di'] > row['plus_di']:
        # 价格反弹到EMA10/20区域
        if abs(row['high'] - ema_zone) < zone_width and row['close'] < row['ema20']:
            # 上一根有上影线确认（拒绝更高）
            prev_upper_wick = prev['high'] - max(prev['close'], prev['open'])
            prev_body = abs(prev['close'] - prev['open'])
            if prev_upper_wick > prev_body * cfg["wick_ratio"]:
                sl = min(row['close'] + MAX_RISK_R, row['high'] + atr * 0.2)
                tp = row['low20'] - atr * 0.5
                return SignalT(
                    direction="SHORT", entry_price=round(float(row['close']), 2),
                    stop_loss=round(float(sl), 2), take_profit=round(float(tp), 2),
                    atr=round(float(atr), 2), adx=round(float(row['adx']), 1),
                    confidence=0.70)

    return None