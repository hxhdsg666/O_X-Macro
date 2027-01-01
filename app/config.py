# -*- coding: utf-8 -*-
"""轻量本地配置（只存界面偏好，不涉及任何用户数据）。"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

_FILE: Path | None = None

# 进程内缓存：界面每建一个控件就会问一次语言，i18n.is_en() → config.get()
# 每次都读盘 + json.loads，构造一页能读两千次配置文件（实测 5.5 秒）。
# 这里按 mtime 缓存，put()/save() 直接刷新缓存，避免同秒写入 mtime 不变。
_CACHE: dict | None = None
_CACHE_MTIME: float = -1.0


def path() -> Path:
    global _FILE
    if _FILE is None:
        base = os.environ.get("APPDATA")
        root = Path(base) / "huXuh_Macro" if base else Path.home() / ".huxuh_macro"
        # 首次使用新目录时，从同级旧版 *_Macro 目录复制迁移（只复制不删除，脚本/宏/AI 配置不丢）
        if base and not (root / "config.json").is_file():
            for legacy in sorted(Path(base).glob("*_Macro")):
                if legacy.is_dir() and (legacy / "config.json").is_file():
                    try:
                        shutil.copytree(legacy, root, dirs_exist_ok=True)
                    except OSError:
                        pass
                    break
        root.mkdir(parents=True, exist_ok=True)
        _FILE = root / "config.json"
    return _FILE


def load() -> dict:
    global _CACHE, _CACHE_MTIME
    p = path()
    try:
        mtime = p.stat().st_mtime
    except OSError:
        # 文件还不存在（首次运行，或 put 之后 150ms 内还没落盘）。
        # 这时内存里的 _CACHE 才是权威的，不能清空 —— 否则
        # 「put 完立刻 get」会读到 None。
        if _CACHE is not None:
            return dict(_CACHE)
        _CACHE, _CACHE_MTIME = {}, -1.0
        return {}
    if _CACHE is not None and mtime == _CACHE_MTIME:
        return dict(_CACHE)
    try:
        data = json.loads(p.read_text("utf-8"))
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    _CACHE, _CACHE_MTIME = data, mtime
    return dict(data)


def save(data: dict) -> None:
    """立即落盘（备份、导出这类要求强一致的场景用它）。"""
    global _CACHE, _CACHE_MTIME, _PENDING
    _PENDING = None                 # 有更新的数据要写，作废排队中的旧数据
    try:
        path().write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
        _CACHE = dict(data)
        _CACHE_MTIME = path().stat().st_mtime
    except Exception:
        pass


def flush() -> None:
    """把排队中的改动立刻写盘。退出前必须调一次。"""
    global _PENDING
    data, _PENDING = _PENDING, None
    if data is not None:
        save(data)


def invalidate() -> None:
    """外部改过配置文件时手动失效（正常读写不需要）。"""
    global _CACHE, _CACHE_MTIME
    _CACHE, _CACHE_MTIME = None, -1.0


def get(key: str, default=None):
    return load().get(key, default)


# ---------------------------------------------------------------------------
# 合并写盘
# ---------------------------------------------------------------------------
# 配置文件里有 AI 会话历史、脚本库、预设，实测用户这台机器上是 257KB。
# 每改一个开关就 json.dumps 全量重写一遍要 5~15ms，而连点器调间隔、
# 拖滑块这类操作一秒能触发几十次 —— 表现就是「点啥都卡一下」。
# 这里改成攒 150ms 再写：内存里立即可见，磁盘上合并成一次。
_PENDING: dict | None = None
_FLUSH_TIMER = None


def _write_later(data: dict) -> None:
    global _PENDING, _FLUSH_TIMER
    _PENDING = data
    # 没有 GUI、不在主线程、或拿不到 Qt 时，老老实实同步写
    import threading
    if threading.current_thread() is not threading.main_thread():
        flush()
        return
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        if QApplication.instance() is None:
            raise RuntimeError("no qapp")
        if _FLUSH_TIMER is None:
            _FLUSH_TIMER = QTimer()
            _FLUSH_TIMER.setSingleShot(True)
            _FLUSH_TIMER.timeout.connect(flush)
        _FLUSH_TIMER.start(150)
    except Exception:
        flush()


def put(key: str, value) -> None:
    global _CACHE
    data = load()
    data[key] = value
    # 内存缓存先更新：紧接着 get() 必须能读到刚写的值，
    # 不能等 150ms 后的磁盘写入。
    _CACHE = dict(data)
    _write_later(data)
