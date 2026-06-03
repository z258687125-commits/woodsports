"""
新闻日历 — 重大事件过滤
手动维护 + 可从 ForexFactory 抓取
"""

from datetime import datetime, timedelta
from typing import Optional, List, Dict

# 重大新闻事件（手动维护，格式: "YYYY-MM-DD HH:MM" 北京时间）
NEWS_EVENTS: List[Dict] = [
    # 示例 — 每周更新
    # {"date": "2026-06-06", "time": "20:30", "event": "NFP", "impact": "HIGH"},
    # {"date": "2026-06-12", "time": "20:30", "event": "CPI", "impact": "HIGH"},
]

# 新闻等级定义
NEWS_CONFIG = {
    "HIGH": {
        "block_minutes_before": 15,
        "block_minutes_after": 20,
        "tighten_trail_before": 5,   # 前N分钟收紧已有持仓的移动止损
        "tighten_trail_distance_r": 0.3,
    },
    "MEDIUM": {
        "block_minutes_before": 5,
        "block_minutes_after": 10,
        "tighten_trail_before": 3,
        "tighten_trail_distance_r": 0.3,
    },
    "LOW": {
        "block_minutes_before": 0,
        "block_minutes_after": 0,
        "tighten_trail_before": 0,
        "tighten_trail_distance_r": 0.0,
    },
}


def add_news_event(date_str: str, time_str: str, event: str, impact: str = "HIGH"):
    """添加新闻事件"""
    NEWS_EVENTS.append({
        "date": date_str,
        "time": time_str,
        "event": event,
        "impact": impact,
    })


def clear_expired_events():
    """清除已过期的新闻事件（保留今天的）"""
    today = datetime.now().strftime("%Y-%m-%d")
    global NEWS_EVENTS
    NEWS_EVENTS = [e for e in NEWS_EVENTS if e["date"] >= today]


def is_in_news_blackout(dt: datetime = None) -> tuple:
    """
    检查当前是否在新闻封锁期
    返回: (is_blocked: bool, event_info: Optional[dict])
    """
    if dt is None:
        dt = datetime.now()

    current_date = dt.strftime("%Y-%m-%d")

    for event in NEWS_EVENTS:
        if event["date"] != current_date:
            continue

        # 解析事件时间
        hour, minute = map(int, event["time"].split(":"))
        event_dt = dt.replace(hour=hour, minute=minute, second=0, microsecond=0)

        config = NEWS_CONFIG.get(event["impact"], NEWS_CONFIG["HIGH"])
        block_before = config["block_minutes_before"]
        block_after = config["block_minutes_after"]

        window_start = event_dt - timedelta(minutes=block_before)
        window_end = event_dt + timedelta(minutes=block_after)

        if window_start <= dt <= window_end:
            return True, event

    return False, None


def get_upcoming_news(dt: datetime = None, hours_ahead: int = 24) -> List[Dict]:
    """获取未来N小时内的新闻事件"""
    if dt is None:
        dt = datetime.now()

    upcoming = []
    cutoff = dt + timedelta(hours=hours_ahead)

    for event in NEWS_EVENTS:
        event_dt_str = f"{event['date']} {event['time']}"
        try:
            event_dt = datetime.strptime(event_dt_str, "%Y-%m-%d %H:%M")
        except ValueError:
            continue

        if dt <= event_dt <= cutoff:
            upcoming.append(event)

    return upcoming


def should_tighten_trailing(dt: datetime = None) -> tuple:
    """
    检查是否应该收紧已有持仓的移动止损
    返回: (should_tighten: bool, tighten_distance_r: float)
    """
    if dt is None:
        dt = datetime.now()

    current_date = dt.strftime("%Y-%m-%d")

    for event in NEWS_EVENTS:
        if event["date"] != current_date:
            continue

        config = NEWS_CONFIG.get(event["impact"], NEWS_CONFIG["HIGH"])
        tighten_before = config["tighten_trail_before"]

        if tighten_before <= 0:
            continue

        hour, minute = map(int, event["time"].split(":"))
        event_dt = dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
        tighten_start = event_dt - timedelta(minutes=tighten_before)

        if tighten_start <= dt < event_dt:
            return True, config["tighten_trail_distance_r"]

    return False, 0.0
