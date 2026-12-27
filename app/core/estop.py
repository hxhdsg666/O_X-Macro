# -*- coding: utf-8 -*-
"""全局急停配置：急停键位绑定（默认 Esc）与急停提示开关。

为什么单独拆出来：
以前全局急停写死 Esc，用户在游戏里 Esc 要开菜单、或想把急停挪到手边
别的键（如 F12 / 鼠标侧键）时没法改。这里集中存配置与匹配判断，
主窗口监听、热键冲突检测、录制排除、连点急停统一从这里读取。
"""
from __future__ import annotations

from .. import config
from .keys import KeyBind

_SECTION = "estop"
_FIELD = "hotkey"
DEFAULT_HOTKEY = KeyBind("key", "esc")


def hotkey() -> KeyBind:
    """当前全局急停热键；配置损坏时回退 Esc，保证任何时候都能急停。"""
    data = config.get(_SECTION, None)
    if isinstance(data, dict) and isinstance(data.get(_FIELD), dict):
        return KeyBind.from_dict(data[_FIELD], DEFAULT_HOTKEY)
    return DEFAULT_HOTKEY


def set_hotkey(bind: KeyBind) -> KeyBind:
    data = dict(config.get(_SECTION, {}) or {})
    data[_FIELD] = bind.as_dict()
    config.put(_SECTION, data)
    return bind


def hint_enabled() -> bool:
    """急停触发时是否弹右下角小窗提示（与最小化提示同款、不抢焦点）。"""
    return bool(config.get("estop_hint_enabled", True))


def set_hint_enabled(on: bool) -> None:
    config.put("estop_hint_enabled", bool(on))


def key_token(key_obj) -> str | None:
    """把 pynput 键盘按键对象转成与 KeyBind.value 一致的小写名字。"""
    name = getattr(key_obj, "name", None)
    if name:
        return str(name).lower()
    ch = getattr(key_obj, "char", None)
    if ch:
        return str(ch).lower()
    return None


def matches_key(key_obj) -> bool:
    """pynput 键盘事件是否命中当前急停键（供连点器内部钩子兜底用）。"""
    b = hotkey()
    if b.kind != "key":
        return False
    tok = key_token(key_obj)
    if tok == b.value.lower():
        return True
    # 修饰键左右值差异兜底（如 ctrl_l vs ctrl）
    if b.value in ("ctrl", "alt", "shift", "cmd") and tok and tok.startswith(b.value):
        return True
    return False


def excluded_key_values() -> set[str]:
    """录制键盘事件时绝不录进去的键名（急停键本身是键盘键时）。"""
    b = hotkey()
    return {b.value.lower()} if b.kind == "key" else set()


def excluded_mouse_values() -> set[str]:
    """录制鼠标点击时绝不录进去的鼠标键（急停键绑到鼠标侧键等时）。"""
    b = hotkey()
    return {b.value.lower()} if b.kind == "mouse" else set()
