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

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRegion,
)
from PySide6.QtWidgets import QWidget

from . import __version__, i18n, theme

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
_ZOOM_FROM = 0.93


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
        self._min_shown = 760.0   # 最短展示时长（毫秒）：主窗就绪即收尾，不硬等
        self._clock = QElapsedTimer()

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
        self._clock.start()
        self._timer.start()
        # 劈砍阶段要用整屏加载画面当碎片底图：在加载动画的空档里先渲染好，
        # 避免进入 SLASH 那一帧才同步渲染整屏（掉一帧）。
        QTimer.singleShot(60, self._warm_scene)

    def _warm_scene(self) -> None:
        if self._state == LOADING and self._scene_pm.isNull() and self.width() > 0:
            try:
                self._render_scene_pm(QRectF(self.rect()).size())
            except Exception:
                pass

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
        # 用真实帧间隔驱动时间轴：慢机器上不会把动画拖成慢动作，
        # 高刷屏上也不会白跑多余的帧。
        dt = min(0.05, max(0.001, self._clock.restart() / 1000.0))
        self._elapsed += dt * 1000.0
        self._t += dt

        if self._state == LOADING:
            # 主窗口就绪且已展示够时间 → 进入劈砍
            if self._ready and self._elapsed >= self._min_shown:
                self._ensure_win_rect()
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
        self._ensure_win_rect()
        try:
            pm = self._target.grab()
            if not pm.isNull():
                self._win_pix = pm
        except Exception:
            self._win_pix = None
        self._set_target_content(False)

    def _ensure_win_rect(self) -> None:
        """把主窗口矩形换算到本层坐标系（本层覆盖整屏）。"""
        if self._target is None or not self._win_rect.isEmpty():
            return
        try:
            geo = self._target.frameGeometry()
            if geo.isValid():
                self._win_rect = QRectF(geo).translated(-self.geometry().topLeft())
        except Exception:
            pass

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
        # 呼吸光晕已画在 _paint_scene 里；这里只负责按时间轴重绘
        # （paintEvent 每次都会调 _paint_loading，光晕随 _elapsed 呼吸）。

    # -- 品牌画面 --------------------------------------------------------
    def _paint_scene(self, p: QPainter, full: QRectF,
                     elapsed: float | None = None) -> None:
        """加载阶段：一张编辑式启动扉页，而非一个孤零零的图标。

        版式：四角元信息 + 细裁切线 + 环绕旋转的墨色圆环 + 用户品牌照片
        + 宋体大字 + 有呼吸的加载线。elapsed 传 None 用当前时间；
        预渲染碎片底图时传固定值，避免把「刚淡入到一半」的画面切碎。
        """
        t = float(self._elapsed if elapsed is None else elapsed)
        w, h = full.width(), full.height()
        c = full.center()
        intro = _ease_out(min(1.0, t / 420.0))
        late = _ease_out(min(1.0, max(0.0, (t - 80.0) / 420.0)))
        bg = QColor(theme.qc(theme.BG))
        bg.setAlpha(252)
        p.fillRect(full, bg)

        # ---- 极淡的同心圆：给中心一个「工作台」的空间感 -----------------
        p.setBrush(Qt.NoBrush)
        for r, a in ((238, 18), (322, 12), (430, 7), (570, 4)):
            ring = QColor(theme.qc(theme.TEXT))
            ring.setAlpha(a + int(8 * intro))
            p.setPen(QPen(ring, 1.0))
            p.drawEllipse(QPointF(c.x(), c.y() - 44.0), r, r)

        # ---- 四角裁切线：像印刷打样一样，让整屏不是空白 -----------------
        p.setPen(QPen(theme.with_alpha(theme.LINE2, 150), 1.0))
        ax, ay = 280.0 * intro + 20, 222.0 * intro + 20
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            x = c.x() + sx * ax
            y = c.y() - 42 + sy * ay
            p.drawLine(QPointF(x - 7, y), QPointF(x + 7, y))
            p.drawLine(QPointF(x, y - 7), QPointF(x, y + 7))

        # ---- 顶部元信息 + 一条长出来的细线 ------------------------------
        self._font.setPixelSize(11)
        self._font.setWeight(QFont.Normal)
        self._font.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        p.setFont(self._font)
        p.setPen(theme.qc(theme.TEXT3))
        margin = 54.0
        p.drawText(QRectF(margin, 40, w - 2 * margin, 20),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   "O_X   /   LOCAL MACRO STUDIO")
        p.drawText(QRectF(margin, 40, w - 2 * margin, 20),
                   Qt.AlignRight | Qt.AlignVCenter, f"v{__version__}")
        line_y = 70.0
        p.setPen(QPen(theme.with_alpha(theme.LINE2, 170), 1.0))
        p.drawLine(QPointF(margin, line_y),
                   QPointF(margin + (w - 2 * margin) * intro, line_y))

        # ---- 底部元信息：本地运行承诺 + 状态编号 -------------------------
        p.setPen(theme.qc(theme.TEXT3))
        base_y = h - 52.0
        p.drawText(QRectF(margin, base_y, w - 2 * margin, 20),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   i18n.t("本机运行 · 数据不上传"))
        p.drawText(QRectF(margin, base_y, w - 2 * margin, 20),
                   Qt.AlignRight | Qt.AlignVCenter,
                   "LOCAL WORKSPACE   ·   001")

        # ---- 中心标识：圆角照片 + 旋转弧线 + 轨道点 ---------------------
        p.save()
        p.setOpacity(late)
        logo_side = 108.0
        logo_rect = QRectF(c.x() - logo_side / 2, c.y() - 192.0,
                           logo_side, logo_side)
        orbit = logo_rect.adjusted(-18, -18, 18, 18)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.with_alpha(theme.LINE2, 255), 1.0))
        p.drawEllipse(orbit)
        # 两段绕圈走的圆弧：不用渐变、不发光，只靠运动表达「正在启动」
        arc_color = QColor(theme.qc(theme.ACCENT))
        p.setPen(QPen(arc_color, 2.0, Qt.SolidLine, Qt.RoundCap))
        start = int((t / 1000.0 * 68.0) % 360.0 * 16)
        p.drawArc(orbit, start, 64 * 16)
        p.drawArc(orbit, start + 180 * 16, 18 * 16)
        ang = math.radians((t / 1000.0 * 68.0 - 90.0))
        p.setPen(Qt.NoPen)
        p.setBrush(arc_color)
        p.drawEllipse(QPointF(orbit.center().x() + math.cos(ang) * orbit.width() / 2,
                              orbit.center().y() + math.sin(ang) * orbit.height() / 2),
                      3.2, 3.2)
        self._draw_logo_rounded(p, logo_rect, 28.0)
        p.restore()

        # ---- 宋体字标：从下方 8px 轻轻升起 -----------------------------
        p.save()
        p.setOpacity(late)
        self._bold = QFont(theme.DISPLAY.strip('"'))
        self._bold.setPixelSize(56)
        self._bold.setWeight(QFont.DemiBold)
        self._bold.setLetterSpacing(QFont.AbsoluteSpacing, 1.5)
        p.setFont(self._bold)
        p.setPen(theme.qc(theme.TEXT))
        rise = 8.0 * (1.0 - late)
        p.drawText(QRectF(c.x() - 320, c.y() - 40 + rise, 640, 72),
                   Qt.AlignHCenter | Qt.AlignVCenter, "O_X 宏")

        self._font.setPixelSize(12)
        self._font.setLetterSpacing(QFont.AbsoluteSpacing, 2.4)
        self._font.setWeight(QFont.Normal)
        p.setFont(self._font)
        p.setPen(theme.qc(theme.TEXT3))
        p.drawText(QRectF(c.x() - 260, c.y() + 34 + rise, 520, 22),
                   Qt.AlignHCenter | Qt.AlignVCenter, i18n.t("本地宏工作室"))

        # 字标下方的一截墨线
        p.setPen(QPen(theme.qc(theme.TEXT), 2.0, Qt.SolidLine, Qt.RoundCap))
        line_w = 28.0 * intro
        p.drawLine(QPointF(c.x() - line_w / 2, c.y() + 68),
                   QPointF(c.x() + line_w / 2, c.y() + 68))
        p.restore()

        # ---- 加载线 + 有节律地吐字的说明 -------------------------------
        p.save()
        p.setOpacity(_ease_out(min(1.0, max(0.0, (t - 180.0) / 420.0))))
        bw, bh = 300.0, 2.0
        bar = QRectF(c.x() - bw / 2, c.y() + 112.0, bw, bh)
        track = QColor(theme.qc(theme.LINE2))
        track.setAlpha(120)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(bar, bh / 2, bh / 2)
        phase = (t / 1000.0) * 1.65
        pos = 0.5 - 0.5 * math.cos(phase)        # 0..1 平滑往返，不硬折返
        seg = 86.0
        x = bar.x() + pos * (bar.width() - seg)
        p.setBrush(theme.qc(theme.ACCENT))
        p.drawRoundedRect(QRectF(x, bar.y(), seg, bh), bh / 2, bh / 2)

        self._font.setPixelSize(12)
        self._font.setLetterSpacing(QFont.AbsoluteSpacing, 0.8)
        p.setFont(self._font)
        p.setPen(theme.qc(theme.TEXT2))
        dots = "·" * (1 + int(t / 330.0) % 3)
        p.drawText(QRectF(c.x() - 260, bar.bottom() + 16, 520, 22),
                   Qt.AlignHCenter | Qt.AlignVCenter,
                   i18n.t("正在整理你的工作台") + "  " + dots)
        p.restore()

    def _draw_logo_rounded(self, p: QPainter, box: QRectF, radius: float) -> None:
        """圆角方形品牌照片（与顶栏、AI 头像同一种裁切）。"""
        if self._logo.isNull():
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qc(theme.INSET))
            p.drawRoundedRect(box, radius, radius)
            return
        scaled, dx, dy = self._scaled_logo(box)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(box, radius, radius)
        p.setClipPath(clip)
        p.drawPixmap(int(dx), int(dy), scaled)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.with_alpha(theme.LINE2, 220), 1.0))
        p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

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
        self._paint_fragments(p, full, dx, dy, nx, ny, gap, 1.0)
        # 缝只在主窗口矩形里露出实时界面，其余部分补回加载底图
        self._paint_gap_cover(p, full, c, dx, dy, nx, ny, gap)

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

    def _gap_path(self, c: QPointF, dx: float, dy: float, nx: float, ny: float,
                  gap: float) -> QPainterPath:
        """刀痕缝隙：两条平行边界线夹出的带状区域。"""
        R = 4200.0
        a = QPointF(c.x() - dx * R, c.y() - dy * R)
        b = QPointF(c.x() + dx * R, c.y() + dy * R)
        h = gap * 0.5
        path = QPainterPath()
        path.moveTo(a.x() - nx * h, a.y() - ny * h)
        path.lineTo(b.x() - nx * h, b.y() - ny * h)
        path.lineTo(b.x() + nx * h, b.y() + ny * h)
        path.lineTo(a.x() + nx * h, a.y() + ny * h)
        path.closeSubpath()
        return path

    def _paint_gap_cover(self, p: QPainter, full: QRectF, c: QPointF,
                         dx: float, dy: float, nx: float, ny: float,
                         gap: float) -> None:
        """缝在主窗口之外的部分继续画加载底图。

        之前整条斜缝都透明，主窗以外的区域会漏出桌面图标，看起来像花屏。
        这里只让主窗口矩形那一段透出实时界面。
        """
        if gap <= 0.5 or self._scene_pm.isNull():
            return
        gp = self._gap_path(c, dx, dy, nx, ny, gap)
        region = QRegion(gp.toFillPolygon().toPolygon())
        win = self._win_rect.toRect()
        if win.isValid() and not win.isEmpty():
            region = region.subtracted(QRegion(win))
        p.save()
        p.setClipRegion(region)
        p.drawPixmap(0, 0, self._scene_pm)
        p.restore()

    def _render_scene_pm(self, size) -> None:
        """把加载画面预渲染成一张位图：碎片阶段只做裁剪平移，不再重画。"""
        w = max(1, int(size.width()))
        h = max(1, int(size.height()))
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        # 固定取完成态：否则 60ms 时截到的只是淡入中的半成品，
        # 劈开时碎片会突然变淡/缺字。
        self._paint_scene(p, QRectF(0, 0, w, h), elapsed=1400.0)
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
        c = full.center()

        # 不再把带字的加载残片叠到新界面上（那是之前双影/糊字的来源）。
        # 这一段只做三件事：纯色幕布 → 主窗从 0.94 放大归位 → 幕布淡出。
        fade = _ease_out(min(1.0, max(0.0, (t - 0.58) / 0.42)))
        bg = QColor(theme.qc(theme.BG))
        bg.setAlpha(int(255 * (1.0 - fade)))
        p.fillRect(full, bg)

        if self._win_pix is not None and not self._win_pix.isNull():
            k = _ZOOM_FROM + (1.0 - _ZOOM_FROM) * _ease_out_quint(t)
            wc = self._win_rect.center()
            # 快照外一圈极细的强调色描边：让「放大归位」有可读的轮廓，
            # 也不会盖住任何文字。随窗口一起缩放，结束前淡掉。
            rim = QColor(theme.qc(theme.ACCENT))
            rim.setAlpha(int(80 * (1.0 - _ease_out(t))))
            p.save()
            p.translate(wc.x(), wc.y())
            p.scale(k, k)
            p.translate(-wc.x(), -wc.y())
            r = self._win_rect.adjusted(2, 2, -2, -2)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(rim, 2.0))
            p.drawRoundedRect(r, theme.R_WINDOW, theme.R_WINDOW)
            p.drawPixmap(self._win_rect.topLeft(), self._win_pix)
            p.restore()

        # 结束时留一道 1px 的细白线在窗口轮廓上，随幕布一起消失
        if t > 0.2:
            alpha = int(70 * (1.0 - _ease_out(t)))
            p.setPen(QPen(QColor(255, 255, 255, alpha), 1.0))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(self._win_rect.adjusted(0.5, 0.5, -0.5, -0.5),
                              theme.R_WINDOW, theme.R_WINDOW)


def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_out_quint(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 5
