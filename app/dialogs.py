# -*- coding: utf-8 -*-
"""两个小部件：选择目标窗口的对话框、轻量提示条。"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, Signal,
)
from PySide6.QtGui import QColor, QCursor, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from . import i18n, motion, theme


def _notice_popup_motion(w: QWidget, target: QPoint) -> None:
    """右下角顶层小窗：从右侧 22px 外滑入 + 淡入；总开关关掉动效时直接落位。"""
    w._hx_dismissing = False
    for attr in ("_hx_fade_anim", "_hx_pos_anim"):
        a = getattr(w, attr, None)
        if a is not None:
            a.stop()
    if not motion.enabled():
        w.move(target)
        w.setWindowOpacity(1.0)
        w.show()
        w.raise_()
        return
    start = target + QPoint(22, 0)
    w.move(start)
    w.setWindowOpacity(0.0)
    w.show()
    w.raise_()
    a_op = QPropertyAnimation(w, b"windowOpacity", w)
    a_op.setDuration(200)
    a_op.setStartValue(0.0)
    a_op.setEndValue(1.0)
    a_op.setEasingCurve(QEasingCurve.OutCubic)
    a_pos = QPropertyAnimation(w, b"pos", w)
    a_pos.setDuration(220)
    a_pos.setStartValue(start)
    a_pos.setEndValue(target)
    a_pos.setEasingCurve(QEasingCurve.OutCubic)
    w._hx_fade_anim = a_op
    w._hx_pos_anim = a_pos
    a_op.start()
    a_pos.start()


def _notice_dismiss_motion(w: QWidget) -> None:
    """右下角顶层小窗：140ms 淡出 + 右移收起，结束后恢复 opacity 供下次复用。"""
    if getattr(w, "_hx_dismissing", False) or not w.isVisible():
        return
    w._timer.stop()
    if not motion.enabled():
        w.hide()
        w.setWindowOpacity(1.0)
        return
    w._hx_dismissing = True
    for attr in ("_hx_fade_anim", "_hx_pos_anim"):
        a = getattr(w, attr, None)
        if a is not None:
            a.stop()
    a_op = QPropertyAnimation(w, b"windowOpacity", w)
    a_op.setDuration(145)
    a_op.setStartValue(max(0.05, w.windowOpacity()))
    a_op.setEndValue(0.0)
    a_op.setEasingCurve(QEasingCurve.InCubic)
    a_pos = QPropertyAnimation(w, b"pos", w)
    a_pos.setDuration(145)
    a_pos.setStartValue(QPoint(w.pos()))
    a_pos.setEndValue(w.pos() + QPoint(16, 0))
    a_pos.setEasingCurve(QEasingCurve.InCubic)

    def _fin():
        try:
            w._hx_dismissing = False
            w.hide()
            w.setWindowOpacity(1.0)
        except RuntimeError:
            pass

    a_op.finished.connect(_fin)
    w._hx_fade_anim = a_op
    w._hx_pos_anim = a_pos
    a_op.start()
    a_pos.start()


def _notice_hide_cleanup(w: QWidget, e) -> None:
    w._timer.stop()
    for attr in ("_hx_fade_anim", "_hx_pos_anim"):
        a = getattr(w, attr, None)
        if a is not None:
            a.stop()
    w._hx_dismissing = False
    w.setWindowOpacity(1.0)
    QWidget.hideEvent(w, e)
from .core.picker import ScreenPicker
from .core.winput import WindowInfo, enumerate_windows, window_at_point


class TargetRow(QFrame):
    """一行窗口选项。"""

    def __init__(self, info: WindowInfo | None, selected: bool, parent=None):
        super().__init__(parent)
        self._info = info
        self._selected = selected
        self.setFixedHeight(52)
        self.setCursor(Qt.PointingHandCursor)

        v = QVBoxLayout(self)
        v.setContentsMargins(12, 7, 12, 7)
        v.setSpacing(2)

        if info is None:
            # 「应用全局」这一行是写死的文案（不是窗口标题），必须跟着语言走；
            # 它构造于弹窗瞬间，控件树翻译来不及兜。
            name = i18n.t("应用全局")
            desc = i18n.t("不绑定窗口，等价真实鼠标键盘操作（会移动指针）")
        else:
            name = info.process or info.title[:20]
            desc = info.title

        self._name = QLabel(name)
        self._name.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")
        self._desc = QLabel()
        metrics = QFontMetrics(self._desc.font())
        self._desc.setText(metrics.elidedText(desc, Qt.ElideRight, 380))
        self._desc.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        v.addWidget(self._name)
        v.addWidget(self._desc)

    def set_selected(self, on: bool) -> None:
        self._selected = on
        self.update()

    def info(self) -> WindowInfo | None:
        return self._info

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._selected:
            p.setBrush(theme.qc(theme.INSET))
            p.setPen(QPen(theme.qc(theme.LINE2), 1))
        else:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(theme.qc(theme.LINE), 1))
        p.drawRoundedRect(rect, 10, 10)
        p.end()


class WindowPicker(QDialog):
    """录制前选择目标窗口。"""

    def __init__(self, parent=None, current: WindowInfo | None = None,
                 hotkey_foreground: WindowInfo | None = None,
                 title: str = ""):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(520, 560)
        self.result_info: WindowInfo | None = None
        self._rows: list[TargetRow] = []
        self._chosen: TargetRow | None = None
        # 弹窗自己会抢焦点；前台窗口必须由调用方在开弹窗前抓好后传进来
        self._foreground = hotkey_foreground

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 20, 22, 16)
        outer.setSpacing(0)

        title_label = QLabel(i18n.t(title or "选择录制目标"))
        title_label.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY}; font-size:22px;"
            "font-weight:600;"
        )
        sub = QLabel(i18n.t(
            "选定窗口后，回放会自动切到该窗口前台执行并跟随窗口位置；"
            "也可选「应用全局」在当前屏幕执行。可用「屏幕拾取」直接点窗口。"
        ))
        sub.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
        sub.setWordWrap(True)
        outer.addWidget(title_label)
        outer.addSpacing(4)
        outer.addWidget(sub)
        outer.addSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            f"QScrollArea{{background:transparent;border:none;}}"
            f"QScrollArea QWidget{{background:transparent;}}"
            f"QScrollBar:vertical{{background:{theme.CARD}; width:8px;"
            "border:none; margin:0;}"
            f"QScrollBar::handle:vertical{{background:{theme.HOVER};"
            "border-radius:4px; min-height:24px;}"
            f"QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical"
            "{background:transparent; height:0;}"
        )

        holder = QWidget()
        holder.setAttribute(Qt.WA_StyledBackground, True)
        holder.setStyleSheet("background:transparent;")
        self._list = QVBoxLayout(holder)
        self._list.setContentsMargins(0, 0, 0, 0)
        self._list.setSpacing(6)

        # 前台窗口排最前：用户多半就是在游戏里按的热键，那才是他想要的目标
        if self._foreground is not None and self._foreground.title:
            self._add_row(self._foreground, True)
        # 再放「应用全局」：即使之前的目标窗口已经不在了，点「用这个」
        # 也会明确落到全局模式，而不是带着一个空选择静默改变行为
        self._add_row(None, self._foreground is None)
        current_pid = QGuiApplication.applicationPid()
        try:
            # 全屏独占时普通枚举会把其它窗口全 cloaked 掉，连游戏自己都看不到
            windows = enumerate_windows(skip_pid=current_pid, include_cloaked=True)
        except Exception:
            windows = []
        seen = {r.info().title for r in self._rows if r.info() is not None}
        for info in windows:
            if info.title in seen:
                continue
            seen.add(info.title)
            self._add_row(info, bool(current and current.title == info.title))
        self._list.addStretch(1)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        outer.addSpacing(10)

        # 手工输入：标题被改过、窗口暂时 cloaked、或列表就是抓不到时兜底
        manual = QHBoxLayout()
        manual.setSpacing(8)
        self.ed_manual = QLineEdit()
        self.ed_manual.setPlaceholderText(
            i18n.t("找不到窗口？输入窗口标题或进程名，例如 cs2"))
        self.ed_manual.setFixedHeight(34)
        self.ed_manual.setStyleSheet(
            f"QLineEdit{{background:{theme.INSET}; border:none; border-radius:9px;"
            f"color:{theme.TEXT}; padding:0 12px; font-size:12px;}}"
        )
        btn_screen = QPushButton(i18n.t("屏幕拾取"))
        btn_screen.setProperty("variant", "ghost")
        btn_screen.setCursor(Qt.PointingHandCursor)
        btn_screen.setFixedHeight(34)
        btn_screen.clicked.connect(self._pick_from_screen)
        manual.addWidget(self.ed_manual, 1)
        manual.addWidget(btn_screen)
        outer.addLayout(manual)
        outer.addSpacing(10)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = QPushButton(i18n.t("取消"))
        cancel.setProperty("variant", "ghost")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setFixedHeight(34)
        cancel.clicked.connect(self.reject)
        ok = QPushButton(i18n.t("用这个"))
        ok.setProperty("variant", "primary")
        ok.setCursor(Qt.PointingHandCursor)
        ok.setFixedHeight(34)
        ok.clicked.connect(self._accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        outer.addLayout(row)

    # ------------------------------------------------------------------
    def _add_row(self, info: WindowInfo | None, selected: bool) -> None:
        row = TargetRow(info, False)
        row.mousePressEvent = lambda e, r=row: self._select(r, e)  # type: ignore
        self._list.addWidget(row)
        self._rows.append(row)
        if selected:
            # 同一时刻只能有一个选中项；后面命中的窗口要覆盖默认的「应用全局」
            for r in self._rows:
                r.set_selected(r is row)
            self._chosen = row

    def _select(self, row: TargetRow, event) -> None:
        self._chosen = row
        for r in self._rows:
            r.set_selected(r is row)
        if event.type() == event.Type.MouseButtonDblClick:
            self._accept()

    def _pick_from_screen(self) -> None:
        """临时收起弹窗，让用户直接点一下目标窗口。"""
        self.hide()
        # 不能拿隐藏的模态框当父窗口：子对话框会被模态链卡住
        picker = ScreenPicker(None)
        picked: dict[str, WindowInfo | None] = {"info": None}

        def on_pick(x: int, y: int) -> None:
            # 遮罩自己就是最上层窗口：不先收起来，WindowFromPoint 只会拿到遮罩
            picker.hide()
            QGuiApplication.processEvents()
            info = window_at_point(x, y)
            if info is not None and info.title:
                picked["info"] = info

        picker.picked.connect(on_pick)
        try:
            picker.exec()
        finally:
            picker.deleteLater()
        if picked["info"] is not None:
            self.result_info = picked["info"]
            self.accept()
        else:
            self.show()
            self.raise_()

    def _accept(self) -> None:
        manual = self.ed_manual.text().strip()
        if manual:
            # 标题 / 进程名都填成用户输入，resolve_target 两条路都能命中
            self.result_info = WindowInfo(0, manual, manual)
        elif self._chosen is not None:
            self.result_info = self._chosen.info()
        self.accept()

    def done(self, r: int) -> None:
        motion.dialog_done(self, r)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 18, 18)
        p.end()


class ConfirmDialog(QDialog):
    """危险操作的确认框，替代风格不统一的 QMessageBox。"""

    def __init__(self, parent, title: str, message: str, ok_text: str = "确定"):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(404, 196)

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 18)
        v.setSpacing(0)

        t = QLabel(title)
        t.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY}; font-size:17px;"
        )
        msg = QLabel(message)
        msg.setWordWrap(True)
        msg.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px; line-height:1.6;")
        v.addWidget(t)
        v.addSpacing(10)
        v.addWidget(msg)
        v.addStretch(1)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = QPushButton(i18n.t("取消"))
        cancel.setProperty("variant", "ghost")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setFixedHeight(34)
        cancel.clicked.connect(self.reject)
        ok = QPushButton(ok_text)
        ok.setProperty("variant", "danger")
        ok.setCursor(Qt.PointingHandCursor)
        ok.setFixedHeight(34)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)

    def done(self, r: int) -> None:
        motion.dialog_done(self, r)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 18, 18)
        p.end()


class RiskDialog(QDialog):
    """左键输出的风险确认：先备份，再执行。

    刻意把「备份文件名」和「Alt + 回车」写在同一屏里 ——
    真出事的时候用户只会记得刚刚看到的那一句。
    """

    def __init__(self, parent, backup_name: str, backup_dir: str = ""):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(492, 322)

        v = QVBoxLayout(self)
        v.setContentsMargins(26, 22, 26, 18)
        v.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(12)
        head.addWidget(self._badge())
        title = QLabel("输出键包含鼠标左键")
        # 标题用正文字体加粗：17-18px 的展示字体横画会粘连，警告要一眼看清
        title.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.FONT}; font-size:18px;"
            "font-weight:600;"
        )
        head.addWidget(title, 1)
        v.addLayout(head)
        v.addSpacing(12)

        body = QLabel(
            "连点器会把左键当作输出反复按下，和你的正常点击混在一起；"
            "一旦点得太快，可能连「停止」都点不到。"
        )
        body.setWordWrap(True)
        body.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; line-height:1.6;"
        )
        v.addWidget(body)
        v.addSpacing(12)

        box = QFrame()
        box.setObjectName("BackupBox")
        box.setAttribute(Qt.WA_StyledBackground, True)
        box.setFixedHeight(52)
        box.setStyleSheet(
            f"QFrame#BackupBox{{background:{theme.INSET}; border:none;"
            "border-radius:11px;}"
        )
        bh = QHBoxLayout(box)
        bh.setContentsMargins(13, 0, 13, 0)
        bh.setSpacing(8)
        cap = QLabel("已自动备份当前配置")
        cap.setStyleSheet(f"color:{theme.TEXT2}; font-size:11px;")
        name = QLabel(backup_name or "—")
        name.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};"
        )
        name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        bh.addWidget(cap)
        bh.addStretch(1)
        bh.addWidget(name)
        v.addWidget(box)
        if backup_dir:
            path = QLabel(backup_dir)
            path.setStyleSheet(
                f"color:{theme.TEXT3}; font-size:10px; font-family:{theme.MONO};"
            )
            path.setAlignment(Qt.AlignRight)
            v.addSpacing(4)
            v.addWidget(path)

        v.addSpacing(10)
        tip = QLabel(
            f'<span style="color:{theme.TEXT3};">若无法返回，按 </span>'
            f'<span style="color:{theme.TEXT}; font-weight:600;">Alt + 回车</span>'
            f'<span style="color:{theme.TEXT3};"> 恢复到本次备份。</span>'
        )
        tip.setTextFormat(Qt.RichText)
        tip.setWordWrap(True)
        tip.setStyleSheet(f"font-size:12px; color:{theme.TEXT3};")
        v.addWidget(tip)
        v.addStretch(1)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = QPushButton(i18n.t("取消"))
        cancel.setProperty("variant", "ghost")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setFixedHeight(34)
        cancel.clicked.connect(self.reject)
        ok = QPushButton("确定继续")
        ok.setProperty("variant", "danger")
        ok.setCursor(Qt.PointingHandCursor)
        ok.setFixedHeight(34)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        v.addLayout(row)

    def done(self, r: int) -> None:
        motion.dialog_done(self, r)

    @staticmethod
    def _badge() -> QWidget:
        lab = QLabel("!")
        lab.setAlignment(Qt.AlignCenter)
        lab.setFixedSize(38, 38)
        lab.setStyleSheet(
            f"background:{theme.DANGER_SOFT}; color:{theme.DANGER};"
            "border-radius:12px; font-size:21px; font-weight:700;"
        )
        return lab

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 18, 18)
        p.end()


class Toast(QWidget):
    """底部居中的轻提示，2.6 秒后自动淡出。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self._text = ""
        self._kind = "ok"
        self.hide()

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(180)
        # 只连一次：淡出结束才隐藏。以前在 _fade_out 里反复 connect(self.hide)，
        # 第二次 show_message 的淡入动画一结束就会把提示条隐藏掉。
        self._anim.finished.connect(self._on_anim_finished)
        self._pos_anim = QPropertyAnimation(self, b"pos", self)
        self._pos_anim.setDuration(200)
        self._pos_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._target_pos = QPoint(0, 0)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

    def show_message(self, text: str, kind: str = "ok") -> None:
        self._text, self._kind = text, kind
        self._resize_to_text()
        self._reposition()
        self._watch_parent()
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()
        self._pos_anim.stop()
        if motion.enabled():
            self._pos_anim.setDuration(210)
            self._pos_anim.setStartValue(self._target_pos + QPoint(0, 12))
            self._pos_anim.setEndValue(self._target_pos)
            self._pos_anim.start()
        else:
            self.move(self._target_pos)
        self._timer.start(2600)

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(0.0)
        self._anim.start()
        self._pos_anim.stop()
        if motion.enabled():
            self._pos_anim.setDuration(180)
            self._pos_anim.setStartValue(QPoint(self.pos()))
            self._pos_anim.setEndValue(self._target_pos + QPoint(0, 8))
            self._pos_anim.start()

    def _on_anim_finished(self) -> None:
        # 只有真的淡到透明才隐藏；淡入结束（opacity=1）不能隐藏
        if self._effect.opacity() <= 0.01:
            self.hide()
            self._pos_anim.stop()
            self._pos_anim.setEndValue(self._target_pos)
            self.move(self._target_pos)

    def _resize_to_text(self) -> None:
        metrics = QFontMetrics(self.font())
        need = metrics.horizontalAdvance(self._text)
        width = max(180, min(520, need + 74))
        # 超过 520px 的长提示直接省略号收尾，不能硬裁成半句话
        self._shown = (self._text if need + 74 <= 520
                       else metrics.elidedText(self._text, Qt.ElideRight, 520 - 74))
        self.setFixedSize(width, 44)
        self.setToolTip(self._text if self._shown != self._text else "")

    def _watch_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None and parent is not getattr(self, "_watched", None):
            try:
                parent.installEventFilter(self)
                self._watched = parent
            except RuntimeError:
                self._watched = None

    def eventFilter(self, obj, event):
        # 窗口缩放时提示条跟着重新居中，不会停在旧位置
        if obj is getattr(self, "_watched", None) and event.type() == QEvent.Resize:
            self._reposition()
        return super().eventFilter(obj, event)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self._target_pos = QPoint(
            (parent.width() - self.width()) // 2,
            parent.height() - self.height() - 72)
        if not self._pos_anim.state() == QPropertyAnimation.State.Running:
            self.move(self._target_pos)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD2))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)

        color = (theme.DANGER if self._kind == "error" else
                 theme.WARN if self._kind == "warn" else theme.TEXT)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(16, self.height() / 2 - 3.5, 7, 7))

        p.setPen(QColor(theme.TEXT))
        p.drawText(self.rect().adjusted(32, 0, -14, 0),
                   Qt.AlignVCenter | Qt.AlignLeft,
                   getattr(self, "_shown", self._text))
        p.end()


class TrayHint(QWidget):
    """最小化到托盘后的自绘小窗：替代系统 Toast，不占任务栏、不抢焦点。

    贴屏幕右下角。点正文恢复主窗；点红色 ✕ 直接完全退出（省去去托盘右键退出）；
    无操作按设置的秒数自动收起，鼠标移开后 0.7 秒快速收起。
    """

    restore_requested = Signal()
    quit_requested = Signal()

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(392, 86)
        self.setCursor(Qt.PointingHandCursor)

        root = QHBoxLayout(self)
        root.setContentsMargins(18, 12, 14, 12)
        root.setSpacing(10)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.dot.setStyleSheet(
            f"background:{theme.ACCENT}; border-radius:4px; border:none;")
        self.title = QLabel("已最小化到托盘")
        self.title.setStyleSheet(
            f"color:{theme.TEXT}; font-size:13px; font-weight:600; background:transparent;")
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        title_row.addWidget(self.dot)
        title_row.addWidget(self.title)
        title_row.addStretch(1)
        self.body = QLabel("双击托盘图标可恢复窗口")
        self.body.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; background:transparent;")
        self.body.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        left.addLayout(title_row)
        left.addWidget(self.body)
        left.addStretch(1)
        root.addLayout(left, 1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(3)
        self.btn_quit = QPushButton("✕")
        self.btn_quit.setFixedSize(36, 30)
        self.btn_quit.setCursor(Qt.PointingHandCursor)
        self.btn_quit.setFocusPolicy(Qt.NoFocus)
        self.btn_quit.setStyleSheet(
            f"QPushButton{{background:{theme.DANGER}; color:#FFFFFF;"
            f"border:1px solid {theme.DANGER}; border-radius:8px;"
            "font-size:15px; font-weight:700; padding:0;}"
            "QPushButton:hover{background:#FF7B63; border-color:#FF7B63;}"
            "QPushButton:pressed{background:#C94832; border-color:#C94832;}")
        self.btn_quit.clicked.connect(self.quit_requested.emit)
        self.cap = QLabel("点击即可完全退出")
        self.cap.setAlignment(Qt.AlignCenter)
        self.cap.setStyleSheet(
            f"color:{theme.DANGER}; font-size:11px; font-weight:600; background:transparent;")
        self.cap.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        right.addWidget(self.btn_quit, 0, Qt.AlignHCenter)
        right.addWidget(self.cap)
        root.addLayout(right)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

    def dismiss(self) -> None:
        _notice_dismiss_motion(self)

    def popup(self, seconds: float = 4.0) -> None:
        """刷新中英文文案，定位到当前屏幕可用区域右下角并显示。"""
        self.title.setText(i18n.t("已最小化到托盘"))
        self.body.setText(i18n.t("双击托盘图标可恢复窗口"))
        self.cap.setText(i18n.t("点击即可完全退出"))
        self.btn_quit.setToolTip(i18n.t("点击即可完全退出，结束整个程序"))
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        target = self.pos()
        if screen is not None:
            geo = screen.availableGeometry()
            target = QPoint(geo.right() - self.width() - 17,
                            geo.bottom() - self.height() - 17)
        _notice_popup_motion(self, target)
        self._timer.start(int(max(1.0, min(30.0, float(seconds)))) * 1000)

    def enterEvent(self, e):
        self._timer.stop()
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self.isVisible() and not getattr(self, "_hx_dismissing", False):
            # 鼠标移开后 0.7 秒即收起，不重新等一整轮
            self._timer.start(700)
        super().leaveEvent(e)

    def hideEvent(self, e):
        _notice_hide_cleanup(self, e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            e.accept()
            self.restore_requested.emit()
            return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.end()


class CornerNotice(QWidget):
    """与「最小化右下角提示（TrayHint）」同款外观的通用右下角小窗。

    用在总开关切换、急停反馈等场景：
      - 顶层无边框小工具窗，不占任务栏、不抢焦点（WA_ShowWithoutActivating）；
      - 贴在鼠标所在屏幕的右下角，按提示时长秒数自动收起，鼠标移开 0.7s 收起；
      - 右侧小叉只关闭这条提示（不会退出软件，避免和托盘红叉混淆）；
      - 宽度按中英文实际字宽自适应，超出上限时省略号收尾并挂完整 Tooltip。
    """

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(392, 86)
        self.setCursor(Qt.PointingHandCursor)
        self._accent = theme.ACCENT

        root = QHBoxLayout(self)
        root.setContentsMargins(18, 12, 14, 12)
        root.setSpacing(10)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.dot.setStyleSheet(
            f"background:{theme.ACCENT}; border-radius:4px; border:none;")
        self.title = QLabel()
        self.title.setStyleSheet(
            f"color:{theme.TEXT}; font-size:13px; font-weight:600; background:transparent;")
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        title_row.addWidget(self.dot)
        title_row.addWidget(self.title, 1)
        self.body = QLabel()
        self.body.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; background:transparent;")
        self.body.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        left.addLayout(title_row)
        left.addWidget(self.body)
        left.addStretch(1)
        root.addLayout(left, 1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(3)
        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedSize(36, 30)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setFocusPolicy(Qt.NoFocus)
        self.btn_close.setStyleSheet(
            f"QPushButton{{background:{theme.CARD2}; color:{theme.TEXT2};"
            f"border:1px solid {theme.LINE2}; border-radius:8px;"
            "font-size:14px; font-weight:700; padding:0;}"
            f"QPushButton:hover{{color:{theme.TEXT}; border-color:{theme.TEXT3};}}")
        self.btn_close.clicked.connect(self.dismiss)
        self.cap = QLabel()
        self.cap.setAlignment(Qt.AlignCenter)
        self.cap.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        self.cap.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        right.addWidget(self.btn_close, 0, Qt.AlignHCenter)
        right.addWidget(self.cap)
        root.addLayout(right)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.dismiss)

    def dismiss(self) -> None:
        _notice_dismiss_motion(self)

    def popup(self, title: str, body: str, kind: str = "ok", seconds: float = 4.0) -> None:
        """显示提示。title/body 传中文原句即可，内部走 i18n.t 自动翻成当前语言。"""
        t_title = i18n.t(title)
        t_body = i18n.t(body)
        dot_color = (theme.DANGER if kind in ("error", "estop") else
                     theme.WARN if kind == "warn" else theme.ACCENT)
        self.dot.setStyleSheet(
            f"background:{dot_color}; border-radius:4px; border:none;")
        # 按实际字体量宽：390 不够时扩到 480，再长就省略号 + Tooltip，绝不硬裁半个词
        fm_t = QFontMetrics(self.title.font())
        fm_b = QFontMetrics(self.body.font())
        need = max(fm_t.horizontalAdvance(t_title), fm_b.horizontalAdvance(t_body))
        # 固定开销 = 左右 margins + dot + 间距 + 右侧按钮列 + 布局间距
        fixed = 18 + 8 + 8 + 36 + 10 + 14 + 8
        target_w = max(392, min(500, need + fixed))
        avail_text_w = target_w - fixed - 6
        self.title.setText(fm_t.elidedText(t_title, Qt.ElideRight, avail_text_w))
        self.body.setText(fm_b.elidedText(t_body, Qt.ElideRight, avail_text_w))
        tip = f"{t_title}\n{t_body}" if (self.title.text() != t_title
                                        or self.body.text() != t_body) else ""
        self.setToolTip(tip)
        self.title.setToolTip(tip)
        self.body.setToolTip(tip)
        self.cap.setText(i18n.t("关闭提示"))
        self.btn_close.setToolTip(i18n.t("关闭这条提示（不会退出软件）"))
        self.btn_close.setStyleSheet(
            f"QPushButton{{background:{theme.CARD2}; color:{theme.TEXT2};"
            f"border:1px solid {theme.LINE2}; border-radius:8px;"
            "font-size:14px; font-weight:700; padding:0;}"
            f"QPushButton:hover{{color:{theme.TEXT}; border-color:{theme.TEXT3};}}")
        self.setFixedSize(target_w, 86)
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        target = self.pos()
        if screen is not None:
            geo = screen.availableGeometry()
            target = QPoint(geo.right() - self.width() - 17,
                            geo.bottom() - self.height() - 17)
        _notice_popup_motion(self, target)
        self._timer.start(int(max(1.0, min(30.0, float(seconds)))) * 1000)

    def enterEvent(self, e):
        self._timer.stop()
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self.isVisible() and not getattr(self, "_hx_dismissing", False):
            self._timer.start(700)
        super().leaveEvent(e)

    def hideEvent(self, e):
        _notice_hide_cleanup(self, e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            e.accept()
            self.dismiss()
            return
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(QPen(theme.qc(theme.LINE2), 1))
        p.setBrush(QColor(theme.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.end()
