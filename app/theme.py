# -*- coding: utf-8 -*-
"""主题系统：9 套配色 + 全局 QSS 生成。

设计原则
--------
1. 中性底层 + 单一强调色。背景接近无彩，让强调色和 emoji 成为唯一的彩色；
2. 三层明度：窗口底 → 卡片 → 内嵌块，靠明度差分层，不靠描边；
3. 所有“白色蒙版”（hover / 轨道 / 虚线）都必须走 token，
   否则浅色主题下会满屏隐形；
4. 切换主题 = 更新模块级全局量 + 重建界面，见 MainWindow.rebuild()。

Qt 的 QSS 不支持小数 alpha，统一写成 0-255 整数。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QColor


@dataclass(frozen=True)
class Theme:
    key: str
    name: str          # 中文名
    en: str            # 英文小字
    bg: str
    sidebar: str
    card: str
    card2: str
    inset: str
    text: str
    text2: str
    text3: str
    accent: str
    accent_d: str
    accent_soft: str   # rgba
    danger: str
    danger_soft: str   # rgba
    warn: str
    line: str          # rgba
    line2: str         # rgba
    hover: str         # rgba 悬停蒙版
    track: str         # rgba 开关/滑块底槽
    dash: str          # rgba 虚线框
    on_accent: str     # 强调色块上的文字色
    is_light: bool = False


THEMES: list[Theme] = [
    # ---------------- 深色 ----------------
    Theme(
        key="muyun", name="暮云", en="MUYUN",
        bg="#17171A", sidebar="#131316", card="#1E1E22", card2="#26262B", inset="#232327",
        text="#ECECF1", text2="#A7A7B2", text3="#86868F",
        accent="#8B7CF6", accent_d="#7A6BE2", accent_soft="rgba(139,124,246,40)",
        danger="#FF6B7A", danger_soft="rgba(255,107,122,30)", warn="#E8B96A",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,24)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,22)",
        dash="rgba(255,255,255,32)", on_accent="#FFFFFF",
    ),
    Theme(
        key="graphite", name="石墨", en="GRAPHITE",
        bg="#141517", sidebar="#101113", card="#1B1C20", card2="#232429", inset="#202127",
        text="#E9EAEF", text2="#A0A2AE", text3="#82848F",
        accent="#6B9BFF", accent_d="#5A88EE", accent_soft="rgba(107,155,255,40)",
        danger="#FF6E7A", danger_soft="rgba(255,110,122,30)", warn="#F0C05A",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,24)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,22)",
        dash="rgba(255,255,255,32)", on_accent="#FFFFFF",
    ),
    Theme(
        key="jade", name="松石", en="JADE",
        bg="#131715", sidebar="#0F1311", card="#1A201D", card2="#222925", inset="#1F2623",
        text="#E7F0EB", text2="#A0B0A8", text3="#82908A",
        accent="#4FD1A5", accent_d="#3FBD92", accent_soft="rgba(79,209,165,38)",
        danger="#FF7B7B", danger_soft="rgba(255,123,123,28)", warn="#E8C06A",
        line="rgba(255,255,255,13)", line2="rgba(255,255,255,22)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,20)",
        dash="rgba(255,255,255,30)", on_accent="#062018",
    ),
    Theme(
        key="sakura", name="樱雾", en="SAKURA",
        bg="#18151A", sidebar="#141116", card="#201C22", card2="#28232B", inset="#251F28",
        text="#F3EAF0", text2="#B7A8B5", text3="#94879B",
        accent="#F08CB0", accent_d="#DE7AA0", accent_soft="rgba(240,140,176,38)",
        danger="#FF5F6D", danger_soft="rgba(255,95,109,28)", warn="#EFC16E",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,24)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,22)",
        dash="rgba(255,255,255,32)", on_accent="#2B0B19",
    ),
    Theme(
        key="amber", name="落日", en="SUNSET",
        bg="#171512", sidebar="#13110F", card="#1F1C18", card2="#272320", inset="#24201B",
        text="#F3EEE8", text2="#B8AC9E", text3="#94897B",
        accent="#F0A45C", accent_d="#DE9150", accent_soft="rgba(240,164,92,38)",
        danger="#FF6B5B", danger_soft="rgba(255,107,91,28)", warn="#E8C46A",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,24)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,22)",
        dash="rgba(255,255,255,32)", on_accent="#2A1403",
    ),
    # ---------------- 浅色 ----------------
    Theme(
        key="daylight", name="晨白", en="DAYLIGHT",
        bg="#F5F5F7", sidebar="#EFEFF2", card="#FFFFFF", card2="#FAFAFC", inset="#F0F0F4",
        text="#1C1C21", text2="#5F5F6B", text3="#74747F",
        accent="#6C63F0", accent_d="#5B52DE", accent_soft="rgba(108,99,240,26)",
        danger="#D94651", danger_soft="rgba(217,70,81,22)", warn="#BF8420",
        line="rgba(0,0,0,16)", line2="rgba(0,0,0,26)",
        hover="rgba(0,0,0,7)", track="rgba(0,0,0,18)",
        dash="rgba(0,0,0,36)", on_accent="#FFFFFF",
        is_light=True,
    ),
    Theme(
        key="sand", name="米砂", en="SAND",
        bg="#F7F4EF", sidebar="#F1EDE6", card="#FFFDFA", card2="#FAF6F0", inset="#F1ECE4",
        text="#221E1A", text2="#665E55", text3="#786F63",
        accent="#C97A45", accent_d="#B56A39", accent_soft="rgba(201,122,69,24)",
        danger="#C4453F", danger_soft="rgba(196,69,63,20)", warn="#A97A1E",
        line="rgba(60,45,30,18)", line2="rgba(60,45,30,30)",
        hover="rgba(60,45,30,8)", track="rgba(60,45,30,20)",
        dash="rgba(60,45,30,40)", on_accent="#FFFFFF",
        is_light=True,
    ),
    Theme(
        key="mint", name="薄荷", en="MINT",
        bg="#EFF4F1", sidebar="#E8EFEB", card="#FFFFFF", card2="#F5FAF7", inset="#EAF1EC",
        text="#17211B", text2="#4E6055", text3="#63786C",
        accent="#17A67C", accent_d="#0F9169", accent_soft="rgba(23,166,124,24)",
        danger="#C7494F", danger_soft="rgba(199,73,79,20)", warn="#A87C22",
        line="rgba(20,60,40,18)", line2="rgba(20,60,40,30)",
        hover="rgba(20,60,40,8)", track="rgba(20,60,40,20)",
        dash="rgba(20,60,40,38)", on_accent="#FFFFFF",
        is_light=True,
    ),
    Theme(
        key="blossom", name="樱雪", en="BLOSSOM",
        bg="#FBF3F6", sidebar="#F4E9EE", card="#FFFFFF", card2="#FDF6F8", inset="#F7ECF0",
        text="#281A20", text2="#6A5560", text3="#7B6871",
        accent="#D9598A", accent_d="#C64A7B", accent_soft="rgba(217,89,138,24)",
        danger="#C23B4A", danger_soft="rgba(194,59,74,20)", warn="#A87C22",
        line="rgba(80,40,55,18)", line2="rgba(80,40,55,30)",
        hover="rgba(80,40,55,8)", track="rgba(80,40,55,20)",
        dash="rgba(80,40,55,38)", on_accent="#FFFFFF",
        is_light=True,
    ),
]

FONT = '"Noto Sans SC"'
DISPLAY = '"Noto Sans SC"'   # 标题 / 大数字用的字体，可被自带字体替换
MONO = '"Consolas"'

R_WINDOW = 16
R_CARD = 18
R_CTRL = 12
R_BLOCK = 12

CURRENT_KEY = THEMES[0].key


def _load_bundled_fonts() -> list[str]:
    """注册 app/assets/fonts 下的字体，返回新增的族名。"""
    try:
        from PySide6.QtGui import QFontDatabase

        folder = Path(__file__).parent / "assets" / "fonts"
        if not folder.is_dir():
            return []
        families: list[str] = []
        for path in sorted(folder.glob("*.ttf")) + sorted(folder.glob("*.otf")):
            fid = QFontDatabase.addApplicationFont(str(path))
            if fid != -1:
                families.extend(QFontDatabase.applicationFontFamilies(fid))
        return families
    except Exception:
        return []


def resolve_fonts() -> None:
    """按可用性挑选字体（必须在 QApplication 创建之后调用）。"""
    global FONT, DISPLAY, MONO

    bundled = _load_bundled_fonts()

    try:
        from PySide6.QtGui import QFontDatabase

        fams = set(QFontDatabase.families())
    except Exception:
        fams = set()

    for cand in ("Noto Sans SC", "MiSans", "HarmonyOS Sans SC",
                 "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI"):
        if cand in fams or not fams:
            FONT = f'"{cand}"'
            break
    for cand in ("Cascadia Mono", "Consolas", "Courier New"):
        if cand in fams or not fams:
            MONO = f'"{cand}"'
            break

    # 有自带字体就优先用它做标题，营造圆润感；正文保持中性无衬线保证易读
    if bundled:
        DISPLAY = f'"{bundled[0]}"'
    else:
        DISPLAY = FONT


_RGBA = re.compile(r"rgba\((\d+),\s*(\d+),\s*(\d+),\s*(\d+)\)")


def qc(color: str) -> QColor:
    """把 '#RRGGBB' 或 'rgba(r,g,b,a)' 解析成 QColor。"""
    m = _RGBA.match(color.strip())
    if m:
        r, g, b, a = (int(x) for x in m.groups())
        return QColor(r, g, b, a)
    return QColor(color)


def with_alpha(color: str, alpha: int) -> QColor:
    """取一个已定义颜色的 RGB，换一个 alpha。"""
    c = qc(color)
    c.setAlpha(alpha)
    return c


def soft(color: str, alpha: int) -> str:
    """生成同色系的半透明底色字符串，用于标签/徽章的背景。"""
    c = qc(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


# ---------------------------------------------------------------------------
# 模块级全局量：界面代码统一用 theme.ACCENT 这类写法，
# 切换主题时只需要重写这些名字，再重建界面即可。
# ---------------------------------------------------------------------------
BG = SIDEBAR = CARD = CARD2 = INSET = ""
TEXT = TEXT2 = TEXT3 = ""
ACCENT = ACCENT_D = ACCENT_SOFT = ""
DANGER = DANGER_SOFT = WARN = ""
LINE = LINE2 = HOVER = TRACK = DASH = ON_ACCENT = ""
IS_LIGHT = False

C_MOVE = C_CLICK = C_SCROLL = C_KEY = ""

# 用户在设置页调出来的强调色（十六进制）。None = 用主题自带配色。
# 只覆盖强调色一族，背景/文字/边框仍由主题决定，避免把可读性改坏。
CUSTOM_ACCENT: str = ""


def _accent_family(hex_color: str) -> tuple[str, str, str]:
    """由一个主色推出深色和柔色，保证按钮/光晕跟着一起变。"""
    c = QColor(hex_color)
    if not c.isValid():
        return ACCENT, ACCENT_D, ACCENT_SOFT
    dark = c.darker(120).name()
    return c.name(), dark, soft(c.name(), 40)


def _publish(t: Theme) -> None:
    """把某套主题写进全局量。"""
    global BG, SIDEBAR, CARD, CARD2, INSET, TEXT, TEXT2, TEXT3
    global ACCENT, ACCENT_D, ACCENT_SOFT, DANGER, DANGER_SOFT, WARN
    global LINE, LINE2, HOVER, TRACK, DASH, ON_ACCENT, IS_LIGHT
    global C_MOVE, C_CLICK, C_SCROLL, C_KEY, CURRENT_KEY, CUSTOM_ACCENT

    BG, SIDEBAR, CARD, CARD2, INSET = t.bg, t.sidebar, t.card, t.card2, t.inset
    TEXT, TEXT2, TEXT3 = t.text, t.text2, t.text3
    ACCENT, ACCENT_D, ACCENT_SOFT = t.accent, t.accent_d, t.accent_soft
    DANGER, DANGER_SOFT, WARN = t.danger, t.danger_soft, t.warn
    LINE, LINE2 = t.line, t.line2
    HOVER, TRACK, DASH = t.hover, t.track, t.dash
    ON_ACCENT = t.on_accent
    IS_LIGHT = t.is_light
    CURRENT_KEY = t.key
    # 事件类型色：贴着强调色取邻近色相，避免出现第四种“主色”
    C_MOVE = t.accent
    C_CLICK = t.accent_d
    C_SCROLL = "#A07CF0" if not t.is_light else "#8C5FD0"
    C_KEY = t.warn
    # 自定义强调色最后覆盖，切主题后用户调的颜色依然生效
    if CUSTOM_ACCENT:
        ACCENT, ACCENT_D, ACCENT_SOFT = _accent_family(CUSTOM_ACCENT)
        C_MOVE, C_CLICK = ACCENT, ACCENT_D


_publish(THEMES[0])


def set_custom_accent(hex_color: str) -> None:
    """设置/清除自定义强调色并即时发布到全局量。传入空串恢复主题色。"""
    global CUSTOM_ACCENT
    CUSTOM_ACCENT = str(hex_color or "").strip()
    _publish(current())


def custom_accent() -> str:
    return CUSTOM_ACCENT


def theme_by_key(key: str) -> Theme:
    for t in THEMES:
        if t.key == key:
            return t
    return THEMES[0]


def set_theme(key: str) -> Theme:
    t = theme_by_key(key)
    _publish(t)
    return t


def current() -> Theme:
    return theme_by_key(CURRENT_KEY)


_QSS = """
QWidget {
    color: @TEXT@;
    font-family: @FONT@;
    font-size: 13px;
}

/* ---------- 窗口骨架 ---------- */
QWidget#Root {
    background: @BG@;
    border: 1px solid @LINE2@;
    border-radius: @R_WINDOW@px;
}
QWidget#Sidebar {
    background: transparent;
    border: none;
}
QWidget#TopBar  { border-bottom: 1px solid @LINE@; }
QWidget#StatusBar {
    background: transparent;
    border-top: 1px solid @LINE@;
    border-bottom-left-radius: @R_WINDOW@px;
    border-bottom-right-radius: @R_WINDOW@px;
}

QLabel#H1       { font-family: @DISPLAY@; font-size: 22px; letter-spacing: 0.4px; }
QLabel#Sub      { color: @TEXT3@; font-size: 12px; }
QLabel#Brand    { font-family: @DISPLAY@; font-size: 15px; }
QLabel#BrandSub { color: @TEXT3@; font-size: 10px; letter-spacing: 1.2px; }

/* ---------- 卡片 ---------- */
QFrame#Card {
    background: @CARD@;
    border: 1px solid @LINE@;
    border-radius: @R_CARD@px;
}
QLabel#CardTitle { font-size: 14px; font-weight: 600; letter-spacing: 0.2px; }
QLabel#CardSub   { color: @TEXT3@; font-size: 12px; }

/* ---------- 内嵌块（日志 / 代码 / 提示） ---------- */
QFrame#Block {
    background: @INSET@;
    border: none;
    border-radius: @R_BLOCK@px;
}
QLabel#BlockLabel {
    color: @TEXT3@;
    font-size: 11px;
    letter-spacing: 0.7px;
}

/* ---------- 按钮 ---------- */
/* 注意：QSS 不支持 cursor 属性，写 "cursor: pointer" 只会刷一堆
   Unknown property cursor 警告，还查不到真正的问题。 */
QPushButton {
    font-family: @FONT@;
}
QPushButton[variant="primary"] {
    background: @ACCENT@;
    color: @ON_ACCENT@;
    border: none;
    border-radius: @R_CTRL@px;
    font-size: 13px;
    font-weight: 600;
    padding: 10px 16px;
}
QPushButton[variant="primary"]:pressed { background: @ACCENT_D@; }
QPushButton[variant="primary"]:disabled {
    background: @INSET@; color: @TEXT3@; border: 1px solid @LINE@;
}

QPushButton[variant="ghost"] {
    background: @INSET@;
    color: @TEXT@;
    border: none;
    border-radius: @R_CTRL@px;
    font-size: 13px;
    padding: 10px 16px;
}
QPushButton[variant="ghost"]:hover { background: @HOVER@; }
QPushButton[variant="ghost"]:disabled { background: @INSET@; color: @TEXT3@; }

QPushButton[variant="danger"] {
    background: @DANGER_SOFT@;
    color: @DANGER@;
    border: none;
    border-radius: @R_CTRL@px;
    font-size: 13px;
    padding: 10px 16px;
}
QPushButton[variant="danger"]:hover { background: @HOVER@; }
QPushButton[variant="danger"]:disabled { background: @INSET@; color: @TEXT3@; }

/* 紧凑按钮：固定高度 26~34 的按钮不能沿用 10px 纵向内边距，否则文字被裁掉一半 */
QPushButton[compact="true"] {
    padding: 0 10px;
    font-size: 12px;
}
QPushButton[compact="true"]:hover,
QPushButton[compact="true"]:pressed,
QPushButton[compact="true"]:disabled { padding: 0 10px; }

/* 幽灵按钮原来 hover 只换 10/255 的蒙版，肉眼几乎没反馈。
   现在给一圈半透明光晕，按下时直接反色，点下去立刻看得见。 */
QPushButton[variant="ghost"]:hover,
QPushButton[variant="ghost"][compact="true"]:hover {
    background: @ACCENT_SOFT@;
    border: 1px solid @ACCENT_HALO@;
    color: @TEXT@;
}
QPushButton[variant="ghost"]:pressed,
QPushButton[variant="ghost"][compact="true"]:pressed {
    background: @ACCENT@;
    color: @ON_ACCENT@;
    border: 1px solid @ACCENT@;
}

QPushButton#WinBtn {
    background: transparent;
    border: none;
    border-radius: 8px;
    color: @TEXT2@;
    font-size: 13px;
    min-width: 30px; max-width: 30px;
    min-height: 28px; max-height: 28px;
}
QPushButton#WinBtn:hover { background: @HOVER@; color: @TEXT@; }
QPushButton#WinBtn[win="close"]:hover { background: @DANGER@; color: #FFFFFF; }

/* ---------- 输入 ---------- */
QFrame#NumBox {
    background: @INSET@;
    border: none;
    border-radius: @R_CTRL@px;
}
QLineEdit#Num {
    background: transparent;
    border: none;
    color: @TEXT@;
    font-size: 14px;
    padding: 0 4px;
}
QPushButton#Step {
    background: transparent;
    border: none;
    color: @TEXT2@;
    font-size: 15px;
    min-width: 32px; max-width: 32px;
    border-radius: 8px;
}
QPushButton#Step:hover { color: @ACCENT@; background: @HOVER@; }

QFrame#SegBox {
    background: @INSET@;
    border: none;
    border-radius: @R_CTRL@px;
}
QPushButton#SegBtn {
    background: transparent;
    border: none;
    border-radius: 9px;
    color: @TEXT2@;
    font-size: 13px;
    padding: 7px 0;
}
QPushButton#SegBtn:hover { color: @TEXT2@; }
QPushButton#SegBtn:checked {
    background: @ACCENT_SOFT@;
    color: @ACCENT@;
    font-weight: 600;
}

QPushButton#Chip {
    background: transparent;
    border: none;
    border-radius: 9px;
    color: @TEXT2@;
    font-size: 12px;
    padding: 5px 0;
}
QPushButton#Chip:hover { color: @TEXT2@; background: @HOVER@; }
QPushButton#Chip:checked {
    background: @ACCENT_SOFT@;
    color: @ACCENT@;
    font-weight: 600;
}
QPushButton#Chip:disabled { color: @TEXT3@; }

QLineEdit#Search {
    background: @INSET@;
    border: none;
    border-radius: 11px;
    color: @TEXT@;
    padding: 8px 12px;
    font-size: 12.5px;
    selection-background-color: @ACCENT@;
    selection-color: #FFFFFF;
}
QLineEdit#Search:focus { background: @CARD2@; }

/* ---------- 滑块 ---------- */
QSlider::groove:horizontal {
    height: 5px;
    background: @TRACK@;
    border-radius: 3px;
}
QSlider::sub-page:horizontal { background: @ACCENT@; border-radius: 3px; }
QSlider::handle:horizontal {
    width: 14px; height: 14px;
    margin: -5px 0;
    border-radius: 7px;
    background: #FFFFFF;
}
QSlider::handle:horizontal:hover { background: @ACCENT@; }

/* ---------- 滚动条 ---------- */
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px 2px 2px 0;
}
QScrollBar::handle:vertical {
    background: @TRACK@;
    border-radius: 5px;
    min-height: 32px;
}
QScrollBar::handle:vertical:hover { background: @TEXT3@; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }

/* ---------- 日志 ---------- */
QTextEdit#Log {
    background: transparent;
    border: none;
    color: @TEXT2@;
}

QToolTip {
    background: @CARD2@;
    color: @TEXT@;
    border: 1px solid @LINE2@;
    border-radius: 8px;
    padding: 6px 9px;
}
"""


def qss() -> str:
    # 英文模式下译文比中文长 1.5~2 倍，中文字号/字距会让按钮文字溢出、
    # 末字符被裁。换成窄一些的西文字体并整体收 1px，保证放得下。
    from . import i18n
    en = i18n.is_en()
    font = '"Segoe UI"' if en else FONT
    display = '"Segoe UI"' if en else DISPLAY
    table = {
        "BG": BG, "SIDEBAR": SIDEBAR, "CARD": CARD, "CARD2": CARD2, "INSET": INSET,
        "TEXT": TEXT, "TEXT2": TEXT2, "TEXT3": TEXT3,
        "ACCENT": ACCENT, "ACCENT_D": ACCENT_D, "ACCENT_SOFT": ACCENT_SOFT,
        "ACCENT_HALO": soft(ACCENT, 150),
        "DANGER": DANGER, "DANGER_SOFT": DANGER_SOFT, "WARN": WARN,
        "LINE": LINE, "LINE2": LINE2, "HOVER": HOVER, "TRACK": TRACK,
        "ON_ACCENT": ON_ACCENT,
        "FONT": font, "DISPLAY": display, "MONO": MONO,
        "R_WINDOW": str(R_WINDOW), "R_CARD": str(R_CARD),
        "R_CTRL": str(R_CTRL), "R_BLOCK": str(R_BLOCK),
    }
    s = _QSS
    for k, v in table.items():
        s = s.replace(f"@{k}@", v)
    if en:
        # 英文整体收一档；标题/品牌字距归零（中文的 letter-spacing
        # 在英文长串上会把字数推宽导致裁切）。
        s = s.replace("font-size: 13px;", "font-size: 12px;", 1)
        s = s.replace("letter-spacing: 0.4px;", "letter-spacing: 0;")
        s = s.replace("letter-spacing: 1.2px;", "letter-spacing: 0;")
        s = s.replace("letter-spacing: 0.2px;", "letter-spacing: 0;")
        # 英文译文偏长，长标签省略号收尾，不再撑破按钮边界
        s += (
            "\nQLabel{text-overflow:ellipsis;}"
            "\nQPushButton, QToolButton{text-overflow:ellipsis;}"
        )
    return s
