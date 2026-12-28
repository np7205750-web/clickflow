# -*- coding: utf-8 -*-
"""配置模型：默认值、校验、读写。界面只通过它落盘，保证任何输入都先过一遍校验。"""
import json
import os

from . import keys, pacing, schedule

APP_NAME = "ClickFlow"
BUTTONS = ("left", "right", "middle")
CLICK_TYPES = ("single", "double")
POSITIONS = ("cursor", "fixed")
REPEAT_MODES = ("until_stopped", "count")


class ConfigError(ValueError):
    """配置项不合法。"""


def defaults():
    return {
        "cps": 10.0,
        "jitter_ms": 0.0,
        "button": "left",
        "click_type": "single",
        "position": "cursor",
        "x": 0,
        "y": 0,
        "lock_pointer": False,
        "repeat_mode": "until_stopped",
        "max_clicks": 100,
        "max_minutes": 0.0,
        "hotkey_start": "F6",
        "hotkey_stop": "F7",
        "keep_awake": True,
        "panic_corner": True,
        "scheduled": False,
        "sched_time": "09:00",
        "sched_minutes": 30.0,
        "minimize_on_start": False,
    }


def _num(value, name, lo, hi):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ConfigError("%s 必须是数字" % name)
    if not (lo <= v <= hi):
        raise ConfigError("%s 需在 %s ~ %s 之间" % (name, lo, hi))
    return v


def _choice(value, name, options):
    if value not in options:
        raise ConfigError("%s 只能是 %s" % (name, "/".join(options)))
    return value


class Settings(object):
    """一份配置。字段同 defaults()，全部走属性访问，界面无需关心字典键拼写。"""

    __slots__ = tuple(defaults().keys())

    def __init__(self, **kw):
        base = defaults()
        base.update({k: v for k, v in kw.items() if k in base})
        for k in self.__slots__:
            object.__setattr__(self, k, base[k])

    # ---------------------------------------------------------------- 校验
    def validate(self):
        try:
            pacing.check_jitter(self.jitter_ms)
        except pacing.PacingError as e:
            raise ConfigError(str(e))
        self.cps = _num(self.cps, "每秒次数", pacing.CPS_MIN, pacing.CPS_MAX)
        self.jitter_ms = _num(self.jitter_ms, "抖动", 0, pacing.JITTER_MAX_MS)
        self.button = _choice(self.button, "鼠标键", BUTTONS)
        self.click_type = _choice(self.click_type, "点击方式", CLICK_TYPES)
        self.position = _choice(self.position, "点击位置", POSITIONS)
        self.repeat_mode = _choice(self.repeat_mode, "重复方式", REPEAT_MODES)
        self.max_clicks = int(_num(self.max_clicks, "次数上限", 1, 10 ** 9))
        self.max_minutes = _num(self.max_minutes, "时长上限", 0, 24 * 60)
        self.sched_minutes = _num(self.sched_minutes, "定时时长", 0.1, 24 * 60)
        self.x = int(_num(self.x, "X 坐标", -100000, 100000))
        self.y = int(_num(self.y, "Y 坐标", -100000, 100000))
        for field, label in (("hotkey_start", "开始热键"), ("hotkey_stop", "停止热键")):
            name = getattr(self, field)
            if not keys.is_valid(name):
                raise ConfigError("%s 不受支持：%s" % (label, name))
        if self.hotkey_start == self.hotkey_stop:
            raise ConfigError("开始和停止不能用同一个热键")
        if self.scheduled:
            try:
                schedule.parse_hhmm(self.sched_time)
            except schedule.ScheduleError as e:
                raise ConfigError(str(e))
        return self

    # ---------------------------------------------------------------- 派生
    @property
    def interval_ms(self):
        return pacing.interval_ms(self.cps)

    def limits(self):
        seconds = self.max_minutes * 60 if self.max_minutes > 0 else 0
        count = self.max_clicks if self.repeat_mode == "count" else 0
        return schedule.Limits(max_clicks=count, max_seconds=seconds)

    # ---------------------------------------------------------------- 序列化
    def to_dict(self):
        return {k: getattr(self, k) for k in self.__slots__}

    @classmethod
    def from_dict(cls, data):
        s = cls(**{k: v for k, v in (data or {}).items() if k in defaults()})
        return s.validate()

    def copy(self):
        return Settings(**self.to_dict())


def config_path():
    """%APPDATA%\\ClickFlow\\config.json；绿色版放 exe 同目录。"""
    override = os.environ.get("CLICKFLOW_CONFIG")
    if override:
        return override
    if os.environ.get("CLICKFLOW_PORTABLE") == "1":
        return os.path.join(os.path.dirname(os.path.abspath(os.sys.argv[0])), "config.json")
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_NAME, "config.json")


def load(path=None):
    path = path or config_path()
    try:
        with open(path, encoding="utf-8") as f:
            return Settings.from_dict(json.load(f))
    except (OSError, ValueError):
        return Settings().validate()


def save(cfg, path=None):
    path = path or config_path()
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg.to_dict(), f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path
