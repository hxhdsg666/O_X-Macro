# -*- coding: utf-8 -*-
"""遮罩式按键捕获：按下键盘任意键或鼠标任意键，即作为绑定值返回。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QWidget
from pynput.keyboard import Key
from pynput.keyboard import Listener as KeyboardListener
from pynput.mouse import Listener as MouseListener

from .. import i18n, theme
from .keys import KeyBind, from_keyboard_key, from_mouse_button


class BindCapture(QDialog):
    """盖在父窗口上的半透明遮罩，抓取下一次输入。

    用 pynput 监听而不是 Qt 事件，因为要能捕获鼠标侧键，
    而且窗口外的点击也要能收进来。
    """

    captured = Signal(object)

    def __init__(self, parent: QWidget, title: str = "", hint: str = ""):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self._title = i18n.t(title or "绑定键位")
        self._hint = i18n.t(hint or "按下一个键或鼠标键")
        self.result_bind: KeyBind | None = None
        self._kl: KeyboardListener | None = None
        self._ml: MouseListener | None = None
        self.captured.connect(self._on_captured)

        win = parent.window() if parent else None
        if win is not None:
            origin = win.mapToGlobal(QPoint(0, 0))
            self.setGeometry(origin.x(), origin.y(), win.width(), win.height())

    # ------------------------------------------------------------------
    def showEvent(self, e):
        super().showEvent(e)
        self._kl = KeyboardListener(on_press=self._on_key)
        self._ml = MouseListener(on_click=self._on_click)
        for listener in (self._kl, self._ml):
            listener.daemon = True
            listener.start()
        self.setFocus()

    def closeEvent(self, e):
        self._stop_listeners()
        super().closeEvent(e)

    def _stop_listeners(self) -> None:
        for listener in (self._kl, self._ml):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        self._kl = self._ml = None

    # ------------------------------------------------------------------
    def _on_key(self, key):
        if key == Key.esc:
            self.captured.emit(None)
            return
        bind = from_keyboard_key(key)
        if bind is not None:
            self.captured.emit(bind)

    def _on_click(self, x, y, button, pressed):
        if pressed:
            self.captured.emit(from_mouse_button(button))

    def _on_captured(self, bind):
        """信号槽跑在 GUI 线程，可以安全地关窗。"""
        self._stop_listeners()
        self.result_bind = bind
        if bind is None:
            self.reject()
        else:
            self.accept()

    # ------------------------------------------------------------------
    def mousePressEvent(self, e):
        # 点到遮罩空白处不算取消，避免误触；真正取消请按 Esc
        e.accept()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._on_captured(None)
        e.accept()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        veil = QColor(0, 0, 0, 150)
        p.setPen(Qt.NoPen)
        p.setBrush(veil)
        p.drawRoundedRect(QRectF(self.rect()), theme.R_WINDOW, theme.R_WINDOW)

        card_w, card_h = 380, 170
        card = QRectF(
            (self.width() - card_w) / 2,
            (self.height() - card_h) / 2,
            card_w,
            card_h,
        )
        p.setBrush(QColor(theme.CARD))
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.drawRoundedRect(card, 18, 18)

        # 图标：一个简化的键盘
        icon = QPainterPath()
        icon.addRoundedRect(QRectF(card.center().x() - 17, card.top() + 26, 34, 22), 6, 6)
        p.setPen(QPen(theme.qc(theme.TEXT), 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawPath(icon)
        p.drawLine(card.center().x() - 9, card.top() + 40, card.center().x() + 9, card.top() + 40)

        f = QFont(theme.DISPLAY.strip('"'))
        f.setPixelSize(17)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        p.drawText(
            QRectF(card.left(), card.top() + 60, card.width(), 26),
            Qt.AlignCenter,
            self._title,
        )

        f2 = QFont(theme.FONT.strip('"'))
        f2.setPixelSize(12)
        p.setFont(f2)
        p.setPen(QColor(theme.TEXT2))
        p.drawText(
            QRectF(card.left(), card.top() + 90, card.width(), 22),
            Qt.AlignCenter,
            self._hint,
        )

        f3 = QFont(theme.FONT.strip('"'))
        f3.setPixelSize(11)
        p.setFont(f3)
        p.setPen(QColor(theme.TEXT3))
        p.drawText(
            QRectF(card.left(), card.bottom() - 36, card.width(), 20),
            Qt.AlignCenter,
            i18n.t("支持鼠标左/右/中键与侧键 1、2 · Esc 取消"),
        )
        p.end()
