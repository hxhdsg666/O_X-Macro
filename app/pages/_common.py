# -*- coding: utf-8 -*-
"""页面公共小工具：表单行、分隔线、按钮。"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget, QFrame,
)

from .. import i18n, icons, theme
from ..core.binder import BindCapture
from ..core.keys import KeyBind
from ..widgets import Switch, hline, icon_badge

ROW_H = 47          # 标准表单行高度，所有页面统一
LABEL_W = 76        # 左侧标签列宽
CTRL_W = 240        # 右侧控件列宽


def _label_with_icon(text: str, size: int = 15) -> QWidget:
    """图标 + 字段名，整体占一列，保证所有行左边缘对齐。"""
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    h.addWidget(icon_badge(text, size))
    lab = QLabel(text)
    lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:13px;")
    h.addWidget(lab)
    h.addStretch(1)
    return box


def form_row(text: str,
             control: QWidget,
             hint: str = "",
             control_width: int = CTRL_W,
             height: int = ROW_H) -> QWidget:
    """左标签 / 右控件的一行，视觉上取代一格格堆叠的方块。

    提示文字放在标签下方，而不是和标签、控件挤同一行：
    英文的「Active while recording / 0 = no gap」横排时会把控件挤到窗口外，
    竖排后提示能拿到整列宽度，一行就放得下。
    """
    w = QWidget()
    # 英文提示会折行，固定行高会把第二行裁掉；给下限、允许长高。
    w.setMinimumHeight(height)
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(12)
    h.setAlignment(Qt.AlignVCenter)

    holder = QWidget()
    vh = QVBoxLayout(holder)
    vh.setContentsMargins(0, 0, 0, 0)
    vh.setSpacing(2)

    top = QHBoxLayout()
    top.setContentsMargins(0, 0, 0, 0)
    top.setSpacing(8)
    top.addWidget(icon_badge(text))
    lab = QLabel(text)
    lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:13px;")
    top.addWidget(lab)
    top.addStretch(1)
    vh.addLayout(top)

    if hint:
        hh = QLabel(hint)
        hh.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        hh.setWordWrap(True)
        hh.setMinimumWidth(0)
        vh.addWidget(hh)

    holder.setMinimumWidth(96)
    holder.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    h.addWidget(holder, 1)
    control.setFixedWidth(control_width)
    h.addWidget(control)
    return w


def ruled(widget: QWidget) -> QWidget:
    """行 + 细分隔线的组合，用于连续表单。"""
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(0)
    v.addWidget(widget)
    v.addWidget(hline())
    return box


def form_row_wide(text: str,
                  control: QWidget,
                  hint: str = "") -> QWidget:
    """标签一行、控件独占下一行。

    英文的分段控件放不进 240px 的右列（Hold to Restart / Hold to Continue
    三个按钮各要 90px+），横排时文字会互相压在一起、溢出按钮边界。
    这一版让控件吃满卡片宽度，按钮就有足够空间。
    """
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 8, 0, 8)
    v.setSpacing(7)

    top = QHBoxLayout()
    top.setContentsMargins(0, 0, 0, 0)
    top.setSpacing(8)
    top.addWidget(icon_badge(text))
    lab = QLabel(text)
    lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:13px;")
    top.addWidget(lab)
    if hint:
        hh = QLabel(hint)
        hh.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        hh.setWordWrap(True)
        hh.setMinimumWidth(0)
        top.addSpacing(4)
        top.addWidget(hh, 1)
    top.addStretch(1)
    v.addLayout(top)

    control.setMinimumWidth(0)
    control.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    v.addWidget(control)
    return w


def switch_row(title: str, desc: str = "", checked: bool = False,
               extra: QWidget | None = None):
    """一行 “标题+说明 …… 开关”，返回 (容器, 开关)。"""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 9, 0, 9)
    h.setSpacing(12)

    box = QVBoxLayout()
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(3)

    head = QWidget()
    hh = QHBoxLayout(head)
    hh.setContentsMargins(0, 0, 0, 0)
    hh.setSpacing(8)
    hh.addWidget(icon_badge(title))
    t = QLabel(title)
    t.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")
    hh.addWidget(t)
    hh.addStretch(1)
    box.addWidget(head)
    if desc:
        d = QLabel(desc)
        # 英文说明比中文长一倍，不换行会把整行最小宽度撑到 490+，
        # 卡片和页面跟着变宽，右侧内容就被窗口裁掉。
        d.setWordWrap(True)
        d.setMinimumWidth(0)
        d.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        d.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        box.addWidget(d)

    sw = Switch(checked)
    h.addLayout(box, 1)
    if extra is not None:
        h.addWidget(extra)
    h.addWidget(sw)
    return w, sw


def action_button(text: str, icon_name: str, variant: str = "ghost",
                  icon_color: str | None = None) -> QPushButton:
    """带矢量图标的操作按钮。"""
    b = QPushButton(" " + text)
    b.setProperty("variant", variant)
    b.setCursor(Qt.PointingHandCursor)
    b.setFixedHeight(38)
    if icon_color is None:
        icon_color = (theme.ON_ACCENT if variant == "primary"
                      else theme.DANGER if variant == "danger" else theme.TEXT)
    b.setIcon(icons.make_icon(icon_name, icon_color, 14))
    return b


def right_text(text: str, color: str | None = None, size: int = 11) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color:{color or theme.TEXT2}; font-size:{size}px;")
    return lab


def mono(text: str, color: str | None = None, size: int = 10) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(
        f"color:{color or theme.TEXT3}; font-size:{size}px; font-family:{theme.MONO};"
    )
    return lab


def left_output_guard(parent, output=None, scope: str | None = None) -> bool:
    """「输出键含左键」的统一保护流程：备份 → 警告 → 用户确认。

    返回 True 表示可以继续执行；False 表示用户取消，调用方要把改动退回去。
    同一组风险配置确认过一次就不再反复弹（ack 记在配置里）。
    """
    from ..core import backup, unified
    from ..dialogs import RiskDialog

    token = unified.risk_token(scope_value=scope, output=output)
    if not token or unified.is_acked(token):
        return True

    path = backup.snapshot("输出键包含鼠标左键")
    name = path.name if path else "备份写入失败"
    folder = str(path.parent) if path else ""
    dlg = RiskDialog(parent, name, folder)
    if dlg.exec() != QDialog.Accepted:
        return False
    unified.ack(token)
    return True


class ResponsivePage(QWidget):
    """两栏页面基类：宽度不够时自动改成上下单列，避免把内容挤出容器。

    子类需要实现 build()，返回 (根布局, 左块, 右块)，并给出 stretch 比例。
    """

    # 两栏布局的最小宽度约 830，所以阈值必须高于它，否则永远触发不了折叠；
    # 再用两个阈值做迟滞，避免折叠后宽度变化引起来回切换
    NARROW_AT = 840
    WIDE_AT = 872

    def __init__(self, parent=None):
        super().__init__(parent)
        self._narrow: bool | None = None

    def _make_root(self) -> QBoxLayout:
        # 注意：必须把 self 传进构造函数，否则布局不会挂到页面控件上
        root = QBoxLayout(QBoxLayout.LeftToRight, self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)
        self._root = root
        return root

    def set_columns(self, left: QWidget, right: QWidget,
                    left_stretch: int = 115, right_stretch: int = 100) -> None:
        self._left, self._right = left, right
        self._stretches = (left_stretch, right_stretch)
        self._root.addWidget(left, left_stretch)
        self._root.addWidget(right, right_stretch)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not hasattr(self, "_stretches"):
            return
        width = self.width()
        narrow = bool(self._narrow)
        if self._narrow is None:
            narrow = width < self.NARROW_AT
        elif narrow and width > self.WIDE_AT:
            narrow = False
        elif not narrow and width < self.NARROW_AT:
            narrow = True
        if narrow == self._narrow:
            return
        self._narrow = narrow
        if narrow:
            self._root.setDirection(QBoxLayout.TopToBottom)
            self._root.setStretch(0, 0)
            self._root.setStretch(1, 0)
        else:
            self._root.setDirection(QBoxLayout.LeftToRight)
            self._root.setStretch(0, self._stretches[0])
            self._root.setStretch(1, self._stretches[1])


class BindField(QWidget):
    """显示当前绑定 + 绑定按钮；绑定过程中会通知外层暂停全局监听。"""

    bind_changed = Signal(object)
    capture_started = Signal()
    capture_finished = Signal()

    def __init__(self, bind: KeyBind, title: str, hint: str, parent=None):
        super().__init__(parent)
        self._bind = bind
        self._title = title
        self._hint = hint

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)

        self.chip = QLabel(bind.label)
        self.chip.setAlignment(Qt.AlignCenter)
        self.chip.setFixedHeight(36)
        self.chip.setStyleSheet(
            f"color:{theme.TEXT}; background:{theme.INSET}; border-radius:10px;"
            "font-size:13px;"
        )

        self.btn = QPushButton("绑定")
        self.btn.setProperty("variant", "ghost")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFixedSize(62, 36)
        self.btn.clicked.connect(self._capture)

        h.addWidget(self.chip, 1)
        h.addWidget(self.btn)

    def bind(self) -> KeyBind:
        return self._bind

    def _capture(self) -> None:
        self.capture_started.emit()
        try:
            dlg = BindCapture(self.window(), self._title, self._hint)
            if dlg.exec() == QDialog.Accepted and dlg.result_bind is not None:
                self._bind = dlg.result_bind
                self.chip.setText(self._bind.label)
                self.bind_changed.emit(self._bind)
        finally:
            self.capture_finished.emit()

    def set_bind(self, bind: KeyBind) -> None:
        self._bind = bind
        self.chip.setText(bind.label)


class WindowMultiPicker(QDialog):
    """多选目标窗口，勾选顺序决定 AI 生成动作的顺序（AI 不能自己查看窗口）。"""

    def __init__(self, parent=None, selected: list[dict] | None = None):
        super().__init__(parent)
        self.setWindowTitle(i18n.t("选择要操作的窗口"))
        self.setStyleSheet(
            f"QDialog{{background:{theme.BG};}}"
            f"QLabel{{color:{theme.TEXT};}}"
            f"QCheckBox{{color:{theme.TEXT2};}}"
        )
        self.resize(480, 460)
        self.selected: list[dict] = list(selected or [])
        self._checks: list[tuple[QCheckBox, dict]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        tip = QLabel(
            "AI 无法自己查看或切换窗口。请按你希望的操作顺序勾选窗口，"
            "生成时会按这个顺序组织动作（例如先 QQ、再微信）。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        lay.addWidget(tip)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        holder = QWidget()
        vl = QVBoxLayout(holder)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        from ..core.appinfo import visible_windows
        try:
            windows = [w for w in visible_windows(60)
                       if ThemeAppName not in w.get("title", "")]
        except Exception:
            windows = []
        chosen_titles = {w.get("title") for w in self.selected}
        for w in windows:
            cb = QCheckBox(f"{w['app']}  ·  {w['title'][:44]}")
            cb.setChecked(w["title"] in chosen_titles)
            cb.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px; padding:4px;")
            vl.addWidget(cb)
            self._checks.append((cb, w))
        if not self._checks:
            empty = QLabel("没有检测到可见窗口，可稍后重试。")
            empty.setStyleSheet(f"color:{theme.TEXT3};")
            vl.addWidget(empty)
        vl.addStretch(1)
        scroll.setWidget(holder)
        lay.addWidget(scroll, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setProperty("variant", "ghost")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        ok = QPushButton("确定")
        ok.setProperty("variant", "primary")
        ok.clicked.connect(self._accept)
        row.addWidget(ok)
        lay.addLayout(row)

    def _accept(self) -> None:
        self.selected = [w for cb, w in self._checks if cb.isChecked()]
        self.accept()


ThemeAppName = "O_X 宏"
