# -*- coding: utf-8 -*-
"""键位绑定：用统一结构描述"鼠标第几个键"或"键盘某个键"。

触发键、输出键都用它，因此两处可以共用同一套捕获与显示逻辑。
"""

from __future__ import annotations

from dataclasses import dataclass

from pynput.keyboard import Key, KeyCode

MOUSE_LABELS = {
    "left": "鼠标左键",
    "right": "鼠标右键",
    "middle": "鼠标中键",
    "x1": "鼠标侧键 1",
    "x2": "鼠标侧键 2",
}

KEY_LABELS = {
    "alt": "Alt", "alt_l": "左 Alt", "alt_r": "右 Alt",
    "alt_gr": "AltGr",
    "ctrl": "Ctrl", "ctrl_l": "左 Ctrl", "ctrl_r": "右 Ctrl",
    "shift": "Shift", "shift_l": "左 Shift", "shift_r": "右 Shift",
    "cmd": "Win", "cmd_l": "左 Win", "cmd_r": "右 Win",
    "esc": "Esc", "space": "空格", "enter": "回车", "tab": "Tab",
    "backspace": "退格", "delete": "Del", "insert": "Ins",
    "home": "Home", "end": "End", "page_up": "PgUp", "page_down": "PgDn",
    "caps_lock": "CapsLock", "num_lock": "NumLock", "scroll_lock": "ScrLock",
    "up": "↑", "down": "↓", "left": "←", "right": "→",
    "print_screen": "PrtSc", "pause": "Pause", "menu": "Menu",
}


@dataclass(frozen=True)
class KeyBind:
    """kind: 'mouse' 用 MOUSE_LABELS 的键名；'key' 用键盘键名或单个字符。"""

    kind: str
    value: str

    @property
    def is_mouse(self) -> bool:
        return self.kind == "mouse"

    @property
    def label(self) -> str:
        if self.kind == "mouse":
            return MOUSE_LABELS.get(self.value, f"鼠标 {self.value}")
        if self.value in KEY_LABELS:
            return KEY_LABELS[self.value]
        if len(self.value) == 1:
            return self.value.upper()
        if self.value.startswith("f") and self.value[1:].isdigit():
            return self.value.upper()
        return self.value

    def to_mouse(self):
        from pynput.mouse import Button

        return getattr(Button, self.value, Button.left)

    def to_key(self):
        if len(self.value) > 1:
            return getattr(Key, self.value, None)
        return KeyCode.from_char(self.value)

    def as_dict(self) -> dict:
        return {"kind": self.kind, "value": self.value}

    @staticmethod
    def from_dict(data: dict | None, fallback: "KeyBind") -> "KeyBind":
        if not data:
            return fallback
        kind = data.get("kind")
        value = data.get("value")
        if kind in ("mouse", "key") and isinstance(value, str) and value:
            return KeyBind(kind, value)
        return fallback


DEFAULT_TRIGGER = KeyBind("key", "f6")
DEFAULT_OUTPUT = KeyBind("mouse", "left")


def from_mouse_button(button) -> KeyBind:
    return KeyBind("mouse", getattr(button, "name", "left"))


def from_keyboard_key(key) -> KeyBind | None:
    if isinstance(key, KeyCode):
        if key.char:
            return KeyBind("key", key.char.lower())
        if key.vk is not None:
            return KeyBind("key", f"vk{key.vk}")
        return None
    if isinstance(key, Key):
        return KeyBind("key", key.name)
    return None
