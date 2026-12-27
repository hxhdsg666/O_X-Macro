# -*- coding: utf-8 -*-
"""全局热键冲突检测。

pynput 是钩子监听，不像 RegisterHotKey 那样会由系统报"已占用"，
所以撞键的表现是"按一下同时触发两件事"或"开了立刻关"。这里把所有
页面、脚本库里正在用的热键集中扫一遍，绑定现场就把冲突挡下来。

注意：全局急停键（默认 Esc，可在设置页改绑）常驻监听，受硬保护不能被其它
功能占用；唯一的例外是宏页「停止键」允许与它共用同一把键（都是停止语义）。
"""
from __future__ import annotations

from typing import Iterable

from .. import config, i18n
from . import estop, macros, power, unified
from .keys import KeyBind

# 这些键在游戏里几乎一定有自己的用途，绑成全局热键会疯狂误触；
# 只警告、不拦截——用户确实想用也可以。
GAME_KEYS = {"mouse:left", "mouse:right", "mouse:x1", "mouse:x2"}

# 鼠标键在游戏里的常见用途。绑成热键/脚本触发键时提示用户：
# 不是拦你用，而是告诉你"按下去游戏本身也会响应"。
GAME_MOUSE_PURPOSE = {
    "mouse:left": "鼠标左键（游戏中通常是射击 / 移动）",
    "mouse:right": "鼠标右键（游戏中通常是开镜 / 瞄准）",
    "mouse:middle": "鼠标中键（游戏中通常是开镜或道具）",
    "mouse:x1": "鼠标侧键 1（游戏中通常是切换武器 / 道具）",
    "mouse:x2": "鼠标侧键 2（游戏中通常是切换武器 / 道具）",
}

DEFAULT_MACRO = {
    "record": KeyBind("key", "f8"),
    "play": KeyBind("key", "f9"),
    "stop": KeyBind("key", "esc"),
}


ALLOW_CONFLICTS_KEY = "hotkeys_allow_conflicts"


def allow_conflicts() -> bool:
    """用户显式允许撞键：打开后冲突只当提醒，不再拦绑定。"""
    return bool(config.get(ALLOW_CONFLICTS_KEY, False))


def set_allow_conflicts(value: bool) -> bool:
    config.put(ALLOW_CONFLICTS_KEY, bool(value))
    return bool(value)


def token(bind: KeyBind | None) -> str:
    if bind is None:
        return ""
    return f"{bind.kind}:{bind.value}".lower()


def parse(text: str) -> KeyBind | None:
    """把脚本库存的 "key:f8" 解开；格式不对返回 None。"""
    try:
        kind, value = str(text).split(":", 1)
    except (ValueError, AttributeError):
        return None
    if kind not in ("key", "mouse") or not value:
        return None
    return KeyBind(kind, value.lower())


def _from(section: str, key: str, fallback: KeyBind | None = None) -> KeyBind | None:
    data = config.get(section, {})
    if not isinstance(data, dict):
        return fallback
    raw = data.get(key)
    if isinstance(raw, dict):
        kind, value = raw.get("kind"), raw.get("value")
        if kind in ("key", "mouse") and isinstance(value, str) and value:
            return KeyBind(kind, value.lower())
    return fallback


def all_binds() -> dict[str, KeyBind]:
    """返回 {归属: KeyBind}，包含所有正在生效的全局监听。"""
    out: dict[str, KeyBind] = {}
    for key, default in DEFAULT_MACRO.items():
        bind = _from("macro", key, default)
        if bind is not None:
            out[{"record": "录制键", "play": "回放键",
                 "stop": "停止键"}[key]] = bind
    clicker = _from("clicker", "trigger")
    if clicker is not None:
        out["连点器触发键"] = clicker
    # 总开关热键也要参与冲突检测：绑到别的键位上时，录制/回放/脚本热键
    # 都要提示「已被总开关占用」。它是常驻监听，关掉总开关也能用。
    out["总开关键"] = power.hotkey()
    # 全局急停键（默认 Esc，可在设置改绑）：常驻监听，其它功能必须让开
    out["急停键"] = estop.hotkey()
    # 统一触发默认 F7 且默认关闭，但用户随时会打开；现在就让其它键让开，
    # 免得开了之后和录制键一起触发。
    out["统一触发开始键"] = unified.start()
    for macro in macros.list_macros():
        bind = parse(getattr(macro, "hotkey", "") or "")
        if bind is not None:
            out[f"脚本「{macro.name}」热键"] = bind
    return out


def conflicts(bind: KeyBind | None, owner: str = "") -> str | None:
    """硬冲突：返回可直接显示给用户的错误文案；没有冲突返回 None。"""
    if bind is None:
        return "没有捕获到键位"
    tok = token(bind)
    estop_tok = token(estop.hotkey())
    # 全局急停键（默认 Esc，改绑后按新键算）永远受保护，不能被其它功能占用。
    # 唯一的例外是宏页「停止键」与急停键共用 Esc：两者语义都是停止，允许同时生效。
    if tok == estop_tok and owner not in ("急停键", "停止键"):
        return i18n.t(f"{estop.hotkey().label} 固定用于全局急停，不能被其它功能占用，换一个键")
    # 用户在设置里明确允许撞键后，只提醒不拦截（上面急停保护除外）
    if allow_conflicts():
        return None
    for label, other in all_binds().items():
        if label == owner:
            continue
        # 「急停键」和「停止键」允许共用同一把键（默认都是 Esc，都是停）
        if {owner, label} == {"急停键", "停止键"}:
            continue
        if token(other) == tok:
            return i18n.t(f"{bind.label} 已经是「{label}」，两个功能会同时触发；换一个键")
    return None


def warning(bind: KeyBind | None, owner: str = "") -> str | None:
    """软提醒：鼠标键常被游戏本身占用，但用户坚持时允许绑定。

    覆盖两类归属：全局功能（录制 / 回放 / 停止 / 连点器 / 统一触发）和
    脚本库里的单条脚本热键——用户在脚本库给一条宏绑右键来"按一下就回放"，
    同样会在游戏里和游戏自己的右键动作撞上，必须一样提示。
    """
    if bind is None:
        return None
    if allow_conflicts():
        return None
    tok = token(bind)
    # 全局功能槽位，或者脚本库里的单条脚本热键
    is_script_owner = owner.startswith("脚本") or owner == ""
    if not (owner in ("录制键", "回放键", "停止键", "急停键",
                      "连点器触发键", "统一触发开始键", "总开关键")
            or is_script_owner):
        return None
    if bind.kind != "mouse":
        return None
    purpose = GAME_MOUSE_PURPOSE.get(tok)
    if not purpose:
        return None
    return f"{purpose}在游戏里本来就有一个作用，绑成热键会两个动作一起触发"


def audit() -> list[str]:
    """启动/运行期体检：列出当前配置里所有互相冲突的键。"""
    seen: dict[str, str] = {}
    problems: list[str] = []
    allow = allow_conflicts()
    estop_tok = token(estop.hotkey())
    for label, bind in all_binds().items():
        tok = token(bind)
        if tok == estop_tok and label not in ("急停键", "停止键"):
            problems.append(f"{label} 用了急停键 {bind.label}，它会和全局急停同时触发")
        if tok in seen:
            prev_label = seen[tok]
            # 急停键与停止键共享同一把键（默认都是 Esc）属于正常设计，不报冲突
            if not allow and {label, prev_label} != {"急停键", "停止键"}:
                problems.append(f"{label} 与 {prev_label} 都是 {bind.label}，会互相触发")
        else:
            seen[tok] = label
    return problems


def usable(bind: KeyBind | None, owner: str = "") -> tuple[bool, str | None, bool]:
    """给绑定界面用：(是否接受, 文案, 是否只是警告)。"""
    err = conflicts(bind, owner)
    if err:
        return False, err, False
    note = warning(bind, owner)
    if note:
        return True, note, True
    return True, None, False


def labels(tokens: Iterable[str]) -> str:
    return "、".join(tokens)


# ---------------------------------------------------------------------------
# 宏输出键 vs 全局热键：撞上了会在回放时自激（按一下触发两条链路）
# ---------------------------------------------------------------------------
_SLOT_KEYS = {
    "录制键": ("macro", "record"),
    "回放键": ("macro", "play"),
    "停止键": ("macro", "stop"),
    "连点器触发键": ("clicker", "trigger"),
    "总开关键": ("power", "hotkey"),
    "急停键": ("estop", "hotkey"),
}
PREVIOUS_KEY = "hotkey_previous"
# 这些键在游戏里几乎都有系统级功能（Alt 在 CS2 里就是 noclip），
# 宏输出里出现时要单独提醒，哪怕它没撞任何热键。
DANGEROUS_KEYS = {"alt", "alt_l", "alt_r", "alt_gr", "win", "cmd"}


def event_keys(events) -> set[str]:
    """扫出宏事件里会真的按下/松开的键盘键名（组合键拆开逐个算）。"""
    out: set[str] = set()
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        if str(ev.get("k", "")).strip().lower() != "k":
            continue
        raw = str(ev.get("key") or "").strip().lower()
        for part in raw.split("+"):
            token = part.strip()
            if token:
                out.add(token)
    return out


def event_buttons(events) -> set[str]:
    """扫出宏事件里会按下的鼠标键（left / right / middle / x1 / x2）。

    以前只查键盘键，鼠标键漏掉了：宏里按住右键开镜、同时右键又是
    某个热键时，回放会自己触发自己——和键盘键自激是同一个问题。
    """
    out: set[str] = set()
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        if str(ev.get("k", "")).strip().lower() != "c":
            continue
        name = str(ev.get("b") or "").strip().lower()
        if name in ("left", "right", "middle", "x1", "x2"):
            out.add(name)
    return out


def output_conflicts(events) -> list[tuple[str, str]]:
    """宏要输出的键撞上全局热键时，返回 [(热键归属, 键位名), ...]。

    键盘键和鼠标键都算：宏里按下右键、右右又是回放键，回放会自激。
    """
    keys = event_keys(events)
    buttons = event_buttons(events)
    hits: list[tuple[str, str]] = []
    for label, bind in all_binds().items():
        if bind.kind == "key" and bind.value.lower() in keys:
            hits.append((label, bind.label))
        elif bind.kind == "mouse" and bind.value.lower() in buttons:
            hits.append((label, bind.label))
    return hits


def dangerous_output(events) -> list[str]:
    """宏输出里出现的系统级危险键名。"""
    return sorted(event_keys(events) & DANGEROUS_KEYS)


def remember_current(binds: dict[str, KeyBind]) -> None:
    """绑定变更成功前存一份快照，供冲突弹窗「恢复上一个键位」用。"""
    config.put(PREVIOUS_KEY, {
        label: bind.as_dict() for label, bind in (binds or {}).items()
        if isinstance(bind, KeyBind)
    })


def previous_bind(label: str) -> KeyBind | None:
    data = config.get(PREVIOUS_KEY, {})
    raw = data.get(label) if isinstance(data, dict) else None
    return KeyBind.from_dict(raw, None) if isinstance(raw, dict) else None


def restore_previous(label: str) -> bool:
    """把某个热键回滚到上一次快照；没有快照就返回 False。"""
    bind = previous_bind(label)
    slot = _SLOT_KEYS.get(label)
    if bind is None or slot is None:
        return False
    section, key = slot
    data = dict(config.get(section, {}) or {})
    data[key] = bind.as_dict()
    config.put(section, data)
    return True
