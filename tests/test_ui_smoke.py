# -*- coding: utf-8 -*-
"""界面冒烟测试：用 tkinter 替身把整套建窗流程跑一遍，验证联动与校验。

覆盖点
  * 三个页签都能构建，控件参数没有拼错
  * 速度输入 → 间隔文案 → 滑块回写 的双向联动
  * 位置、重复方式、定时开关切换时控件启用状态正确
  * 界面取值 → Settings 校验 这条主干路径
  * 点「开始」在非 Windows 上会被挡住（不抛异常）
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    import tkinter  # noqa: F401
    HAS_TK = True
except ImportError:
    HAS_TK = False

import fake_tk

fake_tk.install(force=True)

from clickflow import ui  # noqa: E402
from clickflow.platform.backend import NullBackend  # noqa: E402


def setUpModule():
    """把界面用的系统层钉成空实现。

    否则在 Windows 上跑 CI 时，App 会拿到真的 WindowsBackend：
    热键轮询真的开线程、点「开始」真的会起点击线程，测试就变成有副作用的了。
    """
    ui.get_backend = lambda: NullBackend()


class UiSmoke(unittest.TestCase):
    def setUp(self):
        self.app = ui.App()

    def tearDown(self):
        try:
            if self.app.watcher:
                self.app.watcher.stop()
            self.app.destroy()
        except Exception:
            pass

    def test_build_ok(self):
        self.assertEqual(len(self.app.nb.tabs), 3)
        self.assertEqual([t[1] for t in self.app.nb.tabs], ["点击", "定时", "热键"])

    def test_defaults_rendered(self):
        self.assertEqual(self.app.cps_var.get(), "10")
        self.assertIn("100", self.app.interval_lbl.text)

    def test_cps_updates_interval_and_scale(self):
        self.app.cps_var.set("20")
        self.assertIn("50", self.app.interval_lbl.text)
        self.assertAlmostEqual(float(self.app.cps_scale.get()), 20.0, places=3)

    def test_bad_cps_keeps_placeholder(self):
        self.app.cps_var.set("9999")
        self.assertIn("—", self.app.interval_lbl.text)

    def test_scale_moves_input(self):
        self.app._scale_moved("5.0")
        self.assertEqual(self.app.cps_var.get(), "5")

    def test_position_toggle_enables_entries(self):
        self.app.pos_var.set("fixed")
        self.app._pos_changed()
        self.assertIn("normal", self.app.x_entry.state())
        self.app.pos_var.set("cursor")
        self.app._pos_changed()
        self.assertIn("disabled", self.app.x_entry.state())

    def test_repeat_toggle(self):
        self.app.repeat_var.set("count")
        self.app._repeat_changed()
        self.assertNotIn("disabled", self.app.clicks_entry.state())
        self.app.repeat_var.set("until_stopped")
        self.app._repeat_changed()
        self.assertIn("disabled", self.app.clicks_entry.state())

    def test_schedule_hint(self):
        self.app.sched_var.set(True)
        self.app.sched_time_var.set("07:30")
        self.app._sched_changed()
        self.assertIn("下一次", self.app.sched_hint.text)
        self.app.sched_var.set(False)
        self.app._sched_changed()
        self.assertIn("未启用", self.app.sched_hint.text)

    def test_collect_roundtrip(self):
        self.app.cps_var.set("33")
        self.app.jitter_var.set("15")
        self.app.button_var.set("right")
        self.app.click_type_var = self.app.type_var
        self.app.type_var.set("double")
        cfg = self.app._collect()
        self.assertAlmostEqual(cfg.cps, 33.0)
        self.assertAlmostEqual(cfg.jitter_ms, 15.0)
        self.assertEqual(cfg.button, "right")
        self.assertEqual(cfg.click_type, "double")

    def test_collect_rejects_bad_value(self):
        self.app.cps_var.set("0")
        with self.assertRaises(Exception):
            self.app._collect()

    def test_start_blocked_off_windows(self):
        """非 Windows 上点开始只应弹提示，不应抛异常或进入运行态。"""
        self.app._on_start_click()
        self.assertIsNone(self.app.engine)

    def test_running_ui_state(self):
        self.app._set_running_ui(True)
        self.assertIn("disabled", self.app.go_btn.state())
        self.assertNotIn("disabled", self.app.stop_btn.state())
        self.app._set_running_ui(False)
        self.assertNotIn("disabled", self.app.go_btn.state())
        self.assertIn("disabled", self.app.stop_btn.state())

    def test_stats_format(self):
        self.assertEqual(self.app._fmt(5), "0:05")
        self.assertEqual(self.app._fmt(65), "1:05")
        self.assertEqual(self.app._fmt(3725), "1:02:05")
        self.app._t0 = 100.0
        self.app._render_stats(50)
        self.assertEqual(self.app.stat_lbls["clicks"].text, "50")


if __name__ == "__main__":
    unittest.main()
