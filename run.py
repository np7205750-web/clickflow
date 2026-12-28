# -*- coding: utf-8 -*-
"""程序入口：双击 exe / python run.py 都走这里。"""
import os
import sys


def _bootstrap():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)


if __name__ == "__main__":
    _bootstrap()
    from clickflow.ui import main
    main()
