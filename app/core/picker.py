# -*- coding: utf-8 -*-
"""屏幕取点：全屏遮罩 + 十字准星，点哪儿取哪儿；随后弹命名框存为预设。"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

import math
import time
from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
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
        self.setProperty("_hx_no_anim", True)   # 全屏取点层不播弹窗位移/透明动画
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


class NameSchemeDialog(QDialog):
    """给要保存的多点位方案起个名字。"""

    def __init__(self, parent, default_name: str, summary: str = ""):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(340, 186)
        self.name = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 18)
        outer.setSpacing(0)

        title = QLabel(i18n.t("保存点位方案"))
        title.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY}; font-size:17px;"
        )
        sub = QLabel(summary)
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


# ---------------------------------------------------------------------------
# 多点位坐标：全屏圆圈取点（确认才保存）与常驻穿透标记层
# ---------------------------------------------------------------------------
def virtual_desktop_metrics() -> tuple[int, int, int, int]:
    """返回虚拟桌面的物理坐标矩形 (left, top, width, height)，与 pynput / GetCursorPos 一致。"""
    if os.name == "nt":
        try:
            u32 = ctypes.windll.user32
            return (int(u32.GetSystemMetrics(76)), int(u32.GetSystemMetrics(77)),
                    max(1, int(u32.GetSystemMetrics(78))), max(1, int(u32.GetSystemMetrics(79))))
        except Exception:
            pass
    screen = QGuiApplication.primaryScreen()
    geo = screen.virtualGeometry() if screen else None
    if geo is not None:
        return (geo.x(), geo.y(), max(1, geo.width()), max(1, geo.height()))
    return (0, 0, 1920, 1080)


def physical_to_local(px: float, py: float, vx: float, vy: float, vw: float, vh: float, w: float, h: float) -> tuple[float, float]:
    """把物理屏幕坐标换算成覆盖整个虚拟桌面控件的本地绘制坐标（支持多屏负坐标与高 DPI）。"""
    lx = (float(px) - float(vx)) * (float(w) / max(1.0, float(vw)))
    ly = (float(py) - float(vy)) * (float(h) / max(1.0, float(vh)))
    return (lx, ly)


def _hit_circle(points_local, lp, radius: float = 22.0) -> int:
    best = -1
    best_d = radius
    for i, (cx, cy) in enumerate(points_local):
        d = math.hypot(cx - lp.x(), cy - lp.y())
        if d <= best_d:
            best_d, best = d, i
    return best


class MultiPointPicker(QDialog):
    """全屏多点位取点：点空白即落编号圆圈，圆圈可拖动/选中调序/删除，顶部确认才返回结果。

    坐标一律存物理像素（与 ScreenPicker 和 pynput 点击一致）；调用 exec() == Accepted 后读取
    self.points（[(x, y), ...]）与 self.multi_mode（sequence / parallel）。
    """

    cancelled = Signal()

    def __init__(self, points=None, multi_mode: str = "sequence", parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setProperty("_hx_no_anim", True)   # 全屏多点取点层不播弹窗动画
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        screen = QGuiApplication.primaryScreen()
        geo = screen.virtualGeometry() if screen else None
        if geo is not None:
            self.setGeometry(geo)
        self.points = [(int(x), int(y)) for x, y in (points or ())]
        self.multi_mode = "parallel" if multi_mode == "parallel" else "sequence"
        self.selected = -1
        self._done = False
        self._local = QPoint(self.width() // 2, self.height() // 2)
        self._drag_idx = -1
        self._blank_down = False
        self._press_lp = QPoint(0, 0)
        self._pulses = []
        self._anim = QTimer(self)
        self._anim.setInterval(30)
        self._anim.timeout.connect(self._tick_anim)

        bar_qss = "QFrame#PickerBar{background:" + theme.CARD + "; border:1px solid " + theme.LINE2 + "; border-radius:10px;}"
        self._top_bar = QFrame(self)
        self._top_bar.setObjectName("PickerBar")
        self._top_bar.setStyleSheet(bar_qss)
        th = QHBoxLayout(self._top_bar)
        th.setContentsMargins(14, 8, 8, 8)
        th.setSpacing(6)
        self._info = QLabel()
        self._info.setStyleSheet("color:" + theme.TEXT + "; font-size:12px; font-weight:600; background:transparent;")
        th.addWidget(self._info)
        th.addSpacing(4)
        self._mode_btn = self._mk_bar_btn("", "ghost", self.toggle_mode)
        th.addWidget(self._mode_btn)
        self._undo_btn = self._mk_bar_btn(i18n.t("撤销"), "ghost", self.undo_point)
        th.addWidget(self._undo_btn)
        self._clear_btn = self._mk_bar_btn(i18n.t("清空"), "ghost", self.clear_points)
        th.addWidget(self._clear_btn)
        self._cancel_btn = self._mk_bar_btn(i18n.t("取消"), "ghost", self._cancel)
        th.addWidget(self._cancel_btn)
        self._ok_btn = self._mk_bar_btn(i18n.t("确认"), "primary", self._confirm)
        th.addWidget(self._ok_btn)

        sel_qss = "QFrame#PickerBar{background:" + theme.CARD + "; border:1px solid " + theme.ACCENT + "; border-radius:10px;}"
        self._sel_bar = QFrame(self)
        self._sel_bar.setObjectName("PickerBar")
        self._sel_bar.setStyleSheet(sel_qss)
        sh = QHBoxLayout(self._sel_bar)
        sh.setContentsMargins(12, 6, 8, 6)
        sh.setSpacing(6)
        self._sel_label = QLabel()
        self._sel_label.setStyleSheet("color:" + theme.TEXT + "; font-size:12px; background:transparent; font-family:" + theme.MONO + ";")
        sh.addWidget(self._sel_label)
        self._up_btn = self._mk_bar_btn(i18n.t("前移"), "ghost", lambda: self.move_selected(-1))
        sh.addWidget(self._up_btn)
        self._dn_btn = self._mk_bar_btn(i18n.t("后移"), "ghost", lambda: self.move_selected(1))
        sh.addWidget(self._dn_btn)
        self._del_btn = self._mk_bar_btn(i18n.t("删除"), "ghost", self.delete_selected)
        self._del_btn.setStyleSheet("QPushButton{color:" + theme.DANGER + "; padding:0 10px; border:1px solid " + theme.LINE2 + "; border-radius:6px;}")
        sh.addWidget(self._del_btn)

        self._sync_bars()

    def _mk_bar_btn(self, text: str, variant: str, slot) -> QPushButton:
        b = QPushButton(text)
        b.setProperty("variant", variant)
        b.setCursor(Qt.PointingHandCursor)
        b.setFixedHeight(30)
        b.setStyleSheet("QPushButton{padding:0 10px; font-size:12px;}")
        b.clicked.connect(slot)
        return b

    def _local_points(self):
        vx, vy, vw, vh = virtual_desktop_metrics()
        return [physical_to_local(x, y, vx, vy, vw, vh, self.width(), self.height()) for x, y in self.points]

    def _sel_text(self, n_sel: int) -> str:
        x, y = self.points[n_sel]
        return i18n.t(f"第 {n_sel + 1} 点") + f" ({x}, {y})"

    def _sync_bars(self) -> None:
        self._info.setText(i18n.t("点空白加圈 · 拖圆微调 · 点圆调序"))
        self._mode_btn.setText(i18n.t("先后 1→2") if self.multi_mode == "sequence" else i18n.t("同时点"))
        self._ok_btn.setText(i18n.t("确认") + " (" + str(len(self.points)) + ")")
        n_sel = self.selected if 0 <= self.selected < len(self.points) else -1
        if n_sel >= 0:
            self._sel_label.setText(self._sel_text(n_sel))
        self._top_bar.adjustSize()
        self._top_bar.setFixedHeight(self._top_bar.height())
        has_sel = 0 <= self.selected < len(self.points)
        self._sel_bar.setVisible(has_sel)
        if has_sel:
            self._sel_bar.adjustSize()
            self._sel_bar.setFixedHeight(self._sel_bar.height())
        self._layout_bars_only()
        self.update()

    def _layout_bars_only(self) -> None:
        self._top_bar.move(max(8, (self.width() - self._top_bar.width()) // 2), 28)
        self._sel_bar.move(max(8, (self.width() - self._sel_bar.width()) // 2), max(90, self.height() - self._sel_bar.height() - 34))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._layout_bars_only()

    def showEvent(self, e):
        super().showEvent(e)
        self.activateWindow()
        self.setFocus()

    def _tick_anim(self) -> None:
        now = time.monotonic()
        self._pulses = [p for p in self._pulses if now - p[2] < 0.36]
        if not self._pulses:
            self._anim.stop()
        self.update()

    def toggle_mode(self) -> None:
        self.multi_mode = "parallel" if self.multi_mode == "sequence" else "sequence"
        self._sync_bars()

    def undo_point(self) -> None:
        if self.points:
            self.points.pop()
            if self.selected >= len(self.points):
                self.selected = -1
            self._sync_bars()

    def clear_points(self) -> None:
        self.points = []
        self.selected = -1
        self._sync_bars()

    def delete_selected(self) -> None:
        if 0 <= self.selected < len(self.points):
            self.points.pop(self.selected)
            self.selected = -1
            self._sync_bars()

    def move_selected(self, delta: int) -> None:
        i = self.selected
        j = i + int(delta)
        if 0 <= i < len(self.points) and 0 <= j < len(self.points):
            self.points[i], self.points[j] = self.points[j], self.points[i]
            self.selected = j
            self._sync_bars()

    def nudge_selected(self, dx: int, dy: int) -> None:
        idx = self.selected if 0 <= self.selected < len(self.points) else (len(self.points) - 1 if self.points else -1)
        if idx < 0:
            return
        x, y = self.points[idx]
        self.points[idx] = (x + int(dx), y + int(dy))
        self.selected = idx
        self._sync_bars()

    def _confirm(self) -> None:
        self._done = True
        self._anim.stop()
        self.accept()

    def _cancel(self) -> None:
        self._done = True
        self._anim.stop()
        self.cancelled.emit()
        self.reject()

    def closeEvent(self, e):
        if not self._done:
            self._done = True
            self.cancelled.emit()
        super().closeEvent(e)

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key_Escape:
            self._cancel()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self._confirm()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            step = 10 if (e.modifiers() & Qt.ShiftModifier) else 1
            dx = -step if key == Qt.Key_Left else (step if key == Qt.Key_Right else 0)
            dy = -step if key == Qt.Key_Up else (step if key == Qt.Key_Down else 0)
            self.nudge_selected(dx, dy)
        e.accept()

    def mousePressEvent(self, e):
        lp = e.position().toPoint()
        self._local = lp
        if e.button() == Qt.RightButton:
            self._cancel()
            return
        if e.button() != Qt.LeftButton:
            return
        hit = _hit_circle(self._local_points(), lp, 22.0)
        self._press_lp = lp
        if hit >= 0:
            self.selected = hit
            self._drag_idx = hit
            self._blank_down = False
        else:
            self.selected = -1
            self._drag_idx = -1
            self._blank_down = True
        self._sync_bars()

    def mouseMoveEvent(self, e):
        self._local = e.position().toPoint()
        gp = native_cursor_pos()
        if 0 <= self._drag_idx < len(self.points):
            self.points[self._drag_idx] = (int(gp.x()), int(gp.y()))
            if self.selected == self._drag_idx:
                self._sel_label.setText(self._sel_text(self.selected))
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self._drag_idx >= 0:
            self._drag_idx = -1
        elif self._blank_down:
            gp = native_cursor_pos()
            x, y = int(gp.x()), int(gp.y())
            self.points.append((x, y))
            self._pulses.append((x, y, time.monotonic()))
            if not self._anim.isActive():
                self._anim.start()
        self._blank_down = False
        self._sync_bars()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor(8, 8, 10, 88))
        loc = self._local_points()
        vx, vy, vw, vh = virtual_desktop_metrics()

        if self.multi_mode == "sequence" and len(loc) > 1:
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            for i in range(len(loc) - 1):
                p.drawLine(QPoint(int(loc[i][0]), int(loc[i][1])), QPoint(int(loc[i + 1][0]), int(loc[i + 1][1])))

        p.setPen(QPen(QColor(theme.ACCENT), 1))
        p.setBrush(Qt.NoBrush)
        p.drawLine(0, self._local.y(), self.width(), self._local.y())
        p.drawLine(self._local.x(), 0, self._local.x(), self.height())
        p.drawEllipse(self._local, 9, 9)

        gp = native_cursor_pos()
        text = "#" + str(len(self.points) + 1) + "  (" + str(gp.x()) + ", " + str(gp.y()) + ")"
        p.setFont(QFont(theme.MONO.strip(chr(34)), 11))
        metrics = p.fontMetrics()
        tw = metrics.horizontalAdvance(text) + 18
        bx = self._local.x() + 16
        if bx + tw > self.width() - 8:
            bx = max(8, self._local.x() - tw - 16)
        by = min(self.height() - 36, max(78, self._local.y() + 16))
        bubble = QRectF(bx, by, tw, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(bubble, 6, 6)
        p.setPen(QColor(theme.TEXT))
        p.drawText(bubble, Qt.AlignCenter, text)

        fill = QColor(theme.ACCENT)
        txt_col = QColor(theme.ON_ACCENT)
        f = QFont(theme.DISPLAY.strip(chr(34)), 11)
        f.setBold(True)
        p.setFont(f)
        for i, (cx, cy) in enumerate(loc):
            center = QPoint(int(round(cx)), int(round(cy)))
            p.setPen(QPen(QColor(20, 22, 24), 2))
            p.setBrush(fill)
            p.drawEllipse(center, 14, 14)
            p.setPen(txt_col)
            p.drawText(QRectF(center.x() - 14, center.y() - 14, 28, 28), Qt.AlignCenter, str(i + 1))
            if i == self.selected:
                p.setPen(QPen(QColor(theme.TEXT), 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(center, 20, 20)

        now = time.monotonic()
        for x, y, t0 in self._pulses:
            k = min(1.0, max(0.0, (now - t0) / 0.36))
            px, py = physical_to_local(x, y, vx, vy, vw, vh, self.width(), self.height())
            c = QColor(theme.ACCENT)
            c.setAlpha(int(230 * (1.0 - k)))
            p.setPen(QPen(c, 2))
            p.setBrush(Qt.NoBrush)
            r = 14 + 30 * k
            p.drawEllipse(QPoint(int(px), int(py)), int(r), int(r))
        p.end()


class PointMarksOverlay(QWidget):
    """常驻屏幕点位圆圈标记层：穿透鼠标点击、不抢焦点、不进任务栏。

    显示点位序号与顺序连线；连点引擎命中某点时调用 pulse(x, y) 画扩散小圆环，
    让用户直观看到点到了哪里、按什么顺序在点。
    """

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        screen = QGuiApplication.primaryScreen()
        geo = screen.virtualGeometry() if screen else None
        if geo is not None:
            self.setGeometry(geo)
        self._points = []
        self._mode = "sequence"
        self._pulses = []
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_timer)

    def showEvent(self, e):
        super().showEvent(e)
        self._ensure_click_through()
        # Qt 在首次 show 完成后可能重算一次 Win32 样式，下一轮事件循环再兜底一次
        QTimer.singleShot(0, self._ensure_click_through)

    def _ensure_click_through(self) -> None:
        """强制 Win32 鼠标穿透（WS_EX_TRANSPARENT）。

        只用 Qt.WA_TransparentForMouseEvents 时，分层窗口（WS_EX_LAYERED）在 Windows 上
        只对 alpha=0 的像素自动放行；画出来的编号圆圈 alpha>0，会同时挡住用户自己的
        鼠标和连点器的模拟点击。这里显式补上 WS_EX_TRANSPARENT / NOACTIVATE。
        使用独立 WinDLL 实例设置 argtypes，避免污染全局 ctypes.windll.user32。
        """
        if os.name != "nt":
            return
        try:
            hwnd = int(self.winId())
            if hwnd <= 0:
                return
            u32 = ctypes.WinDLL("user32", use_last_error=True)
            u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            u32.GetWindowLongW.restype = ctypes.c_long
            u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            u32.SetWindowLongW.restype = ctypes.c_long
            u32.SetWindowPos.argtypes = [
                wintypes.HWND, wintypes.HWND,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT,
            ]
            u32.SetWindowPos.restype = wintypes.BOOL
            gwl_exstyle = -20
            ex = int(u32.GetWindowLongW(hwnd, gwl_exstyle)) & 0xFFFFFFFF
            need = 0x00000020 | 0x00080000 | 0x08000000 | 0x00000080  # TRANSPARENT | LAYERED | NOACTIVATE | TOOLWINDOW
            new_ex = (ex | need) & 0xFFFFFFFF
            if (ex & need) != need:
                signed_ex = new_ex - 0x100000000 if new_ex >= 0x80000000 else new_ex
                u32.SetWindowLongW(hwnd, gwl_exstyle, signed_ex)
            # HWND_TOPMOST（不激活、不改尺寸位置）确保置顶且刷新扩展样式
            topmost = wintypes.HWND(ctypes.c_void_p(-1).value)
            u32.SetWindowPos(hwnd, topmost, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0020)
        except Exception:
            pass

    def set_points(self, pts, mode: str = "sequence") -> None:
        self._points = [(int(x), int(y)) for x, y in (pts or [])]
        self._mode = "parallel" if mode == "parallel" else "sequence"
        self.update()

    def pulse(self, x: float, y: float) -> None:
        self._pulses.append((float(x), float(y), time.monotonic()))
        if len(self._pulses) > 16:
            self._pulses = self._pulses[-16:]
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def _on_timer(self) -> None:
        now = time.monotonic()
        self._pulses = [p for p in self._pulses if now - p[2] < 0.32]
        if not self._pulses:
            self._timer.stop()
        self.update()

    def paintEvent(self, e):
        if not self._points and not self._pulses:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        vx, vy, vw, vh = virtual_desktop_metrics()
        loc = [physical_to_local(x, y, vx, vy, vw, vh, self.width(), self.height()) for x, y in self._points]
        if self._mode == "sequence" and len(loc) > 1:
            c = QColor(theme.ACCENT)
            c.setAlpha(170)
            p.setPen(QPen(c, 2))
            for i in range(len(loc) - 1):
                p.drawLine(QPoint(int(loc[i][0]), int(loc[i][1])), QPoint(int(loc[i + 1][0]), int(loc[i + 1][1])))
        f = QFont(theme.DISPLAY.strip(chr(34)), 11)
        f.setBold(True)
        p.setFont(f)
        for i, (cx, cy) in enumerate(loc):
            center = QPoint(int(round(cx)), int(round(cy)))
            p.setPen(QPen(QColor(20, 22, 24, 230), 2))
            p.setBrush(QColor(theme.ACCENT))
            p.drawEllipse(center, 12, 12)
            p.setPen(QColor(theme.ON_ACCENT))
            p.drawText(QRectF(center.x() - 12, center.y() - 12, 24, 24), Qt.AlignCenter, str(i + 1))
        now = time.monotonic()
        for x, y, t0 in self._pulses:
            k = min(1.0, max(0.0, (now - t0) / 0.32))
            cx, cy = physical_to_local(x, y, vx, vy, vw, vh, self.width(), self.height())
            col = QColor(theme.ACCENT)
            col.setAlpha(int(235 * (1.0 - k)))
            p.setPen(QPen(col, 2))
            p.setBrush(Qt.NoBrush)
            r = 12 + 24 * k
            p.drawEllipse(QPoint(int(round(cx)), int(round(cy))), int(r), int(r))
        p.end()