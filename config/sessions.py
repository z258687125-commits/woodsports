"""
交易时段管理 — 北京时间 (UTC+8)
提供当前时段判定、时段权重修正等功能
"""

from datetime import datetime, time
import pytz

BJT = pytz.timezone("Asia/Shanghai")

# 时段定义
SESSION_DEFS = {
    "ASIA":   (time(8, 0),  time(14, 0)),   # 08:00-14:00
    "LONDON": (time(14, 0), time(20, 0)),   # 14:00-20:00
    "NY":     (time(20, 0), time(23, 59)),  # 20:00-00:00
    "NY_LATE":(time(0, 0),  time(1, 0)),    # 00:00-01:00 (美盘尾盘)
    "CLOSED": (time(1, 0),  time(8, 0)),    # 01:00-08:00 关闭
}

# 时段修正系数
SESSION_MODIFIER = {
    "ASIA":    {"B": -0.05, "T": +0.05},
    "LONDON":  {"B":  0.00, "T":  0.00},
    "NY":      {"B": 0.00, "T": 0.00},
    "NY_LATE": {"B": 0.00, "T": 0.00},
    "CLOSED":  {"B": 0.00, "T": 0.00},  # 不交易
}


def get_current_session(dt: datetime = None) -> str:
    """返回当前时段名称"""
    if dt is None:
        dt = datetime.now(BJT)
    t = dt.time()

    for session, (start, end) in SESSION_DEFS.items():
        if session == "NY_LATE" or session == "CLOSED":
            # 跨午夜时段
            if t >= start and t < end:
                return session
        else:
            if start <= t < end:
                return session

    return "CLOSED"


def is_trading_allowed(dt: datetime = None) -> bool:
    """当前是否允许交易"""
    session = get_current_session(dt)
    return session != "CLOSED"


def get_session_weight_modifier(dt: datetime = None) -> dict:
    """获取当前时段的策略权重修正系数"""
    session = get_current_session(dt)
    return SESSION_MODIFIER.get(session, {"B": 0.0, "T": 0.0})


def apply_session_modifier(base_weights: dict, session: str) -> dict:
    """
    将时段修正应用到基础权重
    base_weights: {"B": 0.40, "T": 0.60}
    返回修正后的权重，确保各模型权重 >= 0.05
    """
    modifier = SESSION_MODIFIER.get(session, {"B": 0.0, "T": 0.0})
    adjusted = {}
    for model in ["B", "T"]:
        adjusted[model] = max(0.05, base_weights.get(model, 0.33) + modifier.get(model, 0.0))

    # 归一化
    total = sum(adjusted.values())
    if total > 0:
        adjusted = {k: v / total for k, v in adjusted.items()}

    return adjusted


def get_session_info(dt: datetime = None) -> dict:
    """获取完整的当前时段信息"""
    if dt is None:
        dt = datetime.now(BJT)
    session = get_current_session(dt)

    # 获取时段范围
    start, end = SESSION_DEFS.get(session, (time(0, 0), time(0, 0)))

    return {
        "timestamp": dt.isoformat(),
        "session": session,
        "session_start": start.strftime("%H:%M"),
        "session_end": end.strftime("%H:%M"),
        "is_trading": session != "CLOSED",
        "modifier": SESSION_MODIFIER.get(session, {}),
        "hour": dt.hour,
        "minute": dt.minute,
        "weekday": dt.weekday(),
    }
