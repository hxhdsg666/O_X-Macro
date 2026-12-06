# -*- coding: utf-8 -*-
"""总开关：一个进程级的"能不能开始"闸门。

为什么单独一个模块
    录制、回放、连点、统一触发、脚本热键分散在四个页面里，逐个加
    if 很容易漏。这里给一个统一判断，所有"开始"入口先问一句
    power.on()，关掉时一个都不许启动；"停止"永远放行。

状态存在 config 里，重启后保持；默认开启。
"""

from __future__ import annotations

from .. import config

_KEY = "power_on"


def on() -> bool:
    """总开关是否打开；读不到配置时按打开处理，避免旧配置把功能锁死。"""
    value = config.get(_KEY, True)
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(value)


def set_on(value: bool) -> bool:
    """写入并返回最终状态。"""
    state = bool(value)
    try:
        config.put(_KEY, state)
    except Exception:
        pass
    return state


def toggle() -> bool:
    return set_on(not on())


def blocked_reason() -> str:
    """被总开关拦住时给用户看的一句话。跟随界面语言。

    以前这里直接返回中文常量，英文模式下按开始键弹出来的
    是整句中文（截图里「总开关已关闭 · 先点左上角…」）。
    """
    from .. import i18n
    return i18n.t("总开关已关闭 · 先点左上角「总开关」再开始")
