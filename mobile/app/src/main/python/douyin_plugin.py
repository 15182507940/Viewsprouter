"""抖音采集的插件协作状态机。

与 douyin_login.py 的区别：不再由后端启动/控制浏览器，而是由浏览器插件在
**用户自己的抖音页面**里完成读码与采集，后端只负责收集状态并入库。

这样做的原因（实测结论，见 2026-10-22 日志）：
自动化启动的浏览器会被抖音判定为陌生环境，登录弹窗只显示占位图、不生成二维码；
而插件运行在用户真实浏览器里，不受此限制。

状态：idle → waiting_qr → qr_ready → waiting_scan → collecting → importing → ready
                                                ↘ error
"""
from __future__ import annotations

import threading
import time

# pending 的有效期：用户点「抖音」后，插件需在这段时间内来问，避免平时误触发
PENDING_TTL = 120.0

_lock = threading.RLock()
_state = {
    "pending_at": 0.0,
    "state": "idle",
    "message": "",
    "qr": "",
    "stats": {},
    "error": "",
    "updated": 0.0,
}


def snapshot() -> dict:
    with _lock:
        return {
            "state": _state["state"],
            "message": _state["message"],
            "qr": _state["qr"],
            "stats": _state["stats"],
            "error": _state["error"],
            "pending": _pending(),
        }


def _pending() -> bool:
    return bool(_state["pending_at"]) and (time.time() - _state["pending_at"]) < PENDING_TTL


def start() -> dict:
    """用户点了「抖音」：标记有人在等，前端据此新开抖音标签页。"""
    with _lock:
        _state.update({
            "pending_at": time.time(),
            "state": "waiting_qr",
            "message": "正在打开抖音…",
            "qr": "", "stats": {}, "error": "",
            "updated": time.time(),
        })
        return snapshot()


def cancel() -> dict:
    with _lock:
        _state.update({"pending_at": 0.0, "state": "idle", "message": "",
                       "qr": "", "stats": {}, "error": ""})
        return snapshot()


def is_pending() -> bool:
    with _lock:
        return _pending()


def set_qr(image: str = "", fallback: bool = False, text: str = "") -> dict:
    with _lock:
        if fallback:
            _state.update({"state": "waiting_scan",
                           "message": text or "二维码在抖音页面里，请直接扫码"})
        else:
            _state.update({"state": "qr_ready", "qr": image,
                           "message": "请用抖音 App 扫码登录"})
        _state["updated"] = time.time()
        return snapshot()


def set_status(stage: str, text: str = "") -> dict:
    """插件上报的进度。stage 与状态机同名，未知阶段忽略。"""
    mapping = {
        "opening": "waiting_qr",
        "waiting_scan": "waiting_scan",
        "collecting": "collecting",
        "importing": "importing",
        "done": "ready",
        "error": "error",
    }
    with _lock:
        st = mapping.get(stage)
        if not st:
            return snapshot()
        _state["state"] = st
        _state["message"] = text or _state["message"]
        if st == "error":
            _state["error"] = text or "采集失败"
        _state["updated"] = time.time()
        return snapshot()


def mark_ready(stats: dict, message: str = "") -> dict:
    with _lock:
        _state.update({"state": "ready", "stats": stats or {},
                       "message": message or "采集完成", "qr": "",
                       "pending_at": 0.0})
        _state["updated"] = time.time()
        return snapshot()


def mark_error(text: str) -> dict:
    with _lock:
        _state.update({"state": "error", "error": text, "message": text, "qr": ""})
        _state["updated"] = time.time()
        return snapshot()
