# -*- coding: utf-8 -*-
"""可选热键表。只收功能键与少量导航键，避开字母，减少和游戏/输入法冲突。"""

VK = {
    "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74, "F6": 0x75,
    "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
    "Insert": 0x2D, "Delete": 0x2E, "Home": 0x24, "End": 0x23,
    "PageUp": 0x21, "PageDown": 0x22,
    "Pause": 0x13, "ScrollLock": 0x91,
    "NumLock": 0x90, "CapsLock": 0x14,
    "Num0": 0x60, "Num1": 0x61, "Num2": 0x62,
}

NAMES = sorted(VK.keys())

# Esc 是保留的急停键，不允许被设置成开始/停止
RESERVED = {"Escape": 0x1B}

VK_ESCAPE = 0x1B


def is_valid(name):
    return name in VK


def code(name):
    if name not in VK:
        raise KeyError("不支持的热键: %s" % name)
    return VK[name]
