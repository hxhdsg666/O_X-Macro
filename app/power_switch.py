# -*- coding: utf-8 -*-
"""顶栏总开关：硬件式短行程拨动开关。

视觉
    断开为深色方槽，闭合轨道变为青柠信号色；110ms 线性定位，无回弹。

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
        self._anim.setDuration(110)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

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

        # 轨道：胶囊形；断开深色槽，闭合青柠通电色
        off = QColor(theme.INSET)
        off.setAlpha(255)
        edge = QColor(theme.LINE2 if self._hover else theme.LINE)
        on = QColor(theme.ACCENT)
        track = _blend(off, on, t)

        rect = QRectF(0.5, 3.5, self.width() - 1.0, self.height() - 7.0)
        p.setPen(QPen(_blend(edge, on, t), 1.0))
        p.setBrush(track)
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        d = rect.height() - 4.0
        x = rect.left() + 2.0 + (rect.width() - d - 4.0) * t
        knob = QRectF(x, rect.center().y() - d / 2.0, d, d)
        p.setPen(Qt.NoPen)
        k_off = QColor(theme.TEXT3)
        k_on = QColor(theme.ON_ACCENT)
        p.setBrush(_blend(k_off, k_on, t))
        p.drawEllipse(knob)
        p.end()
