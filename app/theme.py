# -*- coding: utf-8 -*-
"""主题系统：9 套配色 + 全局 QSS 生成。

设计语言（2026 v2「素纸工作室」）
--------------------------------
1. 暖灰纸面 + 纯白卡片 + 墨色文字，窗口内几乎只有一种彩色：强调色；
2. 主要操作是「墨色药丸」按钮（深色主题下自动反相成浅色药丸），
   强调色只留给数据、焦点与当前状态，不铺满界面；
3. 标题用宋体（Noto Serif SC）做编辑感，正文用无衬线（Noto Sans SC）；
4. 大圆角卡片、细描边、无阴影；状态切换靠明度差而不是装饰。

切换主题 = 更新模块级全局量 + 重建界面，见 MainWindow.rebuild()。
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
    en: str            # 英文名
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
    # ---------------- 浅色（默认「晨白」= 暖石色纸面 + 墨 + 钴蓝） ----------------
    Theme(
        key="daylight", name="晨白", en="DAYLIGHT",
        bg="#F5F4EF", sidebar="#F5F4EF", card="#FFFFFF", card2="#FBFAF7", inset="#F1EFE9",
        text="#161616", text2="#5C5A55", text3="#6E6B65",
        accent="#2451D8", accent_d="#1C42B8", accent_soft="rgba(36,81,216,24)",
        danger="#C23A30", danger_soft="rgba(194,58,48,22)", warn="#8A5E0A",
        line="rgba(22,22,22,17)", line2="rgba(22,22,22,38)",
        hover="rgba(22,22,22,11)", track="rgba(22,22,22,26)",
        dash="rgba(22,22,22,52)", on_accent="#FFFFFF",
        is_light=True,
    ),
    Theme(
        key="sand", name="米砂", en="SAND",
        bg="#F2EDE4", sidebar="#F2EDE4", card="#FFFDF9", card2="#FAF6EF", inset="#EEE8DD",
        text="#201B15", text2="#5F574B", text3="#71685B",
        accent="#4F6B3C", accent_d="#40582F", accent_soft="rgba(79,107,60,24)",
        danger="#B6443A", danger_soft="rgba(182,68,58,22)", warn="#8A620F",
        line="rgba(40,32,20,18)", line2="rgba(40,32,20,40)",
        hover="rgba(40,32,20,11)", track="rgba(40,32,20,26)",
        dash="rgba(40,32,20,52)", on_accent="#FFFFFF",
        is_light=True,
    ),
    Theme(
        key="mint", name="薄荷", en="MINT",
        bg="#EEF2EC", sidebar="#EEF2EC", card="#FFFFFF", card2="#F5F8F3", inset="#E7EDE4",
        text="#17201A", text2="#4D5B51", text3="#5E6E62",
        accent="#1F7A55", accent_d="#176344", accent_soft="rgba(31,122,85,24)",
        danger="#B94A44", danger_soft="rgba(185,74,68,22)", warn="#8A620F",
        line="rgba(20,40,28,17)", line2="rgba(20,40,28,38)",
        hover="rgba(20,40,28,11)", track="rgba(20,40,28,26)",
        dash="rgba(20,40,28,52)", on_accent="#FFFFFF",
        is_light=True,
    ),
    Theme(
        key="blossom", name="樱雪", en="BLOSSOM",
        bg="#F6EFF0", sidebar="#F6EFF0", card="#FFFFFF", card2="#FBF6F7", inset="#F2E8EA",
        text="#231A1C", text2="#5E4E52", text3="#6F5D62",
        accent="#B24A6C", accent_d="#993B5A", accent_soft="rgba(178,74,108,24)",
        danger="#B93F45", danger_soft="rgba(185,63,69,22)", warn="#8A620F",
        line="rgba(55,30,38,17)", line2="rgba(55,30,38,38)",
        hover="rgba(55,30,38,11)", track="rgba(55,30,38,26)",
        dash="rgba(55,30,38,52)", on_accent="#FFFFFF",
        is_light=True,
    ),
    # ---------------- 深色 ----------------
    Theme(
        key="muyun", name="暮云", en="MUYUN",
        bg="#101010", sidebar="#101010", card="#181817", card2="#1F1F1D", inset="#232321",
        text="#F3F1EB", text2="#B4B0A8", text3="#918D86",
        accent="#E4B467", accent_d="#D0A058", accent_soft="rgba(228,180,103,30)",
        danger="#FF7B72", danger_soft="rgba(255,123,114,28)", warn="#E7BC6D",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,30)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,24)",
        dash="rgba(255,255,255,46)", on_accent="#1A1408",
    ),
    Theme(
        key="graphite", name="石墨", en="GRAPHITE",
        bg="#0F1011", sidebar="#0F1011", card="#17181A", card2="#1E2023", inset="#222428",
        text="#ECEEF0", text2="#AAB0B8", text3="#8F959D",
        accent="#86A8F5", accent_d="#7396E6", accent_soft="rgba(134,168,245,30)",
        danger="#FF7B72", danger_soft="rgba(255,123,114,28)", warn="#E8BE6A",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,30)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,24)",
        dash="rgba(255,255,255,46)", on_accent="#0D1424",
    ),
    Theme(
        key="jade", name="松石", en="JADE",
        bg="#0D1311", sidebar="#0D1311", card="#151D1A", card2="#1B2521", inset="#202B27",
        text="#E8F1EC", text2="#A6B5AE", text3="#8A9C94",
        accent="#5CC9A7", accent_d="#4BB593", accent_soft="rgba(92,201,167,28)",
        danger="#FF7B72", danger_soft="rgba(255,123,114,28)", warn="#E8C06A",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,30)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,24)",
        dash="rgba(255,255,255,44)", on_accent="#082019",
    ),
    Theme(
        key="sakura", name="樱雾", en="SAKURA",
        bg="#151114", sidebar="#151114", card="#1D171C", card2="#251E23", inset="#2A2228",
        text="#F4EDF2", text2="#B8A9B5", text3="#978A93",
        accent="#F094B6", accent_d="#DF81A3", accent_soft="rgba(240,148,182,28)",
        danger="#FF7B72", danger_soft="rgba(255,123,114,28)", warn="#EFC16E",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,30)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,24)",
        dash="rgba(255,255,255,44)", on_accent="#2A0C19",
    ),
    Theme(
        key="amber", name="落日", en="SUNSET",
        bg="#14110D", sidebar="#14110D", card="#1C1813", card2="#241E18", inset="#29221B",
        text="#F3EDE4", text2="#B7AC9D", text3="#968B7D",
        accent="#ECA45C", accent_d="#DA9149", accent_soft="rgba(236,164,92,28)",
        danger="#FF7B72", danger_soft="rgba(255,123,114,28)", warn="#E8C46A",
        line="rgba(255,255,255,14)", line2="rgba(255,255,255,30)",
        hover="rgba(255,255,255,10)", track="rgba(255,255,255,24)",
        dash="rgba(255,255,255,44)", on_accent="#2A1403",
    ),
]

FONT = '"Noto Sans SC"'
DISPLAY = '"Noto Serif SC"'
BRAND = '"Noto Serif SC"'
MONO = '"Consolas"'

# 圆角尺度：窗口 > 卡片 > 内嵌块 > 控件（大圆角 + 药丸按钮是这版的底色）
R_WINDOW = 20
R_CARD = 22
R_CTRL = 12
R_BLOCK = 16

# 间距尺度（页面/卡片内部统一按这组数取，避免 5/7/9 混用）
SP_XS = 4
SP_SM = 8
SP_MD = 12
SP_LG = 16
SP_XL = 24

CURRENT_KEY = "daylight"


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
    global FONT, DISPLAY, MONO, BRAND

    _load_bundled_fonts()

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
    for cand in ("Noto Serif SC", "Source Han Serif SC", "Songti SC", "SimSun"):
        if cand in fams:
            DISPLAY = f'"{cand}"'
            break
    else:
        DISPLAY = FONT
    BRAND = DISPLAY
    for cand in ("Cascadia Mono", "Consolas", "Courier New"):
        if cand in fams or not fams:
            MONO = f'"{cand}"'
            break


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


def _mix(a: str, b: str, t: float) -> str:
    """把 QColor a 向 b 混合 t（0..1），返回 #rrggbb。"""
    ca, cb = QColor(a), QColor(b)
    r = int(round(ca.red() + (cb.red() - ca.red()) * t))
    g = int(round(ca.green() + (cb.green() - ca.green()) * t))
    bl = int(round(ca.blue() + (cb.blue() - ca.blue()) * t))
    return "#%02X%02X%02X" % (r, g, bl)


# ---------------------------------------------------------------------------
# 模块级全局量：界面代码统一用 theme.ACCENT 这类写法，
# 切换主题时只需要重写这些名字，再重建界面即可。
# ---------------------------------------------------------------------------
BG = SIDEBAR = CARD = CARD2 = INSET = ""
TEXT = TEXT2 = TEXT3 = ""
ACCENT = ACCENT_D = ACCENT_SOFT = ACCENT_HALO = ""
DANGER = DANGER_SOFT = WARN = ""
LINE = LINE2 = HOVER = TRACK = DASH = ON_ACCENT = ""
IS_LIGHT = False

C_MOVE = C_CLICK = C_SCROLL = C_KEY = ""

# 用户在设置页调出来的强调色（十六进制）。None = 用主题自带配色。
# 只覆盖强调色一族，背景/文字/边框仍由主题决定，避免把可读性改坏。
CUSTOM_ACCENT: str = ""


def _accent_family(hex_color: str) -> tuple[str, str, str]:
    """由一个主色推出深色和柔色，保证按钮/焦点跟着一起变。"""
    c = QColor(hex_color)
    if not c.isValid():
        return ACCENT, ACCENT_D, ACCENT_SOFT
    dark = c.darker(118).name()
    return c.name(), dark, soft(c.name(), 26)


def _publish(t: Theme) -> None:
    """把某套主题写进全局量。"""
    global BG, SIDEBAR, CARD, CARD2, INSET, TEXT, TEXT2, TEXT3
    global ACCENT, ACCENT_D, ACCENT_SOFT, ACCENT_HALO, DANGER, DANGER_SOFT, WARN
    global LINE, LINE2, HOVER, TRACK, DASH, ON_ACCENT, IS_LIGHT
    global C_MOVE, C_CLICK, C_SCROLL, C_KEY, CURRENT_KEY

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
    C_SCROLL = "#8B6BD8" if t.is_light else "#B7A0F0"
    C_KEY = t.warn
    # 自定义强调色最后覆盖，切主题后用户调的颜色依然生效
    if CUSTOM_ACCENT:
        ACCENT, ACCENT_D, ACCENT_SOFT = _accent_family(CUSTOM_ACCENT)
        C_MOVE, C_CLICK = ACCENT, ACCENT_D
    ACCENT_HALO = soft(ACCENT, 150)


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

/* ---------- 窗口骨架：纸面 + 一条极细的边 ---------- */
QWidget#Root {
    background: @BG@;
    border: 1px solid @LINE2@;
    border-radius: @R_WINDOW@px;
}
QWidget#Sidebar {
    background: @SIDEBAR@;
    border: none;
    border-top-left-radius: @R_INNER@px;
    border-bottom-left-radius: @R_INNER@px;
}
QWidget#TopBar  { background: transparent; border: none; }
QWidget#PageHeader { background: transparent; border: none; }
QWidget#StatusBar {
    background: transparent;
    border-top: 1px solid @LINE@;
    border-bottom-left-radius: @R_INNER@px;
    border-bottom-right-radius: @R_INNER@px;
}

/* ---------- 页面标题：宋体大标题 + 一行说明 ---------- */
QLabel#H1       { font-family: @DISPLAY@; font-size: 30px; font-weight: 600; letter-spacing: 0.5px; }
QLabel#Sub      { color: @TEXT3@; font-size: 12px; }
QLabel#Brand    { font-family: @BRAND@; font-size: 19px; font-weight: 700; letter-spacing: 0.2px; }
QLabel#BrandSub { color: @TEXT3@; font-size: 11px; letter-spacing: 0.6px; }

/* ---------- 文字层级 ---------- */
QLabel#FieldLabel { color: @TEXT@; font-size: 13px; font-weight: 500; background: transparent; }
QLabel#RowTitle   { color: @TEXT@; font-size: 13px; font-weight: 500; background: transparent; }
QLabel#FieldHint  { color: @TEXT3@; font-size: 12px; background: transparent; }
QLabel#Muted      { color: @TEXT3@; font-size: 12px; background: transparent; }
QLabel#Value      { color: @TEXT@; font-size: 13px; background: transparent; }
QLabel#Caption    { color: @TEXT3@; font-size: 11px; font-weight: 600; letter-spacing: 0.4px; background: transparent; }
QLabel#BindChip   {
    color: @TEXT@;
    background: @INSET@;
    border: 1px solid transparent;
    border-radius: @R_CTRL@px;
    font-size: 12px;
    font-weight: 600;
}

/* ---------- 卡片：白纸、大圆角、没有彩色竖条 ---------- */
QFrame#Card {
    background: @CARD@;
    border: 1px solid @LINE@;
    border-radius: @R_CARD@px;
}
QLabel#CardTitle { font-size: 15px; font-weight: 600; letter-spacing: 0.2px; }
QLabel#CardSub   { color: @TEXT3@; font-size: 12px; }

/* ---------- 内嵌块（日志 / 代码 / 提示） ---------- */
QFrame#Block {
    background: @INSET@;
    border: none;
    border-radius: @R_BLOCK@px;
}
QLabel#BlockLabel {
    color: @TEXT2@;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.2px;
}

/* ---------- 按钮 ---------- */
/* Qt 的 QSS 不支持 cursor 属性，不要在样式里写 cursor。 */
QPushButton {
    font-family: @FONT@;
    background: @INSET@;
    color: @TEXT@;
    border: 1px solid transparent;
    border-radius: 16px;
    font-size: 13px;
    padding: 8px 14px;
}
QPushButton:hover { background: @GHOST_HOVER@; }
QPushButton:pressed { background: @TRACK@; }
QPushButton:disabled { color: @TEXT3@; background: @INSET@; }

/* 主要操作：墨色药丸（深色主题自动反相） */
QPushButton[variant="primary"] {
    background: @PRIMARY@;
    color: @ON_PRIMARY@;
    border: none;
    border-radius: 20px;
    font-size: 13px;
    font-weight: 600;
    padding: 10px 18px;
}
QPushButton[variant="primary"]:hover { background: @PRIMARY_H@; }
QPushButton[variant="primary"]:pressed { background: @PRIMARY_H@; }
QPushButton[variant="primary"]:disabled {
    background: @INSET@; color: @TEXT3@; border: 1px solid @LINE@;
}

/* 次级操作：纸色药丸，悬停微微加深 */
QPushButton[variant="ghost"] {
    background: @INSET@;
    color: @TEXT@;
    border: 1px solid transparent;
    border-radius: 16px;
    font-size: 13px;
    padding: 8px 14px;
}
QPushButton[variant="ghost"]:hover,
QPushButton[variant="ghost"][compact="true"]:hover { background: @GHOST_HOVER@; }
QPushButton[variant="ghost"]:pressed,
QPushButton[variant="ghost"][compact="true"]:pressed { background: @TRACK@; }
QPushButton[variant="ghost"]:disabled {
    background: @INSET@; color: @TEXT3@; border: 1px solid transparent;
}

/* 危险 / 停止：只描边，不用大色块 */
QPushButton[variant="danger"] {
    background: transparent;
    color: @DANGER@;
    border: 1px solid @LINE2@;
    border-radius: 20px;
    font-size: 13px;
    padding: 10px 16px;
}
QPushButton[variant="danger"]:hover {
    background: @DANGER_SOFT@;
    border: 1px solid @DANGER@;
    color: @DANGER@;
}
QPushButton[variant="danger"]:disabled { background: transparent; color: @TEXT3@; border: 1px solid @LINE@; }

/* 紧凑按钮：固定高度 26~36 的按钮不能沿用 10px 纵向内边距 */
QPushButton[compact="true"] {
    padding: 0 12px;
    font-size: 12px;
    border-radius: 14px;
}
QPushButton[compact="true"]:hover,
QPushButton[compact="true"]:pressed,
QPushButton[compact="true"]:disabled { padding: 0 12px; }

/* 文字链按钮：气泡操作栏等弱化动作 */
QPushButton#LinkBtn {
    background: transparent;
    border: none;
    border-radius: 8px;
    color: @TEXT3@;
    font-size: 11px;
    padding: 2px 7px;
}
QPushButton#LinkBtn:hover { background: @HOVER@; color: @TEXT@; }

QPushButton#WinBtn {
    background: transparent;
    border: none;
    border-radius: 10px;
    color: @TEXT2@;
    font-size: 13px;
    min-width: 32px; max-width: 32px;
    min-height: 28px; max-height: 28px;
    padding: 0;
}
QPushButton#WinBtn:hover { background: @HOVER@; color: @TEXT@; }
QPushButton#WinBtn[win="close"]:hover { background: @DANGER@; color: #FFFFFF; }

/* ---------- 输入 ---------- */
QLineEdit {
    background: @INSET@;
    border: 1px solid transparent;
    border-radius: @R_CTRL@px;
    color: @TEXT@;
    padding: 0 11px;
    selection-background-color: @ACCENT@;
    selection-color: @ON_ACCENT@;
}
QLineEdit:focus { border: 1px solid @ACCENT@; background: @CARD@; }

QComboBox {
    background: @INSET@;
    border: 1px solid transparent;
    border-radius: @R_CTRL@px;
    color: @TEXT@;
    padding: 5px 10px;
}
QComboBox:hover { background: @GHOST_HOVER@; }
QComboBox:focus { border: 1px solid @ACCENT@; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView {
    background: @CARD@;
    color: @TEXT@;
    border: 1px solid @LINE2@;
    selection-background-color: @INSET@;
    selection-color: @TEXT@;
    outline: none;
}

QCheckBox { spacing: 7px; color: @TEXT@; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid @LINE2@; border-radius: 5px; background: @CARD@; }
QCheckBox::indicator:checked { background: @TEXT@; border: 1px solid @TEXT@; }

QFrame#NumBox {
    background: @INSET@;
    border: 1px solid transparent;
    border-radius: 14px;
}
QLineEdit#Num {
    background: transparent;
    border: none;
    color: @TEXT@;
    font-size: 14px;
    font-weight: 600;
    padding: 0 4px;
}
QPushButton#Step {
    background: transparent;
    border: none;
    color: @TEXT2@;
    font-size: 15px;
    min-width: 30px; max-width: 30px;
    border-radius: 10px;
    padding: 0;
}
QPushButton#Step:hover { color: @TEXT@; background: @HOVER@; }
QPushButton#Step:pressed { background: @TRACK@; }
QLabel#NumUnit {
    color: @TEXT3@;
    font-size: 11px;
    background: transparent;
}

/* 分段控件：纸色轨道 + 墨色药丸，选中项一眼可见 */
QFrame#SegBox {
    background: @INSET@;
    border: 1px solid transparent;
    border-radius: 17px;
}
QPushButton#SegBtn {
    background: transparent;
    border: none;
    border-radius: 13px;
    color: @TEXT2@;
    font-size: 12px;
    padding: 6px 0;
}
QPushButton#SegBtn:hover { color: @TEXT@; }
QPushButton#SegBtn:checked {
    background: @SEG_ON@;
    color: @ON_SEG@;
    font-weight: 600;
}

QPushButton#Chip {
    background: @INSET@;
    border: 1px solid transparent;
    border-radius: 14px;
    color: @TEXT2@;
    font-size: 12px;
    padding: 5px 0;
}
QPushButton#Chip:hover { color: @TEXT@; background: @GHOST_HOVER@; }
QPushButton#Chip:checked {
    background: @TEXT@;
    color: @BG@;
    font-weight: 600;
}
QPushButton#Chip:disabled { color: @TEXT3@; }

QLineEdit#Search {
    background: @CARD@;
    border: 1px solid @LINE@;
    border-radius: 15px;
    color: @TEXT@;
    padding: 8px 14px;
    font-size: 12px;
    selection-background-color: @ACCENT@;
    selection-color: @ON_ACCENT@;
}
QLineEdit#Search:focus { background: @CARD@; border: 1px solid @TEXT3@; }

/* ---------- 滑块 ---------- */
QSlider::groove:horizontal {
    height: 4px;
    background: @TRACK@;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: @TEXT@; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 14px; height: 14px;
    margin: -5px 0;
    border-radius: 7px;
    background: @TEXT@;
}
QSlider::handle:horizontal:hover { background: @ACCENT@; }
QSlider::sub-page:horizontal:disabled { background: @TRACK@; }
QSlider::handle:horizontal:disabled { background: @TEXT3@; }

/* ---------- 滚动条 ---------- */
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px 1px 2px 1px;
}
QScrollBar::handle:vertical {
    background: @LINE2@;
    border-radius: 4px;
    min-height: 32px;
}
QScrollBar::handle:vertical:hover { background: @TEXT3@; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 1px 2px 1px 2px;
}
QScrollBar::handle:horizontal {
    background: @LINE2@;
    border-radius: 4px;
    min-width: 32px;
}
QScrollBar::handle:horizontal:hover { background: @TEXT3@; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }

/* ---------- 日志 / 菜单 / 提示 ---------- */
QTextEdit#Log {
    background: transparent;
    border: none;
    color: @TEXT2@;
}

QMenu {
    background: @CARD@;
    color: @TEXT@;
    border: 1px solid @LINE2@;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item { padding: 6px 18px; border-radius: 7px; }
QMenu::item:selected { background: @INSET@; }
QMenu::separator { height: 1px; background: @LINE@; margin: 5px 8px; }

QToolTip {
    background: @TEXT@;
    color: @BG@;
    border: none;
    border-radius: 8px;
    padding: 6px 10px;
}
"""


def qss() -> str:
    from . import i18n

    en = i18n.is_en()
    primary = TEXT
    on_primary = BG
    ghost_hover = _mix(INSET, TEXT, 0.07)
    seg_on = CARD if IS_LIGHT else _mix(INSET, TEXT, 0.14)
    on_seg = TEXT if IS_LIGHT else "#F3F1EB"
    table = {
        "BG": BG, "SIDEBAR": SIDEBAR, "CARD": CARD, "CARD2": CARD2, "INSET": INSET,
        "TEXT": TEXT, "TEXT2": TEXT2, "TEXT3": TEXT3,
        "ACCENT": ACCENT, "ACCENT_D": ACCENT_D, "ACCENT_SOFT": ACCENT_SOFT,
        "ACCENT_HALO": ACCENT_HALO,
        "DANGER": DANGER, "DANGER_SOFT": DANGER_SOFT, "WARN": WARN,
        "LINE": LINE, "LINE2": LINE2, "HOVER": HOVER, "TRACK": TRACK,
        "ON_ACCENT": ON_ACCENT,
        "FONT": FONT, "DISPLAY": DISPLAY, "BRAND": BRAND, "MONO": MONO,
        "R_WINDOW": str(R_WINDOW), "R_CARD": str(R_CARD),
        "R_CTRL": str(R_CTRL), "R_BLOCK": str(R_BLOCK),
        "R_INNER": str(max(0, R_WINDOW - 1)),
        "PRIMARY": primary, "ON_PRIMARY": on_primary,
        "PRIMARY_H": _mix(TEXT, BG, 0.16),
        "GHOST_HOVER": ghost_hover,
        "SEG_ON": seg_on, "ON_SEG": on_seg,
    }
    s = _QSS
    for k, v in table.items():
        s = s.replace(f"@{k}@", v)
    if en:
        # 英文译文比中文长 1.5~2 倍：按钮与输入框收一档字号，防止溢出。
        s += (
            "\nQPushButton { font-size: 12px; }"
            "\nQPushButton[variant=\"primary\"] { padding: 10px 14px; }"
            "\nQLabel#FieldLabel, QLabel#RowTitle, QLabel#Value { font-size: 12px; }"
        )
    return s
