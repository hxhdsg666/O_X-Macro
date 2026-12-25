# -*- coding: utf-8 -*-
"""矢量小图标工厂：全部用 QPainter 现画，不依赖任何图片资源。"""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

# 所有图标都按 24x24 的逻辑坐标绘制，再按目标尺寸缩放
_GRID = 24.0


def _draw(name: str, p: QPainter, color: str) -> None:
    c = QColor(color)
    pen = QPen(c, 1.8)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if name == "click":
        path = QPainterPath()
        path.moveTo(7.0, 3.2)
        path.lineTo(7.0, 16.0)
        path.lineTo(10.4, 12.6)
        path.lineTo(12.6, 17.4)
        path.lineTo(14.8, 16.3)
        path.lineTo(12.7, 11.6)
        path.lineTo(17.0, 11.2)
        path.closeSubpath()
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(18.0, 6.4), 2.1, 2.1)

    elif name == "target":
        # 连点器：准星
        p.drawEllipse(QPointF(12, 12), 7.4, 7.4)
        p.drawLine(QPointF(12, 2.6), QPointF(12, 6.4))
        p.drawLine(QPointF(12, 17.6), QPointF(12, 21.4))
        p.drawLine(QPointF(2.6, 12), QPointF(6.4, 12))
        p.drawLine(QPointF(17.6, 12), QPointF(21.4, 12))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 12), 1.9, 1.9)

    elif name == "terminal":
        p.drawRoundedRect(QRectF(2.8, 4.4, 18.4, 15.2), 3.4, 3.4)
        path = QPainterPath()
        path.moveTo(7.0, 9.6); path.lineTo(9.8, 12.0); path.lineTo(7.0, 14.4)
        path.moveTo(12.2, 15.0); path.lineTo(16.6, 15.0)
        p.drawPath(path)

    elif name == "sliders":
        for y, kx in ((7.0, 15.0), (12.0, 9.0), (17.0, 13.5)):
            p.drawLine(QPointF(3.4, y), QPointF(20.6, y))
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(kx, y), 2.1, 2.1)
            p.setPen(pen)

    elif name == "macro":
        p.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 12), 3.0, 3.0)

    elif name == "code":
        path = QPainterPath()
        path.moveTo(8.5, 7.0); path.lineTo(4.5, 12.0); path.lineTo(8.5, 17.0)
        path.moveTo(15.5, 7.0); path.lineTo(19.5, 12.0); path.lineTo(15.5, 17.0)
        path.moveTo(13.6, 5.0); path.lineTo(10.4, 19.0)
        p.drawPath(path)

    elif name == "gear":
        p.drawEllipse(QPointF(12, 12), 3.1, 3.1)
        import math
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(
                QPointF(12 + math.cos(a) * 6.0, 12 + math.sin(a) * 6.0),
                QPointF(12 + math.cos(a) * 8.6, 12 + math.sin(a) * 8.6),
            )

    elif name == "play":
        path = QPainterPath()
        path.moveTo(7.5, 5.0); path.lineTo(18.5, 12.0); path.lineTo(7.5, 19.0)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "stop":
        p.drawRoundedRect(QRectF(6.5, 6.5, 11, 11), 2.2, 2.2)

    elif name == "save":
        path = QPainterPath()
        path.moveTo(12, 4.0); path.lineTo(12, 14.0)
        path.moveTo(8.0, 10.4); path.lineTo(12, 14.4); path.lineTo(16.0, 10.4)
        path.moveTo(5.0, 17.0); path.lineTo(5.0, 19.0); path.lineTo(19.0, 19.0); path.lineTo(19.0, 17.0)
        p.drawPath(path)

    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.5, 7.0)
        path.lineTo(3.5, 18.0); path.lineTo(20.5, 18.0); path.lineTo(20.5, 8.5)
        path.lineTo(11.0, 8.5); path.lineTo(9.0, 6.0); path.lineTo(3.5, 6.0)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "power":
        path = QPainterPath()
        path.moveTo(12, 3.2); path.lineTo(12, 12.0)
        p.drawPath(path)
        p.drawArc(QRectF(4.6, 4.6, 14.8, 14.8), 60 * 16, 300 * 16)

    elif name == "trash":
        path = QPainterPath()
        path.moveTo(4.5, 7.0); path.lineTo(19.5, 7.0)
        path.moveTo(9.5, 7.0); path.lineTo(9.5, 4.5); path.lineTo(14.5, 4.5); path.lineTo(14.5, 7.0)
        path.moveTo(6.5, 7.0); path.lineTo(7.4, 19.5); path.lineTo(16.6, 19.5); path.lineTo(17.5, 7.0)
        p.drawPath(path)

    elif name == "search":
        p.drawEllipse(QPointF(10.8, 10.8), 5.6, 5.6)
        p.drawLine(QPointF(15.0, 15.0), QPointF(19.4, 19.4))

    elif name == "bolt":
        path = QPainterPath()
        path.moveTo(13.2, 3.0); path.lineTo(5.4, 13.4); path.lineTo(11.0, 13.4)
        path.lineTo(10.2, 21.0); path.lineTo(18.6, 10.4); path.lineTo(12.8, 10.4)
        path.closeSubpath()
        p.drawPath(path)


    elif name == "timer":
        p.drawEllipse(QPointF(12, 13.6), 7.4, 7.4)
        p.drawLine(QPointF(12, 9.8), QPointF(12, 13.8))
        p.drawLine(QPointF(12, 13.8), QPointF(14.6, 15.4))
        p.drawLine(QPointF(9.6, 2.8), QPointF(14.4, 2.8))
        p.drawLine(QPointF(12, 2.8), QPointF(12, 5.6))

    elif name == "repeat":
        p.drawLine(QPointF(5.4, 8.6), QPointF(17.4, 8.6))
        path = QPainterPath()
        path.moveTo(15.0, 6.2); path.lineTo(17.8, 8.6); path.lineTo(15.0, 11.0)
        p.drawPath(path)
        p.drawLine(QPointF(18.6, 15.4), QPointF(6.6, 15.4))
        path = QPainterPath()
        path.moveTo(9.0, 13.0); path.lineTo(6.2, 15.4); path.lineTo(9.0, 17.8)
        p.drawPath(path)

    elif name == "wave":
        path = QPainterPath()
        path.moveTo(3.4, 12.0)
        path.cubicTo(6.0, 4.6, 8.4, 4.6, 11.0, 12.0)
        path.cubicTo(13.6, 19.4, 16.0, 19.4, 18.6, 12.0)
        path.lineTo(20.6, 12.0)
        p.drawPath(path)

    elif name == "pin":
        path = QPainterPath()
        path.moveTo(12.0, 20.6)
        path.cubicTo(12.0, 20.6, 5.4, 14.2, 5.4, 10.0)
        path.cubicTo(5.4, 6.3, 8.3, 3.4, 12.0, 3.4)
        path.cubicTo(15.7, 3.4, 18.6, 6.3, 18.6, 10.0)
        path.cubicTo(18.6, 14.2, 12.0, 20.6, 12.0, 20.6)
        path.closeSubpath()
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 9.8), 2.0, 2.0)

    elif name == "hash":
        p.drawLine(QPointF(9.2, 4.0), QPointF(7.4, 20.0))
        p.drawLine(QPointF(16.6, 4.0), QPointF(14.8, 20.0))
        p.drawLine(QPointF(4.4, 9.0), QPointF(19.8, 9.0))
        p.drawLine(QPointF(3.8, 15.0), QPointF(19.2, 15.0))

    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12.0, 3.2)
        path.lineTo(19.4, 6.4)
        path.lineTo(19.4, 12.4)
        path.cubicTo(19.4, 16.8, 16.0, 19.6, 12.0, 20.8)
        path.cubicTo(8.0, 19.6, 4.6, 16.8, 4.6, 12.4)
        path.lineTo(4.6, 6.4)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "lock":
        p.drawRoundedRect(QRectF(5.0, 10.6, 14.0, 9.8), 2.6, 2.6)
        p.drawArc(QRectF(8.0, 4.6, 8.0, 9.0), 0, 180 * 16)

    elif name == "info":
        p.drawEllipse(QPointF(12, 12), 8.4, 8.4)
        p.drawLine(QPointF(12, 11.0), QPointF(12, 16.4))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 7.8), 1.2, 1.2)

    elif name == "palette":
        p.drawEllipse(QPointF(12, 12), 8.6, 8.6)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for x, y in ((9.0, 9.4), (15.0, 9.4), (10.4, 15.2)):
            p.drawEllipse(QPointF(x, y), 1.3, 1.3)

    elif name == "keyboard":
        p.drawRoundedRect(QRectF(2.8, 6.6, 18.4, 11.2), 2.6, 2.6)
        p.drawLine(QPointF(7.4, 14.4), QPointF(16.6, 14.4))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for x in (7.0, 10.4, 13.8, 17.2):
            p.drawEllipse(QPointF(x, 10.4), 1.0, 1.0)

    elif name == "clipboard":
        p.drawRoundedRect(QRectF(4.6, 4.6, 14.8, 16.4), 2.8, 2.8)
        p.drawRoundedRect(QRectF(8.6, 2.8, 6.8, 4.0), 1.6, 1.6)
        p.drawLine(QPointF(8.4, 11.4), QPointF(15.6, 11.4))
        p.drawLine(QPointF(8.4, 15.4), QPointF(13.4, 15.4))

    elif name == "dot":
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(12, 12), 2.6, 2.6)

    elif name == "clock":
        p.drawEllipse(QPointF(12, 12), 8.4, 8.4)
        path = QPainterPath()
        path.moveTo(12, 7.4); path.lineTo(12, 12.2); path.lineTo(15.4, 14.2)
        p.drawPath(path)

    elif name == "gauge":
        p.drawArc(QRectF(4.0, 6.0, 16.0, 16.0), 0, 180 * 16)
        p.drawLine(QPointF(12, 14), QPointF(16.4, 9.6))

    elif name == "sparkle":
        # 四角星 + 小星：AI 生成
        path = QPainterPath()
        path.moveTo(10.6, 3.4)
        path.quadTo(11.6, 9.4, 16.8, 10.6)
        path.quadTo(11.6, 11.8, 10.6, 17.8)
        path.quadTo(9.6, 11.8, 4.4, 10.6)
        path.quadTo(9.6, 9.4, 10.6, 3.4)
        path.closeSubpath()
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(18.2, 5.2), 1.5, 1.5)
        p.drawEllipse(QPointF(17.6, 17.4), 1.2, 1.2)

    elif name == "library":
        p.drawRoundedRect(QRectF(4.2, 4.2, 4.4, 15.6), 1.2, 1.2)
        p.drawRoundedRect(QRectF(10.2, 4.2, 4.4, 15.6), 1.2, 1.2)
        path = QPainterPath()
        path.moveTo(16.4, 5.2)
        path.lineTo(19.8, 4.4)
        path.lineTo(21.2, 18.4)
        path.lineTo(17.8, 19.2)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "image":
        p.drawRoundedRect(QRectF(3.2, 4.6, 17.6, 14.8), 2.8, 2.8)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(8.4, 9.4), 1.6, 1.6)
        p.setPen(pen)
        path = QPainterPath()
        path.moveTo(4.8, 16.6)
        path.lineTo(9.6, 12.2)
        path.lineTo(13.0, 15.2)
        path.lineTo(15.8, 12.8)
        path.lineTo(19.4, 16.4)
        p.drawPath(path)

    elif name == "mouse":
        p.drawRoundedRect(QRectF(6.6, 3.0, 10.8, 18.0), 5.4, 5.4)
        p.drawLine(QPointF(12.0, 3.4), QPointF(12.0, 10.2))
        p.drawLine(QPointF(6.8, 10.4), QPointF(17.2, 10.4))

    elif name == "monitor":
        p.drawRoundedRect(QRectF(3.0, 4.4, 18.0, 12.4), 2.4, 2.4)
        p.drawLine(QPointF(9.0, 20.0), QPointF(15.0, 20.0))
        p.drawLine(QPointF(12.0, 16.8), QPointF(12.0, 20.0))

    elif name == "check":
        path = QPainterPath()
        path.moveTo(5.0, 12.6)
        path.lineTo(10.0, 17.4)
        path.lineTo(19.2, 7.0)
        p.drawPath(path)

    elif name == "plus":
        p.drawLine(QPointF(12.0, 5.0), QPointF(12.0, 19.0))
        p.drawLine(QPointF(5.0, 12.0), QPointF(19.0, 12.0))

    elif name == "close":
        p.drawLine(QPointF(6.4, 6.4), QPointF(17.6, 17.6))
        p.drawLine(QPointF(17.6, 6.4), QPointF(6.4, 17.6))

    elif name == "download":
        path = QPainterPath()
        path.moveTo(12, 4.0); path.lineTo(12, 14.6)
        path.moveTo(8.0, 10.8); path.lineTo(12, 14.8); path.lineTo(16.0, 10.8)
        path.moveTo(5.0, 19.4); path.lineTo(19.0, 19.4)
        p.drawPath(path)

    elif name == "refresh":
        p.drawArc(QRectF(4.6, 4.6, 14.8, 14.8), 40 * 16, 280 * 16)
        path = QPainterPath()
        path.moveTo(16.8, 3.8); path.lineTo(18.6, 7.6); path.lineTo(14.4, 8.2)
        p.drawPath(path)

    elif name == "eye":
        path = QPainterPath()
        path.moveTo(2.8, 12.0)
        path.quadTo(12.0, 4.2, 21.2, 12.0)
        path.quadTo(12.0, 19.8, 2.8, 12.0)
        path.closeSubpath()
        p.drawPath(path)
        p.setBrush(c)
        p.drawEllipse(QPointF(12.0, 12.0), 2.6, 2.6)

    elif name == "bookmark":
        path = QPainterPath()
        path.moveTo(6.4, 3.8); path.lineTo(17.6, 3.8); path.lineTo(17.6, 20.2)
        path.lineTo(12.0, 15.8); path.lineTo(6.4, 20.2)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "window":
        p.drawRoundedRect(QRectF(3.2, 4.6, 17.6, 14.8), 2.6, 2.6)
        p.drawLine(QPointF(3.4, 9.0), QPointF(20.6, 9.0))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for x in (6.4, 9.0):
            p.drawEllipse(QPointF(x, 6.8), 0.8, 0.8)


@lru_cache(maxsize=512)
def _render_pixmap(name: str, color: str, size: int, ratio: int) -> QPixmap:
    pm = QPixmap(size * ratio, size * ratio)
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.scale(size / _GRID, size / _GRID)
    _draw(name, p, color)
    p.end()
    return pm


def make_icon(name: str, color: str, size: int = 18, stroke_scale: float = 1.0) -> QIcon:
    """生成一个矢量图标（2x 超采样，保证高分屏不糊）。

    结果按 (name, color, size) 缓存：列表/表单里几十个同色图标只画一次。
    """
    return QIcon(_render_pixmap(name, color, size, 2))


def make_pixmap(name: str, color: str, size: int = 18) -> QPixmap:
    """只要位图不要 QIcon 时使用（例如自绘控件里贴图）。"""
    return _render_pixmap(name, color, size, 2)


def round_pixmap(path: str, size: int = 36, radius: int = 10) -> QPixmap:
    """把本机图片裁成圆角小图，用于侧栏品牌位；缺文件时返回空图。"""
    src = QPixmap(path)
    if src.isNull():
        return QPixmap()
    scaled = src.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                        Qt.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing, True)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    p.setClipPath(clip)
    p.drawPixmap((size - scaled.width()) // 2,
                 (size - scaled.height()) // 2, scaled)
    p.end()
    return out


@lru_cache(maxsize=1)
def brand_icon() -> QIcon:
    """应用 / 任务栏 / 托盘 / Alt-Tab 统一图标：用户的小胖孩子照片 logo。

    一次生成多尺寸圆角位图放进 QIcon，Windows 在 16px 任务栏、32px 跳转列表、
    48px 窗口小图标和 256px 大图标之间切换时都清晰，不会被退回成矢量图标。
    """
    path = Path(__file__).resolve().parent / "assets" / "brand" / "logo.jpg"
    icon = QIcon()
    if path.exists():
        for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
            pm = round_pixmap(str(path), size, max(4, size // 4))
            if not pm.isNull():
                icon.addPixmap(pm)
    if icon.isNull():
        icon = make_icon("macro", "#B8E356", 64)
    return icon
