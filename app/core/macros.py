# -*- coding: utf-8 -*-
"""录制成品（宏）的存取。每条宏一个 JSON 文件，放在 macros/ 下。"""

from __future__ import annotations

import json
import os
import pathlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from .. import config


def human_created(created: str, now: datetime | None = None) -> str:
    """创建时间转人话：今天显示「今天 14:32」，昨天显示「昨天 09:05」，
    更早显示「12-03 21:40」，跨年才带年份。英文界面下 Today / Yesterday。"""
    try:
        dt = datetime.fromisoformat(str(created))
    except (TypeError, ValueError):
        return "—"
    ref = now or datetime.now()
    days = (ref.date() - dt.date()).days
    hm = dt.strftime("%H:%M")
    if days == 0:
        return f"{_word('今天')} {hm}"
    if days == 1:
        return f"{_word('昨天')} {hm}"
    if dt.year == ref.year:
        return dt.strftime("%m-%d %H:%M")
    return dt.strftime("%Y-%m-%d %H:%M")


def _word(text: str) -> str:
    """界面词走 i18n；中文模式下原样返回。"""
    try:
        from .. import i18n
        return i18n.t(text)
    except Exception:
        return text


@dataclass
class Macro:
    mid: str
    name: str
    app: str
    created: str
    duration: int
    events: list[dict] = field(default_factory=list)
    target: dict = field(default_factory=lambda: {"kind": "global"})
    hotkey: str = ""          # "key:f7" / "mouse:x1"，空表示不绑
    meta: dict = field(default_factory=dict)   # 来源信息（如 AI 会话 id）

    @property
    def created_dt(self) -> datetime:
        try:
            return datetime.fromisoformat(self.created)
        except Exception:
            return datetime.now()

    def as_dict(self) -> dict:
        return {
            "id": self.mid, "name": self.name, "app": self.app,
            "created": self.created, "duration": self.duration,
            "events": self.events, "target": self.target,
            "hotkey": self.hotkey, "meta": self.meta,
        }

    @staticmethod
    def from_dict(data: dict) -> "Macro | None":
        try:
            return Macro(
                mid=str(data.get("id") or uuid.uuid4().hex[:8]),
                name=str(data.get("name") or "未命名"),
                app=str(data.get("app") or "未知"),
                created=str(data.get("created") or datetime.now().isoformat(timespec="seconds")),
                duration=int(data.get("duration") or 0),
                events=list(data.get("events") or []),
                target=dict(data.get("target") or {"kind": "global"}),
                hotkey=str(data.get("hotkey") or ""),
                meta=dict(data.get("meta") or {}),
            )
        except Exception:
            return None


def macros_dir():
    root = config.path().with_name("macros")
    root.mkdir(parents=True, exist_ok=True)
    return root


def _path(mid: str):
    return macros_dir() / f"{mid}.json"


# 脚本库每次切页都会 list_macros()：全量读盘 + json.loads，
# 脚本一多就是几百毫秒。用 (文件名, mtime) 做指纹，没变就直接复用。
_LIST_CACHE: list[Macro] | None = None
_LIST_STAMP: tuple = ()


def _list_stamp() -> tuple:
    try:
        return tuple(sorted((p.name, p.stat().st_mtime)
                            for p in macros_dir().glob("*.json")))
    except Exception:
        return ()


def invalidate() -> None:
    global _LIST_CACHE, _LIST_STAMP
    _LIST_CACHE, _LIST_STAMP = None, ()


def list_macros() -> list[Macro]:
    global _LIST_CACHE, _LIST_STAMP
    stamp = _list_stamp()
    if _LIST_CACHE is not None and stamp == _LIST_STAMP:
        return list(_LIST_CACHE)
    items: list[Macro] = []
    for path in macros_dir().glob("*.json"):
        try:
            macro = Macro.from_dict(json.loads(path.read_text("utf-8")))
        except Exception:
            continue
        if macro is not None:
            items.append(macro)
    items.sort(key=lambda m: m.created, reverse=True)
    _LIST_CACHE, _LIST_STAMP = list(items), stamp
    return items


def get_macro(mid: str) -> Macro | None:
    path = _path(mid)
    if not path.exists():
        return None
    try:
        return Macro.from_dict(json.loads(path.read_text("utf-8")))
    except Exception:
        return None


def save_macro(name: str, app: str, events: list[dict], duration: int,
               target: dict | None = None, hotkey: str = "") -> Macro:
    macro = Macro(
        mid=uuid.uuid4().hex[:8],
        name=name,
        app=app,
        created=datetime.now().isoformat(timespec="seconds"),
        duration=duration,
        events=events,
        target=dict(target or {"kind": "global"}),
        hotkey=hotkey,
    )
    _path(macro.mid).write_text(
        json.dumps(macro.as_dict(), ensure_ascii=False), "utf-8"
    )
    return macro


def rename_macro(mid: str, new_name: str) -> None:
    path = _path(mid)
    try:
        data = json.loads(path.read_text("utf-8"))
        data["name"] = new_name.strip() or "未命名"
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    except Exception:
        pass


def update_macro(mid: str, name: str | None = None,
                 hotkey: str | None = None) -> None:
    """改名 / 改热键。传 None 表示这项不动。"""
    path = _path(mid)
    try:
        data = json.loads(path.read_text("utf-8"))
        if name is not None:
            data["name"] = name.strip() or "未命名"
        if hotkey is not None:
            data["hotkey"] = hotkey.strip()
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    except Exception:
        pass


def update_content(mid: str, *, events: list[dict] | None = None,
                   duration: int | None = None, name: str | None = None,
                   app: str | None = None, meta: dict | None = None) -> bool:
    """更新已有脚本内容；只改传入的字段，热键与目标保持原样。"""
    path = _path(mid)
    try:
        data = json.loads(path.read_text("utf-8"))
        if events is not None:
            data["events"] = list(events)
        if duration is not None:
            data["duration"] = int(duration)
        if name is not None:
            data["name"] = name.strip() or "未命名"
        if app is not None:
            data["app"] = app.strip()
        if meta is not None:
            old = data.get("meta") if isinstance(data.get("meta"), dict) else {}
            old.update(meta)
            data["meta"] = old
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        return True
    except Exception:
        return False


def attach_meta(mid: str, meta: dict) -> bool:
    """给脚本挂来源信息（AI 会话 id 等），不影响其它字段。"""
    return update_content(mid, meta=meta)


def duplicate_macro(mid: str) -> Macro | None:
    """复制一条录制，名字加「副本」，热键不带过去（避免冲突）。"""
    macro = get_macro(mid)
    if macro is None:
        return None
    return save_macro(f"{macro.name} 副本", macro.app, list(macro.events),
                      macro.duration, dict(macro.target), "")


def export_all(path: str) -> int:
    """把所有录制导出成一个文件，返回条数。"""
    items = list_macros()
    payload = {"version": 1, "macros": [m.as_dict() for m in items]}
    pathlib.Path(path).write_text(json.dumps(payload, ensure_ascii=False), "utf-8")
    return len(items)


def export_many(path: str, mids: list[str]) -> int:
    """只导出指定的录制，返回实际写出的条数。"""
    items = []
    for mid in mids:
        macro = get_macro(mid)
        if macro is not None:
            items.append(macro)
    payload = {"version": 1, "macros": [m.as_dict() for m in items]}
    pathlib.Path(path).write_text(json.dumps(payload, ensure_ascii=False), "utf-8")
    return len(items)


def import_file(path: str) -> int:
    """从导出文件导入，全部当新录制追加，返回成功条数。"""
    try:
        data = json.loads(pathlib.Path(path).read_text("utf-8"))
    except Exception:
        return 0
    raw = data.get("macros") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        return 0
    count = 0
    for item in raw:
        macro = Macro.from_dict(item) if isinstance(item, dict) else None
        if macro is None or not macro.events:
            continue
        save_macro(macro.name, macro.app, macro.events, macro.duration,
                   macro.target, "")
        count += 1
    return count


def delete_macro(mid: str) -> None:
    try:
        os.remove(_path(mid))
    except Exception:
        pass


def default_name(app: str) -> str:
    """应用名 + 日期时间（精确到秒），符合"录制完自动命名"的约定。"""
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return f"{app}_{stamp}"


def human_duration(ms: int) -> str:
    """毫秒转人话：0.8s / 1:20.5（60 秒以上按分:秒显示）。"""
    try:
        n = int(ms)
    except (TypeError, ValueError):
        return "—"
    if n <= 0:
        return "0.0s"
    if n < 60000:
        return f"{n / 1000:.1f}s"
    return f"{n // 60000}:{(n % 60000) / 1000:04.1f}"
