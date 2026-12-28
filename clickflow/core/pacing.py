# -*- coding: utf-8 -*-
"""点击节奏：每秒次数与毫秒间隔互转、随机抖动、无累积漂移的时间表。

设计要点：以「起点 + 第 n 次的绝对偏移」排程，而不是每次 sleep 一个间隔，
否则抖动与调度误差会一路累积，跑一分钟实际 CPS 就跑偏了。
"""
import random

CPS_MIN = 0.1
CPS_MAX = 200.0
JITTER_MAX_MS = 500.0


class PacingError(ValueError):
    """节奏参数不合法。"""


def interval_ms(cps):
    """每秒次数 -> 单次间隔毫秒数。"""
    try:
        cps = float(cps)
    except (TypeError, ValueError):
        raise PacingError("每秒次数必须是数字")
    if not (CPS_MIN <= cps <= CPS_MAX):
        raise PacingError("每秒次数需在 %.1f ~ %.0f 之间" % (CPS_MIN, CPS_MAX))
    return 1000.0 / cps


def cps_of(interval):
    """单次间隔毫秒数 -> 每秒次数。"""
    try:
        interval = float(interval)
    except (TypeError, ValueError):
        raise PacingError("间隔必须是数字")
    if interval <= 0:
        raise PacingError("间隔必须大于 0 毫秒")
    cps = 1000.0 / interval
    if not (CPS_MIN <= cps <= CPS_MAX):
        raise PacingError("间隔需在 %.0f ~ %.0f 毫秒之间" % (1000.0 / CPS_MAX, 1000.0 / CPS_MIN))
    return cps


def check_jitter(jitter_ms):
    try:
        jitter_ms = float(jitter_ms)
    except (TypeError, ValueError):
        raise PacingError("抖动必须是数字")
    if not (0 <= jitter_ms <= JITTER_MAX_MS):
        raise PacingError("抖动需在 0 ~ %.0f 毫秒之间" % JITTER_MAX_MS)
    return jitter_ms


def offsets(cps, jitter_ms=0.0, count=None, rng=None):
    """生成每次点击相对起点的绝对偏移（秒），严格递增。

    count 为 None 表示不限次数（无限生成器）。
    """
    interval = interval_ms(cps) / 1000.0
    jitter = check_jitter(jitter_ms) / 1000.0
    rng = rng or random.Random()
    i = 0
    last = 0.0
    while count is None or i < count:
        i += 1
        at = i * interval
        if jitter > 0:
            at += rng.uniform(-jitter, jitter)
        # 抖动可能把落点顶到上一次之前：夹住，保证单调
        if at <= last:
            at = last + 0.001
        last = at
        yield at


def estimate_cps(cps, jitter_ms):
    """抖动的存在不会改变平均 CPS（上下对称），这里给出用于展示的名义值。"""
    return float(cps)
