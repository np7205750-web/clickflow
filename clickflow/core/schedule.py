# -*- coding: utf-8 -*-
"""定时与停止条件：纯逻辑，不碰系统时间函数，全部注入 now，便于测试。"""
from datetime import datetime, timedelta

HHMM_FORMAT = "%H:%M"


class ScheduleError(ValueError):
    """定时参数不合法。"""


def parse_hhmm(text):
    """'09:30' -> (9, 30)；也接受 '9:30'、'0930'。"""
    if text is None:
        raise ScheduleError("时间不能为空")
    s = str(text).strip().replace("：", ":")
    if not s:
        raise ScheduleError("时间不能为空")
    if ":" in s:
        parts = s.split(":")
        if len(parts) != 2:
            raise ScheduleError("时间格式应为 时:分，例如 09:30")
        hh, mm = parts
    elif len(s) == 4 and s.isdigit():
        hh, mm = s[:2], s[2:]
    else:
        raise ScheduleError("时间格式应为 时:分，例如 09:30")
    try:
        h, m = int(hh), int(mm)
    except ValueError:
        raise ScheduleError("时间格式应为 时:分，例如 09:30")
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ScheduleError("时间超出范围，应为 00:00 ~ 23:59")
    return h, m


def next_start(now, hhmm):
    """下一次到达该时刻的时间点；今天已过则排到明天。"""
    h, m = parse_hhmm(hhmm)
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def human_delta(delta):
    """timedelta -> '1 小时 05 分' / '12 分 30 秒'。"""
    total = int(max(0, delta.total_seconds()))
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    if h:
        return "%d 小时 %02d 分" % (h, m)
    if m:
        return "%d 分 %02d 秒" % (m, s)
    return "%d 秒" % s


class Limits(object):
    """一次运行的上限：次数 / 时长 / 绝对截止时刻，三者可叠加，任一触发即停。"""

    def __init__(self, max_clicks=0, max_seconds=0.0, until=None):
        self.max_clicks = int(max_clicks or 0)
        self.max_seconds = float(max_seconds or 0.0)
        self.until = until

    def reached(self, clicks, elapsed, now):
        """返回停止原因，未到上限返回 None。"""
        if self.max_clicks > 0 and clicks >= self.max_clicks:
            return "reached_count"
        if self.max_seconds > 0 and elapsed >= self.max_seconds:
            return "reached_time"
        if self.until is not None and now >= self.until:
            return "reached_clock"
        return None


REASON_TEXT = {
    "manual": "手动停止",
    "hotkey": "按了停止热键",
    "escape": "按了 Esc 急停",
    "panic": "鼠标甩到屏幕角落，已自动停止",
    "reached_count": "达到设定的次数",
    "reached_time": "达到设定的运行时长",
    "reached_clock": "到达定时结束时刻",
    "error": "发生错误",
}
