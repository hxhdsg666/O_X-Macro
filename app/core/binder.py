# -*- coding: utf-8 -*-
"""遮罩式按键捕获：按下键盘任意键或鼠标任意键，即作为绑定值返回。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QPushButton, QWidget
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

    def __init__(self, parent: QWidget, title: str = "", hint: str = "",
                 allow_esc: bool = False):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setProperty("_hx_no_anim", True)   # 键位捕获遮罩不位移、不变透明，保证抓取坐标准确
        self.setModal(True)
        self._title = i18n.t(title or "绑定键位")
        self._hint = i18n.t(hint or "按下一个键或鼠标键")
        # allow_esc=True 用于「急停键 / 宏停止键」：用户改绑后可能要绑回 Esc，
        # 此时 Esc 作为正常绑定值捕获，取消改走卡片下方的取消按钮。
        self._allow_esc = bool(allow_esc)
        self._done = False
        self._cancel_btn: QPushButton | None = None
        self.result_bind: KeyBind | None = None
        self._kl: KeyboardListener | None = None
        self._ml: MouseListener | None = None
        self.captured.connect(self._on_captured)

        win = parent.window() if parent else None
        if win is not None:
            origin = win.mapToGlobal(QPoint(0, 0))
            self.setGeometry(origin.x(), origin.y(), win.width(), win.height())

        if self._allow_esc:
            btn = QPushButton(i18n.t("取消绑定"), self)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setFixedSize(112, 28)
            btn.setStyleSheet(
                f"QPushButton{{background:{theme.HOVER}; color:{theme.TEXT2};"
                f"border:1px solid {theme.LINE2}; border-radius:8px;"
                "font-size:12px; padding:0;}"
                f"QPushButton:hover{{color:{theme.TEXT}; border-color:{theme.TEXT3};}}"
            )
            btn.clicked.connect(lambda: self._on_captured(None))
            self._cancel_btn = btn
            self._layout_cancel_btn()
            btn.show()

    def _card_rect(self) -> QRectF:
        card_w = min(440, max(340, self.width() - 48)) if self.width() > 0 else 420
        card_h = 204 if self._allow_esc else 172
        return QRectF((self.width() - card_w) / 2,
                      (self.height() - card_h) / 2, card_w, card_h)

    def _layout_cancel_btn(self) -> None:
        if self._cancel_btn is not None:
            card = self._card_rect()
            self._cancel_btn.move(int(card.center().x() - 56),
                                 int(card.bottom() - 44))

    def resizeEvent(self, e):
        self._layout_cancel_btn()
        super().resizeEvent(e)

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
        if key == Key.esc and not self._allow_esc:
            self.captured.emit(None)
            return
        bind = from_keyboard_key(key)
        if bind is not None:
            self.captured.emit(bind)

    def _on_click(self, x, y, button, pressed):
        if not pressed:
            return
        # 取消按钮本身也是鼠标左键：必须在这里放行，否则点「取消」会被
        # 全局 pynput 钩子当成「绑定鼠标左键」，永远关不掉弹窗。
        if self._allow_esc and self._cancel_btn is not None:
            try:
                pt = self.mapFromGlobal(QPoint(int(x), int(y)))
                if self._cancel_btn.geometry().contains(pt):
                    return
            except Exception:
                pass
        self.captured.emit(from_mouse_button(button))

    def _on_captured(self, bind):
        """信号槽跑在 GUI 线程，可以安全地关窗。防 Qt/pynput 双路重复回调。"""
        if self._done:
            return
        self._done = True
        self._stop_listeners()
        self.result_bind = bind
        if bind is None:
            self.reject()
        else:
            self.accept()

    # ------------------------------------------------------------------
    def mousePressEvent(self, e):
        # 点到遮罩空白处不算取消，避免误触；取消请按 Esc 或点下方取消按钮
        e.accept()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and not self._allow_esc:
            self._on_captured(None)
        e.accept()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        veil = QColor(0, 0, 0, 150)
        p.setPen(Qt.NoPen)
        p.setBrush(veil)
        p.drawRoundedRect(QRectF(self.rect()), theme.R_WINDOW, theme.R_WINDOW)

        card = self._card_rect()
        p.setBrush(QColor(theme.CARD))
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.drawRoundedRect(card, 18, 18)

        # 图标：一个简化的键盘
        icon = QPainterPath()
        icon.addRoundedRect(QRectF(card.center().x() - 17, card.top() + 22, 34, 22), 6, 6)
        p.setPen(QPen(theme.qc(theme.TEXT), 1.8))
        p.setBrush(Qt.NoBrush)
        p.drawPath(icon)
        p.drawLine(card.center().x() - 9, card.top() + 36, card.center().x() + 9, card.top() + 36)

        inner_w = card.width() - 32
        inner_left = card.left() + 16
        f = QFont(theme.DISPLAY.strip('"'))
        f.setPixelSize(17)
        p.setFont(f)
        fm = QFontMetrics(f)
        p.setPen(QColor(theme.TEXT))
        p.drawText(
            QRectF(inner_left, card.top() + 54, inner_w, 26),
            Qt.AlignCenter,
            fm.elidedText(self._title, Qt.ElideRight, int(inner_w)),
        )

        f2 = QFont(theme.FONT.strip('"'))
        f2.setPixelSize(12)
        p.setFont(f2)
        p.setPen(QColor(theme.TEXT2))
        p.drawText(
            QRectF(inner_left, card.top() + 82, inner_w, 38),
            Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
            self._hint,
        )

        f3 = QFont(theme.FONT.strip('"'))
        f3.setPixelSize(11)
        p.setFont(f3)
        fm3 = QFontMetrics(f3)
        p.setPen(QColor(theme.TEXT3))
        foot = (i18n.t("支持键盘与鼠标键 · Esc 作为绑定键，取消请点下方按钮")
                if self._allow_esc else
                i18n.t("支持鼠标左/右/中键与侧键 1、2 · Esc 取消"))
        p.drawText(
            QRectF(inner_left, card.bottom() - (72 if self._allow_esc else 32),
                   inner_w, 20),
            Qt.AlignCenter,
            fm3.elidedText(foot, Qt.ElideRight, int(inner_w)),
        )
        p.end()
