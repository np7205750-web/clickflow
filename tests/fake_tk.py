# -*- coding: utf-8 -*-
"""一个够用的 tkinter 替身。

目的：在没有图形环境（CI、Linux 服务器）时，也能把界面构建流程完整跑一遍，
把「控件参数写错」「属性名拼错」「联动逻辑分支漏了」这类问题挡在发布之前。
它不渲染任何东西，也不模拟 Tcl 的行为。
"""
import sys
import types


class _Dummy(object):
    def __init__(self, master=None, **kw):
        self.kw = dict(kw)
        self.master = master
        self.children = []
        self.options = {}
        self.state_flags = set()
        self.text = kw.get("text", "")
        self._after = []
        if isinstance(master, _Dummy):
            master.children.append(self)

    # 布局
    def pack(self, *a, **kw):
        return self

    def pack_forget(self):
        return self

    def grid(self, *a, **kw):
        return self

    def place(self, *a, **kw):
        return self

    # 通用
    def configure(self, *a, **kw):
        self.options.update(kw)
        if "text" in kw:
            self.text = kw["text"]
        return self

    config = configure

    def cget(self, key):
        return self.options.get(key)

    def state(self, flags=None):
        if flags is None:
            return list(self.state_flags)
        for f in flags:
            if f.startswith("!"):
                self.state_flags.discard(f[1:])
            else:
                self.state_flags.add(f)
        return list(self.state_flags)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **kw: self

    # Tk 根窗口行为
    def title(self, *a):
        return self

    def geometry(self, *a):
        return self

    def minsize(self, *a):
        return self

    def iconbitmap(self, *a):
        return self

    def option_add(self, *a):
        return self

    def protocol(self, *a):
        return self

    def after(self, ms, fn=None, *a):
        if fn is not None:
            self._after.append((ms, fn, a))
        return "after#%d" % len(self._after)

    def mainloop(self, *a):
        return None

    def destroy(self):
        return None

    def update(self):
        return None

    def update_idletasks(self):
        return None

    def winfo_children(self):
        return list(self.children)

    def iconify(self):
        return self

    def deiconify(self):
        return self

    def bell(self):
        return self


class Variable(object):
    def __init__(self, master=None, value=None, **kw):
        self._v = value if value is not None else kw.get("value", "")
        self._traces = []

    def get(self):
        return self._v

    def set(self, value):
        self._v = value
        for fn in list(self._traces):
            fn("write", "", "write")
        return value

    def trace_add(self, mode, fn):
        self._traces.append(fn)
        return "trace"

    def trace_remove(self, *a):
        return None


class StringVar(Variable):
    pass


class BooleanVar(Variable):
    pass


class IntVar(Variable):
    pass


class Tk(_Dummy):
    def __init__(self, *a, **kw):
        _Dummy.__init__(self, None, **kw)


class TclError(Exception):
    pass


class Scale(_Dummy):
    def __init__(self, master=None, **kw):
        _Dummy.__init__(self, master, **kw)
        self._from = kw.get("from_", 0)
        self._to = kw.get("to", 100)
        self._value = kw.get("value", self._from)

    def set(self, v):
        self._value = float(v)
        return v

    def get(self):
        return self._value


class Style(object):
    def __init__(self, master=None):
        self.map_ = {}

    def theme_use(self, name=None):
        return "clam"

    def theme_names(self):
        return ("clam", "default")

    def configure(self, style, **kw):
        return None

    def map(self, style, **kw):
        self.map_[style] = kw

    def lookup(self, style, option, default=None):
        return default


class Notebook(_Dummy):
    def __init__(self, master=None, **kw):
        _Dummy.__init__(self, master, **kw)
        self.tabs = []

    def add(self, child, **kw):
        self.tabs.append((child, kw.get("text")))
        return child


class _Module(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        cls = type(name, (_Dummy,), {})
        setattr(self, name, cls)
        return cls


def install(force=False):
    """把假的 tkinter / tkinter.ttk 装进 sys.modules。

    默认不覆盖已加载的真实 tkinter；测试里传 force=True 强制接管。
    """
    if not force and "tkinter" in sys.modules and not getattr(
            sys.modules["tkinter"], "__fake__", False):
        return False

    tk = _Module("tkinter")
    tk.__fake__ = True
    for name, obj in (("Tk", Tk), ("TclError", TclError), ("StringVar", StringVar),
                      ("BooleanVar", BooleanVar), ("IntVar", IntVar),
                      ("Variable", Variable), ("Scale", Scale),
                      ("Frame", _Dummy), ("Label", _Dummy), ("Button", _Dummy),
                      ("Canvas", _Dummy), ("Toplevel", _Dummy), ("Menu", _Dummy)):
        setattr(tk, name, obj)

    ttk = _Module("tkinter.ttk")
    ttk.__fake__ = True
    ttk.Style = Style
    ttk.Notebook = Notebook
    for name in ("Frame", "Label", "Button", "Entry", "Combobox", "Spinbox",
                 "Checkbutton", "Radiobutton", "Separator", "LabelFrame"):
        setattr(ttk, name, type(name, (_Dummy,), {}))

    messagebox = _Module("tkinter.messagebox")
    messagebox.__fake__ = True
    ttk.__all__ = []
    for name in ("showinfo", "showwarning", "showerror", "askyesno"):
        setattr(messagebox, name, lambda *a, **kw: True)

    tk.ttk = ttk
    tk.messagebox = messagebox

    sys.modules["tkinter"] = tk
    sys.modules["tkinter.ttk"] = ttk
    sys.modules["tkinter.messagebox"] = messagebox
    return True
