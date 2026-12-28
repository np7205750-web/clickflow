# -*- coding: utf-8 -*-
"""让 `unittest discover -s tests` 把仓库根目录算作顶层目录。

这样 `import clickflow` 在 Windows CI 上也一定找得到，不依赖当前工作目录。
"""
