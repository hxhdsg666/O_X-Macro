# -*- coding: utf-8 -*-
"""拨动开关：顶栏总开关 PowerSwitch 与支路开关条 BranchSwitchBar。

视觉
    断开为深色方槽，闭合轨道变为青柠信号色；短行程顺滑定位，无花哨回弹。

行为
    点击切换 -> toggled(bool)；总开关状态由 core.power 持久化，
    支路开关由 core.power.set_branch_on 持久化，各页面自己订阅信号拦截启动。
"""

from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF,
                            Qt, Signal)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from . import config, i18n, theme


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
        round(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


class PowerSwitch(QWidget):
    """44x24 的拨动开关；点一下切换，拖动窗口时不会误触拖窗。"""

    toggled = Signal(bool)

    def __init__(self, on: bool = True, parent=None):
        super().__init__(parent)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(i18n.t(
            "总开关：关闭后录制 / 回放 / 连点 / 统一触发的开始键全部失效，"
            "停止键仍然可用"))
        self._on = bool(on)
        self._pos = 1.0 if self._on else 0.0
        self._hover = False
        self._anim = QPropertyAnimation(self, b"switch_pos", self)
        self._anim.setDuration(160)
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
        from . import motion
        if animate and self.isVisible() and motion.enabled() and bool(config.get("ui_motion", True)):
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


class BranchSwitchBar(QWidget):
    """支路开关条：拨动开关 + 支路名 + 当前状态，整条可点。

    信号 toggled(bool) 只在用户主动点击时发出；外部同步用 set_on(on, emit=False)。
    总开关断开时仍保留支路自身状态，但状态标签提示「总闸断」。
    """

    toggled = Signal(bool)

    def __init__(self, part: str, title: str, tip: str = "", parent=None):
        super().__init__(parent)
        self.part = str(part)
        self._title_zh = str(title)
        self._master_on = True
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(34)
        self.setMinimumWidth(186)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 10, 4)
        lay.setSpacing(8)

        self.switch = PowerSwitch(True, self)
        self.switch.setToolTip("")
        self.switch.toggled.connect(self._on_switch_toggled)
        lay.addWidget(self.switch, 0, Qt.AlignVCenter)

        self.title_label = QLabel(i18n.t(self._title_zh))
        self.title_label.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:600;"
            "background:transparent; border:none;")
        self.title_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.title_label, 1)

        self.state_label = QLabel("")
        self.state_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.state_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self.state_label, 0)

        self._tip_zh = tip or f"{self._title_zh}：关闭后即使总开关开着，这一路也不会被热键或按钮启动"
        self.setToolTip(i18n.t(self._tip_zh))
        self._refresh_labels()

    def _on_switch_toggled(self, on: bool) -> None:
        self._refresh_labels()
        self.toggled.emit(on)

    def is_on(self) -> bool:
        return self.switch.is_on()

    def set_on(self, on: bool, animate: bool = True, emit: bool = False) -> None:
        self.switch.set_on(on, animate=animate, emit=emit)
        self._refresh_labels()

    def set_master_on(self, master_on: bool) -> None:
        self._master_on = bool(master_on)
        self._refresh_labels()

    def refresh_text(self) -> None:
        self.title_label.setText(i18n.t(self._title_zh))
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        on = self.switch.is_on()
        if not on:
            text, color = i18n.t("已关闭"), theme.TEXT3
        elif not self._master_on:
            text, color = i18n.t("总闸断"), theme.WARN
        else:
            text, color = i18n.t("已开启"), theme.ACCENT
        self.state_label.setText(text)
        self.state_label.setStyleSheet(
            f"color:{color}; font-size:11px; font-weight:600;"
            "background:transparent; border:none;")
        self.title_label.setStyleSheet(
            f"color:{theme.TEXT if on else theme.TEXT2}; font-size:12px; font-weight:600;"
            "background:transparent; border:none;")
        self.setStyleSheet(
            f"BranchSwitchBar{{background:{theme.INSET}; border:1px solid "
            f"{theme.ACCENT if (on and self._master_on) else theme.LINE};"
            f"border-radius:9px;}}"
        )
        self.setToolTip(i18n.t(self._tip_zh))

    def mousePressEvent(self, event) -> None:      # noqa: N802
        if event.button() == Qt.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:      # noqa: N802
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            # 统一经由子开关 toggle 发一次 toggled，子开关自身点击不会冒泡到这里
            self.switch.toggle()
            event.accept()
            return
        super().mouseReleaseEvent(event)
