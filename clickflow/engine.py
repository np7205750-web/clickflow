# -*- coding: utf-8 -*-
"""点击引擎：只管节奏与停止条件，不关心鼠标怎么点。

鼠标动作、系统时钟都由外部注入，所以整套逻辑在 Linux/CI 上也能跑完整测试。
"""
import time

from .core import pacing, schedule


class SystemClock(object):
    def now(self):
        return time.perf_counter()

    def sleep(self, seconds):
        if seconds > 0:
            time.sleep(seconds)


class ClickSpec(object):
    """一次点击要做什么。引擎给 clicker 的唯一输入。"""

    __slots__ = ("button", "count", "fixed", "x", "y", "lock", "panic")

    def __init__(self, button, count, fixed, x=0, y=0, lock=False, panic=True):
        self.button = button
        self.count = count          # 1 = 单击，2 = 双击
        self.fixed = fixed          # True = 在固定坐标点，False = 跟随光标
        self.x = x
        self.y = y
        self.lock = lock
        self.panic = panic

    @classmethod
    def of(cls, cfg):
        return cls(cfg.button,
                   2 if cfg.click_type == "double" else 1,
                   cfg.position == "fixed",
                   cfg.x, cfg.y, cfg.lock_pointer, cfg.panic_corner)


class Engine(object):
    """单次运行的生命周期：start() 阻塞跑完，request_stop() 随时打断。

    on_event(kind, payload) 会在运行线程里被调用：
        ("start", spec)             开始
        ("tick",  clicks)           每点完一次
        ("stop",  reason)           结束，reason 见 schedule.REASON_TEXT
    """

    def __init__(self, cfg, clicker, clock=None, rng=None, on_event=None):
        self.cfg = cfg
        self.clicker = clicker
        self.clock = clock or SystemClock()
        self.rng = rng
        self.on_event = on_event or (lambda kind, payload: None)

        self.clicks = 0
        self._stop_reason = None
        self._running = False
        self.elapsed = 0.0

    # ---------------------------------------------------------------- 控制
    def request_stop(self, reason="manual"):
        self._stop_reason = reason

    def reset(self):
        """复用同一个 Engine 跑下一轮之前调用；能保留「开始前就被叫停」的语义。"""
        self._stop_reason = None
        self.clicks = 0
        self.elapsed = 0.0

    @property
    def running(self):
        return self._running

    @property
    def stop_requested(self):
        """已收到停止请求时返回原因，否则 None。"""
        return self._stop_reason

    def _emit(self, kind, payload=None):
        self.on_event(kind, payload)

    # ---------------------------------------------------------------- 主循环
    def start(self, stop_at=None, limits=None):
        cfg = self.cfg
        limits = limits or schedule.Limits()
        spec = ClickSpec.of(cfg)
        clock = self.clock

        self.clicks = 0
        self._running = True
        t0 = clock.now()
        self._emit("start", spec)

        reason = None
        try:
            for offset in pacing.offsets(cfg.cps, cfg.jitter_ms, None, self.rng):
                target = t0 + offset
                if not self._wait_until(target, t0, limits, stop_at):
                    reason = self._stop_reason or "manual"
                    break

                self.clicker.click(spec)
                self.clicks += 1
                self.elapsed = clock.now() - t0
                self._emit("tick", self.clicks)

                if spec.panic and self.clicker.should_panic():
                    reason = "panic"
                    break
                hit = limits.reached(self.clicks, self.elapsed, clock.now())
                if hit:
                    reason = hit
                    break
        except Exception:
            self._running = False
            self.elapsed = clock.now() - t0
            self._emit("stop", "error")
            raise
        finally:
            self.elapsed = clock.now() - t0

        self._running = False
        self._emit("stop", reason or "manual")
        return reason or "manual"

    def _wait_until(self, target, t0, limits, stop_at):
        """分片睡眠到目标时刻；期间响应停止请求与时限。"""
        while True:
            now = self.clock.now()
            if now >= target:
                return True
            if self._stop_reason:
                return False
            if stop_at is not None and now >= stop_at:
                self._stop_reason = "reached_clock"
                return False
            hit = limits.reached(self.clicks, now - t0, now)
            if hit:
                self._stop_reason = hit
                return False
            # 分片：既能及时停，又不会把 CPU 睡成忙等
            self.clock.sleep(min(0.05, target - now))
