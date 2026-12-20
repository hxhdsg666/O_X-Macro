# -*- coding: utf-8 -*-
"""可复用的界面控件（卡片 / 开关 / 自绘按钮 / 分段控件 / 数字框 …）。

整个皮肤不依赖 QSS 之外的美化库，所有特殊控件都用 QPainter 手绘，
保证在 Windows 上缩放 100% / 125% / 150% 时都不糊。
"""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import (
    Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
    QSlider, QVBoxLayout, QWidget,
)

from . import icons, theme

# 颜色一律在绘制时从 theme 取，绝不缓存 —— 否则切主题后不会变。


class BrandMark(QWidget):
    """产品标记：墨色圆角方块里一枚鼠标光标 + 一颗录制红点（O_X 的两件本行物件）。"""

    def __init__(self, size: int = 38, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        s = self.width() / 38.0
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qc(theme.TEXT))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 12 * s, 12 * s)
        path = QPainterPath()
        path.moveTo(10 * s, 8 * s)
        path.lineTo(10 * s, 28 * s)
        path.lineTo(15.2 * s, 23.2 * s)
        path.lineTo(19.2 * s, 31 * s)
        path.lineTo(23.2 * s, 29 * s)
        path.lineTo(19.2 * s, 21.2 * s)
        path.lineTo(26.4 * s, 21.2 * s)
        path.closeSubpath()
        p.setBrush(theme.qc(theme.BG))
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qc(theme.DANGER))
        p.drawEllipse(QPointF(28.6 * s, 10.2 * s), 3.3 * s, 3.3 * s)
        p.end()


class BrandLogo(QWidget):
    """用户自己的品牌位：assets/brand/logo.jpg 的圆角裁切；缺图时退回矢量标记。"""

    def __init__(self, size: int = 40, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        path = Path(__file__).resolve().parent / "assets" / "brand" / "logo.jpg"
        self._pm = icons.round_pixmap(str(path), size, max(10, size // 3))
        self.setToolTip("O_X 宏")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._pm.isNull():
            # 缺图时画一个迷你墨色标记，不让品牌位留空
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qc(theme.TEXT))
            p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 12, 12)
            p.setPen(QPen(theme.qc(theme.BG), 2.0, Qt.SolidLine, Qt.RoundCap))
            cx, cy = self.width() / 2, self.height() / 2
            p.drawLine(QPointF(cx, cy - 7), QPointF(cx, cy + 1))
            p.drawArc(QRectF(cx - 7, cy - 7, 14, 14), 62 * 16, 296 * 16)
        else:
            p.drawPixmap(0, 0, self._pm)
        # 一层极细的内描边，让照片边缘在纸面/深色背景上都干净
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1,
                                 self.height() - 1), max(10, self.width() // 3),
                           max(10, self.width() // 3))
        p.end()


# ----------------------------------------------------------------------------
# 基础容器
# ----------------------------------------------------------------------------
# 字段名 -> 图标；未登记的统一用圆点，保证左侧始终对齐
ROW_ICONS = {
    "点击间隔": "timer", "快捷": "bolt", "快捷间隔": "bolt",
    "节奏曲线": "wave", "点击次数": "hash", "鼠标按键": "click", "触发方式": "repeat",
    "抖动幅度": "wave", "点击位置": "pin", "启动延迟": "clock", "录制范围": "target",
    "随机波动": "wave", "随机落点": "pin", "限定点击次数": "hash",
    "循环次数": "repeat", "开始倒计时": "timer", "回放速度": "gauge",
    "移动采样间隔": "wave", "录制键": "macro", "回放键": "play", "停止键": "stop",
    "目标窗口": "target",
    "录制浮条": "macro", "回放浮条": "play", "提示音与音量": "wave",
    "标题栏进度": "gauge", "窗口置顶": "pin", "回放后回到窗口": "play",
    "循环间隙": "timer", "回放速度": "gauge", "移动采样": "wave",
    "去除开头空白": "timer", "循环回放": "repeat", "录制鼠标移动": "click", "录制键盘": "keyboard",
    "平滑移动回放": "wave", "开始前倒计时": "timer", "窗口置顶": "pin",
    "最小化到托盘": "save", "无限循环二次确认": "shield", "急停后锁定 1 秒": "lock",
    "版本": "info", "界面引擎": "palette", "数据存储": "folder",
    "开始 / 停止录制": "macro", "开始 / 停止回放": "play",
    "紧急停止": "stop", "连点器开关": "bolt",
    "统一触发": "power", "作用范围": "target", "开始键": "play",
    "应急恢复": "shield",
}


def icon_badge(name: str, size: int = 15, color: str | None = None) -> QLabel:
    """字段名前的小图标，颜色统一用弱化色，不抢文字。"""
    lab = QLabel()
    lab.setFixedSize(size, size)
    lab.setAlignment(Qt.AlignCenter)
    lab.setPixmap(icons.make_pixmap(ROW_ICONS.get(name, "dot"), color or theme.TEXT2, size - 1))
    lab.setStyleSheet("background:transparent;")
    return lab


# 卡片标题的 emoji：放在这里统一管理，调用处不用改
CARD_EMOJI = {
    "点击引擎": "⚡", "快速预设": "🎯", "高级": "⚙️",
    "录制与回放": "🎬", "录制参数": "🎛", "事件预览": "📋", "运行日志": "📝",
    "录制": "🎬", "回放": "▶️", "目标窗口": "🪟", "录制库": "📚",
    "脚本库": "📚", "外观": "🎨", "热键": "⌨️", "运行": "🚀", "安全": "🛡️",
    "提示": "🔔", "关于": "ℹ️",
}


class Card(QFrame):
    """圆角卡片：标题左侧一道主色短竖条 + 标题 + 右上角说明文字。"""

    def __init__(self, title: str = "", sub: str = "", parent=None,
                 margins=(24, 20, 24, 22), spacing: int = 12,
                 extra: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(*margins)
        self._lay.setSpacing(spacing)
        self.sub_label: QLabel | None = None

        if title:
            head = QWidget()
            h = QHBoxLayout(head)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            lab = QLabel(title)
            lab.setObjectName("CardTitle")
            h.addWidget(lab)
            h.addStretch(1)
            if extra is not None:            # 标题栏右侧的小按钮，省一行高度
                h.addWidget(extra)
            if sub:
                self.sub_label = QLabel(sub)
                self.sub_label.setObjectName("CardSub")
                # 短副标题单行排（折行 QLabel 的 sizeHint 很窄，会被挤成两行）；
                # 英文译文更长，超过 20 字符才允许在剩余宽度内折行。
                self.sub_label.setWordWrap(len(sub) > 20)
                self.sub_label.setMinimumWidth(0)
                self.sub_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                h.addWidget(self.sub_label)
            # 用最小高度而不是固定 20：标题栏里放 26px 按钮时不会被裁
            head.setMinimumHeight(20)
            self._lay.addWidget(head)

    def body(self) -> QVBoxLayout:
        return self._lay

    def add(self, widget: QWidget, stretch: int = 0):
        self._lay.addWidget(widget, stretch)
        return widget

    def set_sub(self, text: str) -> None:
        if self.sub_label is not None:
            self.sub_label.setText(text)


def hline(color: str | None = None) -> QFrame:
    """1px 水平分隔线。"""
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background:{color or theme.LINE}; border:none;")
    return f


def vspace(h: int = 6) -> QWidget:
    w = QWidget()
    w.setFixedHeight(h)
    return w


def label(text: str, obj: str = "", wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if obj:
        lab.setObjectName(obj)
    lab.setWordWrap(wrap)
    return lab


def field_label(text: str, hint: str = "") -> QWidget:
    """“字段名 …… 右侧提示” 的一行小标题。"""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    h.addWidget(icon_badge(text, 14))
    t = QLabel(text)
    t.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px;")
    h.addWidget(t)
    h.addStretch(1)
    if hint:
        e = QLabel(hint)
        e.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        h.addWidget(e)
    return w


# ----------------------------------------------------------------------------
# 侧栏导航按钮
# ----------------------------------------------------------------------------
class Block(QFrame):
    """内嵌块：一行小标题 + 内容，参考 Cherry 那种代码块/引用块的做法。"""

    def __init__(self, label: str = "", parent=None, extra: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Block")
        self.setAttribute(Qt.WA_StyledBackground, True)

        self._v = QVBoxLayout(self)
        self._v.setContentsMargins(14, 12, 14, 13)
        self._v.setSpacing(8)

        if label:
            head = QWidget()
            h = QHBoxLayout(head)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(7)
            dot = QLabel()
            dot.setFixedSize(5, 5)
            dot.setStyleSheet(f"background:{theme.ACCENT}; border-radius:2.5px;")
            lab = QLabel(label)
            lab.setObjectName("BlockLabel")
            h.addWidget(dot)
            h.addWidget(lab)
            h.addStretch(1)
            if extra is not None:
                h.addWidget(extra)
            self._v.addWidget(head)

    def body(self) -> QVBoxLayout:
        return self._v

    def add(self, w: QWidget, stretch: int = 0):
        self._v.addWidget(w, stretch)
        return w


class NavItem(QWidget):
    """侧栏导航项：矢量图标 + 文字；选中是纸面托起的一枚浅色药丸，没有彩色竖条。

    用 QWidget 自绘而不是 QPushButton：选中/悬停背景要平滑过渡，
    图标颜色也要跟着状态走（矢量图标按状态色重新着色，结果有缓存）。
    """

    clicked = Signal()

    def __init__(self, text: str, icon: str = "dot", parent=None):
        super().__init__(parent)
        self._checked = False
        self._hover = False
        self._hover_t = 0.0
        self._icon_name = icon
        self._icon_color = ""
        self.setFixedHeight(42)
        self.setCursor(Qt.PointingHandCursor)

        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 10, 0)
        h.setSpacing(10)

        self._emoji = QLabel()          # 保留旧属性名，现在是 30x30 图标徽章
        self._emoji.setFixedSize(30, 30)
        self._emoji.setAlignment(Qt.AlignCenter)
        self._emoji.setStyleSheet("background:transparent;")

        self._text = QLabel(text)
        self._text.setStyleSheet("background:transparent;")

        h.addWidget(self._emoji)
        h.addWidget(self._text)
        h.addStretch(1)

        self._hover_anim = QPropertyAnimation(self, b"hover_t", self)
        self._hover_anim.setDuration(140)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._compact = False
        self._sync()

    # -- 悬停过渡动画属性 ------------------------------------------------
    def _get_hover_t(self) -> float:
        return self._hover_t

    def _set_hover_t(self, v: float) -> None:
        self._hover_t = float(v)
        self.update()

    hover_t = Property(float, _get_hover_t, _set_hover_t)

    def set_compact(self, compact: bool) -> None:
        """窄窗口下只留图标，省出横向空间给内容。"""
        self._compact = compact
        self._text.setVisible(not compact)
        self.update()

    def _sync(self) -> None:
        if self._checked:
            color = theme.TEXT
        elif self._hover:
            color = theme.TEXT
        else:
            color = theme.TEXT2
        if color != self._icon_color:
            self._icon_color = color
            self._emoji.setPixmap(icons.make_pixmap(self._icon_name, color, 18))
        weight = "600" if self._checked else "400"
        self._text.setStyleSheet(
            f"color:{color}; font-size:13px; font-weight:{weight}; background:transparent;"
        )

    def setChecked(self, on: bool) -> None:
        if self._checked == on:
            return
        self._checked = on
        self._sync()
        self.update()

    def isChecked(self) -> bool:
        return self._checked

    def _animate_hover(self, on: bool) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0 if on else 0.0)
        self._hover_anim.start()

    def enterEvent(self, e):
        self._hover = True
        self._sync()
        self._animate_hover(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._sync()
        self._animate_hover(False)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            # 顶栏里的导航在 WindowTitleBar 内；吃掉 press 才不会被当成拖窗。
            e.accept()
            self.clicked.emit()
            return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        # 悬停：平滑淡入的浅色底；选中：白色纸面药丸 + 极细描边
        if self._hover_t > 0.01 and not self._checked:
            p.setPen(Qt.NoPen)
            c = theme.qc(theme.HOVER)
            c.setAlpha(int(c.alpha() * self._hover_t))
            p.setBrush(c)
            p.drawRoundedRect(QRectF(0, 1, self.width(), self.height() - 2), 13, 13)

        if self._checked:
            p.setPen(theme.with_alpha(theme.LINE, 255))
            p.setBrush(theme.qc(theme.CARD))
            p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 13, 13)


# ----------------------------------------------------------------------------
# 自绘开关
# ----------------------------------------------------------------------------
class Switch(QWidget):
    """38x21 的胶囊开关，带 160ms 缓动。"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(38, 21)
        self.setCursor(Qt.PointingHandCursor)
        self._checked = checked
        self._knob = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    # --- 供动画使用的 Qt 属性 ---
    def _get_knob(self) -> float:
        return self._knob

    def _set_knob(self, v: float) -> None:
        self._knob = v
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, on: bool, animate: bool = True) -> None:
        if on == self._checked:
            return
        self._checked = on
        target = 1.0 if on else 0.0
        if animate:
            self._anim.stop()
            self._anim.setStartValue(self._knob)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._set_knob(target)
        self.toggled.emit(on)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.setChecked(not self._checked)
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        t = self._knob

        # 底槽颜色：灰 → 强调色
        off_bg, on_bg = theme.qc(theme.TRACK), theme.qc(theme.TEXT)
        bg = QColor(
            int(off_bg.red() + (on_bg.red() - off_bg.red()) * t),
            int(off_bg.green() + (on_bg.green() - off_bg.green()) * t),
            int(off_bg.blue() + (on_bg.blue() - off_bg.blue()) * t),
            int(off_bg.alpha() + (on_bg.alpha() - off_bg.alpha()) * t),
        )
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, 10.5, 10.5)

        # 圆钮
        d = 15.0
        x = 2.0 + t * (self.width() - d - 4.0)
        k0 = QColor("#FFFFFF") if theme.IS_LIGHT else theme.qc(theme.TEXT3)
        k1 = theme.qc(theme.BG)
        knob_color = QColor(
            int(k0.red() + (k1.red() - k0.red()) * t),
            int(k0.green() + (k1.green() - k0.green()) * t),
            int(k0.blue() + (k1.blue() - k0.blue()) * t),
        )
        p.setPen(Qt.NoPen)
        p.setBrush(knob_color)
        p.drawEllipse(QRectF(x, (self.height() - d) / 2, d, d))


# ----------------------------------------------------------------------------
# 自绘大圆按钮（连点器电源）
# ----------------------------------------------------------------------------
class PowerButton(QWidget):
    """连点器主开关：外圈呼吸光晕 + 电源符号。"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(120, 120)
        self.setCursor(Qt.PointingHandCursor)
        self._on = False
        self._pulse = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def _tick(self) -> None:
        # 60fps 的呼吸光晕（步长按 16ms 换算，约 1.14s 一个周期）
        self._pulse = (self._pulse + 0.014) % 1.0
        self.update()

    def is_on(self) -> bool:
        return self._on

    def set_on(self, on: bool) -> None:
        self._on = on
        if on:
            self._timer.start()
        else:
            self._timer.stop()
            self._pulse = 0.0
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)

    def enterEvent(self, e):
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        cx, cy = self.width() / 2, self.height() / 2
        R = 48.0

        # 开启时只留一圈极淡的呼吸，不做霓虹辉光
        if self._on:
            glow = 0.5 + 0.5 * math.sin(self._pulse * math.tau)
            p.setPen(Qt.NoPen)
            p.setBrush(theme.with_alpha(theme.ACCENT, int(14 + 12 * glow)))
            p.drawEllipse(QPointF(cx, cy), R + 10, R + 10)

        # 底盘：静态的柔和填充，靠明度差不靠渐变
        p.setBrush(theme.with_alpha(theme.ACCENT, 44) if self._on else theme.qc(theme.INSET))
        ring = (theme.with_alpha(theme.ACCENT, 140) if self._on
                else theme.qc(theme.LINE2))
        p.setPen(QPen(ring, 1.2))
        p.drawEllipse(QPointF(cx, cy), R, R)

        # 电源符号
        p.setPen(QPen(theme.qc(theme.ACCENT) if self._on else theme.qc(theme.TEXT2),
                      2.3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, cy - 16), QPointF(cx, cy + 1))
        p.drawArc(QRectF(cx - 15, cy - 16, 30, 30), 62 * 16, 296 * 16)


# ----------------------------------------------------------------------------
# 自绘录制按钮
# ----------------------------------------------------------------------------
class RecordButton(QWidget):
    """大圆录制键：圆点 ⇄ 方块 的形变 + 录制时脉冲。"""

    toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(120, 120)
        self.setCursor(Qt.PointingHandCursor)
        self._recording = False
        self._t = 0.0
        self._pulse = 0.0
        self._anim = QPropertyAnimation(self, b"t", self)
        self._anim.setDuration(240)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def _tick(self) -> None:
        # 60fps 的录制脉冲（约 1.3s 一个周期）
        self._pulse = (self._pulse + 0.012) % 1.0
        self.update()

    def _get_t(self) -> float:
        return self._t

    def _set_t(self, v: float) -> None:
        self._t = v
        self.update()

    t = Property(float, _get_t, _set_t)

    def is_recording(self) -> bool:
        return self._recording

    def set_recording(self, on: bool, emit: bool = True) -> None:
        if on == self._recording:
            return
        self._recording = on
        self._anim.stop()
        self._anim.setStartValue(self._t)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()
        if on:
            self._timer.start()
        else:
            self._timer.stop()
            self._pulse = 0.0
        if emit:
            self.toggled.emit(on)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.set_recording(not self._recording)
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        cx, cy = self.width() / 2, self.height() / 2
        R = 47.0

        # 录制中：一圈缓慢扩散的浅红，克制到几乎看不见
        if self._recording:
            grow = 2 + self._pulse * 9
            p.setPen(QPen(theme.with_alpha(theme.DANGER, int(56 * (1 - self._pulse))), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), R + grow, R + grow)

        # 底盘
        p.setBrush(theme.qc(theme.INSET))
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.drawEllipse(QPointF(cx, cy), R, R)

        # 核心：圆 → 圆角方，纯色不渐变
        size = 40.0 - 10.0 * self._t
        radius = 20.0 - 13.0 * self._t
        core = QRectF(cx - size / 2, cy - size / 2, size, size)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qc(theme.DANGER))
        p.drawRoundedRect(core, radius, radius)


# ----------------------------------------------------------------------------
# 数字输入框 [-][ 50 ][+] unit
# ----------------------------------------------------------------------------
class NumberBox(QFrame):
    """[-] 数值 [+] 单位，支持小数（秒级间隔需要 0.05 这种精度）。"""

    valueChanged = Signal(float)

    def __init__(self, value: float = 0, unit: str = "", minimum: float = 0,
                 maximum: float = 999999, step: float = 1, decimals: int = 0,
                 parent=None):
        super().__init__(parent)
        self.setObjectName("NumBox")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(38)
        self._min, self._max, self._step, self._decimals = minimum, maximum, step, decimals
        self._unit = unit

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        self._minus = QPushButton("−")
        self._minus.setObjectName("Step")
        self._minus.setCursor(Qt.PointingHandCursor)
        self._minus.clicked.connect(lambda: self.setValue(self._raw() - self._step))

        self._edit = QLineEdit()
        self._edit.setObjectName("Num")
        self._edit.setAlignment(Qt.AlignCenter)
        self._edit.setFixedHeight(36)
        self._edit.returnPressed.connect(self._commit)
        self._edit.editingFinished.connect(self._commit)

        self._plus = QPushButton("+")
        self._plus.setObjectName("Step")
        self._plus.setCursor(Qt.PointingHandCursor)
        self._plus.clicked.connect(lambda: self.setValue(self._raw() + self._step))

        self._unit_label = QLabel("")
        self._unit_label.setObjectName("NumUnit")
        self._unit_label.setAlignment(Qt.AlignCenter)
        self._unit_label.setFixedWidth(26)

        h.addWidget(self._minus)
        h.addWidget(self._edit, 1)
        h.addWidget(self._plus)
        h.addWidget(self._unit_label)

        self._set_text(value)

    # --- 取值 / 赋值 ---
    def _raw(self) -> float:
        try:
            return float(self._edit.text())
        except ValueError:
            return float(self._min)

    def value(self) -> int:
        return int(round(self._raw()))

    def valueFloat(self) -> float:
        return self._raw()

    def _set_text(self, v: float) -> None:
        v = max(self._min, min(self._max, float(v)))
        # 去掉浮点误差造成的 0.30000000000000004
        text = f"{v:.{self._decimals}f}" if self._decimals else str(int(round(v)))
        self._edit.setText(text)

    def setValue(self, v: float, emit: bool = True) -> None:
        self._set_text(v)
        if emit:
            self.valueChanged.emit(self._raw())

    def setUnit(self, unit: str) -> None:
        self._unit = unit
        self._unit_label.setText(unit)

    def configure(self, minimum: float, maximum: float, step: float,
                  decimals: int, unit: str) -> None:
        """切换单位时一次性调整取值域与显示精度。"""
        self._min, self._max = minimum, maximum
        self._step, self._decimals = step, decimals
        self.setUnit(unit)

    def _commit(self) -> None:
        self.setValue(self._raw())

    def showEvent(self, e):
        super().showEvent(e)
        self._unit_label.setText(self._unit)


class ToggleChips(QWidget):
    """一排可多选的小胶囊（录制范围之类"可以同时开几项"的场景）。"""

    changed = Signal()

    def __init__(self, items: list[tuple[str, bool]], parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self._buttons: list[QPushButton] = []
        for text, checked in items:
            b = QPushButton(text)
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setChecked(checked)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(30)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            b.toggled.connect(lambda _on: self.changed.emit())
            h.addWidget(b, 1)
            self._buttons.append(b)

    def is_checked(self, index: int) -> bool:
        return self._buttons[index].isChecked()

    def set_checked(self, index: int, on: bool) -> None:
        self._buttons[index].setChecked(on)

    def count(self) -> int:
        return len(self._buttons)


class ProgressLine(QWidget):
    """一条 4px 的细进度线，用于回放进度。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(4)
        self._ratio = 0.0

    def ratio(self) -> float:
        return self._ratio

    def set_ratio(self, value: float) -> None:
        value = max(0.0, min(1.0, float(value)))
        if abs(value - self._ratio) > 0.002:
            self._ratio = value
            self.update()

    def reset(self) -> None:
        self.set_ratio(0.0)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qc(theme.TRACK))
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 2, 2)
        if self._ratio > 0:
            w = max(4.0, self.width() * self._ratio)
            p.setBrush(theme.qc(theme.ACCENT))
            p.drawRoundedRect(QRectF(0, 0, w, self.height()), 2, 2)
        p.end()


# ----------------------------------------------------------------------------
# 分段选择器
# ----------------------------------------------------------------------------
class Segmented(QFrame):
    changed = Signal(int)

    # 按钮左右各留多少内边距：QSS 里 SegBtn 的 padding 是 7px 0（横向为 0），
    # 文字会贴着按钮边，这里自己补上内边距。
    PAD_X = 9

    def __init__(self, items: list[str], index: int = 0, parent=None):
        super().__init__(parent)
        self.setObjectName("SegBox")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(38)

        h = QHBoxLayout(self)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(3)

        self._texts: list[str] = list(items)
        self._buttons: list[QPushButton] = []
        self._font_size = 13
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for i, text in enumerate(items):
            b = QPushButton(text)
            b.setObjectName("SegBtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(i == index)
            # 按钮用 Ignored 才能在窄容器里被压缩，但 Ignored 会让整个
            # Segmented 的 sizeHint 塌成 0 —— 语言切换控件就是这样变成
            # 9px 宽的，肉眼看不见，用户自然「换不了语言」。
            # 这里给每个按钮一个硬下限（9px 字号下的文字宽 + 内边距），
            # 再由 Segmented 自己覆写 sizeHint / minimumSizeHint。
            b.setMinimumWidth(self._text_width(text, 9) + self.PAD_X * 2)
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self._group.addButton(b, i)
            self._buttons.append(b)
            h.addWidget(b, 1)
        self._group.idClicked.connect(self.changed.emit)
        self._fit_font()

    # -- 尺寸测量 --------------------------------------------------------
    @staticmethod
    def _text_width(text: str, size: int) -> int:
        f = QFont()
        f.setPixelSize(size)
        return QFontMetrics(f).horizontalAdvance(str(text))

    def _natural_width(self, size: int) -> int:
        """给定字号下，这个分段控件「不缩字」需要多宽。

        按钮是均分的（Ignored 策略），所以宽度要按「最宽那个标签」算，
        而不是各标签宽度之和——否则均分之后最宽的按钮还是会被裁。
        """
        gap = self.layout().spacing() * max(0, len(self._texts) - 1)
        if not self._texts:
            return 0
        widest = max(self._text_width(t, size) for t in self._texts)
        return widest * len(self._texts) + gap + 6 + self.PAD_X * 2 * len(self._texts)

    def sizeHint(self):                      # noqa: N802 - Qt 命名
        return QSize(self._natural_width(self._font_size), 38)

    def minimumSizeHint(self):               # noqa: N802 - Qt 命名
        return QSize(self._natural_width(9), 38)

    def _fit_font(self) -> None:
        """英文标签比中文长，按实际宽度缩字号，避免文字压到按钮外。

        QSS 固定 13px，`Hold to Continue` 在 70px 的按钮里会画出边界；
        这里实测最宽标签，逐像素降到 9px 为止。

        可用宽度用「实际宽度」和「自然宽度」里更小的那个：控件刚构造
        出来还没布局时 width() 是默认值 640，用它算会以为很宽；
        而被父布局压窄时 actual width 才是真实约束。
        """
        if not self._buttons:
            return
        gap = self.layout().spacing() * (len(self._buttons) - 1)
        width = min(self.width(), self._natural_width(self._font_size))
        if width <= 0:
            width = self._natural_width(self._font_size)
        avail = (width - 6 - gap) / len(self._buttons) - self.PAD_X * 2
        if avail <= 0:
            return
        size = 13
        while size > 9:
            f = QFont(self.font())
            f.setPixelSize(size)
            fm = QFontMetrics(f)
            widest = max(fm.horizontalAdvance(b.text()) for b in self._buttons)
            if widest <= avail:
                break
            size -= 1
        if size != self._font_size:
            self._font_size = size
            for b in self._buttons:
                b.setStyleSheet(f"font-size:{size}px;")
            # 字号变了，天然宽度也变了，必须让父布局重新算一次
            self.updateGeometry()

    def resizeEvent(self, event) -> None:     # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self._fit_font()

    def index(self) -> int:
        return self._group.checkedId()

    def setIndex(self, i: int) -> None:
        btn = self._group.button(i)
        if btn:
            btn.setChecked(True)


class ChipRow(QWidget):
    """一排可互斥的小胶囊（快捷数值）。"""

    changed = Signal(str)

    def __init__(self, items: list[str], current: str = "", parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for i, text in enumerate(items):
            b = QPushButton(text)
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(28)
            b.setChecked(text == current)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            self._group.addButton(b, i)
            h.addWidget(b, 1)
        self._group.buttonClicked.connect(
            lambda b: self.changed.emit(b.text())
        )


# ----------------------------------------------------------------------------
# 滑块 + 数值
# ----------------------------------------------------------------------------
class SliderRow(QWidget):
    changed = Signal(int)

    def __init__(self, minimum: int, maximum: int, value: int,
                 suffix: str = "", scale: float = 1.0, decimals: int = 0,
                 parent=None):
        super().__init__(parent)
        self._scale = scale
        self._decimals = decimals
        self._suffix = suffix

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(11)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setValue(value)
        self.slider.setCursor(Qt.PointingHandCursor)
        self.slider.setFixedHeight(18)

        self.value_label = QLabel()
        self.value_label.setFixedWidth(52)
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.value_label.setStyleSheet(
            f"color:{theme.ACCENT}; font-size:12px; font-weight:bold;"
        )

        h.addWidget(self.slider, 1)
        h.addWidget(self.value_label)
        self._refresh(value)
        self.slider.valueChanged.connect(self._on_change)

    def _refresh(self, v: int) -> None:
        num = v * self._scale
        text = f"{num:.{self._decimals}f}" if self._decimals else str(int(num))
        self.value_label.setText(text + self._suffix)

    def _on_change(self, v: int) -> None:
        self._refresh(v)
        self.changed.emit(v)

    def value(self) -> int:
        return self.slider.value()


# ----------------------------------------------------------------------------
# 小配件
# ----------------------------------------------------------------------------
class Stat(QWidget):
    """上数字下说明的小统计块。"""

    def __init__(self, value: str, caption: str, color: str | None = None, parent=None):
        super().__init__(parent)
        color = color or theme.TEXT          # 默认值必须在构造时取，不能写在签名里
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        self.num = QLabel(value)
        self.num.setStyleSheet(
            f"color:{color}; font-family:{theme.DISPLAY}; font-size:24px; font-weight:500;"
        )
        cap = QLabel(caption)
        cap.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
        v.addWidget(self.num)
        v.addWidget(cap)

    def set_value(self, text: str) -> None:
        self.num.setText(text)


class PresetRow(QFrame):
    """预设条目：图标徽章 + 标题说明 + 右侧动作。"""

    clicked = Signal()

    def __init__(self, title: str, desc: str, icon_name: str,
                 color: str | None = None, parent=None):
        super().__init__(parent)
        color = color or theme.C_MOVE
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(46)
        self._hover = False

        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 8, 6)
        h.setSpacing(11)

        badge = QLabel()
        badge.setFixedSize(30, 30)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(icons.make_pixmap(icon_name, color, 15))
        badge.setStyleSheet(
            f"background:rgba({self._rgb(color)},22); border-radius:8px;"
        )

        txt = QVBoxLayout()
        txt.setContentsMargins(0, 0, 0, 0)
        txt.setSpacing(1)
        t = QLabel(title)
        t.setStyleSheet(f"color:{theme.TEXT}; font-size:12px; font-weight:bold;")
        d = QLabel(desc)
        d.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        txt.addWidget(t)
        txt.addWidget(d)

        go = QLabel("套用 →")
        go.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")

        h.addWidget(badge)
        h.addLayout(txt, 1)
        h.addWidget(go)
        self._go = go

    @staticmethod
    def _rgb(hex_color: str) -> str:
        c = QColor(hex_color)
        return f"{c.red()},{c.green()},{c.blue()}"

    def enterEvent(self, e):
        self._hover = True
        self.setStyleSheet(
            f"QFrame{{background:{theme.HOVER}; border-radius:10px;}}"
        )
        self._go.setStyleSheet(f"color:{theme.ACCENT}; font-size:12px;")
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.setStyleSheet("QFrame{background:transparent; border-radius:10px;}")
        self._go.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)


class TagLabel(QLabel):
    """事件类型标签（移动/按下/滚轮/按键）。"""

    def __init__(self, kind: str, text: str, parent=None):
        super().__init__(text, parent)
        palette = {
            "move": theme.C_MOVE,
            "click": theme.C_CLICK,
            "scroll": theme.C_SCROLL,
            "key": theme.C_KEY,
        }
        fg = palette.get(kind, theme.TEXT2)
        bg = theme.soft(fg, 30)
        self.setStyleSheet(
            f"color:{fg}; background:{bg}; border-radius:5px;"
            "font-size:11px; font-weight:bold; padding:2px 7px;"
        )
        self.setAlignment(Qt.AlignCenter)
        self.setFixedHeight(19)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class EventRow(QFrame):
    """事件列表一行。"""

    def __init__(self, t: str, kind: str, tag: str, data: str, gap: str, parent=None):
        super().__init__(parent)
        self.setFixedHeight(34)
        g = QHBoxLayout(self)
        g.setContentsMargins(10, 0, 10, 0)
        g.setSpacing(8)

        tl = QLabel(t)
        tl.setFixedWidth(56)
        tl.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};")

        tagl = TagLabel(kind, tag)
        tagl.setFixedWidth(46)

        dl = QLabel(data)
        dl.setStyleSheet(f"color:{theme.TEXT2}; font-size:11px; font-family:{theme.MONO};")

        gl = QLabel(gap)
        gl.setFixedWidth(58)
        gl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        gl.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};")

        g.addWidget(tl)
        g.addWidget(tagl)
        g.addWidget(dl, 1)
        g.addWidget(gl)


class EventHeader(QWidget):
    def __init__(self, cols=("时间", "类型", "数据", "间隔"), parent=None):
        super().__init__(parent)
        self.setFixedHeight(26)
        g = QHBoxLayout(self)
        g.setContentsMargins(10, 0, 10, 0)
        g.setSpacing(8)
        widths = [56, 46, -1, 58]
        for i, c in enumerate(cols):
            lab = QLabel(c)
            lab.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
            if widths[i] > 0:
                lab.setFixedWidth(widths[i])
                if i == 3:
                    lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            g.addWidget(lab, 1 if widths[i] < 0 else 0)


class WinButton(QPushButton):
    """标题栏的 最小化 / 最大化 / 关闭。

    不用字体字形：中文字体里的 "−□✕" 笔画细、还常被回退到别的字体，
    10~13px 下会糊成一团灰点。这里直接用 QPainter 画 1.4px 的线，
    打开抗锯齿，在任何缩放比例下都是清楚的。
    """

    def __init__(self, kind: str = "min", parent=None):
        super().__init__(parent)
        self._kind = kind
        self._hover = False
        self.setObjectName("WinBtn")
        self.setProperty("win", kind)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(36, 30)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip({"min": "最小化", "max": "最大化",
                         "restore": "还原", "close": "关闭"}.get(kind, ""))

    def set_kind(self, kind: str) -> None:
        if kind == self._kind:
            return
        self._kind = kind
        self.setProperty("win", kind)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        close = self._kind == "close"
        if self._hover:
            bg = theme.qc(theme.DANGER if close else theme.HOVER)
            fg = theme.qc("#FFFFFF" if close else theme.TEXT)
        else:
            bg = None
            fg = theme.qc(theme.TEXT2)

        if bg is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)

        p.setBrush(Qt.NoBrush)
        pen = QPen(fg, 1.4)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        s = 5.0                     # 图标半宽
        if self._kind == "min":
            p.drawLine(QPointF(cx - s, cy + 0.5), QPointF(cx + s, cy + 0.5))
        elif self._kind in ("max", "restore"):
            if self._kind == "max":
                p.drawRect(QRectF(cx - s, cy - s, s * 2, s * 2))
            else:
                # 还原：后面一片 + 前面一片，错开 2px
                p.drawRect(QRectF(cx - s + 2, cy - s, s * 2 - 2, s * 2 - 2))
                p.setBrush(theme.qc(theme.BG))     # 用底色挖掉重叠部分
                p.drawRect(QRectF(cx - s, cy - s + 2, s * 2 - 2, s * 2 - 2))
        else:                        # close
            d = s - 0.6
            p.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            p.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))


class WindowTitleBar(QWidget):
    """无边框窗口的可拖动标题条（双击最大化）。"""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._win = window
        self._dragging = False

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._dragging = True
            handle = self._win.windowHandle()
            if handle is not None:
                handle.startSystemMove()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._dragging = False

    def mouseDoubleClickEvent(self, e):
        if self._win.isMaximized():
            self._win.showNormal()
        else:
            self._win.showMaximized()


class LineTabs(QWidget):
    """轻量页签栏：图标 + 文字 + 主色下划线，未选中只有灰字。

    比撑满整行的大色块 Segmented 克制，适合设置页顶部的分组切换。
    宽度按文字自适应、不铺满，视觉重量低。接口对齐 Segmented
    （changed / index / setIndex / button / count），可直接替换。
    """

    changed = Signal(int)

    def __init__(self, items: list[tuple[str, str]], spacing: int = 22,
                 parent=None):
        super().__init__(parent)
        self._items = list(items)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: list[QPushButton] = []
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 4)
        h.setSpacing(spacing)
        for i, entry in enumerate(items):
            icon, text = (entry if isinstance(entry, (tuple, list)) else ("", entry))
            label = f"{icon}  {text}" if icon else text
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setCursor(Qt.PointingHandCursor)
            b.setObjectName("LineTab")
            b.setStyleSheet(
                f"QPushButton#LineTab{{background:transparent; border:none;"
                f"color:{theme.TEXT3}; font-size:14px; padding:4px 1px 8px 1px;}}"
                f"QPushButton#LineTab:hover{{color:{theme.TEXT};}}"
                f"QPushButton#LineTab:checked{{color:{theme.TEXT}; font-weight:600;}}"
            )
            self._group.addButton(b, i)
            b.clicked.connect(lambda _c=False, idx=i: self.changed.emit(idx))
            b.toggled.connect(lambda _on: self.update())
            h.addWidget(b)
            self._buttons.append(b)
        h.addStretch(1)

    def paintEvent(self, e):
        """一条贯穿全宽的 1px 规则线 + 选中页签的 2px 墨色短线。"""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        y = self.height() - 1
        p.setPen(QPen(theme.qc(theme.LINE), 1))
        p.drawLine(0, y, self.width(), y)
        for b in getattr(self, "_buttons", []):
            if b.isChecked() and b.isVisible():
                r = b.geometry()
                p.setPen(Qt.NoPen)
                p.setBrush(theme.qc(theme.TEXT))
                p.drawRoundedRect(QRectF(r.x() + 2, y - 2, r.width() - 4, 2.5), 1.2, 1.2)
        p.end()

    def index(self) -> int:
        return self._group.checkedId()

    def setIndex(self, i: int) -> None:
        b = self._group.button(i)
        if b:
            b.setChecked(True)
            self.changed.emit(i)

    def button(self, i: int):
        return self._group.button(i)

    def count(self) -> int:
        return len(self._items)
