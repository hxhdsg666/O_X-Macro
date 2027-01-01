# -*- coding: utf-8 -*-
"""全局界面动效：弹窗弹出/收回、轻提示滑动，以及统一的动效开关判断。

设计原则
    1. 轻、短、不挡事：弹窗 180ms 淡入 + 10px 上浮落位，收回 130ms 淡出。
    2. 不碰「盖满屏幕」的层：取点器、多点取点、键位捕获遮罩、全屏层一律跳过，
       避免位移或半透明干扰鼠标坐标与抓键。
    3. 自动化安全：offscreen / minimal 平台默认不动画；设置里可关（ui_motion）。
"""

from __future__ import annotations

import os

from PySide6.QtCore import (
    QEasingCurve, QEvent, QObject, QPoint, QParallelAnimationGroup,
    QPropertyAnimation, Qt, QTimer, QVariantAnimation,
)
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QColorDialog, QDialog, QFileDialog,
    QFontDialog, QGraphicsOpacityEffect,
)

from . import config

_INSTALLED = False
_FILTER = None


def enabled() -> bool:
    """界面动效是否启用（设置项 ui_motion 默认 True）。"""
    try:
        if not bool(config.get("ui_motion", True)):
            return False
    except Exception:
        pass
    app = QApplication.instance()
    if app is not None and app.platformName() in ("offscreen", "minimal"):
        return False
    return True


def _is_native_dialog(dlg: QDialog) -> bool:
    return isinstance(dlg, (QFileDialog, QColorDialog, QFontDialog))


def can_animate_dialog(dlg: QDialog) -> bool:
    if dlg is None or _is_native_dialog(dlg):
        return False
    if dlg.property("_hx_no_anim"):
        return False
    if dlg.isFullScreen():
        return False
    # 大面积遮罩（取点 / 键位捕获 / 全屏选择层）不做位移和透明度动画
    screen = dlg.screen() or QGuiApplication.primaryScreen()
    if screen is not None:
        geo = screen.availableGeometry()
        if dlg.width() >= int(geo.width() * 0.85) and dlg.height() >= int(geo.height() * 0.85):
            return False
    return True


class MotionEventFilter(QObject):
    """应用级事件监听：新弹窗播放入场动画；所有按钮按下/松开播按压反馈。"""

    def eventFilter(self, obj, event) -> bool:   # noqa: N802
        try:
            et = event.type()
            if et == QEvent.Show and isinstance(obj, QDialog):
                self._animate_open(obj)
            elif (et in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease)
                    and isinstance(obj, QAbstractButton)):
                self._press_feedback(obj, et == QEvent.MouseButtonPress)
        except RuntimeError:
            pass
        except Exception:
            # 动效绝不能影响正常功能
            pass
        return False

    @staticmethod
    def _press_feedback(btn: QAbstractButton, pressed: bool) -> None:
        """统一的按压手感：按下整件轻压暗，松开 120ms 弹回。"""
        if not enabled() or btn.property("_hx_no_press"):
            return
        existing = btn.graphicsEffect()
        if existing is not None and not isinstance(existing, QGraphicsOpacityEffect):
            return  # 业务控件自带特效时不覆盖
        if pressed:
            if not btn.isEnabled() or not btn.isVisible():
                return
            eff = QGraphicsOpacityEffect(btn)
            eff.setOpacity(0.72)
            btn.setGraphicsEffect(eff)
            btn._hx_press_eff = eff
        else:
            eff = getattr(btn, "_hx_press_eff", None)
            if eff is None:
                return
            btn._hx_press_eff = None
            anim = QPropertyAnimation(eff, b"opacity", btn)
            anim.setDuration(120)
            anim.setStartValue(0.72)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)

            def _cleanup(b=btn):
                try:
                    if getattr(b, "_hx_press_eff", None) is None:
                        b.setGraphicsEffect(None)
                except RuntimeError:
                    pass

            anim.finished.connect(_cleanup)
            btn._hx_release_anim = anim
            anim.start()

    @staticmethod
    def _animate_open(dlg: QDialog) -> None:
        if dlg.property("_hx_open_animated"):
            return
        dlg.setProperty("_hx_open_animated", True)
        if not enabled() or not can_animate_dialog(dlg):
            return
        # 不在 exec 模态栈里的非模态对话框也允许播，但跳过仍在关闭流程里的窗口
        if dlg.property("_hx_closing"):
            return

        end_pos = QPoint(dlg.pos())
        start_pos = QPoint(end_pos.x(), end_pos.y() + 10)
        dlg.move(start_pos)
        dlg.setWindowOpacity(0.0)

        group = QParallelAnimationGroup(dlg)
        a_op = QPropertyAnimation(dlg, b"windowOpacity", group)
        a_op.setDuration(185)
        a_op.setStartValue(0.0)
        a_op.setEndValue(1.0)
        a_op.setEasingCurve(QEasingCurve.OutCubic)
        group.addAnimation(a_op)

        a_pos = QPropertyAnimation(dlg, b"pos", group)
        a_pos.setDuration(210)
        a_pos.setStartValue(start_pos)
        a_pos.setEndValue(end_pos)
        a_pos.setEasingCurve(QEasingCurve.OutCubic)
        group.addAnimation(a_pos)

        def _done(d=dlg, ep=end_pos):
            try:
                if not d.property("_hx_closing") and d.isVisible():
                    d.move(ep)
                    d.setWindowOpacity(1.0)
            except RuntimeError:
                pass

        group.finished.connect(_done)
        dlg.setProperty("_hx_open_group_ref", True)
        # 挂在对话框 Python 属性上防 GC（Qt parent 只管 C++ 生命周期）
        dlg._hx_open_group = group
        group.start()


def install(app: QApplication | None = None) -> None:
    """给 QApplication 挂上全局弹窗入场动画过滤器（幂等）。"""
    global _INSTALLED, _FILTER
    app = app or QApplication.instance()
    if app is None or _INSTALLED:
        return
    _FILTER = MotionEventFilter(app)
    app.installEventFilter(_FILTER)
    app._hx_motion_filter = _FILTER
    _INSTALLED = True


def dialog_done(dlg: QDialog, result: int) -> None:
    """统一处理 ConfirmDialog / RiskDialog 的 done：先淡出收回再真正结束。

    直接调用 QDialog.done(dlg, result)，绕过子类 override，杜绝递归。
    """
    if dlg.property("_hx_closing"):
        # 收回动画途中再按 Esc / 重复点按钮：忽略，以第一次的结果为准
        return
    if not enabled() or not can_animate_dialog(dlg) or not dlg.isVisible():
        QDialog.done(dlg, result)
        return

    # 停掉可能还没播完的入场动画，避免两组动画抢 windowOpacity
    open_group = getattr(dlg, "_hx_open_group", None)
    if open_group is not None:
        try:
            open_group.stop()
        except RuntimeError:
            pass

    dlg.setProperty("_hx_closing", True)
    start_pos = QPoint(dlg.pos())
    # 收回用纯透明度淡出（不改 pos）：Qt 属性动画在 finished 后还会写一次终值，
    # 若收回动画改过 pos 会在 exec() 返回后留下几像素偏移。
    anim = QPropertyAnimation(dlg, b"windowOpacity", dlg)
    anim.setDuration(130)
    anim.setStartValue(max(0.05, dlg.windowOpacity()))
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.InCubic)

    def _finish(d=dlg, r=result, pos=start_pos, a=anim):
        try:
            d.setProperty("_hx_closing", False)
            d.setProperty("_hx_open_animated", False)
            a.setEndValue(1.0)
            # 先结束并隐藏再恢复透明度，窗口已隐藏不会闪一下
            QDialog.done(d, r)
            d.setWindowOpacity(1.0)
        except RuntimeError:
            pass

    anim.finished.connect(_finish)
    dlg._hx_close_anim = anim
    anim.start()


def slide_in(widget, target: QPoint, dx: int = 0, dy: int = 12,
             duration: int = 210) -> None:
    """通用滑入：从 target 偏移 (dx, dy) 处淡入/移动到 target。"""
    widget.move(target + QPoint(dx, dy))
    if not enabled() or not widget.isVisible():
        widget.move(target)
        return
    old = getattr(widget, "_hx_slide_anim", None)
    if old is not None:
        old.stop()
    anim = QPropertyAnimation(widget, b"pos", widget)
    anim.setDuration(duration)
    anim.setStartValue(target + QPoint(dx, dy))
    anim.setEndValue(target)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    widget._hx_slide_anim = anim
    anim.start()


# ---------------------------------------------------------------------------
# 通用子控件动效：列表行出入场、成功反馈、呼吸灯
# ---------------------------------------------------------------------------

def pop_in(widget, dy: int = 8, delay: int = 0, duration: int = 240) -> None:
    """列表行/卡片入场：透明度淡入落位。

    注意：布局子项只做透明度淡入，不做 pos 位移动画 —— 布局随时可能重算几何，
    与 pos 动画互相覆盖会在 grab / 重绘时留下错位叠影；节奏感由 stagger 延迟提供。
    """
    if widget is None or not enabled():
        return
    if os.environ.get("HX_NO_POP"):  # 诊断开关：禁用入场动画
        return
    try:
        parent = widget.parentWidget()
        if parent is not None:
            lay = parent.layout()
            if lay is not None:
                lay.activate()
        eff = QGraphicsOpacityEffect(widget)
        eff.setOpacity(0.0)
        widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", widget)
        anim.setDuration(duration)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)

        def _done(w=widget):
            try:
                # 正在播删除淡出的行不要清特效：fade_out 的透明度动画还挂在 effect 上
                if getattr(w, "_hx_fadeout_anim", None) is None:
                    w.setGraphicsEffect(None)
            except RuntimeError:
                pass

        anim.finished.connect(_done)
        widget._hx_pop_group = anim
        if delay > 0:
            # 保存定时器引用：删除行时 fade_out 要能取消还没启动的入场
            widget._hx_pop_timer = QTimer(widget)
            widget._hx_pop_timer.setSingleShot(True)
            widget._hx_pop_timer.timeout.connect(anim.start)
            widget._hx_pop_timer.start(delay)
        else:
            anim.start()
    except Exception:
        pass


def fade_out(widget, duration: int = 150, on_done=None) -> None:
    """淡出后回调 on_done（用于删除行：动画播完再真正重建列表）。"""
    if widget is None:
        if on_done:
            on_done()
        return
    if not enabled():
        if on_done:
            on_done()
        return
    try:
        # 先停掉还没播完的入场动画（stop 会触发它的 finished，需要先立 fadeout 标志）
        widget._hx_fadeout_anim = True
        timer = getattr(widget, "_hx_pop_timer", None)
        if timer is not None:
            try:
                timer.stop()
            except RuntimeError:
                pass
            widget._hx_pop_timer = None
        group = getattr(widget, "_hx_pop_group", None)
        if group is not None:
            try:
                group.stop()
            except RuntimeError:
                pass
            widget._hx_pop_group = None
        eff = widget.graphicsEffect()
        if not isinstance(eff, QGraphicsOpacityEffect):
            eff = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", widget)
        anim.setDuration(duration)
        anim.setStartValue(max(0.05, eff.opacity()))
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.InCubic)

        def _done(w=widget):
            try:
                w.setGraphicsEffect(None)
            except RuntimeError:
                pass
            w._hx_fadeout_anim = None
            if on_done:
                try:
                    on_done()
                except Exception:
                    pass

        anim.finished.connect(_done)
        widget._hx_fadeout_anim = anim
        anim.start()
    except Exception:
        if on_done:
            on_done()


def flash(widget, duration: int = 320) -> None:
    """成功反馈：整件轻闪一下（透明度 1 → 0.5 → 1）。"""
    if widget is None or not enabled():
        return
    try:
        eff = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", widget)
        anim.setDuration(duration)
        anim.setKeyValueAt(0.0, 1.0)
        anim.setKeyValueAt(0.5, 0.5)
        anim.setKeyValueAt(1.0, 1.0)

        def _done(w=widget):
            try:
                w.setGraphicsEffect(None)
            except RuntimeError:
                pass

        anim.finished.connect(_done)
        widget._hx_flash_anim = anim
        anim.start()
    except Exception:
        pass


def glow(widget, color: str | None = None, duration: int = 760) -> None:
    """边框高亮脉冲一次：套用方案 / 保存成功时行卡片短暂亮起。"""
    if widget is None or not enabled():
        return
    try:
        col = QColor(color) if color else QColor(theme_accent())
        if not col.isValid():
            return
        base = widget.styleSheet() or ""
        if getattr(widget, "_hx_glow_restore", None) is None:
            widget._hx_glow_restore = base
        anim = QVariantAnimation(widget)
        anim.setDuration(duration)
        anim.setStartValue(0.0)
        anim.setKeyValueAt(0.35, 1.0)
        anim.setEndValue(0.0)

        def _apply(v, w=widget, b=base, c=col):
            try:
                a = max(0.0, min(1.0, float(v)))
                w.setStyleSheet(
                    b + f"\nborder: 1px solid rgba({c.red()},{c.green()},{c.blue()},{a:.2f});")
            except RuntimeError:
                pass

        def _done(w=widget):
            try:
                w.setStyleSheet(w._hx_glow_restore or "")
                w._hx_glow_restore = None
            except RuntimeError:
                pass

        anim.valueChanged.connect(_apply)
        anim.finished.connect(_done)
        widget._hx_glow_anim = anim
        anim.start()
    except Exception:
        pass


def breathing(widget, on: bool, minimum: float = 0.35, period: int = 1400) -> None:
    """状态点/状态文字循环呼吸（录制中、运行中）。on=False 恢复静止。"""
    if widget is None:
        return
    prev = getattr(widget, "_hx_breath_anim", None)
    if prev is not None:
        try:
            prev.stop()
        except RuntimeError:
            pass
        widget._hx_breath_anim = None
    try:
        if not on or not enabled():
            if getattr(widget, "_hx_breath_owned_effect", False):
                widget.setGraphicsEffect(None)
                widget._hx_breath_owned_effect = False
            return
        eff = widget.graphicsEffect()
        owned = False
        if not isinstance(eff, QGraphicsOpacityEffect):
            eff = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(eff)
            owned = True
        widget._hx_breath_owned_effect = owned
        anim = QPropertyAnimation(eff, b"opacity", widget)
        anim.setDuration(period)
        anim.setStartValue(1.0)
        anim.setKeyValueAt(0.5, minimum)
        anim.setEndValue(1.0)
        anim.setLoopCount(-1)
        widget._hx_breath_anim = anim
        anim.start()
    except Exception:
        pass


def theme_accent() -> str:
    """当前主题强调色（延迟导入避免循环依赖）。"""
    try:
        from . import theme
        return getattr(theme, "ACCENT", "#7c5cff")
    except Exception:
        return "#7c5cff"
