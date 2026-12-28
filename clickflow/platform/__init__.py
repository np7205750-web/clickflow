# -*- coding: utf-8 -*-
"""平台层：Windows 鼠标/键盘/电源状态。非 Windows 上退化为空实现，方便跑测试。"""

from .backend import Backend, get_backend  # noqa: F401
