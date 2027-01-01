# -*- coding: utf-8 -*-
"""提示方式：屏幕浮条 / 提示音 / 标题栏进度，全部可以单独开关。

为什么要单独一个模块
--------------------
回放时最烦的是屏幕上突然糊一条浮条，挡着你要点的东西。但把提示全关掉，
按了 F9 之后又完全不知道跑到哪了。所以这里把「看得见的提示」拆成三种
互不依赖的通道，各自一个开关，默认组合是：

    录制浮条 开      —— 录制没有了它根本不知道按哪个键开始
    回放浮条 关      —— 回放时屏幕留干净，不挡操作
    提示音   开      —— 一声短音就够，不占屏幕
    标题栏进度 开    —— 窗口没最小化时，标题栏直接显示百分比

音量不是装饰：有人戴耳机，有人外放，所以做成 0~100 可调，
0 等于静音（也就不用再去关总开关）。
"""

from __future__ import annotations

import math
import struct
import tempfile
import wave
from pathlib import Path

from .. import config

_KEY = "feedback"

DEFAULTS: dict = {
    "hud_record": True,      # 录制 / 待命时的顶部浮条
    "hud_play": False,       # 回放时的顶部浮条（默认关，别挡视线）
    "sound": True,           # 提示音总开关
    "volume": 55,            # 0~100
    "title_progress": True,  # 标题栏显示回放进度
    "restore_after_play": True,   # 全局回放结束后把主窗口叫回来
}


# 界面上这些开关是「每帧都可能被读到」的（回放进度每秒十几次），
# 不能每次都去读磁盘上的 JSON —— 内存里留一份，写的时候同步。
_settings: dict | None = None


def all() -> dict:
    """读全部开关；缺字段用默认值补齐，坏数据也不会崩。"""
    global _settings
    if _settings is None:
        data = config.get(_KEY, {})
        out = dict(DEFAULTS)
        if isinstance(data, dict):
            for k, v in data.items():
                if k in DEFAULTS:
                    out[k] = v
        _settings = out
    return dict(_settings)


def reload() -> None:
    global _settings
    _settings = None


def get(key: str, default=None):
    return all().get(key, DEFAULTS.get(key, default))


def put(key: str, value) -> None:
    global _settings
    data = all()
    data[key] = value
    _settings = data
    config.put(_KEY, data)


def on(key: str) -> bool:
    return bool(get(key))


# ---------------------------------------------------------------------------
# 提示音：现场合成 WAV，不依赖任何外部音频文件
# ---------------------------------------------------------------------------
# (频率 Hz, 时长 ms, 后面留白 ms)
_SEQS = {
    "start":  [(784, 60, 10), (1046, 95, 0)],      # 上行两声：要开始了
    "stop":   [(1046, 60, 10), (784, 95, 0)],      # 下行两声：结束了
    "error":  [(392, 110, 20), (294, 170, 0)],     # 低音下沉：出问题了
    "tick":   [(1318, 40, 0)],                     # 单声轻点：已进入待命
}

_RATE = 44100
_wav_cache: dict[tuple[str, int], str] = {}


def _wav_path(kind: str, volume: int) -> str | None:
    """按 (类型, 音量) 合成一次并缓存到临时目录。"""
    key = (kind, volume)
    if key in _wav_cache and Path(_wav_cache[key]).exists():
        return _wav_cache[key]

    seq = _SEQS.get(kind)
    if not seq:
        return None

    amp = 0.30 * max(0, min(100, volume)) / 100.0
    frames = bytearray()
    for freq, ms, gap in seq:
        n = int(_RATE * ms / 1000)
        fade = max(1, min(n // 4, int(_RATE * 0.006)))   # 6ms 淡入淡出，消除爆音
        for i in range(n):
            env = 1.0
            if i < fade:
                env = i / fade
            elif i > n - fade:
                env = max(0.0, (n - i) / fade)
            # 二次谐波让声音更"木"一点，不那么刺耳
            v = math.sin(2 * math.pi * freq * i / _RATE)
            v += 0.22 * math.sin(4 * math.pi * freq * i / _RATE)
            frames += struct.pack("<h", int(max(-1.0, min(1.0, v * amp * env)) * 32767))
        frames += b"\x00\x00" * int(_RATE * gap / 1000)

    try:
        fd, path = tempfile.mkstemp(prefix=f"huxuh_{kind}_", suffix=".wav")
        import os

        os.close(fd)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(_RATE)
            w.writeframes(bytes(frames))
        _wav_cache[key] = path
        return path
    except Exception:
        return None


def play(kind: str = "start") -> None:
    """播放一个提示音。延迟为 0，不会挡住任何操作。"""
    if not on("sound"):
        return
    try:
        vol = int(get("volume", 55))
    except Exception:
        vol = 55
    if vol <= 0:
        return
    path = _wav_path(kind, vol)
    if path is None:
        return
    try:
        import winsound

        winsound.PlaySound(
            path,
            winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
        )
    except Exception:
        # 非 Windows 或没有音频设备时安静地放过，绝不因为提示音影响主流程
        pass


def preview() -> None:
    """设置页的「试听」：按当前音量放一次开始音。"""
    play("start")
