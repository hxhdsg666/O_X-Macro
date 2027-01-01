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
    branch_changed = Signal(str, bool)


_BUS = _PowerBus()


def changed_signal():
    """总开关状态变化信号（参数为最新开关状态 bool）。"""
    return _BUS.changed


def branch_signal():
    """支路开关变化信号（参数为支路 key 与最新状态 bool）。"""
    return _BUS.branch_changed


# 并联支路：总开关是干路总闸，各支路独立并联。
# clicker / macro / scripts 存在 config["power"]["branches"] 下（默认全开，
# 老用户升级后热键行为不变）；unified 直接代理 unified.enabled()，不存两份状态。
BRANCHES = ("clicker", "macro", "scripts", "unified")
BRANCH_LABELS = {
    "clicker": "连点支路",
    "macro": "宏支路",
    "scripts": "脚本支路",
    "unified": "统一触发",
}


def _as_bool(value, default: bool = True) -> bool:
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no", "")
    if value is None:
        return bool(default)
    return bool(value)


def branch_on(part: str) -> bool:
    """某条支路自己的开关是否合上（不看总开关）。"""
    if part == "unified":
        from . import unified
        return unified.enabled()
    sec = config.get(_HOTKEY_SECTION, None)
    branches = sec.get("branches") if isinstance(sec, dict) else None
    raw = branches.get(part) if isinstance(branches, dict) else None
    return _as_bool(raw, True) if part in BRANCH_LABELS else True


def set_branch_on(part: str, value: bool) -> bool:
    """写入支路开关并在变化时发 branch_changed；返回最终状态。"""
    if part not in BRANCH_LABELS:
        return True
    state = bool(value)
    before = branch_on(part)
    if part == "unified":
        from . import unified
        unified.put("enabled", state)
    else:
        sec = dict(config.get(_HOTKEY_SECTION, {}) or {})
        branches = dict(sec.get("branches") or {}) if isinstance(sec.get("branches"), dict) else {}
        branches[part] = state
        sec["branches"] = branches
        try:
            config.put(_HOTKEY_SECTION, sec)
        except Exception:
            pass
    if state != before:
        notify_branch_changed(part)
    return state


def notify_branch_changed(part: str) -> None:
    """外部直接改了配置（如设置页 unified.put）后，广播一次支路新状态。"""
    try:
        _BUS.branch_changed.emit(str(part), branch_on(part))
    except RuntimeError:
        pass


def can_run(part: str) -> bool:
    """并联导通条件：总开关开着，且该支路开关也开着。"""
    return on() and branch_on(part)


def branch_blocked_reason(part: str) -> str:
    """被总开关或支路开关拦住时给用户看的一句话（跟随界面语言）。"""
    from .. import i18n
    if not on():
        return blocked_reason()
    label = i18n.t(BRANCH_LABELS.get(part, part))
    suffix = "off · turn on its branch switch to start" if i18n.is_en() else "已关闭 · 打开支路开关后再开始"
    return f"{label} {suffix}" if i18n.is_en() else f"{label}{suffix}"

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
