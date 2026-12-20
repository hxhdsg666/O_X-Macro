# -*- coding: utf-8 -*-
"""延迟回调的安全护栏。

`QTimer.singleShot(ms, self.method)` 挂上去的回调**不随控件销毁而取消**。
页面重建（切语言 / 换主题）时 `old.deleteLater()` 会连带销毁
ChatStream、ChatBubble 等子控件，但已经排队的定时器照样会响；此时
回调里访问 `self.verticalScrollBar()` 就会抛：

    RuntimeError: Internal C++ object (ChatStream) already deleted.

PySide6 里槽函数抛出的异常**不会中断程序**，只会在控制台打一串红字，
用户看到的是「程序莫名其妙在刷错误」。这里统一兜住。

判断依据：只有「C++ 对象已被销毁」这一类才吞掉；真正的逻辑错误
（属性写错、参数不对）照常抛出来，避免把 bug 一起盖住。
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QTimer

# 这些关键词对应「对象已销毁」类的 RuntimeError
_DEAD_MARKERS = (
    "already deleted",
    "Internal C++ object",
    "wrapped C/C++ object has been deleted",
)


def is_dead_error(exc: BaseException) -> bool:
    """判断一个异常是不是「C++ 对象已被销毁」造成的。"""
    if not isinstance(exc, RuntimeError):
        return False
    msg = str(exc)
    return any(m in msg for m in _DEAD_MARKERS)


def after(delay_ms: int, fn: Callable[[], object],
          obj: QObject | None = None) -> None:
    """延迟执行 fn；宿主对象已被销毁时静默跳过。

    obj 只是为了方便调用方标注归属，实际保护靠 try/except ——
    因为 Python 侧的包装对象在 C++ 对象销毁后**仍然存在**，
    `shiboken.isValid()` 在 deleteLater 尚未被事件循环处理时仍返回 True，
    靠 isValid 判断并不可靠。
    """
    def _run() -> None:
        try:
            fn()
        except RuntimeError as exc:
            if not is_dead_error(exc):
                raise
            # 对象已销毁：页面重建或窗口关闭时的正常收尾，静默丢弃
            return

    QTimer.singleShot(delay_ms, _run)


class Throttle:
    """按 key 合并高频延迟调用：间隔内只保留最后一次。

    典型场景是流式输出：每来一个分片都要「60ms 后刷新一次」，
    直接 qtguard.after 会排出几十个定时器、每个都重渲染整段富文本。
    """

    def __init__(self, delay_ms: int, fn: Callable[[], object],
                 obj: QObject | None = None) -> None:
        self._delay = max(0, int(delay_ms))
        self._fn = fn
        self._obj = obj
        self._pending = False
        self._armed_at = 0.0

    def trigger(self) -> None:
        import time as _time
        now = _time.monotonic()
        if self._pending and (now - self._armed_at) * 1000.0 < self._delay:
            return
        self._pending = True
        self._armed_at = now

        def _fire() -> None:
            self._pending = False
            self._fn()

        after(self._delay, _fire, self._obj)

    def cancel(self) -> None:
        self._pending = False


__all__ = ["after", "is_dead_error", "Throttle"]
