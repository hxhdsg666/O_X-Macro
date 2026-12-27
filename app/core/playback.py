# -*- coding: utf-8 -*-
"""回放参数共享设置。

以前这些开关只活在宏页面上，录制库里点「回放」走的是另一条路径，
参数全丢：用户开了「全程跟随」在库里回放，行为完全没变，看起来
就是开关坏了。现在统一存到 config，宏页改设置、录制库读设置，
两边行为一致。

字段：
    scope   list[str]  回放范围：keyboard / clicks / moves
    tap_ms  int        长按压短的时长阈值（0 = 不压）
    anchor  bool       回放前指针归位到脚本起点
    follow  bool       全程跟随指针
    speed   float      回放速度倍率
    trim    bool       去除开头空白
    gap_ms  int        循环间隙
    loop    bool       循环回放
"""
from __future__ import annotations

from .. import config

KEY = "playback_settings"

DEFAULT = {
    "scope": ["keyboard", "clicks", "moves"],
    "tap_ms": 0,
    "anchor": True,
    "follow": False,
    "speed": 1.0,
    "trim": True,
    "gap_ms": 0,
    "loop": False,
    # 后台投递（PostMessage 不抢鼠标）：默认关闭。
    # QQ / 微信 / 浏览器等现代程序对后台消息支持很差，默认走「激活目标窗口
    # 到前台 + 真实键鼠输入」才能稳定点到聊天框并打出字。
    "background": False,
}


def _clean(data) -> dict:
    out = dict(DEFAULT)
    if not isinstance(data, dict):
        return out
    scope = data.get("scope")
    if isinstance(scope, (list, tuple)):
        picked = [s for s in ("keyboard", "clicks", "moves") if s in scope]
        if picked:
            out["scope"] = picked
    try:
        out["tap_ms"] = max(0, int(data.get("tap_ms") or 0))
    except (TypeError, ValueError):
        pass
    out["anchor"] = bool(data.get("anchor", DEFAULT["anchor"]))
    out["follow"] = bool(data.get("follow", DEFAULT["follow"]))
    try:
        out["speed"] = max(0.1, min(5.0, float(data.get("speed") or 1.0)))
    except (TypeError, ValueError):
        pass
    out["trim"] = bool(data.get("trim", DEFAULT["trim"]))
    try:
        out["gap_ms"] = max(0, int(data.get("gap_ms") or 0))
    except (TypeError, ValueError):
        pass
    out["loop"] = bool(data.get("loop", DEFAULT["loop"]))
    out["background"] = bool(data.get("background", DEFAULT["background"]))
    return out


def load() -> dict:
    """当前生效的回放设置（已做范围校验）。"""
    return _clean(config.get(KEY, None))


def save(data: dict) -> dict:
    """写回设置，返回落盘后的结果。"""
    clean = _clean(data)
    config.put(KEY, clean)
    return clean


def update(**kwargs) -> dict:
    """局部更新，返回更新后的完整设置。"""
    data = load()
    data.update(kwargs)
    return save(data)


def kinds() -> set[str]:
    """回放范围集合，空集合表示全放行。"""
    return set(load()["scope"])


def opts(**overrides) -> dict:
    """生成 Player.play() 直接可用的参数字典。

    overrides 里的值优先，用于临时覆盖某一次播放（例如单条宏
    单独设置速度），不写回全局。
    注意：background（后台投递开关）不放进返回字典，因为它不是
    Player.play() 的参数；调用方用 load()["background"] 读取后走
    target_exec.PlayPreparer 统一处理。
    """
    data = load()
    out = {
        "speed": float(data["speed"]),
        "loops": 999999 if data["loop"] else 1,
        "gap_ms": int(data["gap_ms"]),
        "trim_lead": bool(data["trim"]),
        "kinds": kinds(),
        "tap_ms": int(data["tap_ms"]),
        "anchor": bool(data["anchor"]),
        "follow": bool(data["follow"]),
    }
    out.update(overrides)
    return out
