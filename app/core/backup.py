# -*- coding: utf-8 -*-
"""配置备份与应急恢复。

什么时候备份
    · 检测到「输出键含鼠标左键」这类可能让界面点不动的组合时，先存一份；
    · 任何一次备份都同时包含 config.json 与 coords.json，互不覆盖。

怎么恢复
    · Alt + 回车：全局监听，不依赖窗口是否还能点；
    · 设置页「应急恢复」也有一个按钮，走的是同一条路。

备份文件：%APPDATA%/huXuh_Macro/backups/<时间戳>.json
    {"created": "...", "reason": "...", "config": {...}, "coords": [...]}
"""

from __future__ import annotations

import ctypes
import json
import os
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QApplication
from pynput.keyboard import Key
from pynput.keyboard import Listener as KeyboardListener

from .. import config

WM_HOTKEY = 0x0312
_MOD_ALT = 0x0001
_VK_RETURN = 0x0D
_HOTKEY_ID = 0x584F          # 'XO'，避免撞系统保留 ID


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    """接住 RegisterHotKey 发出的 WM_HOTKEY。

    游戏全屏独占时 pynput 的钩子未必收得到按键，系统级热键优先于游戏，
    这条通路专门兜住那种情况。

    注意：PySide6 6.x 的纯虚函数名是 nativeEventFilter（旧名 nativeEvent
    在 6.x 已被移除）。名字写错不会报错，但 Qt 会在第一次派发原生消息时
    抛 NotImplementedError —— 表现就是程序启动到 show() 直接崩。
    """

    def __init__(self, fire):
        super().__init__()
        self._fire = fire

    @staticmethod
    def _addr(message) -> int:
        """PySide6 传进来的是 shiboken VoidPtr / int，统一取成地址。"""
        try:
            return int(message)
        except Exception:
            return int(getattr(message, "__int__", lambda: 0)())

    def nativeEventFilter(self, eventType, message):
        try:
            kind = bytes(eventType) if isinstance(eventType, (bytes, bytearray)) else b""
            if kind not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                return False, 0
            addr = self._addr(message)
            if not addr:
                return False, 0
            msg = wintypes.MSG.from_address(addr)
            if msg.message == WM_HOTKEY and int(msg.wParam) == _HOTKEY_ID:
                self._fire()
                return True, 0
        except Exception:
            # 过滤器里抛异常会直接崩事件循环，任何情况都吞掉
            pass
        return False, 0

    # 老版本 PySide6 / PySide2 走这个方法名，保留一份等价实现
    def nativeEvent(self, eventType, message):
        return self.nativeEventFilter(eventType, message)


MAX_KEEP = 30          # 只留最近 30 份，避免无限长大


def backups_dir() -> Path:
    root = config.path().with_name("backups")
    root.mkdir(parents=True, exist_ok=True)
    return root


def _coords_path() -> Path:
    return config.path().with_name("coords.json")


def _read_coords() -> list:
    try:
        raw = json.loads(_coords_path().read_text("utf-8"))
        return raw if isinstance(raw, list) else []
    except Exception:
        return []


def snapshot(reason: str) -> Path | None:
    """把当前配置存一份，返回文件路径；失败返回 None（不阻断主流程）。"""
    try:
        now = datetime.now()
        payload = {
            "created": now.isoformat(timespec="seconds"),
            "reason": reason,
            "config": config.load(),
            "coords": _read_coords(),
        }
        stamp = now.strftime("%Y%m%d-%H%M%S")
        path = backups_dir() / f"{stamp}.json"
        n = 2
        while path.exists():
            path = backups_dir() / f"{stamp}-{n}.json"
            n += 1
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
        _prune()
        return path
    except Exception:
        return None


def _prune() -> None:
    try:
        for old in listing()[MAX_KEEP:]:
            old.unlink(missing_ok=True)
    except Exception:
        pass


def listing() -> list[Path]:
    """按写入时间从新到旧。文件名在同一秒里会带 -2/-3 后缀，
    单靠名字排序会把后写的排在前面，所以看 mtime。"""
    try:
        files = list(backups_dir().glob("*.json"))
        files.sort(key=lambda p: p.stat().st_mtime_ns, reverse=True)
        return files
    except Exception:
        return []


def latest() -> Path | None:
    items = listing()
    return items[0] if items else None


def latest_label() -> str:
    """给界面用的一行字：20:55:12，没有备份就返回 —。"""
    path = latest()
    if path is None:
        return "—"
    try:
        data = json.loads(path.read_text("utf-8"))
        created = str(data.get("created") or "")
        return datetime.fromisoformat(created).strftime("%m-%d %H:%M:%S")
    except Exception:
        return path.stem


def restore(path: str | Path | None = None) -> dict | None:
    """把备份写回 config.json / coords.json，返回备份内容。"""
    target = Path(path) if path else latest()
    if target is None or not target.exists():
        return None
    try:
        payload = json.loads(target.read_text("utf-8"))
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    data = payload.get("config")
    if not isinstance(data, dict):
        return None
    try:
        config.save(data)
        coords = payload.get("coords")
        if isinstance(coords, list):
            _coords_path().write_text(
                json.dumps(coords, ensure_ascii=False, indent=2), "utf-8"
            )
        return payload
    except Exception:
        return None


class RescueHotkey(QObject):
    """Alt + 回车：全局应急恢复。

    故意不走 Qt 快捷键 —— 出问题时窗口可能被压在下面、甚至被点击风暴盖住，
    只有系统级监听还能收到这个组合。
    """

    triggered = Signal()

    _ALT_KEYS = {"alt", "alt_l", "alt_r", "alt_gr"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._alt = False
        self._kl: KeyboardListener | None = None
        self._filter: _WinHotkeyFilter | None = None
        self._registered = False
        self._last_fire = 0.0

    def start(self) -> None:
        self.stop()
        # 系统级兜底：pynput 钩子在游戏里可能失效，RegisterHotKey 不会。
        if os.name == "nt":
            try:
                app = QApplication.instance()
                if app is not None:
                    self._filter = _WinHotkeyFilter(self._fire)
                    app.installNativeEventFilter(self._filter)
                    self._registered = bool(ctypes.windll.user32.RegisterHotKey(
                        None, _HOTKEY_ID, _MOD_ALT, _VK_RETURN))
            except Exception:
                self._registered = False
        try:
            self._kl = KeyboardListener(on_press=self._on_press,
                                        on_release=self._on_release)
            self._kl.daemon = True
            self._kl.start()
        except Exception:
            self._kl = None

    def stop(self) -> None:
        if self._kl is not None:
            try:
                self._kl.stop()
            except Exception:
                pass
        self._kl = None
        if self._registered:
            try:
                ctypes.windll.user32.UnregisterHotKey(None, _HOTKEY_ID)
            except Exception:
                pass
            self._registered = False
        app = QApplication.instance()
        if self._filter is not None and app is not None:
            try:
                app.removeNativeEventFilter(self._filter)
            except Exception:
                pass
        self._filter = None
        self._alt = False

    def _fire(self) -> None:
        """两条通路都可能上报同一次按键，做 0.8s 去重。"""
        now = time.monotonic()
        if now - self._last_fire < 0.8:
            return
        self._last_fire = now
        self.triggered.emit()

    # ------------------------------------------------------------------
    def _on_press(self, key) -> None:
        name = getattr(key, "name", "")
        if name in self._ALT_KEYS:
            self._alt = True
            return
        if name == "enter" and self._alt:
            self._alt = False           # 一次按住只触发一次
            self._fire()

    def _on_release(self, key) -> None:
        if getattr(key, "name", "") in self._ALT_KEYS:
            self._alt = False


# 方便测试 / 文档引用
ALT_ENTER = f"{Key.alt.name} + {Key.enter.name}"
