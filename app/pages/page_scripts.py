# -*- coding: utf-8 -*-
"""脚本库：录制成品的管理、选择与回放。

两种进入方式：
    · 普通模式 —— 点「回放」直接在这里回放，点一行只是选中；
    · 选择模式 —— 从宏录制页点「选择」进来，点一行选中，再点「选择」
      就把这条交给宏录制页；真正的回放由用户在宏页面按「开始回放」触发。

顺带承担改名、绑脚本热键、复制、删除、导入导出、搜索排序。
"""

from __future__ import annotations

import os
import pathlib

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSizePolicy, QSpacerItem, QVBoxLayout,
    QWidget,
)

from .. import config, i18n, icons, sysdlg, theme
from ..core import (feedback, hotkeys, macros, playback, power, qtguard,
                    target_exec)
from ..core.binder import BindCapture
from ..core.keys import KeyBind
from ..core.recorder import Player
from ..core.winput import resolve_target
from ..dialogs import ConfirmDialog, Toast
from ..power_switch import BranchSwitchBar
from ..widgets import Card, ChipRow, hline
from ._common import action_button

COLS = {"hot": 54, "app": 104, "dur": 68, "events": 62, "act": 144, "time": 96}
PICK_HINT = "点一行选中，再点右侧「选择」把它带到宏页面"


def parse_hotkey(text: str) -> KeyBind | None:
    if not text or ":" not in text:
        return None
    kind, value = text.split(":", 1)
    value = value.strip()
    if kind not in ("key", "mouse") or not value:
        return None
    # 和 page_macro.parse_hotkey 保持一致：键名统一小写，旧配置的 F7 也能生效
    return KeyBind(kind, value.lower())


def _check_style() -> str:
    """批量勾选框：复用主题色，和列表里的 chip /  segmented 同一套视觉。"""
    return (
        "QCheckBox{background:transparent;}"
        f"QCheckBox::indicator{{width:14px;height:14px;border-radius:4px;"
        f"border:1px solid {theme.LINE};background:{theme.CARD2};}}"
        f"QCheckBox::indicator:hover{{border:1px solid {theme.ACCENT};}}"
        f"QCheckBox::indicator:checked{{background:{theme.ACCENT};"
        f"border:1px solid {theme.ACCENT};}}"
    )


# ----------------------------------------------------------------------------
# 编辑对话框：改名 + 脚本热键
# ----------------------------------------------------------------------------
class EditDialog(QDialog):
    def __init__(self, parent, macro: macros.Macro, validator=None, warner=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(430, 322)

        self.name = macro.name
        self.hotkey = macro.hotkey or ""
        self._original_hotkey = self.hotkey
        self.duplicate = False
        self._validator = validator
        self._warner = warner
        self._error = ""

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 18)
        v.setSpacing(0)

        title = QLabel("编辑录制")
        title.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY}; font-size:17px;"
        )
        sub = QLabel("改名，或者给它绑一个「按一下就回放」的独立热键")
        sub.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        v.addWidget(title)
        v.addSpacing(4)
        v.addWidget(sub)
        v.addSpacing(16)

        v.addWidget(self._caption("名称"))
        v.addSpacing(6)
        self.edit = QLineEdit(macro.name)
        self.edit.setFixedHeight(38)
        self.edit.setStyleSheet(
            f"QLineEdit{{background:{theme.INSET}; border:none; border-radius:10px;"
            f"color:{theme.TEXT}; padding:0 12px; font-size:13px;"
            f"selection-background-color:{theme.ACCENT}; selection-color:#FFFFFF;}}"
            f"QLineEdit:focus{{background:{theme.CARD2};}}"
        )
        v.addWidget(self.edit)
        v.addSpacing(14)

        v.addWidget(self._caption("脚本热键"))
        v.addSpacing(6)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.chip = QLabel()
        self.chip.setFixedHeight(34)
        self.chip.setAlignment(Qt.AlignCenter)
        self.chip.setStyleSheet(
            f"color:{theme.TEXT}; background:{theme.INSET}; border-radius:9px;"
            "font-size:12px;"
        )
        self._sync_chip()

        bind = QPushButton("绑定")
        bind.setProperty("variant", "ghost")
        bind.setCursor(Qt.PointingHandCursor)
        bind.setFixedHeight(34)
        bind.setMinimumWidth(62)
        bind.clicked.connect(self._capture)

        clear = QPushButton("清除")
        clear.setCursor(Qt.PointingHandCursor)
        clear.setFixedHeight(34)
        clear.setMinimumWidth(48)
        clear.setStyleSheet(
            f"QPushButton{{background:transparent; border:none; color:{theme.TEXT3};"
            "font-size:12px;}"
            f"QPushButton:hover{{color:{theme.DANGER};}}"
        )
        clear.clicked.connect(self._clear_hotkey)

        row.addWidget(self.chip, 1)
        row.addWidget(bind)
        row.addWidget(clear)
        v.addLayout(row)
        v.addSpacing(6)

        tip = QLabel("建议用 F 键或鼠标侧键 —— 字母键会在你打字时被误触发")
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        v.addWidget(tip)

        # 鼠标键的用途提醒：右键这类键在游戏里本来就有动作，
        # 绑成热键会两个动作一起触发。和全局热键的提醒同一套口径。
        self.warn_label = QLabel("")
        self.warn_label.setWordWrap(True)
        self.warn_label.setStyleSheet(
            f"color:{theme.WARN if hasattr(theme, 'WARN') else theme.TEXT2};"
            "font-size:11px;")
        self.warn_label.hide()
        v.addWidget(self.warn_label)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color:{theme.DANGER}; font-size:11px;")
        self.error_label.hide()
        v.addWidget(self.error_label)
        v.addStretch(1)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        copy = QPushButton("复制一份")
        copy.setProperty("variant", "ghost")
        copy.setCursor(Qt.PointingHandCursor)
        copy.setFixedHeight(34)
        copy.clicked.connect(self._duplicate)
        cancel = QPushButton("取消")
        cancel.setProperty("variant", "ghost")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setFixedHeight(34)
        cancel.clicked.connect(self.reject)
        ok = QPushButton("保存")
        ok.setProperty("variant", "primary")
        ok.setCursor(Qt.PointingHandCursor)
        ok.setFixedHeight(34)
        ok.clicked.connect(self._accept)
        btns.addWidget(copy)
        btns.addStretch(1)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        v.addLayout(btns)

    @staticmethod
    def _caption(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        return lab

    def _sync_chip(self) -> None:
        bind = parse_hotkey(self.hotkey)
        if bind is None:
            self.chip.setText(i18n.t("未绑定"))
            self.chip.setStyleSheet(
                f"color:{theme.TEXT3}; background:{theme.INSET}; border-radius:9px;"
                "font-size:12px;"
            )
        else:
            self.chip.setText(bind.label)
            self.chip.setStyleSheet(
                f"color:{theme.ACCENT}; background:{theme.ACCENT_SOFT};"
                "border-radius:9px; font-size:12px; font-weight:600;"
            )

    def _capture(self) -> None:
        dlg = BindCapture(self, "绑定脚本热键", "按下这个键就直接回放这条脚本")
        if dlg.exec() == QDialog.Accepted and dlg.result_bind is not None:
            self.hotkey = f"{dlg.result_bind.kind}:{dlg.result_bind.value}"
            self._clear_error()
            self._sync_chip()
            # 绑完立刻提示这个键在游戏里的用途，别等保存才说
            if self._warner is not None:
                self._warn(self._warner(self.hotkey))
            else:
                self._warn(None)

    def _clear_hotkey(self) -> None:
        self.hotkey = ""
        self._clear_error()
        self._sync_chip()
        self._warn(None)

    def _clear_error(self) -> None:
        self._error = ""
        self.error_label.clear()
        self.error_label.hide()

    def _warn(self, text: str | None) -> None:
        """显示/隐藏软提醒（不拦保存，只告诉用户这个键在游戏里的用途）。"""
        if text:
            self.warn_label.setText(text)
            self.warn_label.show()
        else:
            self.warn_label.clear()
            self.warn_label.hide()

    def _duplicate(self) -> None:
        self.duplicate = True
        self.accept()

    def _accept(self) -> None:
        changed = self.hotkey.strip().lower() != self._original_hotkey.strip().lower()
        if changed and self.hotkey and self._validator is not None:
            error = self._validator(self.hotkey)
            if error:
                # 留在对话框里改，别把用户刚输入的键位丢掉
                self._error = error
                self.error_label.setText(error)
                self.error_label.show()
                self._warn(None)
                return
        # 软提醒：鼠标键在游戏里的用途。有提醒也允许保存——用户可能真要用。
        if self._warner is not None and self.hotkey:
            self._warn(self._warner(self.hotkey))
        else:
            self._warn(None)
        self.name = self.edit.text().strip() or self.name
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


# ----------------------------------------------------------------------------
# 列表行
# ----------------------------------------------------------------------------
class MacroRow(QFrame):
    """两行式条目：名字 + 一行元信息（应用 · 时长 · 时间 · 事件数），操作收在右侧。"""

    activated = Signal(object)
    play_clicked = Signal(object)
    stop_clicked = Signal(object)
    edit_clicked = Signal(object)
    delete_clicked = Signal(object)

    def __init__(self, macro: macros.Macro, parent=None):
        super().__init__(parent)
        self._macro = macro
        self._selected = False
        self._hover = False
        self._playing = False
        self._paused = False
        self._pick_mode = False
        self._flash = False
        self._flash_left = 0

        self.setFixedHeight(66)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_StyledBackground, False)

        h = QHBoxLayout(self)
        h.setContentsMargins(14, 0, 12, 0)
        h.setSpacing(12)

        # 批量勾选框：只负责标记，不参与原来的单选 / 回放状态
        self.check = QCheckBox()
        self.check.setFixedWidth(22)
        self.check.setToolTip(i18n.t("勾选后可批量导出 / 删除"))
        self.check.setStyleSheet(_check_style())
        h.addWidget(self.check)

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)

        name = QLabel()
        fm = QFontMetrics(name.font())
        name.setText(fm.elidedText(macro.name, Qt.ElideRight, 360))
        name.setToolTip(macro.name)
        name.setStyleSheet(f"color:{theme.TEXT}; font-size:14px; font-weight:700;")

        meta = QLabel(
            f"{macro.app}  ·  {macros.human_duration(macro.duration)}"
            f"  ·  {macros.human_created(macro.created)}"
            f"  ·  {len(macro.events)} {i18n.t('事件')}"
        )
        meta.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
        meta.setToolTip(str(macro.created))

        col.addWidget(name)
        col.addWidget(meta)
        h.addLayout(col, 1)

        # 脚本热键：绑了才亮出一枚键帽；没绑就留白，不占视线
        bind = parse_hotkey(macro.hotkey)
        self.hot = QLabel(bind.label if bind else "")
        self.hot.setAlignment(Qt.AlignCenter)
        if bind:
            self.hot.setStyleSheet(
                f"color:{theme.TEXT}; background:{theme.INSET};"
                f"border:1px solid {theme.LINE}; border-radius:8px;"
                "font-size:11px; font-weight:600; padding:3px 9px;"
            )
        self.hot.setVisible(bool(bind))
        h.addWidget(self.hot)

        self.btn_play = QPushButton(i18n.t("播放"))
        self.btn_play.setCursor(Qt.PointingHandCursor)
        self.btn_play.setFixedHeight(30)
        self.btn_play.setMinimumWidth(56)
        self.btn_play.clicked.connect(lambda: self.play_clicked.emit(macro))

        # 暂停/续接走同一个按钮（回放 → 暂停 → 继续），彻底停止单独一个按钮。
        self.btn_stop = QPushButton(i18n.t("停止"))
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setFixedHeight(30)
        self.btn_stop.setMinimumWidth(46)
        self.btn_stop.clicked.connect(lambda: self.stop_clicked.emit(macro))
        self.btn_stop.setVisible(False)
        self._style_play(False)

        edit = QPushButton(i18n.t("编辑"))
        edit.setCursor(Qt.PointingHandCursor)
        edit.setFixedHeight(30)
        edit.setMinimumWidth(44)
        edit.setStyleSheet(
            f"QPushButton{{background:transparent; border:none; border-radius:10px;"
            f"color:{theme.TEXT3}; font-size:12px; padding:0;}}"
            f"QPushButton:hover{{background:{theme.HOVER}; color:{theme.TEXT};}}"
        )
        edit.clicked.connect(lambda: self.edit_clicked.emit(macro))

        delete = QPushButton("×")
        delete.setCursor(Qt.PointingHandCursor)
        delete.setFixedSize(26, 26)
        delete.setToolTip(i18n.t("删除"))
        delete.setStyleSheet(
            f"QPushButton{{background:transparent; border:none; color:{theme.TEXT3};"
            "font-size:15px; padding:0;}"
            f"QPushButton:hover{{color:{theme.DANGER}; background:{theme.DANGER_SOFT};}}"
        )
        delete.clicked.connect(lambda: self.delete_clicked.emit(macro))

        h.addWidget(self.btn_play)
        h.addWidget(self.btn_stop)
        h.addWidget(edit)
        h.addWidget(delete)

    def macro(self) -> macros.Macro:
        return self._macro

    def _style_play(self, playing: bool) -> None:
        self.btn_stop.setVisible(playing or self._paused)
        if self._paused:
            self.btn_play.setText(i18n.t("继续"))
            self.btn_play.setStyleSheet(
                f"QPushButton{{background:{theme.TEXT}; border:none; border-radius:15px;"
                f"color:{theme.BG}; font-size:12px; font-weight:600; padding:0 10px;}}"
            )
        elif playing:
            self.btn_play.setText(i18n.t("暂停"))
            self.btn_play.setStyleSheet(
                f"QPushButton{{background:{theme.INSET}; border:none; border-radius:15px;"
                f"color:{theme.TEXT}; font-size:12px; padding:0 10px;}}"
            )
            self.btn_stop.setStyleSheet(
                f"QPushButton{{background:transparent; border:1px solid {theme.DANGER};"
                f"border-radius:15px; color:{theme.DANGER}; font-size:12px; padding:0 10px;}}"
            )
        elif self._pick_mode:
            # 选择模式下这个按钮只是"把它带过去"，叫「回放」会让人以为点了就跑
            self.btn_play.setText(i18n.t("选择"))
            self.btn_play.setStyleSheet(
                f"QPushButton{{background:{theme.TEXT}; border:none; border-radius:15px;"
                f"color:{theme.BG}; font-size:12px; font-weight:600; padding:0 10px;}}"
            )
        else:
            self.btn_play.setText(i18n.t("播放"))
            self.btn_play.setStyleSheet(
                f"QPushButton{{background:{theme.INSET}; border:none; border-radius:15px;"
                f"color:{theme.TEXT}; font-size:12px; padding:0 10px;}}"
                f"QPushButton:hover{{background:{theme.TEXT}; color:{theme.BG};}}"
            )

    def set_pick_mode(self, on: bool) -> None:
        self._pick_mode = on
        # 选择模式只能有一个目标，勾选框会让人以为能多选带走
        self.check.setVisible(not on)
        self._style_play(self._playing)

    def set_selected(self, on: bool) -> None:
        if on == self._selected:
            return
        self._selected = on
        self.update()

    def is_selected(self) -> bool:
        return self._selected

    def set_playing(self, on: bool) -> None:
        self._playing = on
        if not on:
            self._paused = False
        self._style_play(on)
        self.update()

    def set_paused(self, on: bool) -> None:
        self._paused = on
        if on:
            self._playing = False
        self._style_play(not on)
        self.update()

    def flash(self) -> None:
        """保存后跳过来时闪两下，帮用户把眼睛落到这一行。"""
        self._flash_left = 4
        self._flash = True
        try:
            self.update()
        except RuntimeError:          # 行已被列表重载销毁
            return
        qtguard.after(220, self._flash_tick, self)

    def _flash_tick(self) -> None:
        if self._flash_left <= 0:
            self._flash = False
            try:
                self.update()
            except RuntimeError:          # 行已经被列表重载销毁
                pass
            return
        self._flash_left -= 1
        self._flash = not self._flash
        try:
            self.update()
        except RuntimeError:
            return
        qtguard.after(220, self._flash_tick, self)

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.activated.emit(self._macro)
        super().mousePressEvent(e)

    def paintEvent(self, e):
        state = self._playing or self._selected or self._hover or self._flash
        if not state:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._playing:
            p.setBrush(theme.qc(theme.DANGER_SOFT))
            p.setPen(QPen(theme.with_alpha(theme.DANGER, 120), 1))
        elif self._flash:
            p.setBrush(theme.qc(theme.ACCENT_SOFT))
            p.setPen(QPen(theme.qc(theme.ACCENT), 1))
        elif self._selected:
            p.setBrush(theme.qc(theme.INSET))
            p.setPen(QPen(theme.with_alpha(theme.TEXT, 46), 1))
        else:
            p.setBrush(theme.qc(theme.HOVER))
            p.setPen(Qt.NoPen)
        p.drawRoundedRect(rect, 14, 14)
        p.end()


class ScriptsPage(QWidget):
    script_picked = Signal(object)       # 选择模式下确认了一条
    pick_cancelled = Signal()
    macros_changed = Signal()
    play_started = Signal()
    play_stopped = Signal()
    record_requested = Signal()      # 空列表时的「去录一段」

    def __init__(self, parent=None):
        super().__init__(parent)
        self.player = Player()
        self.player.stopped.connect(self._on_player_stopped)
        self.player.started.connect(self._on_player_started)
        self.player.failed.connect(lambda msg: self._toast(msg, "error"))

        self._rows: dict[str, MacroRow] = {}
        self._selected_mid: str | None = None
        # 批量勾选：和单选（_selected_mid）完全分开，互不影响
        self._checked: set[str] = set()
        self._playing_mid: str | None = None
        # 已按下播放但还没真正起播（全局模式要让开窗口 180ms）。
        # 这期间上一条的 stopped 会迟到，不能拿来清掉新手次的状态。
        self._launching_mid: str | None = None
        self._launch_timer: QTimer | None = None
        self._prep = target_exec.PlayPreparer(self)   # 与宏页共用同一套目标准备与坐标映射
        self._active_spec: dict | None = None
        self._bg_mode = False
        # 暂停态：保留 Player 的断点，按钮显示「继续」，再点从断点接着放。
        self._paused = False
        self._pausing = False
        self._pause_mid: str | None = None
        self._last_opts: dict = {}
        self._pick = False
        self._sort = "recent"
        self._query = ""
        self._toast_widget = None
        # 录制/回放/停止/统一触发/连点器占用的键，由主窗同步进来
        self._reserved: set[str] = set()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        card = Card("全部脚本", "共 0 条 · 本地保存")
        self.card = card
        body = card.body()
        body.setSpacing(8)

        # ---------------- 工具条 ----------------
        bar = QWidget()
        self._bar_grid = QGridLayout(bar)
        bh = self._bar_grid
        bh.setContentsMargins(0, 0, 0, 2)
        bh.setHorizontalSpacing(8)
        bh.setVerticalSpacing(8)

        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(i18n.t("搜索名称 / 应用"))
        self.search.setFixedHeight(36)
        # 英文 placeholder 比中文长一倍，给一个下限，别被右侧按钮挤没
        self.search.setMinimumWidth(180)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_search)
        pal = self.search.palette()
        pal.setColor(pal.ColorRole.PlaceholderText, QColor(theme.TEXT3))
        self.search.setPalette(pal)

        self.sort_chips = ChipRow(["最近", "名称", "时长"], "最近")
        self.sort_chips.changed.connect(self._on_sort)
        self.sort_chips.setMinimumWidth(204)

        self.btn_import = self._tool("导入", "download")
        self.btn_import.clicked.connect(self._import)
        self.btn_export = self._tool("导出", "save")
        self.btn_export.clicked.connect(self._export)
        self.btn_folder = self._tool("文件夹", "folder")
        self.btn_folder.clicked.connect(self._open_folder)

        self.check_all = QCheckBox(i18n.t("全选"))
        self.check_all.setToolTip(i18n.t("全选 / 取消全选（只对当前筛选结果生效）"))
        self.check_all.setStyleSheet(
            _check_style() + f"QCheckBox{{color:{theme.TEXT3}; font-size:12px;}}")
        self.check_all.setTristate(True)
        self.check_all.clicked.connect(self._on_check_all)
        self._toolbar_widgets = (self.check_all, self.search, self.sort_chips,
                                 self.btn_import, self.btn_export, self.btn_folder)
        self._toolbar_narrow = None
        self._reflow_toolbar(False)

        # 支路开关横条：脚本库回放与每条脚本的独立热键共用脚本支路
        branch_row = QWidget()
        brh = QHBoxLayout(branch_row)
        brh.setContentsMargins(0, 0, 0, 4)
        brh.setSpacing(12)
        br_txt = QVBoxLayout()
        br_txt.setContentsMargins(0, 0, 0, 0)
        br_txt.setSpacing(2)
        br_title = QLabel(i18n.t("脚本支路（并联于总开关）"))
        br_title.setStyleSheet(f"color:{theme.TEXT}; font-size:12px; font-weight:600;")
        br_hint = QLabel(i18n.t("控制脚本库回放与每条脚本的独立热键；关闭后热键不误触"))
        br_hint.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        br_hint.setWordWrap(True)
        br_txt.addWidget(br_title)
        br_txt.addWidget(br_hint)
        brh.addLayout(br_txt, 1)
        self.branch_bar = BranchSwitchBar(
            "scripts", "脚本支路",
            "脚本支路：关闭后脚本库回放与脚本独立热键暂停，录制/回放主热键不受影响")
        self.branch_bar.setMinimumWidth(196)
        self.branch_bar.toggled.connect(lambda on: power.set_branch_on("scripts", on))
        brh.addWidget(self.branch_bar, 0)
        body.addWidget(branch_row)
        body.addWidget(hline())
        body.addWidget(bar)

        # ---------------- 选择模式提示 ----------------
        self.banner = QFrame()
        self.banner.setObjectName("PickBanner")
        self.banner.setAttribute(Qt.WA_StyledBackground, True)
        self.banner.setStyleSheet(
            f"QFrame#PickBanner{{background:{theme.ACCENT_SOFT}; border:none;"
            "border-radius:12px;}"
        )
        bv = QHBoxLayout(self.banner)
        bv.setContentsMargins(14, 10, 10, 10)
        bv.setSpacing(10)
        ico = QLabel("🎯")
        ico.setStyleSheet(
            'font-family:"Segoe UI Emoji"; font-size:13px; background:transparent;'
        )
        btxt = QLabel(PICK_HINT)
        btxt.setStyleSheet(f"color:{theme.ACCENT}; font-size:12px; font-weight:600;")
        cancel = QPushButton("取消选择")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.setFixedHeight(26)
        cancel.setStyleSheet(
            f"QPushButton{{background:{theme.CARD}; border:none; border-radius:8px;"
            f"color:{theme.TEXT2}; font-size:11px; padding:0 12px;}}"
            f"QPushButton:hover{{color:{theme.ACCENT};}}"
        )
        cancel.clicked.connect(self.cancel_pick)
        bv.addWidget(ico)
        bv.addWidget(btxt, 1)
        bv.addWidget(cancel)
        self.banner.hide()
        body.addWidget(self.banner)

        # ---------------- 批量操作条（有人勾选才出现） ----------------
        self.batch_bar = QFrame()
        self.batch_bar.setObjectName("BatchBar")
        self.batch_bar.setAttribute(Qt.WA_StyledBackground, True)
        self.batch_bar.setStyleSheet(
            f"QFrame#BatchBar{{background:{theme.ACCENT_SOFT}; border:none;"
            "border-radius:12px;}"
        )
        bvh = QHBoxLayout(self.batch_bar)
        bvh.setContentsMargins(12, 6, 10, 6)
        bvh.setSpacing(8)
        self.batch_label = QLabel("已选 0 条")
        self.batch_label.setStyleSheet(
            f"color:{theme.ACCENT}; font-size:12px; font-weight:600;"
        )
        bvh.addWidget(self.batch_label, 1)
        for text, slot in (("导出选中", self._batch_export),
                           ("删除选中", self._batch_delete),
                           ("取消选择", self._clear_checked)):
            b = QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(26)
            b.setStyleSheet(
                f"QPushButton{{background:{theme.CARD}; border:none; border-radius:8px;"
                f"color:{theme.TEXT2}; font-size:11px; padding:0 12px;}}"
                f"QPushButton:hover{{color:{theme.ACCENT};}}"
            )
            b.clicked.connect(slot)
            bvh.addWidget(b)
        self.batch_bar.hide()
        body.addWidget(self.batch_bar)

        # 表头并入工具条（全选在左）；列信息写进每行的第二行，不再占一整条表头。
        self.head_row = QWidget(self)
        self.head_row.hide()
        self.head_line = hline()
        self.head_line.hide()

        # ---------------- 列表 ----------------
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")

        holder = QWidget()
        holder.setAttribute(Qt.WA_StyledBackground, False)
        self.list_layout = QVBoxLayout(holder)
        self.list_layout.setContentsMargins(0, 4, 0, 4)
        self.list_layout.setSpacing(2)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(holder)
        body.addWidget(self.scroll, 1)

        root.addWidget(card, 1)
        self.reload()
        power.branch_signal().connect(self._on_branch_changed)
        power.changed_signal().connect(self._on_power_changed)
        self._sync_branch_ui()

    def _on_power_changed(self, on: bool) -> None:
        if not on and self._playing_mid is not None:
            self.stop_playback()
        self._sync_branch_ui()

    def _on_branch_changed(self, part: str, on: bool) -> None:
        if part != "scripts":
            return
        if not on:
            # 关闭脚本支路：停掉脚本库正在跑/暂停的回放，不影响连点或宏页录制
            if self._playing_mid is not None:
                self.stop_playback()
        self._sync_branch_ui()

    def _sync_branch_ui(self) -> None:
        ok = power.branch_on("scripts")
        if hasattr(self, "branch_bar"):
            self.branch_bar.set_on(ok, emit=False)
            self.branch_bar.set_master_on(power.on())
        self._sync_playing()
        if hasattr(self, "card"):
            self._sync_card_sub()

    def _sync_card_sub(self) -> None:
        if not power.can_run("scripts") and not self._pick:
            self.card.set_sub(i18n.t(power.branch_blocked_reason("scripts")))
        else:
            self.card.set_sub(getattr(self, "_card_sub_normal", i18n.t("本地保存")))

    def _reflow_toolbar(self, narrow: bool) -> None:
        """宽屏一行排开，窄屏把搜索独占一行、其余操作落到第二行。"""
        if narrow == self._toolbar_narrow or not hasattr(self, "_bar_grid"):
            return
        self._toolbar_narrow = narrow
        grid = self._bar_grid
        widgets = self._toolbar_widgets
        for w in widgets:
            grid.removeWidget(w)
        for c in range(7):
            grid.setColumnStretch(c, 0)
        check, search, sort, imp, exp, folder = widgets
        if narrow:
            grid.addWidget(check, 0, 0)
            grid.addWidget(search, 0, 1, 1, 6)
            grid.addWidget(sort, 1, 0, 1, 3)
            grid.addWidget(imp, 1, 3)
            grid.addWidget(exp, 1, 4)
            grid.addWidget(folder, 1, 5)
            grid.setColumnStretch(6, 1)
        else:
            grid.addWidget(check, 0, 0)
            grid.addWidget(search, 0, 1)
            grid.addWidget(sort, 0, 2)
            grid.addWidget(imp, 0, 3)
            grid.addWidget(exp, 0, 4)
            grid.addWidget(folder, 0, 5)
            grid.setColumnStretch(1, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reflow_toolbar(self.width() < 900)

    # ------------------------------------------------------------------
    @staticmethod
    def _tool(text: str, icon_name: str) -> QPushButton:
        b = action_button(text, icon_name, "ghost")
        b.setProperty("compact", True)
        b.setFixedHeight(34)
        return b

    def _toast(self, text: str, kind: str = "ok") -> None:
        text = i18n.t(text)
        try:
            ok = (self._toast_widget is not None
                  and self._toast_widget.parent() is self.window())
        except RuntimeError:          # 主题重建后旧的 C++ 对象已销毁
            ok = False
        if not ok:
            self._toast_widget = Toast(self.window())
        self._toast_widget.show_message(text, kind)

    # ------------------------------------------------------------------
    # 选择模式
    # ------------------------------------------------------------------
    def begin_pick(self) -> None:
        self._pick = True
        self.banner.show()
        self._card_sub_normal = i18n.t("选择模式 · 点「选择」带回宏页面")
        self.card.set_sub(self._card_sub_normal)
        self._sync_playing()
        self.reload()
        if self._selected_mid is None and self._rows:
            self._select(next(iter(self._rows)))
        self.search.setFocus()

    # ------------------------------------------------------------------
    # 脚本热键校验
    # ------------------------------------------------------------------
    def set_reserved_hotkeys(self, tokens: set[str]) -> None:
        self._reserved = {t.lower() for t in tokens}

    def _validate_hotkey(self, text: str, current_mid: str | None = None) -> str | None:
        """返回错误文案；None 表示这个键可以绑。

        以前冲突只在注册时悄悄跳过：列表上显示着 F8，按下去却是开始录制。
        现在保存前就拦住，并说明被谁占用。

        鼠标键（尤其右键）另有一层提醒：它在游戏里本来就有动作，
        绑成热键会两个动作一起触发。这个只提示不拦，和全局热键的
        「游戏操作键」提醒保持同一套口径。
        """
        bind = parse_hotkey(text)
        if bind is None:
            return None
        if bind.kind == "mouse" and bind.value == "left":
            return "鼠标左键会被每一次正常点击误触发，请换成 F 键或鼠标侧键"
        token = f"{bind.kind}:{bind.value}".lower()
        if token in self._reserved:
            return f"{bind.label} 已经是录制 / 回放 / 停止 / 统一触发或连点器在用，换一个键"
        for other in macros.list_macros():
            if other.mid == current_mid:
                continue
            if (other.hotkey or "").lower() == text.lower():
                return f"{bind.label} 已经被「{other.name}」占用，换一个键"
        return None

    def _hotkey_warning(self, text: str) -> str | None:
        """脚本热键的软提醒（鼠标键在游戏里的用途），不拦保存。"""
        bind = parse_hotkey(text)
        if bind is None:
            return None
        return hotkeys.warning(bind, "脚本热键")

    def cancel_pick(self) -> None:
        """取消选择：退出选择模式，并把高亮一起清掉。

        只隐藏横幅不够——行还亮着、宏页里还留着刚带过去的脚本，
        用户按开始键仍然会跑，看起来就像"取消没生效"。
        """
        if not self._pick:
            return
        self.end_pick(clear_selection=True)
        self.pick_cancelled.emit()

    def end_pick(self, clear_selection: bool = False) -> None:
        self._pick = False
        self.banner.hide()
        if clear_selection:
            self._selected_mid = None
        self.reload()
        if clear_selection:
            # reload 会把第一行自动选中，这里再抹掉高亮
            for row in self._rows.values():
                row.set_selected(False)

    def is_picking(self) -> bool:
        return self._pick

    # ------------------------------------------------------------------
    # 列表
    # ------------------------------------------------------------------
    def showEvent(self, e):
        super().showEvent(e)
        self.reload()          # 每次切到这一页都重读磁盘，免得看到旧列表

    def _on_search(self, text: str) -> None:
        self._query = text.strip().casefold()
        self.reload()

    def _on_sort(self, name: str) -> None:
        # 用索引取排序键，不能用按钮文字：英文模式下 ChipRow 的文字会被
        # 翻译成 Recent / Name / Duration，拿英文去比中文字面量永远不命中。
        keys = ("recent", "name", "duration")
        idx = self.sort_chips._group.checkedId()
        self._sort = keys[idx] if 0 <= idx < len(keys) else "recent"
        self.reload()

    def _items(self) -> list[macros.Macro]:
        items = macros.list_macros()
        if self._query:
            items = [
                m for m in items
                if self._query in m.name.casefold() or self._query in m.app.casefold()
            ]
        if self._sort == "name":
            items.sort(key=lambda m: m.name.casefold())
        elif self._sort == "duration":
            items.sort(key=lambda m: m.duration, reverse=True)
        return items

    def reload(self) -> None:
        items = self._items()
        # 切页/改搜索都会重进这里。内容没变就别把上百行控件删了重建，
        # 只同步选中态即可 —— 这是「切页面卡一下」的主要来源之一。
        sig = tuple((m.mid, m.name, m.created, m.duration, m.hotkey,
                     len(m.events)) for m in items)
        if (sig == getattr(self, "_list_sig", None)
                and self._rows and self.list_layout.count() > 1):
            self._sync_after_reload(items)
            return
        self._list_sig = sig
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._rows = {}

        for macro in items:
            row = MacroRow(macro)
            row.activated.connect(lambda m: self._select(m.mid))
            row.play_clicked.connect(self._on_play)
            row.stop_clicked.connect(lambda m: self.stop_playback())
            row.edit_clicked.connect(self._on_edit)
            row.delete_clicked.connect(self._on_delete)
            row.set_pick_mode(self._pick)
            row.check.setChecked(macro.mid in self._checked)
            row.check.toggled.connect(
                lambda on, mid=macro.mid: self._on_checked(mid, on)
            )
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
            self._rows[macro.mid] = row

        if not items:
            self.list_layout.insertWidget(0, self._build_empty(), 1)
        self._sync_after_reload(items)

    def _sync_after_reload(self, items: list) -> None:
        if self._selected_mid not in self._rows:
            self._selected_mid = next(iter(self._rows), None)
        # 已删除 / 被筛掉的脚本不该继续留在批量选择里
        self._checked.intersection_update(self._rows)
        for mid, row in self._rows.items():
            row.set_selected(mid == self._selected_mid)
            row.set_pick_mode(self._pick)
            row.check.setChecked(mid in self._checked)
        self._sync_batch_controls()
        self._sync_playing()
        total = len(macros.list_macros())
        if self._pick:
            sub_text = i18n.t(f"选择模式 · 共 {total} 条 · 点「选择」带回")
        elif self._query:
            sub_text = i18n.t(f"找到 {len(items)} / {total} 条")
        else:
            sub_text = i18n.t(f"共 {total} 条 · 本地保存")
        self._card_sub_normal = sub_text
        if power.can_run("scripts") or self._pick:
            self.card.set_sub(sub_text)
        else:
            self._sync_card_sub()

    # ------------------------------------------------------------------
    # 批量操作：勾选与原来的单选 / 回放各走各的，互不覆盖
    # ------------------------------------------------------------------
    def _sync_batch_controls(self) -> None:
        n = len(self._checked)
        total = len(self._rows)
        self.batch_label.setText(i18n.t(f"已选 {n} 条 · 可批量导出 / 删除"))
        self.batch_bar.setVisible(n > 0 and not self._pick)
        self.check_all.setVisible(bool(total) and not self._pick)
        if n == 0:
            state = Qt.Unchecked
        elif n == total:
            state = Qt.Checked
        else:
            state = Qt.PartiallyChecked
        self.check_all.setCheckState(state)

    def _on_checked(self, mid: str, on: bool) -> None:
        if on:
            self._checked.add(mid)
        else:
            self._checked.discard(mid)
        self._sync_batch_controls()

    def _on_check_all(self, on: bool) -> None:
        for row in self._rows.values():
            row.check.setChecked(on)
        self._sync_batch_controls()

    def _clear_checked(self) -> None:
        for row in self._rows.values():
            row.check.setChecked(False)
        self._checked.clear()
        self._sync_batch_controls()

    def _batch_export(self) -> None:
        mids = [mid for mid in self._checked if mid in self._rows]
        if not mids:
            return
        dlg = sysdlg.make_file_dialog(
            self, "save", i18n.t("导出选中录制"),
            str(pathlib.Path.home() / "macros_selected.json"),
            i18n.t("JSON 文件 (*.json)"),
        )
        if not dlg.exec():
            return
        path = dlg.selectedFiles()[0] if dlg.selectedFiles() else ""
        if not path:
            return
        try:
            count = macros.export_many(path, mids)
        except Exception as exc:                 # noqa: BLE001
            self._toast(f"导出失败：{exc}", "error")
            return
        self._toast(f"已导出 {count} 条录制")

    def _batch_delete(self) -> None:
        mids = [mid for mid in self._checked if mid in self._rows]
        if not mids:
            return
        names = [self._rows[mid].macro().name for mid in mids]
        detail = "\n".join(names[:6])
        if len(names) > 6:
            detail += f"\n……另有 {len(names) - 6} 条"
        dlg = ConfirmDialog(self.window(), f"删除这 {len(mids)} 条录制？",
                            detail + "\n删除后无法恢复。", "删除")
        if dlg.exec() != QDialog.Accepted:
            return
        if self._playing_mid in mids:
            self.player.stop()
        for mid in mids:
            macros.delete_macro(mid)
        if self._selected_mid in mids:
            self._selected_mid = None
        self._checked.clear()
        self.reload()
        self._toast(f"已删除 {len(mids)} 条")
        self.macros_changed.emit()

    def _build_empty(self) -> QWidget:
        """空列表：居中说一句人话，再给一个直接去录的入口。"""
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 24, 0, 24)
        v.setSpacing(9)
        v.addStretch(1)

        ico = QLabel()
        ico.setAlignment(Qt.AlignHCenter)
        ico.setPixmap(icons.make_pixmap("library", theme.TEXT3, 30))
        ico.setStyleSheet("background:transparent;")
        # 空状态是运行时按搜索词现拼的，控件树遍历翻不到（时机不固定），
        # 这里直接取译文。
        title = QLabel(i18n.t("没有匹配的脚本" if self._query else "还没有录制"))
        title.setAlignment(Qt.AlignHCenter)
        title.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:14px; font-weight:600;")

        desc = QLabel(i18n.t(
            "换个关键词，或者清空搜索框" if self._query
            else "在宏录制页点「开始录制」，选个窗口后按录制键开录，再按一次就保存"
        ))
        desc.setAlignment(Qt.AlignHCenter)
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")

        v.addWidget(ico)
        v.addWidget(title)
        v.addWidget(desc)

        if not self._query:
            go = QPushButton("去录一段")
            go.setProperty("variant", "primary")
            go.setCursor(Qt.PointingHandCursor)
            go.setFixedHeight(34)
            go.setMinimumWidth(112)
            go.clicked.connect(self.record_requested.emit)
            v.addSpacing(4)
            v.addWidget(go, 0, Qt.AlignHCenter)
        v.addStretch(1)
        return box

    def _select(self, mid: str | None) -> None:
        self._selected_mid = mid
        for rid, row in self._rows.items():
            row.set_selected(rid == mid)

    def focus(self, mid: str, flash: bool = True) -> None:
        """外部调用：重载后选中并滚动到某一条。"""
        self._selected_mid = mid
        self.reload()

        # 延时回调里不能直接抓行对象 —— 这期间列表可能又 reload 了一次，
        # 旧行已被销毁，再去碰它就是 RuntimeError
        def reveal() -> None:
            row = self._rows.get(mid)
            if row is None:
                return
            try:
                self.scroll.ensureWidgetVisible(row, 0, 60)
                if flash:
                    row.flash()
            except RuntimeError:
                pass

        QTimer.singleShot(30, reveal)

    def focus_latest(self) -> None:
        items = macros.list_macros()
        if items:
            self.focus(items[0].mid)
        else:
            self.reload()

    # ------------------------------------------------------------------
    # 回放
    # ------------------------------------------------------------------
    def _on_play(self, macro: macros.Macro) -> None:
        if self._pick:
            self.script_picked.emit(macro)
            return
        # 同一条按第二次：播放中→暂停，暂停中→从断点续接。
        # 彻底停止走每行的独立「停止」按钮。
        if self._playing_mid == macro.mid:
            if self._paused:
                self.resume_play()
            else:
                self.pause_play()
            return
        self.play_macro(macro)

    def play_macro(self, macro: macros.Macro) -> None:
        if not power.can_run("scripts"):
            self._toast(power.branch_blocked_reason("scripts"), "error")
            return
        if not macro.events:
            self._toast("这条录制没有事件", "error")
            return
        self._prep.cancel()
        self._cancel_launch()
        self._pausing = False
        self.player.stop()
        self._clear_pause()
        self._launching_mid = macro.mid
        self._playing_mid = macro.mid
        self._sync_playing()
        self._select(macro.mid)
        # 与宏页共用同一套目标解析：宏自身绑定窗口优先遵守界面规则；
        # 若宏存为全局但「目标窗口」行明确选了窗口，脚本库回放也切到该窗口。
        self._active_spec = target_exec.resolve_play_spec(
            macro.target, prefer_macro_target=False)

        # 脚本库的回放固定单次、固定归位起点；回放范围/倍速/跟随与宏页共享设置。
        self._last_opts = playback.opts(loops=1, anchor=True)
        self.play_started.emit()
        self._begin_sequence(macro, resume=False)

    def _begin_sequence(self, macro: macros.Macro, *, resume: bool) -> None:
        """与宏页完全一致的回放准备：收面板 → 激活目标窗口 → 映射坐标 → 开跑。"""
        if not resume:
            self._bg_mode = bool(playback.load().get("background", False))
        self._launching_mid = macro.mid

        def hide_main() -> None:
            win = self.window()
            if win is not None:
                win.showMinimized()

        self._prep.start(
            self._active_spec,
            macro.events,
            on_ready=lambda info: self._on_prepared(macro, info, resume),
            on_failed=lambda msg: self._on_prepare_failed(macro, msg),
            hide_cb=hide_main,
            origin_hwnd=0,
            background=self._bg_mode,
            allow_fallback=bool(config.get("macro_allow_global_fallback", False)),
        )

    def _on_prepared(self, macro: macros.Macro, info: dict, resume: bool) -> None:
        if self._playing_mid != macro.mid:
            return                          # 准备期间已被停止/急停
        if info.get("fell_back"):
            self._toast("目标窗口暂时不可用，本次按全局模式执行", "error")
        self._launch(macro, info["target"], resume=resume,
                     events=info.get("events"))

    def _on_prepare_failed(self, macro: macros.Macro, message: str) -> None:
        if self._playing_mid != macro.mid:
            return
        self._launching_mid = None
        self._playing_mid = None
        self._clear_pause()
        self._sync_playing()
        self._restore_window()
        self.play_stopped.emit()
        self._toast(message, "error")

    def _cancel_launch(self) -> None:
        """撤掉还没执行的起播定时器（换片 / 起播前按停都要用）。"""
        self._prep.cancel()
        if self._launch_timer is not None:
            self._launch_timer.stop()
            self._launch_timer = None

    def _launch(self, macro: macros.Macro, target, resume: bool = False,
                events: list | None = None) -> None:
        self._launch_timer = None
        if self._launching_mid != macro.mid or self._playing_mid != macro.mid:
            return
        self._launching_mid = None
        try:
            opts = dict(self._last_opts or playback.opts(loops=1, anchor=True))
            opts["target"] = target
            opts["resume"] = resume
            evs = macro.events if events is None else events
            self.player.play(evs, **opts)
            if not resume:
                self._sync_playing()
        except Exception as exc:                 # noqa: BLE001
            self._toast(f"回放启动失败：{exc}", "error")
            self._playing_mid = None
            self._sync_playing()
            self.play_stopped.emit()

    def pause_play(self) -> None:
        """暂停：保住引擎断点，按钮变「继续」，进度不清。"""
        if self._playing_mid is None or self._paused:
            return
        self._pausing = True
        if self._launching_mid is not None:
            # 窗口还在让开、线程没起来：撤掉起播，断点记在开头。
            # mark_start 不会发 stopped，所以这里自己把守卫撤掉。
            self._cancel_launch()
            self._launching_mid = None
            self.player.mark_start()
            self._pausing = False
        elif self.player.is_running():
            # pause() 发出的 stopped 是跨线程异步的，必须留着 _pausing
            # 等 _on_player_stopped 收到回声再清，否则暂停态当场被冲掉。
            self.player.pause()
        self._paused = True
        self._pause_mid = self._playing_mid
        self._sync_playing()
        self._restore_window()               # 面板叫回来，方便看进度/点继续
        self._toast(i18n.t("已暂停 · 点「继续」从断点接着放"))

    def resume_play(self) -> None:
        """从断点接着放：不再等 180ms，也不重做归位（别抢用户鼠标）。"""
        if not self._paused or self._pause_mid is None:
            return
        macro = next((m.macro() for mid, m in self._rows.items()
                      if mid == self._pause_mid), None)
        if macro is None or not self.player.has_checkpoint():
            # 断点没了（换片/已到末尾）：当新的一次从头放
            self.play_macro(macro) if macro is not None else self._clear_pause()
            return
        self._clear_pause()
        self._playing_mid = macro.mid
        self._launching_mid = macro.mid
        self._active_spec = target_exec.resolve_play_spec(
            macro.target, prefer_macro_target=False)
        self._sync_playing()
        if not power.can_run("scripts"):
            self._toast(power.branch_blocked_reason("scripts"), "error")
            self._launching_mid = None
            self._playing_mid = None
            self._sync_playing()
            return
        self.play_started.emit()
        # 续接也必须先收起本面板并确认目标窗口在前台（和宏页同一套逻辑）
        self._begin_sequence(macro, resume=True)

    def _clear_pause(self) -> None:
        self._paused = False
        self._pause_mid = None

    def is_playing(self) -> bool:
        return self._playing_mid is not None

    def is_paused(self) -> bool:
        return self._paused

    def stop_playback(self) -> None:
        self._cancel_launch()
        # 暂停态已经没有活线程，但 _pausing 守卫可能还在等回声；
        # 这里彻底停，必须把守卫清掉，否则这次 stopped 也会被吞。
        self._pausing = False
        self.player.stop()
        self._clear_pause()
        if self._playing_mid is not None and not self.player.is_running():
            # 还没真正起播（窗口正在让开）就按了停：手动收回状态
            self._launching_mid = None
            self._playing_mid = None
            self._sync_playing()
            self._restore_window()
            self.play_stopped.emit()
        elif self._playing_mid is not None:
            # 线程还在：这次 stopped 会到，但不能让它把状态留下
            self._launching_mid = None

    def _on_player_started(self) -> None:
        # 全局模式延迟 180ms 才真正起播。以前没接这个信号：起播后按钮还停在
        # 「回放」，用户再点一次就变停止，刚起来就被掐掉 —— 看起来「点了没用」。
        if self._launching_mid is not None:
            self._launching_mid = None
        self._sync_playing()

    def _sync_playing(self) -> None:
        branch_ok = power.branch_on("scripts")
        for mid, row in self._rows.items():
            active = mid == self._playing_mid
            if active and self._paused:
                row.set_paused(True)
            elif active and (self.player.is_running() or
                             self._launching_mid is not None):
                row.set_playing(True)
            else:
                row.set_playing(False)
            # 支路关闭时禁用各行的「播放」；正在播的这一行仍允许点「暂停」，
            # 停止按钮 btn_stop 始终可用（停止永远放行）。选择模式下按钮是「选择」，不禁用。
            can_click = branch_ok or self._pick or (active and not self._paused)
            row.btn_play.setEnabled(can_click)
            row.btn_play.setToolTip(
                "" if (branch_ok or self._pick)
                else i18n.t(power.branch_blocked_reason("scripts")))

    def _on_player_stopped(self) -> None:
        if self._pausing:
            self._pausing = False         # 这次是 pause() 的回声：吃掉，保留断点
            return
        if self._launching_mid is not None:
            # 换片时自己 stop() 的回声：新手次还在等起播，别把它清掉
            return
        self._playing_mid = None
        self._clear_pause()
        self._sync_playing()
        self._restore_window()
        self.play_stopped.emit()

    def _restore_window(self) -> None:
        """库里的回放是收着窗口跑的，停了就把它放回来（可在设置里关掉）。"""
        if not feedback.on("restore_after_play"):
            return
        try:
            win = self.window()
            if win is not None and win.isMinimized():
                win.showNormal()
                win.raise_()
                win.activateWindow()
        except RuntimeError:                    # 主题重建 / 已关闭
            pass

    # ------------------------------------------------------------------
    # 编辑 / 删除 / 导入导出
    # ------------------------------------------------------------------
    def _on_edit(self, macro: macros.Macro) -> None:
        dlg = EditDialog(self.window(), macro,
                         validator=lambda text: self._validate_hotkey(text, macro.mid),
                         warner=self._hotkey_warning)
        if dlg.exec() != QDialog.Accepted:
            return
        if dlg.duplicate:
            dup = macros.duplicate_macro(macro.mid)
            self.reload()
            if dup is not None:
                self.focus(dup.mid)
            self._toast("已复制一份")
        else:
            macros.update_macro(macro.mid, dlg.name, dlg.hotkey)
            self.reload()
            self._toast("已保存修改")
        self.macros_changed.emit()

    def _on_delete(self, macro: macros.Macro) -> None:
        dlg = ConfirmDialog(self.window(), "删除这条录制？",
                            f"{macro.name}\n删除后无法恢复。", "删除")
        if dlg.exec() != QDialog.Accepted:
            return
        if self._playing_mid == macro.mid:
            self.player.stop()
        macros.delete_macro(macro.mid)
        if self._selected_mid == macro.mid:
            self._selected_mid = None
        self.reload()
        self._toast("已删除")
        self.macros_changed.emit()

    def _export(self) -> None:
        dlg = sysdlg.make_file_dialog(
            self, "save", i18n.t("导出录制"),
            str(pathlib.Path.home() / "macros.json"),
            i18n.t("JSON 文件 (*.json)"),
        )
        if not dlg.exec():
            return
        files = dlg.selectedFiles()
        path = files[0] if files else ""
        if not path:
            return
        try:
            count = macros.export_all(path)
        except Exception as exc:                 # noqa: BLE001
            self._toast(f"导出失败：{exc}", "error")
            return
        self._toast(f"已导出 {count} 条录制")

    def _import(self) -> None:
        dlg = sysdlg.make_file_dialog(
            self, "open", i18n.t("导入录制"), str(pathlib.Path.home()),
            i18n.t("JSON 文件 (*.json)"),
        )
        if not dlg.exec():
            return
        files = dlg.selectedFiles()
        path = files[0] if files else ""
        if not path:
            return
        count = macros.import_file(path)
        self.reload()
        self._toast(f"导入了 {count} 条录制" if count else "文件里没有可导入的录制",
                    "ok" if count else "error")
        if count:
            self.macros_changed.emit()

    def _open_folder(self) -> None:
        try:
            os.startfile(str(macros.macros_dir()))
        except Exception:
            pass

    def shutdown(self) -> None:
        try:
            self._prep.cancel()
            self.player.stop()
        except Exception:
            pass
