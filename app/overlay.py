# -*- coding: utf-8 -*-
"""录制时的顶部悬浮条：显示当前应用名与状态，不抢焦点。"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen,
)
from PySide6.QtWidgets import QWidget

from . import i18n, theme

HUD_W = 520
HUD_H = 74


class RecordHud(QWidget):
    """两种状态：待命（等你按录制键）/ 录制中（显示计时与事件数）。"""

    clicked = Signal()

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(HUD_W, HUD_H)

        self._mode = "armed"
        self._app = "桌面"
        self._hint = ""
        self._count = 0
        self._elapsed = 0
        self._pulse = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------
    def place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(geo.center().x() - HUD_W // 2, geo.top() + 24)

    def show_state(self, mode: str, app: str, hint: str,
                   count: int = 0, elapsed_ms: int = 0) -> None:
        self._mode, self._app, self._hint = mode, app, hint
        self._count, self._elapsed = count, elapsed_ms
        self.place()
        if not self.isVisible():
            self.show()
        self.raise_()
        if mode in ("recording", "armed") and not self._timer.isActive():
            self._timer.start()
        elif mode not in ("recording", "armed"):
            self._timer.stop()
            self._pulse = 0.0
        self.update()

    def hide_hud(self) -> None:
        self._timer.stop()
        self.hide()

    def _tick(self) -> None:
        # 33ms 一帧（约 30fps），脉冲步长按帧间隔等比换算
        self._pulse = (self._pulse + 0.045) % 1.0
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        e.accept()

    # ------------------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        card = QRectF(1, 1, self.width() - 2, self.height() - 2)
        armed = self._mode == "armed"
        if armed:
            p.setPen(QPen(theme.with_alpha(theme.ACCENT, 120 + int(60 * self._pulse)), 1.5))
        else:
            p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(card, 16, 16)

        recording = self._mode == "recording"
        paused = self._mode == "paused"
        if recording:
            dot_color = QColor(theme.DANGER)
        elif paused:
            dot_color = QColor(theme.WARN)
        else:
            dot_color = QColor(theme.ACCENT)
        if recording:
            dot_color.setAlpha(int(150 + 105 * abs(1 - 2 * self._pulse)))

        # 左侧状态点
        cx, cy = 25, self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(dot_color.red(), dot_color.green(), dot_color.blue(), 46))
        p.drawEllipse(QRectF(cx - 11, cy - 11, 22, 22))
        p.setBrush(dot_color)
        p.drawEllipse(QRectF(cx - 5, cy - 5, 10, 10))

        # 应用名（太长就省略，别顶到右侧的计时）
        f = QFont(theme.FONT.strip('"'))
        f.setPixelSize(14)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        fm = QFontMetrics(f)
        # HUD 是自绘控件，没有 QLabel 可供控件树翻译 —— 这几个词必须在
        # 画之前现取当前语言，否则英文界面里会一直画「待开始 / 回放中」。
        shown = fm.elidedText(i18n.t(self._app), Qt.ElideRight, 300)
        p.drawText(QRectF(48, 14, 320, 20), Qt.AlignLeft | Qt.AlignVCenter, shown)

        # 提示：待命时用强调色，提醒"还要再按一次"
        f2 = QFont(theme.FONT.strip('"'))
        f2.setPixelSize(11)
        f2.setWeight(QFont.DemiBold if armed else QFont.Normal)
        p.setFont(f2)
        p.setPen(QColor(theme.ACCENT) if armed else QColor(theme.TEXT3))
        p.drawText(QRectF(48, 36, 330, 18), Qt.AlignLeft | Qt.AlignVCenter, self._hint)

        # 待命时右侧给一个明确的“还没开始”胶囊
        if armed:
            pill = QRectF(self.width() - 100, self.height() / 2 - 12, 80, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qc(theme.ACCENT_SOFT))
            p.drawRoundedRect(pill, 12, 12)
            pf = QFont(theme.FONT.strip('"'))
            pf.setPixelSize(10.5)
            pf.setWeight(QFont.DemiBold)
            p.setFont(pf)
            p.setPen(QColor(theme.ACCENT))
            p.drawText(pill, Qt.AlignCenter, i18n.t("待开始"))
        elif self._mode == "playing":
            pill = QRectF(self.width() - 100, self.height() / 2 - 12, 80, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qc(theme.HOVER))
            p.drawRoundedRect(pill, 12, 12)
            pf = QFont(theme.FONT.strip('"'))
            pf.setPixelSize(10.5)
            p.setFont(pf)
            p.setPen(QColor(theme.TEXT2))
            p.drawText(pill, Qt.AlignCenter, i18n.t("回放中"))
        elif paused:
            pill = QRectF(self.width() - 100, self.height() / 2 - 12, 80, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(theme.with_alpha(theme.WARN, 34))
            p.drawRoundedRect(pill, 12, 12)
            pf = QFont(theme.FONT.strip('"'))
            pf.setPixelSize(10.5)
            pf.setWeight(QFont.DemiBold)
            p.setFont(pf)
            p.setPen(QColor(theme.WARN))
            p.drawText(pill, Qt.AlignCenter, i18n.t("已暂停"))

        # 右侧计时 / 事件数
        if recording:
            secs = self._elapsed / 1000.0
            text = f"{int(secs // 60):02d}:{secs % 60:04.1f}  ·  {self._count}" + i18n.t(" 事件")
            fm = p.fontMetrics()
            p.setFont(QFont(theme.MONO.strip('"'), 12))
            p.setPen(QColor(theme.DANGER))
            p.drawText(QRectF(self.width() - 210, 0, 190, self.height()),
                       Qt.AlignRight | Qt.AlignVCenter, text)
        p.end()
