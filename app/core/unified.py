# -*- coding: utf-8 -*-
"""统一触发（全部）：一个开始键，按作用范围同时管理宏与连点器。

作用范围
    clicker  只控制连点器
    macro    只控制宏回放
    all      「全部」= 宏 + 连点器一起

两条保护规则（都是为了别把自己锁在门外）
    · 范围 = 全部时，开始键不能是鼠标左键：左键要留给正常点击，
      连点器输出的左键也会被当成开始信号，一点就乱。
    · 连点器的输出键含左键时，保存前先备份并弹警告 —— 左键风暴里
      你可能连「停止」都点不到，这时按 Alt + 回车 回到备份。

本模块只管配置与判断，不碰界面。
"""

from __future__ import annotations

from .. import config
from .keys import DEFAULT_OUTPUT, DEFAULT_TRIGGER, KeyBind

SCOPES: tuple[tuple[str, str], ...] = (
    ("clicker", "连点器"),
    ("macro", "宏录制"),
    ("all", "全部"),
)
SCOPE_LABELS = dict(SCOPES)

MODES: tuple[tuple[str, str], ...] = (
    ("toggle", "按一下切换"),
    ("restart", "按住·松手重来"),
    ("resume", "按住·接着上次"),
)
MODE_LABELS = dict(MODES)

# 设置页分段控件窄，用短标签；summary 里仍用完整文案
MODE_SHORT = (
    ("toggle", "切换"),
    ("restart", "按住重来"),
    ("resume", "按住接着"),
)
MODE_SHORT_LABELS = dict(MODE_SHORT)


def normalize_mode(value) -> str:
    """旧配置里的 hold 等价于现在的 restart（松手从头），平滑升级。"""
    if value == "hold":
        return "restart"
    return value if value in MODE_LABELS else "toggle"


def is_hold(mode_value: str | None = None) -> bool:
    """是不是按住类模式（松手会停/暂停，而不是点一下切换）。"""
    return (mode_value or mode()) in ("restart", "resume")

DEFAULTS = {
    "enabled": False,          # 默认关：不动原有热键，用户主动开启才接管
    "scope": "clicker",
    "start": {"kind": "key", "value": "f7"},
    "mode": "toggle",
    "ack": "",                 # 已确认过的风险组合，避免反复弹窗
}

DEFAULT_START = KeyBind("key", "f7")


# ---------------------------------------------------------------------------
# 存取
# ---------------------------------------------------------------------------
def _section(name: str) -> dict:
    data = config.get(name, {})
    return data if isinstance(data, dict) else {}


def all() -> dict:
    """读统一触发配置；缺字段用默认补齐，坏数据也不会崩。"""
    raw = _section("unified")
    data = dict(DEFAULTS)
    data.update({k: v for k, v in raw.items() if k in DEFAULTS})
    if data["scope"] not in SCOPE_LABELS:
        data["scope"] = DEFAULTS["scope"]
    data["mode"] = normalize_mode(data["mode"])
    data["enabled"] = bool(data["enabled"])
    data["ack"] = str(data.get("ack") or "")
    data["start"] = KeyBind.from_dict(raw.get("start"), DEFAULT_START).as_dict()
    return data


def get(key: str, default=None):
    return all().get(key, default)


def put(key: str, value) -> None:
    data = config.get("unified", {})
    if not isinstance(data, dict):
        data = {}
    if key == "start" and isinstance(value, KeyBind):
        value = value.as_dict()
    data[key] = value
    config.put("unified", data)


def enabled() -> bool:
    return bool(all()["enabled"])


def scope() -> str:
    return str(all()["scope"])


def start() -> KeyBind:
    return KeyBind.from_dict(all()["start"], DEFAULT_START)


def mode() -> str:
    return str(all()["mode"])


def includes(part: str, scope_value: str | None = None) -> bool:
    """part: clicker / macro。范围「全部」包含两者。"""
    sc = scope_value or scope()
    if sc == "all":
        return part in ("clicker", "macro")
    return sc == part


def label_of(scope_value: str | None = None) -> str:
    return SCOPE_LABELS.get(scope_value or scope(), "全部")


def summary() -> str:
    return (f"{start().label} · {label_of()} · "
            f"{MODE_LABELS.get(mode(), MODE_LABELS['toggle'])}")


# ---------------------------------------------------------------------------
# 两个模块各自的输出 / 热键（从配置里读，避免和页面互相 import）
# ---------------------------------------------------------------------------
def clicker_output() -> KeyBind:
    return KeyBind.from_dict(_section("clicker").get("output"), DEFAULT_OUTPUT)


def clicker_trigger() -> KeyBind:
    return KeyBind.from_dict(_section("clicker").get("trigger"), DEFAULT_TRIGGER)


def macro_play_bind() -> KeyBind:
    return KeyBind.from_dict(_section("macro").get("play"), KeyBind("key", "f9"))


def is_left(bind: KeyBind | None) -> bool:
    return bool(bind and bind.kind == "mouse" and bind.value == "left")


# ---------------------------------------------------------------------------
# 规则
# ---------------------------------------------------------------------------
def check_start(bind: KeyBind | None, scope_value: str | None = None) -> str | None:
    """开始键的硬性规则，返回错误文案；None 表示可用。"""
    if bind is None:
        return "没有捕获到键位"
    sc = scope_value or scope()
    from . import estop
    eb = estop.hotkey()
    if bind.kind == "key" and eb.kind == "key" and bind.value.lower() == eb.value.lower():
        return f"{eb.label} 是全局急停，不能当开始键"
    if is_left(bind) and sc == "all":
        return ("「全部」同时管宏和连点器：开始键不能用鼠标左键 —— "
                "左键要留给正常点击，连点器输出的左键也会被当成开始信号。"
                "换一个键（比如 F7），或把范围改成单个模块。")
    return None


def conflict_of(bind: KeyBind | None, scope_value: str | None = None) -> str | None:
    """开始键与既有关键热键撞车时的提示。

    只挡连点器触发键：连点器是「按一下切换」，同一下会被两个监听器各处理一次，
    结果等于按了两下 —— 开了立刻关。宏是幂等的（重复开始/重复停止都无害），
    不挡，免得把用户想要的键位逼走。
    """
    if bind is None:
        return None
    sc = scope_value or scope()
    if includes("clicker", sc) and bind == clicker_trigger():
        return (f"{bind.label} 已经是连点器的触发键，两个监听器会互相抵消。"
                f"换一个开始键，或先把连点器的触发键改掉。")
    return None


def risk_token(scope_value: str | None = None,
               output: KeyBind | None = None) -> str:
    """风险组合的指纹；空串表示这条配置没有左键输出风险。"""
    sc = scope_value or scope()
    if not includes("clicker", sc):
        return ""
    out = output or clicker_output()
    if is_left(out):
        return f"{sc}|mouse:left"
    return ""


def is_acked(token: str) -> bool:
    return bool(token) and all().get("ack") == token


def ack(token: str) -> None:
    put("ack", token)


def describe_rule() -> str:
    """设置页底部的一行说明，跟着当前范围变。"""
    if scope() == "all":
        return "全部 · 开始键不能用左键，左键要留给正常点击"
    return "也可以改成「全部」，用一个键同时管宏与连点器"
