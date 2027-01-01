# -*- coding: utf-8 -*-
"""主题系统：九套「精密操作台」配色与全局 QSS。

视觉语言：石墨/金属机身底色、暖白文字、细边框面板、3px 小圆角；
青柠绿只表示可启动/运行状态，珊瑚红只表示停止或错误；
标题用等线，正文用微软雅黑 UI，数字与键位用 Bahnschrift / Consolas。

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
    # ---------------- 深色机身：石墨底、暖白字、青柠可启动、珊瑚停止 ----------------
    Theme(
        key="muyun", name="石墨", en="GRAPHITE",
        bg="#1B1D1F", sidebar="#17191B", card="#24272A", card2="#2B2E32", inset="#141618",
        text="#EDEAE2", text2="#B5B1A8", text3="#9E9B92",
        accent="#B8E356", accent_d="#98C83A", accent_soft="rgba(184,227,86,28)",
        danger="#E86850", danger_soft="rgba(232,104,80,30)", warn="#E8B84B",
        line="rgba(237,234,226,22)", line2="rgba(237,234,226,44)",
        hover="rgba(237,234,226,14)", track="rgba(237,234,226,32)",
        dash="rgba(237,234,226,58)", on_accent="#17210A",
    ),
    Theme(
        key="graphite", name="深海", en="NAVY",
        bg="#131C26", sidebar="#101821", card="#1C2835", card2="#233242", inset="#0F1720",
        text="#ECEEE9", text2="#B0BCC4", text3="#98AAB5",
        accent="#5FB8D9", accent_d="#4399BA", accent_soft="rgba(95,184,217,28)",
        danger="#E86850", danger_soft="rgba(232,104,80,30)", warn="#E8B84B",
        line="rgba(236,238,233,22)", line2="rgba(236,238,233,44)",
        hover="rgba(236,238,233,14)", track="rgba(236,238,233,32)",
        dash="rgba(236,238,233,58)", on_accent="#0A1C26",
    ),
    Theme(
        key="jade", name="磷光", en="PHOSPHOR",
        bg="#101B16", sidebar="#0C1611", card="#172820", card2="#1D3228", inset="#0D1B14",
        text="#E8F0E8", text2="#ACC2B3", text3="#95B4A2",
        accent="#5AD69A", accent_d="#3EB67E", accent_soft="rgba(90,214,154,28)",
        danger="#E86850", danger_soft="rgba(232,104,80,30)", warn="#E8B84B",
        line="rgba(232,240,232,22)", line2="rgba(232,240,232,44)",
        hover="rgba(232,240,232,14)", track="rgba(232,240,232,32)",
        dash="rgba(232,240,232,58)", on_accent="#0A2316",
    ),
    Theme(
        key="sakura", name="赤陶", en="TERRACOTTA",
        bg="#221917", sidebar="#1C1412", card="#2E2220", card2="#382A27", inset="#1B1311",
        text="#F2EAE5", text2="#C4B2AA", text3="#B09C93",
        accent="#E58A63", accent_d="#C96D47", accent_soft="rgba(229,138,99,28)",
        danger="#FF7A62", danger_soft="rgba(255,122,98,30)", warn="#E8B84B",
        line="rgba(242,234,229,22)", line2="rgba(242,234,229,44)",
        hover="rgba(242,234,229,14)", track="rgba(242,234,229,32)",
        dash="rgba(242,234,229,58)", on_accent="#26130A",
    ),
    Theme(
        key="amber", name="琥珀", en="AMBER",
        bg="#1D1A14", sidebar="#17140F", card="#29241C", card2="#332C22", inset="#17140F",
        text="#F3EDE0", text2="#C2B8A4", text3="#ABA089",
        accent="#F0B24A", accent_d="#CC912B", accent_soft="rgba(240,178,74,28)",
        danger="#E86850", danger_soft="rgba(232,104,80,30)", warn="#F0B24A",
        line="rgba(243,237,224,22)", line2="rgba(243,237,224,44)",
        hover="rgba(243,237,224,14)", track="rgba(243,237,224,32)",
        dash="rgba(243,237,224,58)", on_accent="#261A05",
    ),
    # ---------------- 浅色机身：铝灰 / 蓝图 / 军绿 / 岩灰 ----------------
    Theme(
        key="daylight", name="铝灰", en="ALLOY",
        bg="#E5E5E1", sidebar="#DBDBD5", card="#F4F4F0", card2="#ECECE7", inset="#D9D9D2",
        text="#1D1F21", text2="#4B4E51", text3="#5F6266",
        accent="#3F6E1A", accent_d="#2F5312", accent_soft="rgba(63,110,26,24)",
        danger="#C8442E", danger_soft="rgba(200,68,46,24)", warn="#8A6112",
        line="rgba(29,31,33,24)", line2="rgba(29,31,33,48)",
        hover="rgba(29,31,33,12)", track="rgba(29,31,33,34)",
        dash="rgba(29,31,33,58)", on_accent="#FFFFFF", is_light=True,
    ),
    Theme(
        key="sand", name="蓝图", en="BLUEPRINT",
        bg="#E4E9ED", sidebar="#D9E0E6", card="#F6F8FA", card2="#EBF0F4", inset="#D4DEE5",
        text="#17242E", text2="#455863", text3="#586B76",
        accent="#0E6B8A", accent_d="#0A536B", accent_soft="rgba(14,107,138,24)",
        danger="#C8442E", danger_soft="rgba(200,68,46,24)", warn="#8A6112",
        line="rgba(23,36,46,24)", line2="rgba(23,36,46,48)",
        hover="rgba(23,36,46,12)", track="rgba(23,36,46,34)",
        dash="rgba(23,36,46,58)", on_accent="#FFFFFF", is_light=True,
    ),
    Theme(
        key="mint", name="军绿", en="FIELD",
        bg="#E7E8E2", sidebar="#DDDFD6", card="#F6F6F2", card2="#ECEEE8", inset="#D7DAD0",
        text="#21261C", text2="#50574A", text3="#62695B",
        accent="#4B6E22", accent_d="#385317", accent_soft="rgba(75,110,34,24)",
        danger="#C8442E", danger_soft="rgba(200,68,46,24)", warn="#8A6112",
        line="rgba(33,38,28,24)", line2="rgba(33,38,28,48)",
        hover="rgba(33,38,28,12)", track="rgba(33,38,28,34)",
        dash="rgba(33,38,28,58)", on_accent="#FFFFFF", is_light=True,
    ),
    Theme(
        key="blossom", name="岩灰", en="SLATE",
        bg="#E6E6E8", sidebar="#DCDCDE", card="#F6F6F7", card2="#ECECEE", inset="#D6D6D9",
        text="#222226", text2="#525258", text3="#626269",
        accent="#96502F", accent_d="#7A3E22", accent_soft="rgba(150,80,47,24)",
        danger="#C8442E", danger_soft="rgba(200,68,46,24)", warn="#8A6112",
        line="rgba(34,34,38,24)", line2="rgba(34,34,38,48)",
        hover="rgba(34,34,38,12)", track="rgba(34,34,38,34)",
        dash="rgba(34,34,38,58)", on_accent="#FFFFFF", is_light=True,
    ),
]

FONT = '"Microsoft YaHei UI"'
DISPLAY = '"Microsoft YaHei UI"'
BRAND = '"Microsoft YaHei UI"'
NUM = '"Bahnschrift", "Consolas"'
MONO = '"Consolas"'

# 圆角尺度：窗口 > 卡片 > 控件 > 内嵌块；精密操作台用硬朗小圆角。
R_WINDOW = 12
R_CARD = 10
R_CTRL = 8
R_BLOCK = 8

# 间距尺度（页面/卡片内部统一按这组数取，避免 5/7/9 混用）
SP_XS = 4
SP_SM = 8
SP_MD = 12
SP_LG = 16
SP_XL = 24

CURRENT_KEY = "muyun"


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
    global FONT, DISPLAY, MONO, BRAND, NUM

    _load_bundled_fonts()

    try:
        from PySide6.QtGui import QFontDatabase

        fams = set(QFontDatabase.families())
    except Exception:
        fams = set()

    for cand in ("Microsoft YaHei UI", "Microsoft YaHei", "DengXian", "Segoe UI"):
        if cand in fams or not fams:
            FONT = f'"{cand}"'
            break
    for cand in ("Microsoft YaHei UI", "Microsoft YaHei", "DengXian"):
        if cand in fams:
            DISPLAY = f'"{cand}"'
            break
    else:
        DISPLAY = FONT
    BRAND = DISPLAY
    for cand in ("Consolas", "Cascadia Mono", "Courier New"):
        if cand in fams or not fams:
            MONO = f'"{cand}"'
            break
    NUM = '"Bahnschrift", "Consolas"' if ("Bahnschrift" in fams or not fams) else MONO

    # 96 DPI 下全量 hinting：让 11–13px 中文笔画更实，避免小字号发虚。
    try:
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            f = app.font()
            f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
            app.setFont(f)
    except Exception:
        pass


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
    C_SCROLL = "#3B7388" if t.is_light else "#6FA8B8"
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

/* ---------- 窗口骨架：机身底色 + 1px 外框 ---------- */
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

/* ---------- 页面标题：等线标题 + 一行清晰说明 ---------- */
QLabel#H1       { font-family: @DISPLAY@; font-size: 22px; font-weight: 700; }
QLabel#Sub      { color: @TEXT2@; font-size: 12px; }
QLabel#Brand    { font-family: @BRAND@; font-size: 16px; font-weight: 700; }
QLabel#BrandSub { color: @TEXT3@; font-size: 12px; }

/* ---------- 文字层级 ---------- */
QLabel#FieldLabel { color: @TEXT@; font-size: 13px; font-weight: 400; background: transparent; }
QLabel#RowTitle   { color: @TEXT@; font-size: 13px; font-weight: 400; background: transparent; }
QLabel#FieldHint  { color: @TEXT3@; font-size: 12px; background: transparent; }
QLabel#Muted      { color: @TEXT3@; font-size: 12px; background: transparent; }
QLabel#Value      { color: @TEXT@; font-size: 13px; background: transparent; }
QLabel#Caption    { color: @TEXT3@; font-size: 12px; font-weight: 400; background: transparent; }
QLabel#BindChip   {
    color: @TEXT@;
    background: @INSET@;
    border: 1px solid transparent;
    border-radius: @R_CTRL@px;
    font-size: 12px;
    font-weight: 700;
}

/* ---------- 卡片：面板底色 + 可见细边框 + 3px 小圆角 ---------- */
QFrame#Card {
    background: @CARD@;
    border: 1px solid @LINE@;
    border-radius: @R_CARD@px;
}
QLabel#CardTitle { font-size: 14px; font-weight: 700; }
QLabel#CardSub   { color: @TEXT3@; font-size: 12px; }

/* ---------- 内嵌块（日志 / 代码 / 提示） ---------- */
QFrame#Block {
    background: @INSET@;
    border: 1px solid @LINE@;
    border-radius: @R_BLOCK@px;
}
QLabel#BlockLabel {
    color: @TEXT2@;
    font-size: 12px;
    font-weight: 700;
}

/* ---------- 按钮 ---------- */
/* Qt 的 QSS 不支持 cursor 属性，不要在样式里写 cursor。 */
QPushButton {
    font-family: @FONT@;
    background: @CARD2@;
    color: @TEXT@;
    border: 1px solid @LINE2@;
    border-radius: 8px;
    font-size: 13px;
    padding: 7px 14px;
}
QPushButton:hover { background: @GHOST_HOVER@; border-color: @LINE2@; }
QPushButton:pressed { background: @TRACK@; }
QPushButton:disabled { color: @TEXT3@; background: @INSET@; border-color: @LINE@; }

/* 主要操作：青柠信号面（深色主题），浅色主题为深信号色 */
QPushButton[variant="primary"] {
    background: @PRIMARY@;
    color: @ON_PRIMARY@;
    border: 1px solid @ACCENT_D@;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    padding: 10px 18px;
}
QPushButton[variant="primary"]:hover { background: @PRIMARY_H@; }
QPushButton[variant="primary"]:pressed { background: @ACCENT_D@; padding: 11px 18px 9px 18px; }
QPushButton[variant="primary"]:disabled {
    background: @INSET@; color: @TEXT3@; border: 1px solid @LINE@;
}

/* 运行中的主控停止键：实心珊瑚面，只在运行状态出现 */
QPushButton[variant="stop"] {
    background: @DANGER@;
    color: @ON_STOP@;
    border: 1px solid @DANGER_D@;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    padding: 10px 18px;
}
QPushButton[variant="stop"]:hover { background: @STOP_H@; border-color: @STOP_H@; }
QPushButton[variant="stop"]:pressed { background: @DANGER_D@; padding: 11px 18px 9px 18px; }
QPushButton[variant="stop"]:disabled {
    background: @INSET@; color: @TEXT3@; border: 1px solid @LINE@;
}

/* 次级操作：有明确边框的按键 */
QPushButton[variant="ghost"] {
    background: @CARD2@;
    color: @TEXT@;
    border: 1px solid @LINE2@;
    border-radius: 8px;
    font-size: 13px;
    padding: 7px 14px;
}
QPushButton[variant="ghost"]:hover,
QPushButton[variant="ghost"][compact="true"]:hover { background: @GHOST_HOVER@; }
QPushButton[variant="ghost"]:pressed,
QPushButton[variant="ghost"][compact="true"]:pressed { background: @TRACK@; padding-top: 8px; padding-bottom: 6px; }
QPushButton[variant="ghost"]:disabled {
    background: @INSET@; color: @TEXT3@; border: 1px solid @LINE@;
}

/* 次要危险动作（删除 / 清空等）：珊瑚细描边，不与主控停止键抢焦点 */
QPushButton[variant="danger"] {
    background: transparent;
    color: @DANGER@;
    border: 1px solid @DANGER@;
    border-radius: 8px;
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
    border-radius: 8px;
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
    font-size: 12px;
    padding: 2px 7px;
}
QPushButton#LinkBtn:hover { background: @HOVER@; color: @TEXT@; }

QPushButton#WinBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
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
    border: 1px solid @LINE@;
    border-radius: @R_CTRL@px;
    color: @TEXT@;
    padding: 0 11px;
    selection-background-color: @ACCENT@;
    selection-color: @ON_ACCENT@;
}
QLineEdit:focus { border: 1px solid @ACCENT@; background: @CARD@; }

QComboBox {
    background: @INSET@;
    border: 1px solid @LINE2@;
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
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid @LINE2@; border-radius: 4px; background: @CARD@; }
QCheckBox::indicator:checked { background: @TEXT@; border: 1px solid @TEXT@; }

QFrame#NumBox {
    background: @INSET@;
    border: 1px solid @LINE2@;
    border-radius: 8px;
}
QLineEdit#Num {
    background: transparent;
    border: none;
    color: @TEXT@;
    font-family: @NUM@;
    font-size: 14px;
    font-weight: 700;
    padding: 0 4px;
}
QPushButton#Step {
    background: transparent;
    border: none;
    color: @TEXT2@;
    font-size: 15px;
    min-width: 30px; max-width: 30px;
    border-radius: 6px;
    padding: 0;
}
QPushButton#Step:hover { color: @TEXT@; background: @HOVER@; }
QPushButton#Step:pressed { background: @TRACK@; }
QLabel#NumUnit {
    color: @TEXT3@;
    font-size: 11px;
    background: transparent;
}

/* 分段控件：同色轨道 + 明度分层 */
QFrame#SegBox {
    background: @INSET@;
    border: 1px solid @LINE2@;
    border-radius: 8px;
}
QPushButton#SegBtn {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    color: @TEXT2@;
    font-size: 12px;
    padding: 5px 0;
}
QPushButton#SegBtn:hover { color: @TEXT@; }
QPushButton#SegBtn:checked {
    background: transparent;
    color: @ACCENT@;
    border: 1px solid transparent;
    font-weight: 700;
}
QFrame#SegSlider {
    background: @CARD@;
    border: 1px solid @ACCENT@;
    border-radius: 6px;
}

QPushButton#Chip {
    background: @INSET@;
    border: 1px solid @LINE@;
    border-radius: 8px;
    color: @TEXT2@;
    font-size: 12px;
    padding: 5px 0;
}
QPushButton#Chip:hover { color: @TEXT@; background: @GHOST_HOVER@; }
QPushButton#Chip:checked {
    background: @ACCENT_SOFT@;
    color: @TEXT@;
    border: 1px solid @ACCENT@;
    font-weight: 700;
}
QPushButton#Chip:disabled { color: @TEXT3@; }

QLineEdit#Search {
    background: @CARD@;
    border: 1px solid @LINE@;
    border-radius: 8px;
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
QSlider::sub-page:horizontal { background: @ACCENT@; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 10px; height: 16px;
    margin: -6px 0;
    border-radius: 5px;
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
    border-radius: 8px;
    padding: 6px;
}
QMenu::item { padding: 6px 18px; border-radius: 6px; }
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
    primary = ACCENT
    on_primary = ON_ACCENT
    primary_h = _mix(ACCENT, "#FFFFFF", 0.12)
    ghost_hover = _mix(CARD2, TEXT, 0.08)
    seg_on = CARD if IS_LIGHT else _mix(INSET, TEXT, 0.14)
    on_seg = TEXT
    on_stop = "#1D0F0B" if QColor(DANGER).lightnessF() > 0.55 else "#FFFFFF"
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
        "PRIMARY_H": primary_h,
        "ON_STOP": on_stop, "STOP_H": _mix(DANGER, "#FFFFFF", 0.12),
        "DANGER_D": _mix(DANGER, "#000000", 0.18),
        "NUM": NUM,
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
            "\nQPushButton[variant=\"primary\"], QPushButton[variant=\"stop\"] { padding: 10px 14px; }"
            "\nQLabel#FieldLabel, QLabel#RowTitle, QLabel#Value { font-size: 12px; }"
        )
    return s
