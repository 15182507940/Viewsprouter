# -*- coding: utf-8 -*-
"""Chaquo 启动引导：先把 Android 私有目录写进环境变量，再导入并启动后端。

必须在 import app 之前设好环境变量（app.py import 时就会据此计算
KEY_FILE / WORKSPACE / FRONTEND / ENGINE 等路径）。Kotlin 把 filesDir 与
引擎真实路径（nativeLibraryDir/libengine.so）传进来。

任何启动异常都会把完整堆栈写到 filesDir/start_error.log 并向外抛出。
"""
import os


def start(port, base_dir, engine_path=None):
    base_dir = str(base_dir)
    try:
        os.environ["APPDATA"] = base_dir
        os.environ["LOCALAPPDATA"] = base_dir
        os.environ["MINIBUDDY_WORKSPACE"] = os.path.join(base_dir, "workspace")
        os.environ["VIEWSPROUTER_ENGINE"] = str(engine_path) if engine_path else os.path.join(base_dir, "engine")
        os.environ["VIEWSPROUTER_FRONTEND"] = os.path.join(base_dir, "frontend")
        os.environ["VIEWSPROUTER_NO_BROWSER"] = "1"
        for d in (os.environ["MINIBUDDY_WORKSPACE"], os.environ["VIEWSPROUTER_FRONTEND"]):
            try:
                os.makedirs(d, exist_ok=True)
            except OSError:
                pass
        import mobile_app
        mobile_app.run(int(port))
    except Exception:
        import traceback
        tb = traceback.format_exc()
        try:
            with open(os.path.join(base_dir, "start_error.log"), "w", encoding="utf-8") as f:
                f.write(tb)
        except Exception:
            pass
        traceback.print_exc()
        raise