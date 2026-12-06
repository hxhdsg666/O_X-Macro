# -*- coding: utf-8 -*-
"""武器弹道基线：把「枪怎么跳」变成「鼠标要往哪补多少」。

为什么需要这个模块
    AI 本身不知道 CS2 的 AK 弹道，让它自由发挥只会得到"匀速往下拉"。
    这里存一份**近似但可用**的弹道形状（每发的累计垂直/水平偏移，单位度），
    再按用户的游戏内灵敏度换算成鼠标计数，注入提示词。模型拿到的是
    真实数字，而不是靠感觉编。

换算公式（Source 引擎）
    1 个鼠标计数 = 0.022 × 灵敏度 度
    → 1 度 = 1 / (0.022 × 灵敏度) 个计数
    DPI 不参与换算：DPI 只改变手部移动距离，不改变"转 1 度需要多少计数"。
    这是很多压枪脚本算错的地方。

数据说明
    表里的数值是公开弹道形状的近似累计值，够用作起点；不同版本/不同
    灵敏度下需要微调。skill 里明确要求模型把它当基线、不要另编一套。
"""

from __future__ import annotations

import re

# 每发累计角度，来自 CS2 1.41.9.0（2026-10-09）逐发实测：
#   实测源 imbaboost.com/tools/cs2-recoil-patterns，2560×1440 每像素 0.06°，
#   逐发在墙上的弹着点质心换算成角度，版本更新会重测。
#   pitch = 弹着点相对准心的上跳角度（正=上跳）→ 补偿时鼠标往下压同样角度；
#   yaw   = 鼠标补偿的水平累计角度（正=向右拉鼠标）= -弹着点 yaw（弹着点镜像）。
# 第 n 项是「打到第 n 发时总共偏了多少度」，不是单发增量；差分由 _deltas 负责。
# 第 1 发实测为 0（子弹就在准心），所以不需要补偿。
WEAPONS: dict[str, dict] = {
    "ak47": {
        "name": "AK-47",
        "aliases": ("ak47", "ak-47", "ak 47", "ak", "阿卡", "火麒麟"),
        "rpm": 600,
        "peak": 11.18,           # 第 26 发达到峰值，之后回落
        "peak_bullet": 26,
        "pitch": [
            0.000, 1.015, 2.636, 4.437, 6.065, 7.507, 8.706, 9.486, 9.288, 9.491,
            10.048, 10.169, 9.874, 10.048, 10.256, 10.545, 10.919, 10.936, 10.452, 10.464,
            10.556, 10.879, 11.161, 10.982, 11.046, 11.184, 11.028, 10.135, 10.071, 10.071,
        ],
        "yaw": [
            0.000, 0.048, -0.018, -0.036, -0.119, 0.591, 1.009, 1.778, 0.895, -1.307,
            -2.594, -1.927, -2.737, -4.069, -4.337, -2.350, -1.152, -0.322, 1.044, 2.928,
            1.885, 2.118, 1.766, 1.313, 2.338, 2.612, 1.629, -0.209, -2.559, -3.547,
        ],
        "note": "前 9~10 发近垂直上跳，11~15 发弹着点右偏需向左拉，19~26 发左偏需向右拉，第26发峰值 11.18°",
    },
    "m4a4": {
        "name": "M4A4",
        "aliases": ("m4a4", "m4"),
        "rpm": 667,
        "peak": 9.11,
        "peak_bullet": 30,
        "pitch": [
            0.000, 0.567, 1.480, 2.743, 3.951, 5.267, 6.148, 6.931, 7.149, 7.518,
            7.929, 7.888, 7.735, 7.366, 7.618, 7.958, 7.934, 7.647, 7.929, 8.016,
            8.227, 8.233, 8.432, 8.624, 8.717, 8.811, 8.921, 9.026, 9.108, 9.114,
        ],
        "yaw": [
            0.000, -0.018, -0.215, 0.036, -0.310, -0.656, 0.197, 0.794, 2.016, 1.665,
            0.800, -0.734, -2.130, -3.434, -3.547, -3.100, -3.648, -4.372, -4.301, -2.559,
            -1.855, -0.507, 0.078, 0.674, 0.203, 0.370, 0.573, 0.764, 0.985, 0.991,
        ],
        "note": "比 AK 更稳（峰值 9.11°），12~19 发弹着点右偏明显需向左拉，适合中距离扫射",
    },
    "m4a1s": {
        "name": "M4A1-S",
        "aliases": ("m4a1-s", "m4a1s", "消音m4", "静音m4"),
        "rpm": 600,
        "peak": 5.98,
        "peak_bullet": 16,
        "pitch": [
            0.000, 0.245, 0.901, 1.921, 2.928, 3.939, 4.639, 5.249, 5.297, 5.634,
            5.941, 5.829, 5.693, 5.498, 5.687, 5.982, 5.894, 5.717, 5.900, 5.888,
        ],
        "yaw": [
            0.000, 0.006, -0.191, 0.072, -0.263, -0.477, 0.281, 0.680, 1.593, 1.229,
            0.418, -0.782, -1.796, -2.690, -2.523, -2.106, -2.588, -3.130, -3.005, -2.981,
        ],
        "note": "20 发、峰值 5.98°，三把里后坐最小；不要照抄 AK 数值",
    },
}

# 没识别出具体枪械、但用户明确要压枪时的通用形状
GENERIC = {
    "name": "通用步枪（未指定枪械）",
    "rpm": 600,
    "peak": 11.0,
    "peak_bullet": 26,
    # 形状参照实测 AK/M4 的均值量级；第 1 发在准心，不做补偿。
    "pitch": [0.0, 1.0, 2.2, 3.5, 4.8, 6.0, 7.1, 8.1, 8.7, 9.2,
              9.7, 10.0, 9.8, 10.0, 10.2, 10.4, 10.7, 10.8, 10.6, 10.6,
              10.7, 10.9, 11.0, 10.9, 11.0, 11.0, 10.8, 10.3, 10.1, 10.1],
    "yaw": [0.0, 0.0, -0.1, -0.1, -0.2, 0.3, 0.6, 1.0, 0.6, -0.6,
            -1.5, -1.2, -2.0, -3.0, -3.2, -1.8, -0.8, -0.2, 1.0, 2.0,
            1.5, 1.6, 1.3, 1.0, 1.7, 1.9, 1.2, -0.2, -1.8, -2.5],
    "note": "通用形状（实测三枪的量级均值），只用于没点名枪械的场合；让用户确认枪型后应改用真实基线",
}

DEFAULT_SENS = 2.0
YAW_PER_COUNT = 0.022          # 灵敏度 1.0 时，每个计数转多少度


def counts_per_degree(sens: float) -> float:
    """1 度需要多少个鼠标计数；灵敏度非法时退回默认值。"""
    try:
        value = float(sens)
    except (TypeError, ValueError):
        value = DEFAULT_SENS
    if value <= 0.01:
        value = DEFAULT_SENS
    return 1.0 / (YAW_PER_COUNT * value)


def _clean(text: str) -> str:
    return str(text or "").lower().replace("－", "-").replace("—", "-")


def detect(text: str) -> str | None:
    """从用户想法里认出枪械；认不出返回 None。

    先匹配长别名（m4a1-s、ak-47），避免 "m4" 抢先命中 "m4a1-s"。
    """
    src = _clean(text)
    if not src:
        return None
    best: tuple[int, str] | None = None
    for key, item in WEAPONS.items():
        for alias in item["aliases"]:
            alias_l = _clean(alias)
            # 英文别名要求前后不是字母数字，避免 "task" 里命中 "ak"
            if re.fullmatch(r"[a-z0-9\- ]+", alias_l):
                hit = re.search(r"(?<![a-z0-9])" + re.escape(alias_l) +
                                r"(?![a-z0-9])", src)
            else:
                hit = re.search(re.escape(alias_l), src)
            if hit and (best is None or len(alias_l) > best[0]):
                best = (len(alias_l), key)
    return best[1] if best else None


def wants_recoil(text: str) -> bool:
    src = _clean(text)
    if any(word in src for word in
           ("压枪", "后坐", "弹道", "扫射", "spray", "recoil", "拉枪")):
        return True
    # "压 30 发" / "压三十发" 也是压枪意图，别漏掉这种说法
    if re.search(r"压\s*\d+\s*发", src):
        return True
    cn = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    if re.search(r"压\s*[零一二两三四五六七八九十]+\s*发", src):
        digits = re.search(r"压\s*([零一二两三四五六七八九十]+)\s*发", src)
        if digits:
            return sum(cn.get(ch, 0) for ch in digits.group(1)) > 0
    return False


def get(key: str | None) -> dict:
    if key and key in WEAPONS:
        return WEAPONS[key]
    return GENERIC


def _deltas(item: dict, shots: int) -> list[tuple[int, int]]:
    """把累计角度差分并换算成计数增量（dy 正=向下，dx 正=向右）。"""
    pitch = item["pitch"]
    yaw = item["yaw"]
    out: list[tuple[int, int]] = []
    last_p = last_y = 0.0
    for i in range(min(shots, len(pitch))):
        dp = pitch[i] - last_p
        dy = yaw[i] - last_y
        last_p, last_y = pitch[i], yaw[i]
        out.append((dp, dy))
    return out


def prompt_block(key: str | None, sens: float | None,
                 shots: int = 30) -> str:
    """生成注入提示词的「武器弹道基线」段落；不需要压枪时返回空串。"""
    item = get(key)
    pitch = item["pitch"]
    shots = max(1, min(int(shots), len(pitch)))
    # 30 发表太长会挤掉其它上下文，只给前 30 发；用累计值控制篇幅
    scale = counts_per_degree(sens) if sens else counts_per_degree(DEFAULT_SENS)
    sens_used = float(sens) if sens and float(sens) > 0.01 else DEFAULT_SENS

    lines = [
        f"【武器弹道基线：{item['name']}（CS2 1.41.9.0 逐发实测，作为起点，不要自行另编一套）】",
        f"射速 {item['rpm']} RPM ≈ 每发 {int(round(60000 / item['rpm']))}ms；"
        f"{item['note']}。",
        f"换算：1 度 ≈ {scale:.1f} 个鼠标计数"
        f"（公式 1/(0.022×灵敏度)，本次按灵敏度 {sens_used:g} 计算；"
        "DPI 不参与换算，不要按 DPI 缩放计数）。",
        "每发相对上一发需要补偿的鼠标计数（dy 正=向下，dx 正=向右）：",
    ]
    pairs = _deltas(item, shots)
    row: list[str] = []
    for i, (d_pitch, d_yaw) in enumerate(pairs, 1):
        row.append(f"{i}:dy{int(round(d_pitch * scale))}"
                   f"/dx{int(round(d_yaw * scale))}")
        if len(row) == 6:
            lines.append("  " + "  ".join(row))
            row = []
    if row:
        lines.append("  " + "  ".join(row))
    total_y = int(round(pitch[shots - 1] * scale))
    total_x = int(round(item["yaw"][shots - 1] * scale))
    lines.append(f"合计：向下 {total_y} 计数、水平 {total_x} 计数"
                 f"（{shots} 发，约 {shots * 60000 // item['rpm']}ms）。")
    lines.append(
        "用法：以用户给出的起点为准（没给就用屏幕中心），用相对移动事件 r "
        "把上表的 dy/dx 逐发喂进去；不要把一个总数一次性丢出去。")
    return "\n".join(lines)


def summary(key: str | None, sens: float | None, shots: int = 30) -> dict:
    """给界面/测试用的摘要：枪名、每发间隔、总补偿。"""
    item = get(key)
    scale = counts_per_degree(sens)
    shots = max(1, min(int(shots), len(item["pitch"])))
    return {
        "key": key or "generic",
        "name": item["name"],
        "interval_ms": int(round(60000 / item["rpm"])),
        "down_counts": int(round(item["pitch"][shots - 1] * scale)),
        "side_counts": int(round(item["yaw"][shots - 1] * scale)),
        "shots": shots,
        "sens": float(sens) if sens and float(sens) > 0.01 else DEFAULT_SENS,
    }
