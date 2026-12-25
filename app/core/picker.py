# -*- coding: utf-8 -*-
"""屏幕取点：全屏遮罩 + 十字准星，点哪儿取哪儿；随后弹命名框存为预设。"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from .. import i18n, theme


def native_cursor_pos() -> QPoint:
    """当前光标的 Windows 物理坐标。

    高 DPI（125% / 150%）下 Qt 的 QCursor.pos() 是设备无关的逻辑坐标，
    而 pynput 的移动/点击用的是物理坐标。取点必须和回放用同一套坐标，
    否则 125% 缩放下存进去的 (x, y) 会偏小 20%，点不到目标位置。
    """
    if os.name == "nt":
        try:
            pt = wintypes.POINT()
            if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return QPoint(pt.x, pt.y)
        except Exception:
            pass
    return QCursor.pos()


class ScreenPicker(QDialog):
    """覆盖整个虚拟桌面的取点层（多显示器也能用）。"""

    picked = Signal(int, int)
    cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Dialog
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        screen = QGuiApplication.primaryScreen()
        geo = screen.virtualGeometry() if screen else None
        if geo is not None:
            self.setGeometry(geo)
        self._origin = geo.topLeft() if geo is not None else QPoint(0, 0)
        self._local = QPoint(0, 0)
        self._global = QPoint(0, 0)
        self._active = False

    # ------------------------------------------------------------------
    def showEvent(self, e):
        super().showEvent(e)
        self._active = True
        # 十字线用 Qt 逻辑坐标绘制；存下来的数值用物理坐标（和 pynput 一致）
        self._local = self.mapFromGlobal(QCursor.pos())
        self._global = native_cursor_pos()
        self.activateWindow()
        self.setFocus()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._finish_cancel()
        e.accept()

    def mouseMoveEvent(self, e):
        self._local = e.position().toPoint()
        self._global = native_cursor_pos()
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._global = native_cursor_pos()
            self._active = False
            self.picked.emit(self._global.x(), self._global.y())
            self._active = False
            self.accept()
        else:
            self._finish_cancel()

    def closeEvent(self, e):
        if self._active:
            self._active = False
            self.cancelled.emit()
        super().closeEvent(e)

    def _finish_cancel(self):
        self._active = False
        self.cancelled.emit()
        self.reject()

    # ------------------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)

        p.fillRect(self.rect(), QColor(8, 8, 10, 130))

        # 十字准星
        pen = QPen(QColor(theme.ACCENT), 1)
        p.setPen(pen)
        p.drawLine(0, self._local.y(), self.width(), self._local.y())
        p.drawLine(self._local.x(), 0, self._local.x(), self.height())

        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor(theme.ACCENT), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(self._local, 9, 9)

        # 坐标气泡
        text = f"{self._global.x()}, {self._global.y()}"
        p.setFont(QFont(theme.MONO.strip('"'), 11))
        metrics = p.fontMetrics()
        tw = metrics.horizontalAdvance(text) + 18
        bubble = QRectF(self._local.x() + 16, self._local.y() + 16, tw, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(bubble, 8, 8)
        p.setPen(QColor(theme.TEXT))
        p.drawText(bubble, Qt.AlignCenter, text)

        # 顶部提示条
        hint = i18n.t("点击屏幕上任意位置取点 · Esc 取消")
        p.setFont(QFont(theme.FONT.strip('"'), 12))
        hm = p.fontMetrics()
        hw = hm.horizontalAdvance(hint) + 44
        bar = QRectF((self.width() - hw) / 2, 40, hw, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(bar, 12, 12)

        p.setPen(QPen(QColor(theme.ACCENT), 2))
        p.drawEllipse(QRectF(bar.left() + 16, bar.center().y() - 5, 10, 10))

        p.setPen(QColor(theme.TEXT))
        p.drawText(bar.adjusted(34, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft, hint)
        p.end()


class NameCoordDialog(QDialog):
    """给刚取的坐标起个名字。"""

    def __init__(self, parent, x: int, y: int, default_name: str):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(340, 186)
        self.name = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 18)
        outer.setSpacing(0)

        title = QLabel(i18n.t("保存为坐标预设"))
        title.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY}; font-size:17px;"
        )
        sub = QLabel(i18n.t(f"已选点  ({x}, {y})"))
        sub.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:12px; font-family:{theme.MONO};"
        )
        outer.addWidget(title)
        outer.addSpacing(4)
        outer.addWidget(sub)
        outer.addSpacing(14)

        self.edit = QLineEdit(default_name)
        self.edit.setStyleSheet(
            f"QLineEdit{{background:{theme.INSET}; border:none; border-radius:10px;"
            f"color:{theme.TEXT}; padding:10px 12px; font-size:13px;"
            f"selection-background-color:{theme.ACCENT}; selection-color:#FFFFFF;}}"
            f"QLineEdit:focus{{background:{theme.CARD2};}}"
        )
        self.edit.returnPressed.connect(self._accept)
        outer.addWidget(self.edit)
        outer.addSpacing(14)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addStretch(1)
        cancel = QPushButton(i18n.t("取消"))
        cancel.setProperty("variant", "ghost")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setFixedHeight(34)
        cancel.clicked.connect(self.reject)
        save = QPushButton(i18n.t("保存"))
        save.setProperty("variant", "primary")
        save.setCursor(Qt.PointingHandCursor)
        save.setFixedHeight(34)
        save.clicked.connect(self._accept)
        row.addWidget(cancel)
        row.addWidget(save)
        outer.addLayout(row)

    def _accept(self):
        self.name = self.edit.text().strip() or "未命名"
        self.accept()

    def showEvent(self, e):
        super().showEvent(e)
        self.edit.selectAll()
        self.edit.setFocus()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 18, 18)
        p.end()
