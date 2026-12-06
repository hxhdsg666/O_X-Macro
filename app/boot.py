# -*- coding: utf-8 -*-
"""启动加载动画：品牌画面被一刀劈开，缝里透出真实程序，再放大归位。

效果分三段：

1. **蓄力**（LOADING）：深色底 + 品牌圆形图标 + 光晕呼吸 + 「正在加载…」。
   主窗口就在这一刻后台构建，用户看到的不是空白。
2. **劈砍**（SLASH）：一道斜刀光从左上扫到右下，随后整个加载画面沿
   刀痕裂开 —— 裂缝里是**实时**的程序画面（BootScreen 是置顶的透明
   顶层窗口，缝里不画东西，下面的主窗口就透了出来）。
3. **成形**（ZOOM）：把主窗口抓一张快照，以它自己的中心从 0.72 倍
   瞬间放大回原位，放大结束时和真实窗口严丝合缝 —— 就是「那个画面
   瞬间放大，形成加载完的界面」。

实现要点（都是踩过的坑）：

* **裁剪与平移的顺序不能反**。``QPainter.setClipPath`` 用的是**调用时**
  的世界变换：先 ``translate`` 再 ``setClipPath``，裁剪区会跟着内容一起
  平移，等于没裁 —— 画面会完整出现两次而不是被切开。所以顺序必须是
  「先 setClipPath 固定刀痕，再 translate 让内容错开」。
* **裁剪路径必须是平行四边形**，不能是三角形。三角形顶点朝法线收成
  一点，在屏幕范围内退化成一条射线，裁剪等于没裁。
* **缝隙里要露出的是实时画面**，不是快照。BootScreen 铺在整屏上，
  加载画面是「不透明的品牌层」，裂缝处不画任何东西，下面的主窗口
  自然透出来。
* **放大阶段不要隐藏整个窗口**。隐藏再显示会让任务栏闪一下、焦点
  跳走。只隐藏窗口里的内容（壁纸层 + Root），窗口本身始终在，
  动画结束时用像素完全一致的快照换回来，看不出接缝。
"""

from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QWidget

from . import theme

# 状态
LOADING = 0
SLASH = 1
ZOOM = 2
DONE = 3

# 刀光方向：左上 -> 右下，略平一点，像一道斜斩
_SLASH_DEG = -22.0

# 劈开两半的最大缝宽（像素）
_MAX_GAP = 150.0
# 放大阶段程序画面的起始缩放
_ZOOM_FROM = 0.72


class BootScreen(QWidget):
    """全屏无边框的启动动画层。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        # 动画期间不接收鼠标事件，避免挡住下面的界面
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.NoFocus)

        self._state = LOADING
        self._t = 0.0            # 当前状态内的时间轴 0~1
        self._elapsed = 0.0      # 启动动画已进行的总时长（毫秒）
        self._started = False
        self._ready = False       # 主窗口是否已就绪
        self._min_shown = 900.0   # 最短展示时长（毫秒）

        self._logo = QPixmap()
        self._scene_pm = QPixmap()           # 加载画面离屏快照（碎片用）
        self._win_pix: QPixmap | None = None  # 真实程序窗口快照
        self._win_rect = QRectF()            # 主窗口在「本层」坐标系里的位置
        self._target: QWidget | None = None

        self._font = QFont(theme.FONT.strip('"'))
        self._bold = QFont(theme.DISPLAY.strip('"'))

        self._timer = QTimer(self)
        self._timer.setInterval(16)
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
        """显示动画层并开始计时。"""
        screen = self.screen()
        if screen is None:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            screen = app.primaryScreen() if app else None
        if screen is not None:
            self.setGeometry(screen.geometry())
        self.show()
        self.raise_()
        self._started = True
        self._timer.start()

    def set_target(self, win: QWidget | None) -> None:
        """登记真实主窗口：放大阶段要抓它的画面。"""
        self._target = win

    def mark_ready(self) -> None:
        """主窗口就绪：等最短展示时间到了就演劈砍。"""
        self._ready = True

    def stop(self) -> None:
        self._timer.stop()
        self._state = DONE
        self._restore_target()
        self.hide()

    # ------------------------------------------------------------------
    def _tick(self) -> None:
        dt = 0.016
        self._elapsed += dt * 1000.0
        self._t += dt

        if self._state == LOADING:
            # 主窗口就绪且已展示够时间 → 进入劈砍
            if self._ready and self._elapsed >= self._min_shown:
                self._state = SLASH
                self._t = 0.0
            self.update()
            return

        if self._state == SLASH:
            self._t += dt / 0.66          # 劈砍 660ms
            if self._t >= 1.0:
                self._state = ZOOM
                self._t = 0.0
                self._enter_zoom()
            self.update()
            return

        if self._state == ZOOM:
            self._t += dt / 0.46          # 放大 460ms
            if self._t >= 1.0:
                self._state = DONE
                self._timer.stop()
                self._restore_target()
                self.hide()
                return
            self.update()
            return

    # ------------------------------------------------------------------
    # 与真实窗口的交接
    # ------------------------------------------------------------------
    def _enter_zoom(self) -> None:
        """进入放大阶段：抓快照，并把真实窗口的内容藏起来。

        藏的是**内容**（壁纸层 + Root），不是窗口本身 ——
        隐藏窗口会让任务栏闪一下、焦点跳走，用户体验很差。
        """
        if self._target is None:
            return
        try:
            pm = self._target.grab()
            if not pm.isNull():
                self._win_pix = pm
            geo = self._target.frameGeometry()
            # 换算到本层坐标系：本层覆盖整屏，主窗口是其中的一个矩形
            self._win_rect = QRectF(geo).translated(-self.geometry().topLeft())
        except Exception:
            self._win_pix = None
        self._set_target_content(False)

    def _set_target_content(self, visible: bool) -> None:
        if self._target is None:
            return
        setter = getattr(self._target, "set_boot_content_visible", None)
        if callable(setter):
            try:
                setter(visible)
            except Exception:
                pass

    def _restore_target(self) -> None:
        self._set_target_content(True)

    # ------------------------------------------------------------------
    # 绘制
    # ------------------------------------------------------------------
    def paintEvent(self, e):
        if self._state == DONE:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        full = QRectF(self.rect())

        if self._state == LOADING:
            self._paint_loading(p, full)
        elif self._state == SLASH:
            self._paint_slash(p, full)
        else:
            self._paint_zoom(p, full)
        p.end()

    # -- 阶段 1：加载 ----------------------------------------------------
    def _paint_loading(self, p: QPainter, full: QRectF) -> None:
        self._paint_scene(p, full)
        # 呼吸光晕叠在最上层，让静止画面也有呼吸感
        c = full.center()
        pulse = 0.5 + 0.5 * math.sin(self._elapsed / 620.0)
        halo = QColor(theme.qc(theme.ACCENT))
        halo.setAlpha(int(10 + 14 * pulse))
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, 150 + 12 * pulse, 150 + 12 * pulse)
        p.restore()

    # -- 品牌画面 --------------------------------------------------------
    def _paint_scene(self, p: QPainter, full: QRectF) -> None:
        """加载阶段的完整画面：暗底 + 图标 + 标题 + 进度。"""
        bg = QColor(theme.qc(theme.BG))
        bg.setAlpha(250)
        p.fillRect(full, bg)

        c = full.center()
        # 光晕呼吸
        pulse = 0.5 + 0.5 * math.sin(self._elapsed / 620.0)
        halo = QColor(theme.qc(theme.ACCENT))
        halo.setAlpha(int(26 + 24 * pulse))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, 132 + 10 * pulse, 132 + 10 * pulse)

        self._draw_logo_circle(p, QRectF(c.x() - 84, c.y() - 96, 168, 168))

        # 标题
        self._bold.setPixelSize(22)
        self._bold.setBold(True)
        p.setFont(self._bold)
        p.setPen(theme.qc(theme.TEXT))
        p.drawText(QRectF(c.x() - 220, c.y() + 88, 440, 32),
                   Qt.AlignHCenter | Qt.AlignVCenter, "O_X 宏")

        # 状态文字
        self._font.setPixelSize(12)
        p.setFont(self._font)
        p.setPen(theme.qc(theme.TEXT3))
        p.drawText(QRectF(c.x() - 220, c.y() + 120, 440, 22),
                   Qt.AlignHCenter | Qt.AlignVCenter, "正在加载…")

        # 进度条：来回扫的一道高光，暗示「还在动」
        bw, bh = 220, 3
        bar = QRectF(c.x() - bw / 2, c.y() + 160, bw, bh)
        track = QColor(theme.qc(theme.LINE2))
        track.setAlpha(120)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(bar, 1.5, 1.5)
        pos = (math.sin(self._elapsed / 520.0) * 0.5 + 0.5)
        head = QColor(theme.qc(theme.ACCENT))
        p.setBrush(head)
        seg = 64
        x = bar.x() + pos * (bar.width() - seg)
        p.drawRoundedRect(QRectF(x, bar.y(), seg, bh), 1.5, 1.5)

    # -- 图标绘制 --------------------------------------------------------
    def _scaled_logo(self, box: QRectF) -> tuple[QPixmap, float, float]:
        """按 cover 方式缩放品牌图，返回 (pixmap, dx, dy)。"""
        side = max(box.width(), box.height())
        scaled = self._logo.scaled(int(side), int(side),
                                   Qt.KeepAspectRatioByExpanding,
                                   Qt.SmoothTransformation)
        dx = box.x() - (scaled.width() - box.width()) / 2
        dy = box.y() - (scaled.height() - box.height()) / 2
        return scaled, dx, dy

    def _draw_logo_circle(self, p: QPainter, box: QRectF) -> None:
        """把品牌图按圆形裁剪后画出来。"""
        if self._logo.isNull():
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qc(theme.ACCENT_SOFT))
            p.drawEllipse(box)
            return
        scaled, dx, dy = self._scaled_logo(box)
        p.save()
        p.setPen(Qt.NoPen)
        clip = QPainterPath()
        clip.addEllipse(box)
        p.setClipPath(clip)
        p.drawPixmap(int(dx), int(dy), scaled)
        p.restore()

    # -- 阶段 2：劈砍 ----------------------------------------------------
    def _slash_axes(self) -> tuple[float, float, float, float]:
        """返回 (dx, dy, nx, ny)：刀痕方向与法线。"""
        rad = math.radians(_SLASH_DEG)
        dx, dy = math.cos(rad), math.sin(rad)
        nx, ny = -dy, dx
        return dx, dy, nx, ny

    def _half_path(self, c: QPointF, dx: float, dy: float,
                   nx: float, ny: float, sign: float,
                   gap: float) -> QPainterPath:
        """刀痕一侧的半平面，世界坐标，不含平移。

        两条要点：

        1. 必须是**平行四边形**而不是三角形。三角形只有三条边、顶点朝
           法线方向收成一点，在屏幕范围内（远小于 R）会退化成一条射线 ——
           裁剪等于没裁，画面会完整出现两次。
        2. 边界要**沿法线让开半个缝宽**（``gap``）。两块各让开一半，
           中间才真的空出一条缝；缝里不画东西，下面的真实程序就透了出来。
           边界是斜着「平移」出来的，不是简单的半平面，所以用
           「过刀痕线上的两点 + 沿法线偏移」的四点构造。
        """
        R = 4200.0
        # 缝的中心线就是刀痕线；边界往两侧各退 gap/2
        off = gap * 0.5 * sign
        a = QPointF(c.x() - dx * R, c.y() - dy * R)
        b = QPointF(c.x() + dx * R, c.y() + dy * R)
        # 把刀痕线整体沿法线推 off，再沿刀痕方向拉成平行四边形
        p0 = QPointF(a.x() + nx * off, a.y() + ny * off)
        p1 = QPointF(b.x() + nx * off, b.y() + ny * off)
        path = QPainterPath()
        path.moveTo(p0)
        path.lineTo(p1)
        path.lineTo(p1 + QPointF(nx * R * sign, ny * R * sign))
        path.lineTo(p0 + QPointF(nx * R * sign, ny * R * sign))
        path.closeSubpath()
        return path

    def _paint_slash(self, p: QPainter, full: QRectF) -> None:
        t = self._t
        c = full.center()
        dx, dy, nx, ny = self._slash_axes()

        # 刀光先沿刀痕线划过去（0~0.55），划完再裂开（0.55~1）
        span = full.width() + full.height()
        sweep = min(1.0, t / 0.55)
        travel = -0.15 + 1.30 * _ease_out(sweep)
        bx = c.x() + dx * (span * (travel - 0.5))
        by = c.y() + dy * (span * (travel - 0.5))

        # 裂缝张开：刀光划完之后才开始
        grow = max(0.0, (t - 0.5) / 0.5)
        gap = _MAX_GAP * _ease_out(grow)

        # 上：被劈开的两半加载画面。
        # 关键：裂缝那一条**什么都不画**，于是下面的真实程序透出来。
        self._paint_fragments(p, full, dx, dy, nx, ny, gap, 1.0)

        # 缝边高光
        if gap > 1.0:
            edge = QColor(255, 255, 255, int(180 * min(1.0, gap / 50.0)))
            p.setPen(QPen(edge, 1.6, Qt.SolidLine, Qt.RoundCap))
            half_len = 900.0
            for sign in (1.0, -1.0):
                ox = nx * gap * 0.5 * sign
                oy = ny * gap * 0.5 * sign
                p.drawLine(QPointF(c.x() + ox - dx * half_len,
                                   c.y() + oy - dy * half_len),
                           QPointF(c.x() + ox + dx * half_len,
                                   c.y() + oy + dy * half_len))

        # 刀光本身
        self._draw_blade(p, bx, by, dx, dy, t)

    def _paint_fragments(self, p: QPainter, full: QRectF,
                         dx: float, dy: float, nx: float, ny: float,
                         gap: float, alpha: float) -> None:
        """把加载画面沿刀痕切成两半，中间空出一条缝。

        顺序很关键：**先 setClipPath 固定裁剪区，再 translate 让内容错开**。
        反过来的话裁剪路径会跟着平移一起动，等于没裁 —— 画面会完整地
        出现两次而不是被切开。
        """
        if self._scene_pm.isNull():
            self._render_scene_pm(full.size())
        c = full.center()
        # 错位：两块各往外挪一点，制造「被撬开」的立体感
        shift = gap * 0.10
        for sign in (1.0, -1.0):
            p.save()
            # 裁剪固定在世界坐标：此时还没有任何平移
            p.setClipPath(self._half_path(c, dx, dy, nx, ny, sign, gap))
            # 内容再平移 —— 裁剪区不动，于是画面被真的「错开」了
            p.translate(nx * shift * sign, ny * shift * sign)
            p.setOpacity(alpha)
            p.drawPixmap(0, 0, self._scene_pm)
            p.restore()

    def _render_scene_pm(self, size) -> None:
        """把加载画面预渲染成一张位图：碎片阶段只做裁剪平移，不再重画。"""
        w = max(1, int(size.width()))
        h = max(1, int(size.height()))
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        self._paint_scene(p, QRectF(0, 0, w, h))
        p.end()
        self._scene_pm = pm

    def _draw_blade(self, p: QPainter, cx: float, cy: float,
                    dx: float, dy: float, t: float) -> None:
        """刀光：一道带辉光的斜线。"""
        span = 1500.0
        x1, y1 = cx - dx * span, cy - dy * span
        x2, y2 = cx + dx * span, cy + dy * span

        glow = QColor(255, 255, 255)
        glow.setAlpha(int(215 * _ease_out(min(1.0, t * 1.3))))
        p.setPen(QPen(glow, 5.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        core = QColor(theme.qc(theme.ACCENT))
        p.setPen(QPen(core, 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # 刀口附近的柔光
        grad = QLinearGradient(QPointF(cx - dx * 150, cy - dy * 150),
                               QPointF(cx + dx * 150, cy + dy * 150))
        a = QColor(theme.qc(theme.ACCENT))
        a.setAlpha(0)
        b = QColor(theme.qc(theme.ACCENT))
        b.setAlpha(int(130 * _ease_out(min(1.0, t * 1.2))))
        grad.setColorAt(0.0, a)
        grad.setColorAt(0.5, b)
        grad.setColorAt(1.0, a)
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    # -- 阶段 3：放大成形 ------------------------------------------------
    def _paint_zoom(self, p: QPainter, full: QRectF) -> None:
        t = self._t
        dx, dy, nx, ny = self._slash_axes()
        c = full.center()

        # 程序画面：以它自己的中心从 0.72 瞬间放大到 1.0
        if self._win_pix is not None and not self._win_pix.isNull():
            k = _ZOOM_FROM + (1.0 - _ZOOM_FROM) * _ease_out_quint(t)
            wc = self._win_rect.center()
            p.save()
            p.translate(wc.x(), wc.y())
            p.scale(k, k)
            p.translate(-wc.x(), -wc.y())
            p.drawPixmap(self._win_rect.topLeft(), self._win_pix)
            p.restore()

        # 加载碎片继续往外飞并淡出，缝同时合拢
        gap = _MAX_GAP * (1.0 - _ease_out(t))
        self._paint_fragments(p, full, dx, dy, nx, ny, gap, 1.0 - t)

        # 刀光余韵：一条快速淡出的光线
        if t < 0.45:
            alpha = int(190 * (1.0 - t / 0.45))
            pen = QColor(255, 255, 255)
            pen.setAlpha(alpha)
            p.setPen(QPen(pen, 4.0, Qt.SolidLine, Qt.RoundCap))
            span = 1700.0
            p.drawLine(QPointF(c.x() - dx * span, c.y() - dy * span),
                       QPointF(c.x() + dx * span, c.y() + dy * span))


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_out_quint(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 5
