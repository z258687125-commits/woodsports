"""
市场状态识别器 — 实时判定当前市场结构
根据 ADX, ATR, Bollinger Bands, EMA 排列判定5种状态
这是整个策略系统的核心决策层
"""

import pandas as pd
import numpy as np
from typing import Dict, Tuple
from enum import Enum

from config.settings import (
    ADX_PERIOD, ADX_TREND_THRESHOLD, ADX_RANGE_THRESHOLD,
    ATR_PERIOD, ATR_LONG_PERIOD, ATR_HIGH_VOL_RATIO,
    BB_PERIOD, BB_STD, BB_LONG_PERIOD, BB_COMPRESSION_RATIO,
    EMA_FAST, EMA_MEDIUM, EMA_SLOW,
)


class MarketRegime(str, Enum):
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    COMPRESSION = "COMPRESSION"
    RANGING = "RANGING"
    HIGH_VOLATILITY = "HIGH_VOLATILITY"


def compute_adx(df: pd.DataFrame, period: int = ADX_PERIOD) -> pd.Series:
    """
    计算 ADX (Average Directional Index)
    df 必须有 'high', 'low', 'close' 列
    """
    high = df['high']
    low = df['low']
    close = df['close']

    # True Range
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(span=period, adjust=False).mean()

    # Directional Movement
    up_move = high - high.shift(1)
    down_move = low.shift(1) - low

    plus_dm = pd.Series(0.0, index=df.index)
    minus_dm = pd.Series(0.0, index=df.index)

    mask_plus = (up_move > down_move) & (up_move > 0)
    mask_minus = (down_move > up_move) & (down_move > 0)

    plus_dm[mask_plus] = up_move[mask_plus]
    minus_dm[mask_minus] = down_move[mask_minus]

    # Smooth DM
    plus_di = 100 * (plus_dm.ewm(span=period, adjust=False).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(span=period, adjust=False).mean() / atr)

    # ADX
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
    adx = dx.ewm(span=period, adjust=False).mean()

    return adx


def compute_atr(df: pd.DataFrame, period: int = ATR_PERIOD) -> pd.Series:
    """计算 ATR"""
    high, low, close = df['high'], df['low'], df['close']
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.ewm(span=period, adjust=False).mean()


def compute_bollinger_bands(df: pd.DataFrame, period: int = BB_PERIOD, std: int = BB_STD):
    """计算 Bollinger Bands"""
    sma = df['close'].rolling(window=period).mean()
    std_dev = df['close'].rolling(window=period).std()
    upper = sma + std * std_dev
    lower = sma - std * std_dev
    bandwidth = (upper - lower) / sma  # 带宽比
    return sma, upper, lower, bandwidth


def compute_ema_slope(df: pd.DataFrame, period: int, lookback: int = 5) -> float:
    """
    计算EMA斜率（最近lookback根K线的变化率）
    返回百分比变化
    """
    ema = df['close'].ewm(span=period, adjust=False).mean()
    if len(ema) < lookback + 1:
        return 0.0
    return (ema.iloc[-1] - ema.iloc[-lookback]) / (ema.iloc[-lookback] + 1e-10)


def get_ema_values(df: pd.DataFrame) -> Dict[str, pd.Series]:
    """获取各个EMA值"""
    return {
        "ema_fast": df['close'].ewm(span=EMA_FAST, adjust=False).mean(),
        "ema_medium": df['close'].ewm(span=EMA_MEDIUM, adjust=False).mean(),
        "ema_slow": df['close'].ewm(span=EMA_SLOW, adjust=False).mean(),
    }


def detect_regime(df_m5: pd.DataFrame, df_m15: pd.DataFrame = None) -> Tuple[MarketRegime, Dict]:
    """
    核心方法：根据M5数据判定市场状态

    返回: (MarketRegime, details_dict)

    判定逻辑:
    1. 高波动: ATR(14)/ATR(50) > 1.5
    2. 下跌趋势: ADX > 25, EMA(20)价格在EMA以下（空头排列）
    3. 上涨趋势: ADX > 25, EMA(20)价格在EMA以上（多头排列）
    4. 压缩: BB带宽比 < 0.55
    5. 震荡: 其余情况
    """
    if len(df_m5) < max(ATR_LONG_PERIOD, BB_LONG_PERIOD, EMA_SLOW):
        return MarketRegime.RANGING, {"error": "数据不足", "bars": len(df_m5)}

    # 计算各项指标
    adx = compute_adx(df_m5)
    atr_short = compute_atr(df_m5, ATR_PERIOD)
    atr_long = compute_atr(df_m5, ATR_LONG_PERIOD)
    sma, upper, lower, bb_bandwidth = compute_bollinger_bands(df_m5)
    bb_bandwidth_long = compute_bollinger_bands(df_m5, BB_LONG_PERIOD, BB_STD)[3]
    emas = get_ema_values(df_m5)

    # 最新值
    latest_adx = float(adx.iloc[-1])
    latest_atr_short = float(atr_short.iloc[-1])
    latest_atr_long = float(atr_long.iloc[-1])
    latest_bb_width = float(bb_bandwidth.iloc[-1])
    latest_bb_width_long = float(bb_bandwidth_long.iloc[-1])
    latest_ema_fast = float(emas['ema_fast'].iloc[-1])
    latest_ema_medium = float(emas['ema_medium'].iloc[-1])
    latest_ema_slow = float(emas['ema_slow'].iloc[-1])
    latest_close = float(df_m5['close'].iloc[-1])

    # EMA斜率
    ema_fast_slope = compute_ema_slope(df_m5, EMA_FAST, 5)
    ema_medium_slope = compute_ema_slope(df_m5, EMA_MEDIUM, 10)

    # 构建详细信息
    details = {
        "adx": round(latest_adx, 2),
        "atr_short": round(latest_atr_short, 2),
        "atr_long": round(latest_atr_long, 2),
        "atr_ratio": round(latest_atr_short / (latest_atr_long + 1e-10), 3),
        "bb_bandwidth": round(latest_bb_width, 4),
        "bb_bandwidth_long": round(latest_bb_width_long, 4),
        "bb_ratio": round(latest_bb_width / (latest_bb_width_long + 1e-10), 3),
        "close": round(latest_close, 2),
        "ema_fast": round(latest_ema_fast, 2),
        "ema_medium": round(latest_ema_medium, 2),
        "ema_slow": round(latest_ema_slow, 2),
        "ema_fast_slope": round(ema_fast_slope, 6),
        "ema_medium_slope": round(ema_medium_slope, 6),
    }

    # === 判定逻辑 ===
    # 优先级: 高波动 > 趋势 > 压缩 > 震荡
    # 趋势必须在BB压缩之前判断，避免强趋势被偷判为压缩

    atr_ratio = latest_atr_short / (latest_atr_long + 1e-10)
    bb_ratio = latest_bb_width / (latest_bb_width_long + 1e-10)
    ema_bullish = latest_ema_fast > latest_ema_medium > latest_ema_slow
    ema_bearish = latest_ema_fast < latest_ema_medium < latest_ema_slow
    has_trend = latest_adx > ADX_TREND_THRESHOLD and (ema_bullish or ema_bearish)

    # 1. 高波动（最优先）
    if atr_ratio > ATR_HIGH_VOL_RATIO:
        regime = MarketRegime.HIGH_VOLATILITY
        details["regime_reason"] = f"ATR比值 {atr_ratio:.2f} > {ATR_HIGH_VOL_RATIO}"

    # 2. 趋势（ADX强 + EMA排列明确）— 优先于压缩
    elif has_trend and ema_bullish:
        regime = MarketRegime.TRENDING_UP
        details["regime_reason"] = f"ADX {latest_adx:.1f} > {ADX_TREND_THRESHOLD}, EMA多头排列"

    elif has_trend and ema_bearish:
        regime = MarketRegime.TRENDING_DOWN
        details["regime_reason"] = f"ADX {latest_adx:.1f} > {ADX_TREND_THRESHOLD}, EMA空头排列"

    # 3. 压缩（无趋势时才判断）
    elif bb_ratio < BB_COMPRESSION_RATIO:
        regime = MarketRegime.COMPRESSION
        details["regime_reason"] = f"BB带宽比 {bb_ratio:.3f} < {BB_COMPRESSION_RATIO}"

    # 4. 震荡（默认）
    else:
        regime = MarketRegime.RANGING
        reasons = []
        if latest_adx <= ADX_TREND_THRESHOLD:
            reasons.append(f"ADX {latest_adx:.1f} ≤ {ADX_TREND_THRESHOLD}")
        if not (ema_bullish or ema_bearish):
            reasons.append("EMA交织无序")
        details["regime_reason"] = "; ".join(reasons) if reasons else "无明显趋势特征"
        reasons = []
        if latest_adx <= ADX_TREND_THRESHOLD:
            reasons.append(f"ADX {latest_adx:.1f} ≤ {ADX_TREND_THRESHOLD}")
        if not (ema_bullish or ema_bearish):
            reasons.append("EMA交织无序")
        details["regime_reason"] = "; ".join(reasons) if reasons else "无明显趋势特征"

    details["regime"] = regime.value
    return regime, details


def get_strategy_weights(regime: MarketRegime) -> Dict[str, float]:
    """根据市场状态获取策略权重"""
    from config.settings import REGIME_WEIGHTS
    return REGIME_WEIGHTS.get(regime.value, {"A": 0.33, "B": 0.33, "C": 0.34})


def select_model_by_weight(weights: Dict[str, float]) -> str:
    """
    根据权重随机选择一个策略模型
    权重格式: {"A": 0.30, "B": 0.60, "C": 0.10}
    """
    import random
    models = list(weights.keys())
    probs = list(weights.values())
    return random.choices(models, weights=probs, k=1)[0]
