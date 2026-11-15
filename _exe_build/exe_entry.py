"""PyInstaller 冻结包入口。

只做启动适配；业务逻辑一行都不在这里，仍然全部在 minibuddy/app.py。
这样源码树（启动.vbs）和 exe 包跑的是同一份后端代码，不会出现「两份实现」。
"""
import os
import sys

import runtime_paths as P

P.bootstrap()                       # 建用户目录、铺离线种子、日志落盘
try:
    # 单文件版解压目录退出时要被删掉，cwd 不能留在里面
    os.chdir(P.USER_DIR)
except OSError:
    pass
for d in (P.ROOT, P.HERE):
    if d and d not in sys.path:
        sys.path.insert(0, d)

import app as A

A.main()
