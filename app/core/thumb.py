# -*- coding: utf-8 -*-
"""缩略图解码：视频第一帧 + 磁盘缓存，异步串行，不阻塞界面。

系统里没有 ffmpeg / OpenCV，QtMultimedia 的 QVideoSink 是唯一可用的
视频取帧通道。这里用「signal 驱动的状态机」逐张解码，不用嵌套事件循环，
列表里几十个视频也不会把界面卡住。

图片 / GIF 直接用 QPixmap 首帧；WE 项目自带的 preview.jpg/gif 优先。
"""
from __future__ import annotations

import hashlib
from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QPixmap

from .. import config
from . import qtguard

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
    _MEDIA = True
except Exception:                     # noqa: BLE001 - 打包可能没带多媒体模块
    QMediaPlayer = QAudioOutput = QVideoSink = None  # type: ignore
    _MEDIA = False

SIZE = (168, 100)          # 与设置页网格图标一致
TIMEOUT_MS = 2500          # 单个视频最多等这么久，坏了就跳过
VIDEO_EXT = {".mp4", ".webm", ".avi", ".mkv", ".mov"}


def _cache_dir() -> Path:
    d = config.path().with_name("thumbs")
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return d


def _cache_file(path: str) -> Path:
    key = hashlib.sha1(path.encode("utf-8", "replace")).hexdigest()[:24]
    return _cache_dir() / f"{key}.png"


def _fit(pm: QPixmap) -> QPixmap:
    if pm.isNull():
        return pm
    return pm.scaled(*SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class ThumbnailLoader(QObject):
    """单例式加载器：request() 命中缓存立即返回，否则排队解码。"""

    ready = Signal(str, QPixmap)      # 源路径 -> 缩略图（空图表示失败）

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mem: dict[str, QPixmap] = {}
        self._queue: deque[str] = deque()
        self._busy = ""
        self._last_error = ""

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._timeout)

        self._player = None
        self._sink = None
        if _MEDIA:
            try:
                self._player = QMediaPlayer(self)
                audio = QAudioOutput(self)
                audio.setVolume(0)
                self._player.setAudioOutput(audio)
                self._sink = QVideoSink(self)
                self._sink.videoFrameChanged.connect(self._on_frame)
                self._player.setVideoSink(self._sink)
                self._player.errorOccurred.connect(self._on_error)
            except Exception:            # noqa: BLE001
                self._player = None
                self._sink = None

    # ------------------------------------------------------------------
    def get(self, path: str, preview: str = "") -> QPixmap | None:
        """优先 WE 预览图；否则取图片首帧 / 视频缓存，未命中返回 None。"""
        if preview:
            pm = self._from_preview(preview)
            if pm is not None:
                return pm
        if not path:
            return None
        p = str(Path(path).resolve())
        if p in self._mem:
            return self._mem[p]
        disk = _cache_file(p)
        if disk.is_file():
            try:
                pm = _fit(QPixmap(str(disk)))
                if not pm.isNull():
                    self._mem[p] = pm
                    return pm
            except Exception:
                pass
        if Path(p).suffix.lower() not in VIDEO_EXT:
            try:
                pm = _fit(QPixmap(p))
                if not pm.isNull():
                    self._mem[p] = pm
                    return pm
            except Exception:
                pass
            return None
        if self._player is not None:
            self.request(p)
        return None

    def request(self, path: str) -> None:
        """把视频加进解码队列；已有缓存 / 正在处理则忽略。"""
        if not path or self._player is None:
            return
        p = str(Path(path).resolve())
        if p in self._mem or p in self._queue or p == self._busy:
            return
        if len(self._queue) > 64:      # 工坊上千张时别把内存和解码器吃满
            return
        self._queue.append(p)
        if not self._busy:
            self._start_next()

    def clear_cache(self) -> int:
        n = 0
        try:
            for f in _cache_dir().glob("*.png"):
                f.unlink(missing_ok=True)
                n += 1
        except Exception:
            pass
        self._mem.clear()
        return n

    # ------------------------------------------------------------------
    def _from_preview(self, preview: str) -> QPixmap | None:
        p = Path(str(preview)).expanduser()
        if not p.is_file():
            return None
        try:
            pm = _fit(QPixmap(str(p)))
            return pm if not pm.isNull() else None
        except Exception:
            return None

    def _start_next(self) -> None:
        if self._busy or not self._queue or self._player is None:
            return
        self._busy = self._queue.popleft()
        try:
            self._player.setSource(QUrl.fromLocalFile(self._busy))
            self._player.play()
            self._timer.start(TIMEOUT_MS)
        except Exception:              # noqa: BLE001
            self._finish(None)

    def _on_frame(self, frame) -> None:
        if not self._busy:
            return
        try:
            img = frame.toImage()
            if img.isNull():
                return
            pm = _fit(QPixmap.fromImage(img))
            self._finish(pm)
        except Exception:              # noqa: BLE001
            self._finish(None)

    def _on_error(self, *args) -> None:
        self._last_error = "缩略图解码失败"
        self._finish(None)

    def _timeout(self) -> None:
        self._finish(None)

    def _finish(self, pm: QPixmap | None) -> None:
        path = self._busy
        self._busy = ""
        self._timer.stop()
        try:
            if self._player is not None:
                self._player.stop()
        except Exception:
            pass
        if pm is not None and not pm.isNull() and path:
            self._mem[path] = pm
            try:
                pm.save(str(_cache_file(path)), "PNG")
            except Exception:
                pass
        if path:
            self.ready.emit(path, pm or QPixmap())
        # 队列串行解码：这一条结束后接着处理下一条
        qtguard.after(0, self._start_next, self)


_loader: ThumbnailLoader | None = None


def loader() -> ThumbnailLoader:
    global _loader
    if _loader is None:
        _loader = ThumbnailLoader()
    return _loader
