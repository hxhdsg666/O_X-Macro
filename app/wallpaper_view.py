# -*- coding: utf-8 -*-
"""壁纸渲染层：铺在主窗口最底层的图片 / GIF / 视频画面。

对齐原插件 dsh-wallpaper-engine 的播放与外观能力，用 Qt 原生实现：
- 静态图 / GIF：QPixmap / QMovie
- 视频：QMediaPlayer + QGraphicsVideoItem（Qt 场景内直接绘制，不产生原生 HWND，
  也不在 GUI 线程逐帧 toImage 4K 位图，彻底解决高分辨率壁纸卡顿）
- 切换动画：cut / fade / slide（左右上下）
- 外观：不透明度、壁纸模糊、亮度/对比度/饱和度、水平镜像、填充模式
- 遮挡暂停 / 失焦暂停 / 启动暂停
- 本机 Wallpaper Engine 项目识别后的媒体 / 预览图播放

层次结构（从下到上）：stage(canvas/video_view + blur) → veil(亮度遮罩)。
opacity 挂在 stage，blur 挂在 canvas/video_view，两者不冲突：
QGraphicsEffect 一个部件只能挂一个，所以用父/子两层分开。

这层是主窗口的子控件，永远 lower() 到底；开关壁纸只切自身可见性，
不销毁控件，避免换肤/重建时抖动。停用壁纸时先立刻隐藏并延后 stop()，
保证「正在播放视频时点停用」不会卡住 GUI 主线程。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QEvent, QPoint, QPointF, QPropertyAnimation,
    QRectF, Qt, QTimer, QUrl, QSizeF, Signal,
)
from PySide6.QtGui import QImage, QMovie, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import (
    QApplication, QGraphicsBlurEffect, QGraphicsOpacityEffect,
    QGraphicsScene, QGraphicsView, QLabel, QStackedLayout, QVBoxLayout, QWidget,
)

from .core import wallpaper

try:
    import ctypes
    from ctypes import wintypes
except Exception:                     # pragma: no cover - 平台分支
    ctypes = None                     # type: ignore[assignment]
    wintypes = None                   # type: ignore[assignment]

try:
    # 不用 QVideoWidget：Windows 上它是原生 HWND，会盖住整个 Qt 界面。
    # QGraphicsVideoItem 只在 QGraphicsScene 里绘制，无 HWND、无逐帧 Python 回调。
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
    _MEDIA = True
except Exception:                     # noqa: BLE001 - 打包可能没带多媒体模块
    QMediaPlayer = QAudioOutput = QGraphicsVideoItem = None  # type: ignore
    _MEDIA = False


class WallpaperLayer(QWidget):
    """主窗口底层壁纸。状态从 wallpaper.load() 读，改完调 apply()。"""

    error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("WallpaperLayer")
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setVisible(False)

        self._cfg = wallpaper.load()
        self._current = ""
        self._kind = ""
        self._source: QPixmap | None = None      # 原始 pixmap（未调色）
        self._tuned: QPixmap | None = None       # 调色后缓存
        self._movie: QMovie | None = None
        self._player = None
        self._audio = None
        self._video_item = None
        self._user_paused = False
        self._watching_window = False
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._last_restart_ms = -1000
        # 停用壁纸时延后 stop()，用代号取消已经过期的停止动作
        self._stop_gen = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # stage 承载 opacity；画布/视频在子布局里各自挂 blur
        self.stage = QWidget()
        self.stage.setObjectName("WallpaperStage")
        stage_lay = QStackedLayout(self.stage)
        stage_lay.setStackingMode(QStackedLayout.StackAll)
        stage_lay.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.stage, 1)

        self.canvas = QLabel()
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.canvas.setAttribute(Qt.WA_OpaquePaintEvent, True)
        stage_lay.addWidget(self.canvas)

        self.video_view = QGraphicsView(self.stage)
        self.video_view.setFrameShape(QGraphicsView.NoFrame)
        self.video_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.video_view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.video_view.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.video_view.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.video_view.hide()
        self.video_scene = QGraphicsScene(self.video_view)
        self.video_view.setScene(self.video_scene)
        stage_lay.addWidget(self.video_view)

        if _MEDIA:
            try:
                self._player = QMediaPlayer(self)
                self._audio = QAudioOutput(self)
                self._audio.setVolume(0)
                self._player.setAudioOutput(self._audio)
                self._video_item = QGraphicsVideoItem()
                self._video_item.nativeSizeChanged.connect(self._layout_video_item)
                self.video_scene.addItem(self._video_item)
                self._player.setVideoOutput(self._video_item)
                self._player.errorOccurred.connect(self._on_media_error)
                # 老版本 Qt 没有 loops 属性，靠状态回调兜底重播；
                # 回调里绝不直接 stop/seek，全部投递到下一轮事件循环，避免重入死锁。
                try:
                    self._player.mediaStatusChanged.connect(self._on_media_status)
                except Exception:
                    pass
            except Exception:            # noqa: BLE001
                self._player = None
                self._audio = None
                self._video_item = None

        # 亮度遮罩：独立一层，不进 stage（否则被 opacity 一起淡掉）
        self.veil = QWidget()
        self.veil.setObjectName("WallpaperVeil")
        self.veil.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        root.addWidget(self.veil)

        self._opacity_eff = QGraphicsOpacityEffect(self.stage)
        self.stage.setGraphicsEffect(self._opacity_eff)
        self._blur = QGraphicsBlurEffect(self)

        self._rotation = QTimer(self)
        self._rotation.timeout.connect(self.next)

        self._switch_timer = QTimer(self)
        self._switch_timer.setSingleShot(True)

    # ------------------------------------------------------------------
    # 配置与生命周期
    # ------------------------------------------------------------------
    def apply(self, cfg: dict | None = None) -> None:
        """读配置并刷新画面，外部改设置后的统一入口。"""
        self._cfg = dict(cfg or wallpaper.load())
        c = self._cfg
        self._user_paused = bool(c.get("startPaused"))
        self._watch_window()
        # 壁纸库被清空 / 当前壁纸被隐藏或文件被删掉时，必须立刻停掉播放器。
        current = str(c.get("current") or "")
        visible = wallpaper.visible_library(c)
        usable = bool(current) and current in visible and Path(current).is_file()
        enabled = bool(c.get("enabled")) and usable
        self.setVisible(enabled)
        if not enabled:
            # 先隐藏 + 延后 stop()，让「停用」点击立刻返回、界面立即响应
            self._stop_video(deferred=True)
            self._stop_movie()
            self._rotation.stop()
            if current and not usable:
                try:
                    wallpaper.update(current="", enabled=False)
                    c["current"] = ""
                    c["enabled"] = False
                except Exception:
                    pass
            return
        self._render(current)
        self._apply_blur(c)
        self._apply_opacity(c)
        self._apply_audio(c)
        self._apply_loop()
        self._apply_veil(c)
        self._sync_rotation(c)
        self._apply_pause_policy(c)

    def _sync_rotation(self, c: dict) -> None:
        if c.get("rotationEnabled") and len(wallpaper.visible_library(c)) > 1:
            sec = max(1, int(c.get("rotationInterval") or 30))
            self._rotation.start(sec * 1000)
        else:
            self._rotation.stop()

    def next(self) -> None:
        nxt = wallpaper.next_wallpaper(self._cfg, self._current)
        if nxt:
            self.show_wallpaper(nxt)

    def show_wallpaper(self, path: str) -> None:
        """切换壁纸：按配置过场，并写回 current。"""
        if not path or not Path(path).exists():
            self.error.emit(f"壁纸文件不存在：{path}")
            return
        prev = self._current
        self._current = path
        self._cfg["current"] = path
        wallpaper.update(current=path)

        kind = str(self._cfg.get("switchTransition") or "cut")
        if not prev or kind == "cut" or not self.isVisible():
            self._render(path)
            return
        self._animate_switch(path, kind)

    def _animate_switch(self, path: str, kind: str) -> None:
        speed = str(self._cfg.get("switchTransitionSpeed") or "normal")
        ms = {"slow": 700, "normal": 380, "fast": 180}.get(speed, 380)

        if kind == "slide":
            d = str(self._cfg.get("switchTransitionDir") or "left")
            dx, dy = {"left": (-48, 0), "right": (48, 0),
                      "up": (0, -48), "down": (0, 48)}.get(d, (-48, 0))
            base = self.stage.pos()
            pos = QPropertyAnimation(self.stage, b"pos", self)
            pos.setDuration(ms)
            pos.setEasingCurve(QEasingCurve.InOutQuad)
            pos.setStartValue(base)
            pos.setEndValue(QPoint(base.x() + dx, base.y() + dy))
            pos.start()
            try:
                self._switch_timer.timeout.disconnect()
            except (TypeError, RuntimeError):
                pass
            self._switch_timer.timeout.connect(lambda: self.stage.move(base))
            self._switch_timer.start(ms)
            self._render(path)
            return

        # fade：淡出→换图→淡入（满不透明时特效被摘掉了，先重建挂回来）
        eff = self._ensure_opacity_effect()
        if self.stage.graphicsEffect() != eff:
            self.stage.setGraphicsEffect(eff)
        out = QPropertyAnimation(eff, b"opacity", self)
        out.setDuration(max(80, ms // 2))
        out.setStartValue(max(0.05, float(self._opacity_eff.opacity())))
        out.setEndValue(0.05)
        out.finished.connect(lambda: self._render(path))
        out.finished.connect(lambda: self._fade_in(ms // 2))
        out.start()

    def _fade_in(self, ms: int) -> None:
        target = int(self._cfg.get("wallpaperOpacity") or 100) / 100.0
        a = QPropertyAnimation(self._ensure_opacity_effect(), b"opacity", self)
        a.setDuration(ms)
        a.setStartValue(0.05)
        a.setEndValue(max(0.05, target))
        a.finished.connect(lambda: self._apply_opacity(self._cfg))
        a.start()

    # ------------------------------------------------------------------
    # 画面渲染
    # ------------------------------------------------------------------
    def _render(self, path: str) -> None:
        if not path:
            return
        # 幂等：同一张壁纸重复 apply（改个轮播间隔、拖一下遮罩滑块）
        # 不该重开视频文件。setSource 会让 QMediaPlayer 重新打开并解码，
        # 大视频上就是几百毫秒的白卡。
        if path == getattr(self, "_render_path", None) and self._rendered_ok:
            return
        self._render_path = path
        self._rendered_ok = False
        self._stop_video()
        self._stop_movie()
        self._kind = wallpaper.kind_of(path)
        try:
            if self._kind == "video":
                if self._player is None or self._video_item is None:
                    self.error.emit("视频组件不可用，无法播放该壁纸")
                    return
                self.canvas.hide()
                self.canvas.clear()
                self._source = None
                self._tuned = None
                self.video_view.show()
                self._player.setSource(QUrl.fromLocalFile(path))
                self._player.setPlaybackRate(float(self._cfg.get("playbackRate") or 1))
                self._apply_loop()
                self._layout_video_item()
                if bool(self._cfg.get("startPaused")):
                    self._player.pause()
                else:
                    self._player.play()
            elif self._kind == "gif":
                self.video_view.hide()
                self.canvas.show()
                self._movie = QMovie(path)
                self.canvas.setMovie(self._movie)
                self._apply_loop()
                if bool(self._cfg.get("startPaused")):
                    self._movie.stop()
                else:
                    self._movie.start()
            else:
                self.video_view.hide()
                self.canvas.show()
                pm = QPixmap(path)
                if pm.isNull():
                    self.error.emit(f"图片无法解码：{Path(path).name}")
                    return
                self._source = pm
                self._tuned = None
                self._repaint_pixmap()
            # 切换可见部件后重新把 blur 挂到当前画面上
            self._apply_blur(self._cfg, force=True)
            self._apply_veil(self._cfg)
            self._rendered_ok = True
        except Exception as exc:          # noqa: BLE001
            self.error.emit(f"壁纸加载失败：{exc}")

    def _layout_video_item(self, *_args) -> None:
        """按 objectFit / flip 把视频项铺满视口，不生成任何大临时位图。"""
        if self._video_item is None:
            return
        w, h = self.video_view.width(), self.video_view.height()
        if w <= 0 or h <= 0:
            return
        ns = self._video_item.nativeSize()
        iw = ns.width() if ns.isValid() and ns.width() > 0 else w
        ih = ns.height() if ns.isValid() and ns.height() > 0 else h
        fit = str(self._cfg.get("objectFit") or "cover")
        if fit == "stretch":
            ratio = None
            dw, dh = float(w), float(h)
        else:
            ratio = (min(w / iw, h / ih) if fit == "contain"
                     else max(w / iw, h / ih))
            dw, dh = iw * ratio, ih * ratio
        x, y = (w - dw) / 2, (h - dh) / 2
        self._video_item.setSize(QSizeF(dw, dh))
        self._video_item.setPos(QPointF(x, y))
        # 水平镜像：绕视频项自身中心翻转，位置不变
        self._video_item.resetTransform()
        if bool(self._cfg.get("flip")):
            tr = QTransform()
            tr.translate(x + dw, y).scale(-1, 1)
            self._video_item.setTransform(tr)

    def _stop_video(self, deferred: bool = False) -> None:
        """停掉视频。

        deferred=True 用于「正在播放时点停用」：先隐藏画面、让点击立即返回，
        再在下一轮事件循环里真正 stop()，避免解码器排空把 GUI 卡住。
        """
        self._rendered_ok = False
        self._render_path = None
        self._stop_gen += 1
        if deferred:
            gen = self._stop_gen
            self.video_view.hide()
            QTimer.singleShot(24, lambda: self._do_stop_video(gen))
            return
        self._do_stop_video(self._stop_gen)

    def _do_stop_video(self, gen: int) -> None:
        if gen != self._stop_gen:
            return
        # 期间若已经重新启用同一张壁纸，就不要把新播放掐掉
        if self.isVisible() and self._kind == "video" and self._player is not None:
            if self._player.playbackState() == QMediaPlayer.PlayingState:
                return
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass

    def _stop_movie(self) -> None:
        if self._movie is not None:
            try:
                self._movie.stop()
            except Exception:
                pass
            self._movie = None

    def _tune(self, pm: QPixmap) -> QPixmap:
        """静态图调色：亮度/对比度/饱和度/镜像，带缓存。

        全部走 C++ 路径：
        - 亮度/对比度：256 级查找表 + bytes.translate，一次映射整张图；
        - 饱和度 <= 100%：灰度底上按比例叠回原图；
        - 饱和度 > 100%：Overlay 自叠加增强；
        - 镜像：QImage.mirrored（C++）。
        """
        c = self._cfg
        b = int(c.get("backgroundBrightness") or 100)
        ct = int(c.get("backgroundContrast") or 100)
        sa = int(c.get("backgroundSaturate") or 100)
        flip = bool(c.get("flip"))
        if b == 100 and ct == 100 and sa == 100 and not flip:
            return pm
        img = pm.toImage().convertToFormat(QImage.Format_RGB32)
        if img.isNull() or img.width() <= 0:
            return pm
        if b != 100 or ct != 100:
            bf, cf = b / 100.0, ct / 100.0
            tbl = bytearray(256)
            for v in range(256):
                x = ((v / 255.0 - 0.5) * cf + 0.5) * 255.0 * bf
                tbl[v] = 0 if x < 0 else (255 if x > 255 else int(x))
            tbl[255] = 255          # alpha 字节保持 255（RGB32 全不透明）
            raw = bytes(img.constBits())
            mapped = raw.translate(bytes(tbl))
            img = QImage(mapped, img.width(), img.height(),
                         QImage.Format_RGB32).copy()
        if sa != 100:
            sa = max(0, sa)
            gray = img.convertToFormat(QImage.Format_Grayscale8).convertToFormat(
                QImage.Format_RGB32)
            if sa <= 100:
                out = gray
                p = QPainter(out)
                p.setOpacity(sa / 100.0)
                p.drawImage(0, 0, img)
                p.end()
                img = out
            else:
                boost = min(1.0, (sa - 100) / 100.0)
                out = img.copy()
                p = QPainter(out)
                p.setCompositionMode(
                    QPainter.CompositionMode.CompositionMode_Overlay)
                p.setOpacity(boost)
                p.drawImage(0, 0, img)
                p.end()
                img = out
        if flip:
            img = img.mirrored(True, False)
        return QPixmap.fromImage(img)

    def _repaint_pixmap(self) -> None:
        if self._source is None:
            return
        if self._tuned is None:
            self._tuned = self._tune(self._source)
        self._fit_pixmap(self._tuned)

    def _fit_pixmap(self, pm: QPixmap) -> None:
        """按填充模式把任意来源（静态图 / GIF 静态帧）画满画布。"""
        if pm is None or pm.isNull() or self.width() <= 0 or self.height() <= 0:
            return
        fit = str(self._cfg.get("objectFit") or "cover")
        mode = Qt.KeepAspectRatio if fit == "contain" else (
            Qt.IgnoreAspectRatio if fit == "stretch" else Qt.KeepAspectRatioByExpanding)
        scaled = pm.scaled(self.width(), self.height(), mode,
                           Qt.SmoothTransformation)
        if scaled.isNull():
            return
        target = scaled
        if fit == "cover" and (scaled.width() > self.width()
                               or scaled.height() > self.height()):
            x = (scaled.width() - self.width()) // 2
            y = (scaled.height() - self.height()) // 2
            target = scaled.copy(x, y, self.width(), self.height())
        self.canvas.setPixmap(target)

    def _apply_blur(self, c: dict, force: bool = False) -> None:
        try:
            r = max(0, int(c.get("wallpaperBlur") or 0))
            target = self.video_view if self._kind == "video" else self.canvas
            key = (r, self._kind)
            # 值没变就别碰 setGraphicsEffect：它会重建整层离屏缓冲
            if not force and key == getattr(self, "_blur_key", None):
                return
            self._blur_key = key
            self._blur.setBlurRadius(r)
            self._blur.setBlurHints(QGraphicsBlurEffect.PerformanceHint)
            if target.graphicsEffect() != (self._blur if r else None):
                target.setGraphicsEffect(self._blur if r else None)
        except Exception:
            pass

    def _ensure_opacity_effect(self) -> QGraphicsOpacityEffect:
        """Qt 在 setGraphicsEffect(None) 时会删掉旧对象，再挂必须重建。"""
        if self._opacity_eff is None:
            self._opacity_eff = QGraphicsOpacityEffect(self.stage)
        return self._opacity_eff

    def _apply_opacity(self, c: dict) -> None:
        try:
            op = max(0, min(100, int(c.get("wallpaperOpacity") or 100)))
            if op == getattr(self, "_opacity_pct", -1):
                return          # 同 _apply_blur：重挂特效等于整层重绘
            self._opacity_pct = op
            # 满不透明时图形特效会把整个 stage 每帧重绘到离屏缓冲，
            # 视频壁纸因此明显掉帧；100% 时直接摘掉。
            if op >= 100:
                if self.stage.graphicsEffect() is not None:
                    self.stage.setGraphicsEffect(None)
                self._opacity_eff = None       # 旧对象已被 Qt 释放
                return
            eff = self._ensure_opacity_effect()
            eff.setOpacity(op / 100.0)
            if self.stage.graphicsEffect() != eff:
                self.stage.setGraphicsEffect(eff)
        except Exception:
            pass

    def _apply_audio(self, c: dict) -> None:
        """壁纸声音：默认静音；取消静音后按音量播放（无音轨则依旧无声）。"""
        if self._audio is None:
            return
        try:
            vol = 0 if bool(c.get("audioMuted")) else max(
                0, min(100, int(c.get("audioVolume") or 70)))
            self._audio.setVolume(vol / 100.0)
        except Exception:
            pass

    def _apply_veil(self, c: dict) -> None:
        """视频/GIF 的亮度用遮罩近似（静态图已在 _tune 里真调色）。"""
        try:
            if self._kind == "image":
                if self.veil.isVisible():
                    self.veil.hide()
                return
            b = int(c.get("backgroundBrightness") or 100)
            key = (self._kind, b)
            if key == getattr(self, "_veil_key", None) and self.veil.isVisible():
                return
            self._veil_key = key
            alpha = max(0, min(180, int(abs(100 - b) * 1.6)))
            color = "255,255,255" if b > 100 else "0,0,0"
            self.veil.setStyleSheet(
                f"QWidget#WallpaperVeil{{background:rgba({color},{alpha});}}")
            self.veil.show()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 暂停策略：遮挡 / 失焦 / 电池
    # ------------------------------------------------------------------
    def _watch_window(self) -> None:
        win = self.window()
        if win is not None and win is not self and not self._watching_window:
            win.installEventFilter(self)
            self._watching_window = True

    def eventFilter(self, obj, event) -> bool:
        if (self._watching_window and obj is self.window()
                and event.type() in (QEvent.WindowStateChange,
                                     QEvent.ActivationChange,
                                     QEvent.Show, QEvent.Hide)):
            QTimer.singleShot(0, lambda: self._apply_pause_policy(self._cfg))
        return super().eventFilter(obj, event)

    def _app_is_active(self) -> bool:
        app = QApplication.instance()
        active = app.activeWindow() if app is not None else None
        target = self.window()
        while active is not None:
            if active is target:
                return True
            active = active.parentWidget()
        return False

    @staticmethod
    def _on_battery() -> bool:
        """Windows 电源状态：ACLineStatus=0 表示用电池。读不到就当插电。"""
        if ctypes is None or wintypes is None:
            return False
        dll = getattr(ctypes, "windll", None)
        if dll is None:
            return False

        class PowerStatus(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", wintypes.BYTE),
                ("BatteryFlag", wintypes.BYTE),
                ("BatteryLifePercent", wintypes.BYTE),
                ("Reserved1", wintypes.BYTE),
                ("BatteryLifeTime", wintypes.DWORD),
                ("BatteryFullLifeTime", wintypes.DWORD),
            ]

        try:
            status = PowerStatus()
            if dll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
                return status.ACLineStatus == 0
        except Exception:
            pass
        return False

    def _apply_pause_policy(self, c: dict) -> None:
        if not bool(c.get("enabled")):
            return
        win = self.window()
        hidden = self.isHidden() or (win is not None
                                     and (win.isMinimized() or win.isHidden()))
        paused = (bool(c.get("pauseOnHidden")) and hidden) or (
            bool(c.get("pauseOnBlur")) and not self._app_is_active()) or (
            bool(c.get("pauseOnBattery")) and self._on_battery())
        if paused:
            self.pause()
        elif not self._user_paused:
            self.play()

    # ------------------------------------------------------------------
    # 播放控制
    # ------------------------------------------------------------------
    def _apply_loop(self) -> None:
        """按配置设置循环：视频用 loops，GIF 用 loopCount，老版本状态兜底。"""
        loop = bool(self._cfg.get("loopWallpaper", True))
        if self._movie is not None:
            try:
                self._movie.setLoopCount(-1 if loop else 1)
            except Exception:
                pass
        if self._player is None or not hasattr(self._player, "setLoops"):
            return
        try:
            self._player.setLoops(QMediaPlayer.Loops.Infinite if loop
                                  else QMediaPlayer.Loops.Once)
        except Exception:
            pass

    def _on_media_status(self, status) -> None:
        """兼容没有 loops 属性的 Qt：播完自动回到开头继续播。

        必须在 mediaStatusChanged 信号之外再操作播放器；
        同步 setPosition/stop 会与 QtMultimedia 后端重入，表现就是界面卡死。
        """
        if not bool(self._cfg.get("enabled")) or not self.isVisible():
            return
        if not bool(self._cfg.get("loopWallpaper", True)):
            return
        if getattr(status, "name", "") != "EndOfMedia":
            return
        if self._player is None:
            return
        if getattr(self._player, "loops", 1) == int(QMediaPlayer.Loops.Infinite):
            return                      # Qt 自己会循环，不要重复 seek
        now = self._elapsed.elapsed()
        if now - self._last_restart_ms < 300:
            # 文件被删或媒体损坏时 EndOfMedia 会高频触发，直接延后停播
            QTimer.singleShot(0, lambda: self._stop_video(deferred=True))
            self.error.emit("壁纸无法继续播放，已自动停止")
            return
        self._last_restart_ms = now
        QTimer.singleShot(0, self._restart_video)

    def _restart_video(self) -> None:
        if (not self.isVisible() or not bool(self._cfg.get("enabled"))
                or self._player is None or self._kind != "video"):
            return
        try:
            self._player.setPosition(0)
            if not self._user_paused:
                self._player.play()
        except Exception:
            self._stop_video(deferred=True)

    def play(self) -> None:
        if self._kind == "video" and self._player is not None:
            self._player.play()
        elif self._movie is not None:
            self._movie.start()

    def pause(self) -> None:
        if self._kind == "video" and self._player is not None:
            self._player.pause()
        elif self._movie is not None:
            self._movie.stop()

    def toggle(self) -> bool:
        playing = self.is_playing()
        if playing:
            self.pause()
            self._user_paused = True
        else:
            self.play()
            self._user_paused = False
        return not playing

    def pause_for_build(self) -> None:
        """构造大页面期间临时停帧，避免解码和布局重算抢 GUI 线程。"""
        try:
            self.pause()
        except Exception:
            pass

    def resume_after_build(self) -> None:
        try:
            self.play()
        except Exception:
            pass

    def is_playing(self) -> bool:
        if self._kind == "video" and self._player is not None:
            return self._player.playbackState() == QMediaPlayer.PlayingState
        return self._movie is not None and self._movie.state() == QMovie.Running

    def set_rate(self, rate: float) -> None:
        if self._player is not None:
            try:
                self._player.setPlaybackRate(float(rate))
            except Exception:
                pass

    def clear(self) -> None:
        self.setVisible(False)
        self._stop_video(deferred=True)
        self._stop_movie()
        self._rotation.stop()
        wallpaper.update(current="", enabled=False)

    def _on_media_error(self, *args) -> None:
        self.error.emit("视频无法播放：格式不支持或文件已损坏")

    # ------------------------------------------------------------------
    # 尺寸变化
    # ------------------------------------------------------------------
    def resizeEvent(self, e) -> None:      # noqa: N802
        super().resizeEvent(e)
        try:
            self._layout_video_item()
            self._repaint_pixmap()
        except Exception:
            pass
