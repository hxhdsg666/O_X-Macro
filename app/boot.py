# -*- coding: utf-8 -*-
"""启动画面：精密操作台的「上电自检」面板。

不做刀光劈裂、窗口抓屏放大、旋转环或呼吸光晕。主窗口在后台构建时，
屏幕只显示一块石墨面板：品牌照片、型号字标、BOOT / READY 状态签、
当前初始化文案和一条 3px 线性进度条；主窗首帧就绪后推进到 100%，
再经 120ms 原生窗口透明度淡出。全程鼠标穿透，不藏主窗内容、不露桌面。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor, QFont, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QWidget

from . import __version__, i18n

LOADING = 0
DONE = 3

# 启动画面固定使用「石墨」机身配色，不随用户上次主题漂移，开机身份一致。
_BG = "#1B1D1F"
_PANEL = "#24272A"
_LINE = "#3A3E44"
_TEXT = "#EDEAE2"
_TEXT2 = "#B5B1A8"
_TEXT3 = "#8E8B83"
_LIME = "#B8E356"
_DARK_ON_LIME = "#17210A"


class BootScreen(QWidget):
    """全屏置顶、鼠标穿透的启动自检层。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.NoFocus)

        self._state = LOADING
        self._elapsed = 0.0          # 已展示毫秒数
        self._progress = 0.0         # 0.0 ~ 1.0
        self._started = False
        self._ready = False
        self._ready_at = 0.0
        self._fade_start = None
        self._min_shown = 300.0      # 最短展示 300ms，主窗快就绪也不闪一下就没
        self._clock = QElapsedTimer()
        self._target: QWidget | None = None

        self._logo = QPixmap()
        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._tick)
        self._load_logo()

    # ------------------------------------------------------------------
    def _load_logo(self) -> None:
        path = Path(__file__).resolve().parent / "assets" / "brand" / "logo.jpg"
        if path.exists():
            pm = QPixmap(str(path))
            if not pm.isNull():
                self._logo = pm

    def begin(self) -> None:
        """铺满屏幕并开始计时；不激活窗口、不抢焦点。"""
        screen = self.screen()
        if screen is None:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            screen = app.primaryScreen() if app else None
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self._started = True
        self._elapsed = 0.0
        self._clock.start()
        self._timer.start()

    def set_target(self, win: QWidget | None) -> None:
        """兼容入口：仅记录主窗口引用，不再抓屏或隐藏窗口内容。"""
        self._target = win

    def mark_ready(self) -> None:
        """主窗口首帧已绘制：进度推进到 100%，随后短暂停留并淡出。"""
        if not self._ready:
            self._ready = True
            self._ready_at = self._elapsed

    def stop(self) -> None:
        self._timer.stop()
        self._state = DONE
        self.setWindowOpacity(1.0)
        self.hide()

    # ------------------------------------------------------------------
    def _tick(self) -> None:
        dt = min(100.0, max(1.0, self._clock.restart()))
        self._elapsed += dt

        if not self._ready:
            # 线性推进到 88% 后停住等待真实首帧信号，不假装走完。
            self._progress = min(0.88, (self._elapsed / 950.0) * 0.88)
        else:
            self._progress += (1.0 - self._progress) * min(1.0, dt / 50.0)
            if self.progress_done():
                if self._fade_start is None:
                    self._fade_start = self._elapsed
                alpha = 1.0 - (self._elapsed - self._fade_start) / 120.0
                if alpha <= 0.0:
                    self.stop()
                    return
                self.setWindowOpacity(alpha)
        self.update()

    def progress_done(self) -> bool:
        return (self._progress >= 0.985
                and self._elapsed - self._ready_at >= 200.0
                and self._elapsed >= self._min_shown)

    # ------------------------------------------------------------------
    def paintEvent(self, e):
        if self._state == DONE:
            return
        p = QPainter(self)
        self._paint_scene(p, QRectF(self.rect()))
        p.end()

    def _paint_scene(self, p: QPainter, full: QRectF,
                     elapsed: float | None = None, progress: float | None = None,
                     ready: bool | None = None) -> None:
        """绘制整屏与居中自检模块；传 elapsed/progress/ready 可做静态预览。"""
        if elapsed is not None and progress is None:
            progress = 1.0 if ready else min(0.88, (elapsed / 950.0) * 0.88)
        progress = self._progress if progress is None else max(0.0, min(1.0, progress))
        ready = self._ready if ready is None else bool(ready)

        bg = QColor(_BG)
        bg.setAlpha(248)
        p.fillRect(full, bg)

        w, h = 480.0, 204.0
        x = full.center().x() - w / 2
        y = full.center().y() - h / 2
        card = QRectF(x, y, w, h)

        # 面板与外框：直角微圆，无阴影无渐变
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(QColor(_LINE), 1.0))
        p.setBrush(QColor(_PANEL))
        p.drawRoundedRect(card, 4, 4)

        # 方形品牌照片（保留用户小胖孩子照片 logo）
        logo_rect = QRectF(x + 24, y + 22, 46, 46)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(logo_rect, 4, 4)
        p.setClipPath(clip)
        if not self._logo.isNull():
            pm = self._logo.scaled(
                46, 46, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap(int(logo_rect.x()), int(logo_rect.y()), pm)
        p.restore()
        p.setPen(QPen(QColor(_LINE), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(logo_rect, 4, 4)

        # 品牌字标：Bahnschrift 几何无衬线 + 中文型号说明
        p.setPen(QColor(_TEXT))
        f_brand = QFont("Bahnschrift")
        f_brand.setPixelSize(25)
        f_brand.setWeight(QFont.DemiBold)
        f_brand.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        p.setFont(f_brand)
        p.drawText(QRectF(x + 84, y + 20, 260, 30), Qt.AlignLeft | Qt.AlignVCenter, "O_X Macro")

        f_sub = QFont("Microsoft YaHei UI")
        f_sub.setPixelSize(12)
        f_sub.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
        p.setFont(f_sub)
        p.setPen(QColor(_TEXT3))
        p.drawText(QRectF(x + 84, y + 50, 260, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   i18n.t("本地宏控制台"))

        # 右上状态签：BOOT（灰框）→ READY（青柠面）
        badge = QRectF(x + w - 108, y + 32, 82, 24)
        p.setPen(QPen(QColor(_LIME if ready else _LINE), 1.0))
        p.setBrush(QColor(_LIME if ready else _BG))
        p.drawRoundedRect(badge, 2, 2)
        f_tag = QFont("Consolas")
        f_tag.setPixelSize(11)
        f_tag.setWeight(QFont.Bold)
        p.setFont(f_tag)
        p.setPen(QColor(_DARK_ON_LIME if ready else _TEXT2))
        p.drawText(badge, Qt.AlignCenter, "READY" if ready else "BOOT")

        # 分隔细线
        p.fillRect(QRectF(x + 24, y + 88, w - 48, 1), QColor(_LINE))

        # 状态文案与百分比
        f_status = QFont("Microsoft YaHei UI")
        f_status.setPixelSize(12)
        p.setFont(f_status)
        p.setPen(QColor(_TEXT2))
        status = i18n.t("本机输入引擎就绪" if ready else "正在加载界面组件")
        p.drawText(QRectF(x + 24, y + 104, w - 130, 22), Qt.AlignLeft | Qt.AlignVCenter, status)

        f_pct = QFont("Consolas")
        f_pct.setPixelSize(13)
        p.setFont(f_pct)
        p.setPen(QColor(_TEXT))
        p.drawText(QRectF(x + w - 110, y + 104, 86, 22), Qt.AlignRight | Qt.AlignVCenter,
                   f"{int(round(progress * 100)):02d}%")

        # 3px 线性进度条：轨道深色、已完成青柠，无渐变
        track = QRectF(x + 24, y + 138, w - 48, 3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#33373D"))
        p.drawRect(track)
        p.setBrush(QColor(_LIME))
        p.drawRect(QRectF(track.x(), track.y(), track.width() * progress, track.height()))

        # 底部铭牌小字
        f_meta = QFont("Consolas")
        f_meta.setPixelSize(10)
        p.setFont(f_meta)
        p.setPen(QColor(_TEXT3))
        p.drawText(QRectF(x + 24, y + 156, w - 48, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   f"LOCAL ONLY  /  SYSTEM INPUT  /  v{__version__}")