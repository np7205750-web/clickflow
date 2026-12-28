# -*- coding: utf-8 -*-
"""核心逻辑测试：不需要 Windows、不需要 GUI、不需要模拟器。

    python -m unittest discover -s tests -v
"""
import json
import os
import random
import tempfile
import unittest
from datetime import datetime, timedelta

from clickflow.core import config, keys, pacing, schedule
from clickflow.engine import Engine


class TestPacing(unittest.TestCase):
    def test_interval_roundtrip(self):
        self.assertAlmostEqual(pacing.interval_ms(10), 100.0)
        self.assertAlmostEqual(pacing.cps_of(100), 10.0)
        self.assertAlmostEqual(pacing.interval_ms(0.5), 2000.0)

    def test_bounds(self):
        with self.assertRaises(pacing.PacingError):
            pacing.interval_ms(0)
        with self.assertRaises(pacing.PacingError):
            pacing.interval_ms(500)
        with self.assertRaises(pacing.PacingError):
            pacing.cps_of(0)

    def test_offsets_monotonic_and_count(self):
        got = list(pacing.offsets(20, 0, 50))
        self.assertEqual(len(got), 50)
        self.assertTrue(all(b > a for a, b in zip(got, got[1:])))
        self.assertAlmostEqual(got[0], 0.05)
        self.assertAlmostEqual(got[-1], 2.5)

    def test_jitter_no_accumulated_drift(self):
        """抖动只影响单次落点，平均间隔仍等于基准间隔。"""
        rng = random.Random(7)
        got = list(pacing.offsets(10, 40, 400, rng))
        self.assertTrue(all(b > a for a, b in zip(got, got[1:])))
        for a, b in zip(got, got[1:]):
            self.assertLessEqual(b - a, 0.1 + 0.08)

    def test_jitter_bounds_respected(self):
        rng = random.Random(1)
        interval = 0.1
        for at in pacing.offsets(10, 50, 200, rng):
            n = round(at / interval)
            self.assertLessEqual(abs(at - n * interval), 0.051)

    def test_jitter_validation(self):
        with self.assertRaises(pacing.PacingError):
            pacing.check_jitter(-1)
        with self.assertRaises(pacing.PacingError):
            pacing.check_jitter(pacing.JITTER_MAX_MS + 1)


class TestSchedule(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(schedule.parse_hhmm("09:30"), (9, 30))
        self.assertEqual(schedule.parse_hhmm("9:05"), (9, 5))
        self.assertEqual(schedule.parse_hhmm("0930"), (9, 30))
        self.assertEqual(schedule.parse_hhmm("０９：３０".replace("０", "0")), (9, 30))
        for bad in ("", "24:00", "9:70", "abc", "9:1:1"):
            with self.assertRaises(schedule.ScheduleError):
                schedule.parse_hhmm(bad)

    def test_next_start_today_and_tomorrow(self):
        now = datetime(2026, 12, 28, 8, 0)
        self.assertEqual(schedule.next_start(now, "09:00"), datetime(2026, 12, 28, 9, 0))
        self.assertEqual(schedule.next_start(now, "07:00"), datetime(2026, 12, 29, 7, 0))
        self.assertEqual(schedule.next_start(datetime(2026, 12, 28, 9, 0), "09:00"),
                         datetime(2026, 12, 29, 9, 0))

    def test_human_delta(self):
        self.assertEqual(schedule.human_delta(timedelta(seconds=30)), "30 秒")
        self.assertEqual(schedule.human_delta(timedelta(minutes=12, seconds=5)), "12 分 05 秒")
        self.assertEqual(schedule.human_delta(timedelta(hours=1, minutes=5)), "1 小时 05 分")
        self.assertEqual(schedule.human_delta(timedelta(seconds=-5)), "0 秒")

    def test_limits(self):
        lim = schedule.Limits(max_clicks=3)
        self.assertIsNone(lim.reached(2, 10, datetime.now()))
        self.assertEqual(lim.reached(3, 10, datetime.now()), "reached_count")

        lim = schedule.Limits(max_seconds=5)
        self.assertIsNone(lim.reached(99, 4.9, datetime.now()))
        self.assertEqual(lim.reached(99, 5.0, datetime.now()), "reached_time")

        until = datetime(2026, 12, 28, 10, 0)
        lim = schedule.Limits(until=until)
        self.assertIsNone(lim.reached(0, 0, datetime(2026, 12, 28, 9, 59)))
        self.assertEqual(lim.reached(0, 0, until), "reached_clock")


class TestConfig(unittest.TestCase):
    def test_defaults_valid(self):
        cfg = config.Settings().validate()
        self.assertEqual(cfg.hotkey_start, "F6")
        self.assertEqual(cfg.hotkey_stop, "F7")
        self.assertAlmostEqual(cfg.interval_ms, 100.0)

    def test_invalid_values(self):
        for kw in ({"cps": 0}, {"cps": 999}, {"jitter_ms": -1}, {"button": "x"},
                   {"click_type": "triple"}, {"position": "none"},
                   {"hotkey_start": "A"}, {"hotkey_start": "F6", "hotkey_stop": "F6"},
                   {"scheduled": True, "sched_time": "25:00"}):
            cfg = config.Settings(**kw)
            with self.assertRaises(config.ConfigError, msg=str(kw)):
                cfg.validate()

    def test_roundtrip_and_persist(self):
        cfg = config.Settings(cps=25.5, jitter_ms=12, button="right", click_type="double",
                              position="fixed", x=800, y=600, scheduled=True,
                              sched_time="22:15", repeat_mode="count", max_clicks=42)
        cfg.validate()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "config.json")
            config.save(cfg, path)
            self.assertTrue(os.path.isfile(path))
            back = config.load(path)
            self.assertEqual(back.to_dict(), cfg.to_dict())
            with open(path, encoding="utf-8") as f:
                json.load(f)

    def test_broken_file_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{oops")
            self.assertEqual(config.load(path).cps, config.Settings().cps)

    def test_limits_from_settings(self):
        cfg = config.Settings(repeat_mode="count", max_clicks=7, max_minutes=2).validate()
        lim = cfg.limits()
        self.assertEqual(lim.max_clicks, 7)
        self.assertEqual(lim.max_seconds, 120.0)
        cfg = config.Settings(repeat_mode="until_stopped", max_clicks=7).validate()
        self.assertEqual(cfg.limits().max_clicks, 0)

    def test_keys_table(self):
        self.assertTrue(keys.is_valid("F6"))
        self.assertFalse(keys.is_valid("Escape"))
        self.assertEqual(keys.code("F6"), 0x75)


class FakeClock(object):
    """假时钟：sleep 只是把时间往前推，让整套节奏在毫秒内跑完。"""

    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, seconds):
        if seconds > 0:
            self.t += seconds


class FakeClicker(object):
    def __init__(self, panic_after=None):
        self.specs = []
        self.panic_after = panic_after

    def click(self, spec):
        self.specs.append(spec)

    def should_panic(self):
        return self.panic_after is not None and len(self.specs) >= self.panic_after


class TestEngine(unittest.TestCase):
    def run_engine(self, cfg, clicker=None, stop_after=None, **kw):
        clock = FakeClock()
        clicker = clicker or FakeClicker()
        events = []

        def on_event(kind, payload):
            events.append((kind, payload))
            if kind == "tick" and stop_after and payload >= stop_after:
                eng.request_stop("manual")

        eng = Engine(cfg, clicker, clock=clock, rng=random.Random(0), on_event=on_event)
        reason = eng.start(**kw)
        return eng, clicker, events, reason, clock

    def test_until_stopped_then_manual(self):
        cfg = config.Settings(cps=10).validate()
        eng, clicker, events, reason, clock = self.run_engine(cfg, stop_after=25)
        self.assertEqual(eng.clicks, 25)
        self.assertEqual(reason, "manual")
        self.assertAlmostEqual(clock.t, 2.5, places=6)
        self.assertEqual(events[0][0], "start")
        self.assertEqual(events[-1], ("stop", "manual"))
        self.assertEqual(clicker.specs[0].count, 1)

    def test_count_limit(self):
        cfg = config.Settings(cps=20, repeat_mode="count", max_clicks=10).validate()
        eng, clicker, events, reason, clock = self.run_engine(cfg, limits=cfg.limits())
        self.assertEqual(eng.clicks, 10)
        self.assertEqual(reason, "reached_count")
        self.assertAlmostEqual(clock.t, 0.5, places=6)

    def test_time_limit(self):
        cfg = config.Settings(cps=10, max_minutes=0.5).validate()   # 30 秒
        eng, clicker, events, reason, clock = self.run_engine(cfg, limits=cfg.limits())
        self.assertEqual(reason, "reached_time")
        self.assertTrue(299 <= eng.clicks <= 301, eng.clicks)
        self.assertAlmostEqual(clock.t, 30.0, places=3)

    def test_clock_deadline(self):
        cfg = config.Settings(cps=10).validate()
        eng, clicker, events, reason, clock = self.run_engine(cfg, stop_at=0.51)
        self.assertEqual(reason, "reached_clock")
        self.assertEqual(eng.clicks, 5)

    def test_panic_corner(self):
        cfg = config.Settings(cps=10, position="fixed", lock_pointer=True).validate()
        eng, clicker, events, reason, clock = self.run_engine(cfg, clicker=FakeClicker(panic_after=3))
        self.assertEqual(reason, "panic")
        self.assertEqual(eng.clicks, 3)

    def test_double_click_spec(self):
        cfg = config.Settings(cps=5, click_type="double", button="right",
                              position="fixed", x=7, y=9).validate()
        eng, clicker, events, reason, clock = self.run_engine(cfg, stop_after=2)
        spec = clicker.specs[0]
        self.assertEqual((spec.button, spec.count), ("right", 2))
        self.assertEqual((spec.fixed, spec.x, spec.y), (True, 7, 9))

    def test_no_click_when_stopped_before_first(self):
        cfg = config.Settings(cps=1).validate()
        clock = FakeClock()
        clicker = FakeClicker()
        eng = Engine(cfg, clicker, clock=clock, rng=random.Random(0))
        eng.request_stop("hotkey")
        reason = eng.start()
        self.assertEqual(reason, "hotkey")
        self.assertEqual(eng.clicks, 0)

    def test_error_propagates(self):
        class Boom(FakeClicker):
            def click(self, spec):
                raise RuntimeError("boom")

        cfg = config.Settings(cps=10).validate()
        clock = FakeClock()
        eng = Engine(cfg, Boom(), clock=clock, rng=random.Random(0))
        with self.assertRaises(RuntimeError):
            eng.start()
        self.assertFalse(eng.running)


if __name__ == "__main__":
    unittest.main()
