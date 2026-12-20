# -*- coding: utf-8 -*-
"""总开关：一个带闭合/断开动画的拨动开关。

视觉
    轨道从灰（断开）渐变到主题色（闭合），滑块同时滑过去；
    缓动带一点点回弹，手感像真的把开关"推"上去。

行为
    点击切换 -> toggled(bool)；状态由 core.power 持久化，
    真正"关掉后不许开始"的拦截在各页的启动入口里做。
"""

from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF,
                            Qt, Signal)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import theme


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class PowerSwitch(QWidget):
    """44x24 的拨动开关；不支持键盘焦点以外的花活，点一下就好。"""

    toggled = Signal(bool)

    def __init__(self, on: bool = True, parent=None):
        super().__init__(parent)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(
            "总开关：关闭后录制 / 回放 / 连点 / 统一触发的开始键全部失效，"
            "停止键仍然可用")
        self._on = bool(on)
        self._pos = 1.0 if self._on else 0.0
        self._hover = False
        self._anim = QPropertyAnimation(self, b"switch_pos", self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.OutBack)

    # -- 动画属性 --------------------------------------------------------
    # 注意：属性名不能叫 pos —— QWidget 自带一个 QPoint 类型的 pos，
    # 重名会让 QPropertyAnimation 驱动到内置属性上，滑块一动不动。
    def get_switch_pos(self) -> float:
        return self._pos

    def set_switch_pos(self, value: float) -> None:
        self._pos = max(0.0, min(1.0, float(value)))
        self.update()

    switch_pos = Property(float, get_switch_pos, set_switch_pos)

    # -- 状态 ------------------------------------------------------------
    def is_on(self) -> bool:
        return self._on

    def set_on(self, on: bool, animate: bool = True, emit: bool = False) -> None:
        on = bool(on)
        changed = on != self._on
        self._on = on
        self.update()
        target = 1.0 if on else 0.0
        self._anim.stop()
        if animate and self.isVisible():
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self.set_switch_pos(target)
        if changed and emit:
            self.toggled.emit(on)

    def toggle(self) -> None:
        self.set_on(not self._on, emit=True)

    # -- 交互 ------------------------------------------------------------
    def mousePressEvent(self, event) -> None:      # noqa: N802
        # 必须吃掉 press，否则事件冒泡到 WindowTitleBar 会开始拖窗，
        # 释放被系统拖拽循环吞掉 —— 表现就是「点总开关没反应」。
        if event.button() == Qt.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:      # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.toggle()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event) -> None:             # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:             # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    # -- 绘制 ------------------------------------------------------------
    def paintEvent(self, event) -> None:             # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        t = self._pos

        # 轨道：断开时是纸槽，闭合时是墨色（深色主题自动反相成浅色）
        off = QColor(theme.INSET)
        off.setAlpha(255)
        edge = QColor(theme.LINE2 if self._hover else theme.LINE)
        on = QColor(theme.TEXT)
        track = _blend(off, on, t)

        rect = QRectF(1.0, 3.0, self.width() - 2.0, self.height() - 6.0)
        radius = rect.height() / 2.0
        p.setPen(QPen(_blend(edge, on, t), 1.0))
        p.setBrush(track)
        p.drawRoundedRect(rect, radius, radius)

        # 滑块：留 3px 边距，行程 = 宽 - 直径 - 6
        d = rect.height() - 5.0
        x = rect.left() + 2.5 + (rect.width() - d - 5.0) * t
        knob = QRectF(x, rect.center().y() - d / 2.0, d, d)
        p.setPen(Qt.NoPen)
        k_off = QColor(theme.CARD if theme.IS_LIGHT else theme.TEXT3)
        k_on = QColor(theme.BG)
        p.setBrush(_blend(k_off, k_on, t))
        p.drawEllipse(knob)

        # 中心小符号：闭合=实心点（通电），断开=短横（断开）
        center = knob.center()
        if t > 0.55:
            p.setBrush(QColor(theme.TEXT))
            p.drawEllipse(center, 2.2, 2.2)
        else:
            p.setPen(QPen(QColor(theme.TEXT3), 1.6))
            p.drawLine(int(center.x() - 2.4), int(center.y()),
                       int(center.x() + 2.4), int(center.y()))
        p.end()
