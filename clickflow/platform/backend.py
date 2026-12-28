# -*- coding: utf-8 -*-
"""Windows 系统层：SendInput 点击、光标位置、全局按键探测、防休眠。

所有 ctypes 调用都集中在这一个文件里，其余模块保持可移植；非 Windows 上退化为
NullBackend，界面会提示「仅支持 Windows」，但测试仍可完整运行。
"""
import ctypes
import threading
from ctypes import wintypes

from ..core import keys

IS_WINDOWS = __import__("sys").platform.startswith("win")

# ------------------------------------------------------------------ 结构体
ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
BUTTON_FLAGS = {
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

INPUT_MOUSE = 0


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


class Backend(object):
    """平台能力接口。"""

    name = "null"

    def click(self, spec):
        raise NotImplementedError

    def pointer(self):
        return None

    def should_panic(self):
        return False

    def key_down(self, vk):
        return False

    def keep_awake(self, on):
        pass

    def prepare(self):
        """进程级初始化（DPI 感知等）。"""
        pass


class NullBackend(Backend):
    name = "null"

    def click(self, spec):
        raise RuntimeError("点击功能仅支持 Windows")


class WindowsBackend(Backend):
    name = "windows"

    CORNER = 8  # 屏幕角落判定半径（像素）

    def __init__(self):
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user32.SendInput.argtypes = (wintypes.UINT,
                                          ctypes.POINTER(INPUT),
                                          ctypes.c_int)
        self.user32.SendInput.restype = wintypes.UINT
        self.user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
        self.user32.SetCursorPos.restype = wintypes.BOOL
        self.user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
        self.user32.GetAsyncKeyState.restype = ctypes.c_short
        self.kernel32.SetThreadExecutionState.argtypes = (wintypes.DWORD,)
        self.kernel32.SetThreadExecutionState.restype = wintypes.DWORD
        self._awake = False

    # -------------------------------------------------------- 进程级初始化
    def prepare(self):
        """声明 DPI 感知：高分屏下拾取的坐标才不会和实际点击坐标偏差。"""
        try:
            self.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
            return
        except (AttributeError, OSError):
            pass
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
            return
        except (AttributeError, OSError):
            pass
        try:
            self.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass

    # -------------------------------------------------------------- 点击
    def click(self, spec):
        if spec.fixed:
            self.user32.SetCursorPos(int(spec.x), int(spec.y))
        down, up = BUTTON_FLAGS[spec.button]
        events = (INPUT * (spec.count * 2))()
        for i in range(spec.count):
            events[i * 2].type = INPUT_MOUSE
            events[i * 2].mi.dwFlags = down
            events[i * 2 + 1].type = INPUT_MOUSE
            events[i * 2 + 1].mi.dwFlags = up
        sent = self.user32.SendInput(len(events), events, ctypes.sizeof(INPUT))
        if sent != len(events):
            raise RuntimeError("点击未送达（错误码 %d）" % ctypes.get_last_error())

    # -------------------------------------------------------------- 光标
    def pointer(self):
        pt = wintypes.POINT()
        if not self.user32.GetCursorPos(ctypes.byref(pt)):
            return None
        return (pt.x, pt.y)

    def screen_size(self):
        return (self.user32.GetSystemMetrics(0), self.user32.GetSystemMetrics(1))

    def should_panic(self):
        """鼠标甩到任一屏幕角落即停：防止连点中失控拿不回来。"""
        pos = self.pointer()
        if pos is None:
            return False
        w, h = self.screen_size()
        x, y = pos
        m = self.CORNER
        return (x <= m and y <= m) or (x >= w - 1 - m and y <= m) \
            or (x <= m and y >= h - 1 - m) or (x >= w - 1 - m and y >= h - 1 - m)

    # -------------------------------------------------------------- 按键
    def key_down(self, vk):
        return bool(self.user32.GetAsyncKeyState(vk) & 0x8000)

    # -------------------------------------------------------------- 防休眠
    def keep_awake(self, on):
        if on == self._awake:
            return
        if on:
            self.kernel32.SetThreadExecutionState(
                ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED)
        else:
            self.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
        self._awake = on


def get_backend():
    return WindowsBackend() if IS_WINDOWS else NullBackend()


class KeyWatcher(threading.Thread):
    """轮询式全局按键监听。

    相比键盘钩子，轮询不会被杀软当可疑行为，也不会因为目标程序装钩子而失效；
    代价是最多 15 ms 的响应延迟，对人手按键完全够用。
    """

    def __init__(self, backend, on_event, interval=0.015):
        threading.Thread.__init__(self, name="clickflow-hotkeys", daemon=True)
        self.backend = backend
        self.on_event = on_event
        self.interval = interval
        self._lock = threading.Lock()
        self._watch = {}          # 名称 -> (vk, 上一次是否按下)
        self._stop = threading.Event()
        self.set_hotkeys("F6", "F7")

    def set_hotkeys(self, start, stop):
        with self._lock:
            vks = [("start", keys.code(start)), ("stop", keys.code(stop)),
                   ("escape", keys.VK_ESCAPE)]
            self._watch = {name: [vk, False] for name, vk in vks}

    def stop(self):
        self._stop.set()

    def run(self):
        while not self._stop.is_set():
            with self._lock:
                items = list(self._watch.items())
            for name, state in items:
                down = self.backend.key_down(state[0])
                if down and not state[1]:
                    state[1] = True
                    self.on_event(name)
                elif not down:
                    state[1] = False
            self._stop.wait(self.interval)
