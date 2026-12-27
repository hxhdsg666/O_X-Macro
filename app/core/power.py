# -*- coding: utf-8 -*-
"""总开关：一个进程级的"能不能开始"闸门。

为什么单独一个模块
    录制、回放、连点、统一触发、脚本热键分散在四个页面里，逐个加
    if 很容易漏。这里给一个统一判断，所有"开始"入口先问一句
    power.on()，关掉时一个都不许启动；"停止"永远放行。

状态存在 config 里，重启后保持；默认开启。
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from .. import config
from .keys import KeyBind


class _PowerBus(QObject):
    changed = Signal(bool)


_BUS = _PowerBus()


def changed_signal():
    """总开关状态变化信号（参数为最新开关状态 bool）。"""
    return _BUS.changed

_KEY = "power_on"
# 总开关热键默认 F5：F6 连点器 / F7 统一触发 / F8 录制 / F9 回放 / Esc 急停
# 都已经占用，F5 是唯一空闲的功能键。关掉总开关后仍要靠它打开，所以这个键
# 的监听是常驻的（见 main_window._build_guards）。
# 用 power 段里的 hotkey 字段存，和 hotkeys._SLOT_KEYS 的回滚槽位保持一致，
# 否则「恢复上一个键位」写进 config["power"]["hotkey"] 后这里读不到。
_HOTKEY_SECTION = "power"
_HOTKEY_FIELD = "hotkey"
DEFAULT_HOTKEY = KeyBind("key", "f5")


def hotkey() -> KeyBind:
    """总开关热键；坏配置回退到 F5，不让它把开关锁死。"""
    data = config.get(_HOTKEY_SECTION, None)
    if isinstance(data, dict):
        raw = data.get(_HOTKEY_FIELD)
        if isinstance(raw, dict):
            return KeyBind.from_dict(raw, DEFAULT_HOTKEY)
    return DEFAULT_HOTKEY


def set_hotkey(bind: KeyBind) -> KeyBind:
    data = dict(config.get(_HOTKEY_SECTION, {}) or {})
    data[_HOTKEY_FIELD] = bind.as_dict()
    config.put(_HOTKEY_SECTION, data)
    return bind


def on() -> bool:
    """总开关是否打开；读不到配置时按打开处理，避免旧配置把功能锁死。"""
    value = config.get(_KEY, True)
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(value)


def set_on(value: bool) -> bool:
    """写入并返回最终状态。"""
    state = bool(value)
    before = on()
    try:
        config.put(_KEY, state)
    except Exception:
        pass
    if state != before:
        try:
            _BUS.changed.emit(state)
        except RuntimeError:
            pass
    return state


def toggle() -> bool:
    return set_on(not on())


def hint_enabled() -> bool:
    """切换总开关时是否弹右下角提示小窗（可在设置里关掉）。"""
    return bool(config.get("power_hint_enabled", True))


def set_hint_enabled(on: bool) -> None:
    config.put("power_hint_enabled", bool(on))


def blocked_reason() -> str:
    """被总开关拦住时给用户看的一句话。跟随界面语言与实际绑定键位。"""
    from .. import i18n
    return i18n.t(f"总开关已关闭 · 按 {hotkey().label} 或点右上角「总开关」再开始")
