# -*- coding: utf-8 -*-
"""界面：单窗口三页，一屏管完「怎么点 / 什么时候点 / 用什么键点」。

界面上任何操作都先落到 Settings 校验，再交给引擎，避免非法输入跑进点击线程。
"""
import queue
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox, ttk

from . import __version__
from .core import config, keys, pacing, schedule
from .engine import Engine
from .platform import get_backend
from .platform.backend import KeyWatcher

BG = "#f5f6f8"
CARD = "#ffffff"
TEXT = "#1b1d21"
DIM = "#6b7280"
ACCENT = "#2f7a5a"
DANGER = "#b3402f"

FONT = ("Microsoft YaHei UI", 10)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_T = ("Microsoft YaHei UI", 16, "bold")
FONT_S = ("Microsoft YaHei UI", 9)


class App(tk.Tk):
    def __init__(self):
        tk.Tk.__init__(self)
        self.backend = get_backend()
        self.backend.prepare()
        self.cfg = config.load()

        self.engine = None
        self.worker = None
        self.events = queue.Queue()
        self.watcher = None
        self.next_start_at = None
        self._picking = False
        self._syncing = False

        self.title("顺点 ClickFlow %s" % __version__)
        self.configure(bg=BG)
        self.minsize(568, 748)
        self.geometry("568x748")
        self._style()
        self._set_icon()
        self._build()
        self._apply(self.cfg)
        self._start_watcher()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.after(60, self._poll)
        self.after(500, self._tick_clock)

    # ------------------------------------------------------------ 外观
    def _set_icon(self):
        """设置窗口图标：源码运行取项目 assets，打包后取 PyInstaller 解包目录。"""
        import os
        import sys
        root = getattr(sys, "_MEIPASS", None) or os.path.dirname(
            os.path.dirname(os.path.abspath(__file__)))
        for name in ("clickflow.ico", "assets/clickflow.png"):
            path = os.path.join(root, "assets", name) if "/" not in name else os.path.join(root, name)
            if os.path.isfile(path):
                try:
                    self.iconbitmap(path)
                    return
                except tk.TclError:
                    continue

    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", font=FONT, background=BG, foreground=TEXT)
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", padding=(18, 9), font=FONT)
        st.map("TNotebook.Tab", background=[("selected", CARD)],
               foreground=[("selected", ACCENT)])
        st.configure("TFrame", background=BG)
        st.configure("Card.TFrame", background=CARD)
        st.configure("TLabel", background=BG, foreground=TEXT)
        st.configure("Card.TLabel", background=CARD, foreground=TEXT)
        st.configure("Dim.TLabel", background=BG, foreground=DIM, font=FONT_S)
        st.configure("CardDim.TLabel", background=CARD, foreground=DIM, font=FONT_S)
        st.configure("Title.TLabel", background=BG, foreground=TEXT, font=FONT_T)
        st.configure("TCheckbutton", background=CARD)
        st.configure("TRadiobutton", background=CARD)
        st.configure("TButton", padding=(12, 7))
        st.configure("TEntry", font=FONT)
        st.configure("TSpinbox", font=FONT)
        st.configure("TCombobox", font=FONT)
        st.configure("Go.TButton", font=("Microsoft YaHei UI", 12, "bold"),
                     padding=(10, 12))
        st.configure("Stop.TButton", font=("Microsoft YaHei UI", 11),
                     padding=(10, 12))
        self.option_add("*TCombobox*Listbox.font", FONT)

    def _card(self, parent, pad=14):
        outer = tk.Frame(parent, bg=BG)
        outer.pack(fill="x", pady=(0, 10))
        inner = tk.Frame(outer, bg=CARD, highlightbackground="#e3e6ea",
                         highlightthickness=1)
        inner.pack(fill="x")
        body = tk.Frame(inner, bg=CARD)
        body.pack(fill="x", padx=pad, pady=pad)
        return body

    def _head(self, parent, text, hint=None):
        tk.Label(parent, text=text, bg=CARD, fg=TEXT, font=FONT_B,
                 anchor="w").pack(fill="x")
        if hint:
            tk.Label(parent, text=hint, bg=CARD, fg=DIM, font=FONT_S,
                     anchor="w", justify="left").pack(fill="x", pady=(2, 6))
        else:
            tk.Frame(parent, bg=CARD, height=6).pack()

    # ------------------------------------------------------------ 搭建
    def _build(self):
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=18, pady=(14, 6))
        ttk.Label(top, text="顺点 ClickFlow", style="Title.TLabel").pack(anchor="w")
        ttk.Label(top, style="Dim.TLabel",
                  text="毫秒级节奏 · 热键随手可停 · 全程离线，不联网、不上传").pack(anchor="w")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=18)
        self.nb = nb

        t1 = tk.Frame(nb, bg=BG)
        t2 = tk.Frame(nb, bg=BG)
        t3 = tk.Frame(nb, bg=BG)
        nb.add(t1, text="点击")
        nb.add(t2, text="定时")
        nb.add(t3, text="热键")

        self._build_click(t1)
        self._build_schedule(t2)
        self._build_hotkeys(t3)
        self._build_footer()

    def _build_click(self, page):
        # ---- 速度
        c = self._card(page)
        self._head(c, "速度", "输入每秒次数，或拖滑块；下方实时算出间隔。")
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x")
        self.cps_var = tk.StringVar(value="10")
        self.interval_lbl = tk.Label(row, text="", bg=CARD, fg=ACCENT, font=FONT_B)
        ttk.Spinbox(row, from_=pacing.CPS_MIN, to=pacing.CPS_MAX, increment=0.5,
                    textvariable=self.cps_var, width=7,
                    command=self._cps_changed).pack(side="left")
        tk.Label(row, text="次/秒", bg=CARD, fg=TEXT).pack(side="left", padx=(6, 14))
        self.interval_lbl.pack(side="left")
        self.cps_var.trace_add("write", lambda *a: self._cps_changed())

        self.cps_scale = tk.Scale(c, from_=0.5, to=50, orient="horizontal",
                                  resolution=0.5, showvalue=False, bg=CARD,
                                  highlightthickness=0, troughcolor="#e3e6ea",
                                  sliderrelief="flat", command=self._scale_moved)
        self.cps_scale.pack(fill="x", pady=(10, 0))

        jr = tk.Frame(c, bg=CARD)
        jr.pack(fill="x", pady=(10, 0))
        self.jitter_var = tk.StringVar(value="0")
        tk.Label(jr, text="随机抖动 ±", bg=CARD, fg=TEXT).pack(side="left")
        ttk.Spinbox(jr, from_=0, to=pacing.JITTER_MAX_MS, increment=5,
                    textvariable=self.jitter_var, width=7).pack(side="left", padx=4)
        tk.Label(jr, text="毫秒", bg=CARD, fg=TEXT).pack(side="left")
        tk.Label(jr, text="  让点击间隔有些自然起伏，不像机器", bg=CARD,
                 fg=DIM, font=FONT_S).pack(side="left")

        # ---- 点击方式
        c = self._card(page)
        self._head(c, "点哪里、怎么点")
        r1 = tk.Frame(c, bg=CARD)
        r1.pack(fill="x")
        self.button_var = tk.StringVar(value="left")
        self.type_var = tk.StringVar(value="single")
        tk.Label(r1, text="鼠标键", bg=CARD).pack(side="left")
        ttk.Combobox(r1, textvariable=self.button_var, width=6, state="readonly",
                     values=("left", "right", "middle")).pack(side="left", padx=(6, 18))
        tk.Label(r1, text="点击方式", bg=CARD).pack(side="left")
        ttk.Combobox(r1, textvariable=self.type_var, width=8, state="readonly",
                     values=("single", "double")).pack(side="left", padx=6)
        tk.Label(r1, text="  （单击 / 双击）", bg=CARD, fg=DIM,
                 font=FONT_S).pack(side="left")

        r2 = tk.Frame(c, bg=CARD)
        r2.pack(fill="x", pady=(12, 0))
        self.pos_var = tk.StringVar(value="cursor")
        ttk.Radiobutton(r2, text="跟随光标", value="cursor", variable=self.pos_var,
                        command=self._pos_changed).pack(side="left")
        ttk.Radiobutton(r2, text="固定坐标", value="fixed", variable=self.pos_var,
                        command=self._pos_changed).pack(side="left", padx=(14, 0))

        r3 = tk.Frame(c, bg=CARD)
        r3.pack(fill="x", pady=(8, 0))
        self.x_var = tk.StringVar(value="0")
        self.y_var = tk.StringVar(value="0")
        tk.Label(r3, text="X", bg=CARD).pack(side="left")
        self.x_entry = ttk.Entry(r3, textvariable=self.x_var, width=7)
        self.x_entry.pack(side="left", padx=(4, 12))
        tk.Label(r3, text="Y", bg=CARD).pack(side="left")
        self.y_entry = ttk.Entry(r3, textvariable=self.y_var, width=7)
        self.y_entry.pack(side="left", padx=(4, 12))
        self.pick_btn = ttk.Button(r3, text="拾取光标位置", command=self._pick_point)
        self.pick_btn.pack(side="left")

        # ---- 停止条件
        c = self._card(page)
        self._head(c, "什么时候停", "随时按 Esc 都能急停，这一条永远有效。")
        self.repeat_var = tk.StringVar(value="until_stopped")
        ttk.Radiobutton(c, text="一直点到手动停止（热键 / Esc / 按钮）",
                        value="until_stopped", variable=self.repeat_var,
                        command=self._repeat_changed).pack(anchor="w")
        rr = tk.Frame(c, bg=CARD)
        rr.pack(fill="x", pady=(6, 0))
        ttk.Radiobutton(rr, text="点满", value="count", variable=self.repeat_var,
                        command=self._repeat_changed).pack(side="left")
        self.clicks_var = tk.StringVar(value="100")
        self.clicks_entry = ttk.Spinbox(rr, from_=1, to=10 ** 8, increment=10,
                                        textvariable=self.clicks_var, width=8)
        self.clicks_entry.pack(side="left", padx=4)
        tk.Label(rr, text="次后自停", bg=CARD).pack(side="left")

        rt = tk.Frame(c, bg=CARD)
        rt.pack(fill="x", pady=(10, 0))
        tk.Label(rt, text="运行时长上限", bg=CARD).pack(side="left")
        self.minutes_var = tk.StringVar(value="0")
        ttk.Spinbox(rt, from_=0, to=1440, increment=1, textvariable=self.minutes_var,
                    width=6).pack(side="left", padx=4)
        tk.Label(rt, text="分钟（0 = 不限）", bg=CARD).pack(side="left")

    def _build_schedule(self, page):
        c = self._card(page)
        self._head(c, "定时开始", "到点自己开始点，点满时长自己停；笔记本挂着也能安心。")
        tr = tk.Frame(c, bg=CARD)
        tr.pack(fill="x")
        self.sched_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(tr, text="启用定时", variable=self.sched_var,
                        command=self._sched_changed).pack(side="left")
        tk.Label(tr, text="  开始时间", bg=CARD).pack(side="left")
        self.sched_time_var = tk.StringVar(value="09:00")
        ttk.Entry(tr, textvariable=self.sched_time_var, width=7).pack(side="left", padx=4)
        tk.Label(tr, text="运行", bg=CARD).pack(side="left")
        self.sched_min_var = tk.StringVar(value="30")
        ttk.Spinbox(tr, from_=0.1, to=1440, increment=1, textvariable=self.sched_min_var,
                    width=6).pack(side="left", padx=4)
        tk.Label(tr, text="分钟", bg=CARD).pack(side="left")
        self.sched_hint = tk.Label(c, text="", bg=CARD, fg=ACCENT, font=FONT_S,
                                   anchor="w", justify="left")
        self.sched_hint.pack(fill="x", pady=(8, 0))

        c = self._card(page)
        self._head(c, "系统不睡觉", "长时间连点时最怕半路熄屏，勾上后运行期间保持唤醒。")
        self.awake_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(c, text="点击运行期间防止系统休眠、防熄屏",
                        variable=self.awake_var).pack(anchor="w")

        c = self._card(page)
        self._head(c, "防失控", "连点把鼠标抢走后，最需要一个能立刻夺回控制权的动作。")
        self.panic_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(c, text="鼠标甩到屏幕任意角落，立即停止",
                        variable=self.panic_var).pack(anchor="w")
        tk.Label(c, text="Esc 急停永远生效，不受此处设置影响。", bg=CARD,
                 fg=DIM, font=FONT_S, anchor="w").pack(fill="x", pady=(6, 0))

        c = self._card(page)
        self._head(c, "其它")
        self.minimize_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(c, text="开始后最小化窗口，不挡视线",
                        variable=self.minimize_var).pack(anchor="w")

    def _build_hotkeys(self, page):
        c = self._card(page)
        self._head(c, "开始 / 停止热键",
                   "窗口在后台、甚至被全屏游戏盖住时同样有效，不必切回来点按钮。")
        r1 = tk.Frame(c, bg=CARD)
        r1.pack(fill="x")
        self.hk_start_var = tk.StringVar(value="F6")
        self.hk_stop_var = tk.StringVar(value="F7")
        tk.Label(r1, text="开始", bg=CARD).pack(side="left")
        ttk.Combobox(r1, textvariable=self.hk_start_var, values=keys.NAMES, width=8,
                     state="readonly").pack(side="left", padx=(6, 20))
        tk.Label(r1, text="停止", bg=CARD).pack(side="left")
        ttk.Combobox(r1, textvariable=self.hk_stop_var, values=keys.NAMES, width=8,
                     state="readonly").pack(side="left", padx=6)
        ttk.Button(c, text="恢复默认 F6 / F7", command=self._reset_hotkeys).pack(
            anchor="w", pady=(12, 0))

        c = self._card(page)
        self._head(c, "急停")
        tk.Label(c, text="Esc —— 任何时候按下都立刻停止点击，固定保留，不可改。",
                 bg=CARD, fg=TEXT, anchor="w", justify="left").pack(fill="x")
        tk.Label(c, text="建议：开始热键和停止热键不要用同一个；也不要和常用游戏键冲突。",
                 bg=CARD, fg=DIM, font=FONT_S, anchor="w",
                 justify="left").pack(fill="x", pady=(6, 0))

        c = self._card(page)
        self._head(c, "配置")
        tk.Label(c, text="所有设置自动保存，下次打开就是上次的样子。", bg=CARD,
                 fg=DIM, font=FONT_S, anchor="w").pack(fill="x")
        ttk.Button(c, text="打开配置文件所在目录", command=self._open_config_dir).pack(
            anchor="w", pady=(10, 0))

    def _build_footer(self):
        foot = tk.Frame(self, bg=BG)
        foot.pack(fill="x", padx=18, pady=(10, 14))

        box = tk.Frame(foot, bg=CARD, highlightbackground="#e3e6ea",
                       highlightthickness=1)
        box.pack(fill="x")

        inner = tk.Frame(box, bg=CARD)
        inner.pack(fill="x", padx=14, pady=12)

        self.status_lbl = tk.Label(inner, text="待命", bg=CARD, fg=TEXT, font=FONT_B,
                                   anchor="w")
        self.status_lbl.grid(row=0, column=0, columnspan=4, sticky="w")

        self.stat_lbls = {}
        specs = (("clicks", "已点击"), ("cps", "实时"), ("time", "用时"))
        for i, (k, label) in enumerate(specs):
            wrap = tk.Frame(inner, bg=CARD)
            wrap.grid(row=1, column=i, sticky="w", pady=(8, 0), padx=(0, 18))
            tk.Label(wrap, text=label, bg=CARD, fg=DIM, font=FONT_S).pack(anchor="w")
            v = tk.Label(wrap, text="—", bg=CARD, fg=TEXT, font=FONT_B)
            v.pack(anchor="w")
            self.stat_lbls[k] = v

        btns = tk.Frame(box, bg=CARD)
        btns.pack(fill="x", padx=14, pady=(0, 12))
        self.go_btn = ttk.Button(btns, text="开始  F6", style="Go.TButton",
                                 command=self._on_start_click)
        self.go_btn.pack(side="left", fill="x", expand=True)
        self.stop_btn = ttk.Button(btns, text="停止  F7", style="Stop.TButton",
                                   command=lambda: self._stop("manual"))
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.stop_btn.state(["disabled"])

        credit = tk.Label(
            foot,
            text="v%s  ·  Apache License 2.0  ·  © 2026 np7205750-web  ·  "
                 "github.com/np7205750-web/clickflow" % __version__,
            bg=BG, fg=DIM, font=FONT_S, anchor="w", cursor="hand2")
        credit.pack(fill="x", pady=(6, 0))
        credit.bind("<Button-1>", lambda _e: self._open_repo())

    def _open_repo(self):
        try:
            import webbrowser
            webbrowser.open("https://github.com/np7205750-web/clickflow")
        except Exception:
            pass

    # ------------------------------------------------------------ 同步
    def _apply(self, cfg):
        self._syncing = True
        self.cps_var.set("%g" % cfg.cps)
        self.jitter_var.set("%g" % cfg.jitter_ms)
        self.button_var.set(cfg.button)
        self.type_var.set(cfg.click_type)
        self.pos_var.set(cfg.position)
        self.x_var.set(str(cfg.x))
        self.y_var.set(str(cfg.y))
        self.repeat_var.set(cfg.repeat_mode)
        self.clicks_var.set(str(cfg.max_clicks))
        self.minutes_var.set("%g" % cfg.max_minutes)
        self.sched_var.set(cfg.scheduled)
        self.sched_time_var.set(cfg.sched_time)
        self.sched_min_var.set("%g" % cfg.sched_minutes)
        self.awake_var.set(cfg.keep_awake)
        self.panic_var.set(cfg.panic_corner)
        self.minimize_var.set(cfg.minimize_on_start)
        self.hk_start_var.set(cfg.hotkey_start)
        self.hk_stop_var.set(cfg.hotkey_stop)
        self._syncing = False
        self._pos_changed()
        self._repeat_changed()
        self._sched_changed()
        self._cps_changed()

    def _collect(self):
        cfg = config.Settings(
            cps=self.cps_var.get(), jitter_ms=self.jitter_var.get(),
            button=self.button_var.get(), click_type=self.type_var.get(),
            position=self.pos_var.get(),
            x=self.x_var.get() if self.x_var.get().strip() else 0,
            y=self.y_var.get() if self.y_var.get().strip() else 0,
            repeat_mode=self.repeat_var.get(), max_clicks=self.clicks_var.get() or 1,
            max_minutes=self.minutes_var.get() or 0,
            hotkey_start=self.hk_start_var.get(), hotkey_stop=self.hk_stop_var.get(),
            keep_awake=self.awake_var.get(), panic_corner=self.panic_var.get(),
            scheduled=self.sched_var.get(), sched_time=self.sched_time_var.get(),
            sched_minutes=self.sched_min_var.get() or 30,
            minimize_on_start=self.minimize_var.get(),
        )
        return cfg.validate()

    # ------------------------------------------------------------ 联动
    def _cps_changed(self):
        if self._syncing:
            return
        try:
            ms = pacing.interval_ms(self.cps_var.get())
        except pacing.PacingError:
            self.interval_lbl.config(text="间隔 —")
            return
        self.interval_lbl.config(text="间隔 ≈ %.1f 毫秒" % ms)
        if abs(self.cps_scale.get() - float(self.cps_var.get() or 0)) > 1e-9:
            self._syncing = True
            self.cps_scale.set(min(50, max(0.5, float(self.cps_var.get() or 1))))
            self._syncing = False

    def _scale_moved(self, value):
        if self._syncing:
            return
        try:
            v = float(value)
        except ValueError:
            return
        self._syncing = True
        self.cps_var.set("%g" % v)
        self._syncing = False
        self._cps_changed()

    def _pos_changed(self):
        fixed = self.pos_var.get() == "fixed"
        state = "normal" if fixed else "disabled"
        for w in (self.x_entry, self.y_entry, self.pick_btn):
            w.state([state])

    def _repeat_changed(self):
        if self.repeat_var.get() == "count":
            self.clicks_entry.state(["!disabled"])
        else:
            self.clicks_entry.state(["disabled"])

    def _sched_changed(self):
        self.next_start_at = None
        if not self.sched_var.get():
            self.sched_hint.config(text="未启用，点「开始」立即运行。")
            return
        try:
            self.next_start_at = schedule.next_start(datetime.now(), self.sched_time_var.get())
        except schedule.ScheduleError as e:
            self.sched_hint.config(text=str(e))
            return
        self.sched_hint.config(text="下一次：%s" % self.next_start_at.strftime("%m-%d %H:%M"))

    def _reset_hotkeys(self):
        self.hk_start_var.set("F6")
        self.hk_stop_var.set("F7")
        self._start_watcher()

    def _open_config_dir(self):
        import os
        import subprocess
        path = config.config_path()
        d = os.path.dirname(path)
        if not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        try:
            subprocess.Popen(["explorer", "/select,", path])
        except OSError:
            messagebox.showinfo("配置文件位置", path)

    # ------------------------------------------------------------ 拾取坐标
    def _pick_point(self):
        if self._picking:
            return
        self._picking = True
        self.pick_btn.state(["disabled"])
        self.pick_btn.config(text="3 秒后取点…")
        self.after(3000, self._grab_point)

    def _grab_point(self):
        self._picking = False
        self.pick_btn.config(text="拾取光标位置")
        self.pick_btn.state(["!disabled"])
        pos = self.backend.pointer()
        if not pos:
            messagebox.showwarning("取点失败", "读不到光标位置，请确认在 Windows 上运行。")
            return
        self.x_var.set(str(pos[0]))
        self.y_var.set(str(pos[1]))

    # ------------------------------------------------------------ 热键
    def _start_watcher(self):
        if self.watcher:
            self.watcher.stop()
            self.watcher = None
        try:
            start = self.hk_start_var.get()
            stop = self.hk_stop_var.get()
        except tk.TclError:
            return
        watcher = KeyWatcher(self.backend,
                             lambda name: self.events.put(("hotkey", name)))
        try:
            watcher.set_hotkeys(start, stop)
        except KeyError:
            return
        watcher.start()
        self.watcher = watcher

    def _on_hotkey(self, name):
        if name == "escape":
            if self.engine and self.engine.running:
                self._stop("escape")
            return
        if name == "stop":
            if self.engine and self.engine.running:
                self._stop("hotkey")
            return
        if name == "start" and not (self.engine and self.engine.running):
            self._on_start_click()

    # ------------------------------------------------------------ 运行
    def _on_start_click(self):
        if self.backend.name != "windows":
            messagebox.showwarning("仅支持 Windows",
                                   "这个版本的点击功能只针对 Windows 编写。")
            return
        try:
            cfg = self._collect()
        except config.ConfigError as e:
            messagebox.showerror("设置有问题", str(e))
            return
        self.cfg = cfg
        try:
            config.save(cfg)
        except OSError:
            pass
        if self.watcher:
            self.watcher.set_hotkeys(cfg.hotkey_start, cfg.hotkey_stop)
        self._launch(cfg, self.next_start_at if cfg.scheduled else None)

    def _launch(self, cfg, start_at=None):
        if self.engine and self.engine.running:
            return
        self._set_running_ui(True)
        self.status_lbl.config(text="准备中…", fg=TEXT)
        for v in self.stat_lbls.values():
            v.config(text="—")

        self.engine = Engine(cfg, self.backend,
                             rng=None,
                             on_event=lambda kind, payload: self.events.put((kind, payload)))
        limit = cfg.limits()
        until = None
        if start_at is not None:
            until = start_at + timedelta(minutes=cfg.sched_minutes)
            limit = schedule.Limits(max_clicks=limit.max_clicks,
                                    max_seconds=0.0, until=until)

        def runner():
            if start_at is not None:
                self.events.put(("waiting", start_at))
                while datetime.now() < start_at:
                    if self.engine.stop_requested:
                        self.events.put(("stop", self.engine.stop_requested))
                        return
                    time.sleep(0.1)
            if self.cfg.keep_awake:
                self.backend.keep_awake(True)
            try:
                self.engine.start(limits=limit)
            finally:
                self.backend.keep_awake(False)

        if cfg.minimize_on_start:
            self.iconify()
        self.worker = threading.Thread(target=runner, name="clickflow-run", daemon=True)
        self.worker.start()

    def _stop(self, reason="manual"):
        if self.engine:
            self.engine.request_stop(reason)

    def _set_running_ui(self, running):
        if running:
            self.go_btn.state(["disabled"])
            self.stop_btn.state(["!disabled"])
            self.nb.state(["disabled"])
        else:
            self.go_btn.state(["!disabled"])
            self.stop_btn.state(["disabled"])
            self.nb.state(["!disabled"])

    # ------------------------------------------------------------ 事件泵
    def _poll(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "hotkey":
                    self._on_hotkey(payload)
                elif kind == "waiting":
                    self.status_lbl.config(
                        text="已排定 %s 自动开始" % payload.strftime("%m-%d %H:%M"), fg=ACCENT)
                elif kind == "start":
                    self.status_lbl.config(text="运行中…（Esc 急停）", fg=ACCENT)
                    self._t0 = time.perf_counter()
                    self._last_sync = self._t0
                elif kind == "tick":
                    self._render_stats(payload)
                elif kind == "stop":
                    self._on_stopped(payload)
        except queue.Empty:
            pass
        if self.engine and self.engine.running and hasattr(self, "_last_sync"):
            # 空闲时也刷新一次，避免低速率下数字不动
            if time.perf_counter() - self._last_sync > 0.5:
                self._render_stats(self.engine.clicks)
        self.after(60, self._poll)

    def _render_stats(self, clicks):
        now = time.perf_counter()
        elapsed = max(1e-6, now - self._t0)
        self._last_sync = now
        self.stat_lbls["clicks"].config(text="%d" % clicks)
        self.stat_lbls["cps"].config(text="%.1f 次/秒" % (clicks / elapsed))
        self.stat_lbls["time"].config(text=self._fmt(elapsed))

    @staticmethod
    def _fmt(seconds):
        s = int(seconds)
        h, rest = divmod(s, 3600)
        m, sec = divmod(rest, 60)
        return ("%d:%02d:%02d" % (h, m, sec)) if h else ("%d:%02d" % (m, sec))

    def _on_stopped(self, reason):
        text = schedule.REASON_TEXT.get(reason, reason)
        clicks = self.engine.clicks if self.engine else 0
        elapsed = self.engine.elapsed if self.engine else 0.0
        self.status_lbl.config(text="已停止：%s（共 %d 次，用时 %s）"
                               % (text, clicks, self._fmt(elapsed)), fg=TEXT)
        self._set_running_ui(False)
        self.backend.keep_awake(False)

    # ------------------------------------------------------------ 定时轮询
    def _tick_clock(self):
        try:
            if self.sched_var.get():
                if self.next_start_at is None:
                    self._sched_changed()
                if self.next_start_at:
                    left = self.next_start_at - datetime.now()
                    if left.total_seconds() <= 0 and not (self.engine and self.engine.running):
                        self._on_start_click_scheduled()
                    else:
                        self.sched_hint.config(
                            text="下一次：%s（还有 %s）"
                                 % (self.next_start_at.strftime("%m-%d %H:%M"),
                                    schedule.human_delta(left)))
        except tk.TclError:
            pass
        self.after(500, self._tick_clock)

    def _on_start_click_scheduled(self):
        if self.backend.name != "windows":
            return
        try:
            cfg = self._collect()
        except config.ConfigError as e:
            self.status_lbl.config(text="定时未启动：%s" % e, fg=DANGER)
            self.sched_var.set(False)
            return
        self.cfg = cfg
        started = self.next_start_at
        self.next_start_at = schedule.next_start(datetime.now(), cfg.sched_time)
        self._launch(cfg, started)

    # ------------------------------------------------------------ 收尾
    def _on_close(self):
        try:
            cfg = self._collect()
            config.save(cfg)
        except (config.ConfigError, OSError):
            pass
        if self.engine:
            self.engine.request_stop("manual")
        if self.watcher:
            self.watcher.stop()
        self.backend.keep_awake(False)
        self.destroy()


def main():
    app = App()
    app.mainloop()
