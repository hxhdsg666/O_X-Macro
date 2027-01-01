# -*- coding: utf-8 -*-
"""宏录制页：录制与回放是两条独立流程，各占一栏。

录制：
    点「开始录制」（或按录制键）→ 首次选择目标窗口（可选「应用全局」）
    → 顶部悬浮条进入「等待开始」→ **再按一次录制键**才真正抓取
    → 再按一次结束，自动保存「应用名_日期_时间」，并跳到脚本库定位到这一条

回放：
    「选择」→ 脚本库里点一行 → 点「回放」→ 自动回到本页开始回放
    也可以直接按回放键，或用脚本自带的独立热键。
"""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QBoxLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from .. import config, i18n, icons, motion, theme
from ..core import (estop, feedback, hotkeys, macros, playback, power, qtguard,
                    target_exec, unified)
from ..core.appinfo import (
    activate_hwnd, activate_window, current_app, foreground_handle,
)
from ..core.keys import KeyBind
from ..core.recorder import BindWatcher, Player, RecordOptions, Recorder
from ..core.winput import WindowInfo, foreground_window, resolve_target, window_alive
from ..dialogs import Toast, WindowPicker
from ..overlay import RecordHud
from ..power_switch import BranchSwitchBar
from ..widgets import (
    Block, Card, NumberBox, ProgressLine, Segmented, SliderRow, Stat,
    ToggleChips, hline, icon_badge,
)
from ._common import BindField, ResponsivePage, form_row, ruled, switch_row

DEFAULT_BINDS = {
    "record": KeyBind("key", "f8"),
    "play": KeyBind("key", "f9"),
    "stop": KeyBind("key", "esc"),
}

BUTTON_TEXT = {"left": "左键", "right": "右键", "middle": "中键",
               "x1": "侧键1", "x2": "侧键2"}

STATE_TEXT = {
    "idle": "已就绪",
    "armed": "等待开始",
    "recording": "录制中",
    "playing": "回放中",
    "paused": "已暂停",
}

# 按住类模式松手后的两种去向：从头重来 / 停在断点接着放
TRIGGER_MODES = [
    ("toggle", "切换"),
    ("restart", "按住重来"),
    ("resume", "按住续接"),
]

def _mode_index(value: str) -> int:
    key = unified.normalize_mode(value)
    return next((i for i, (k, _l) in enumerate(TRIGGER_MODES) if k == key), 0)


def _is_hold(mode: str) -> bool:
    return mode in ("restart", "resume")


def _load_saved() -> dict:
    """读出上次保存的键位与触发方式，缺字段就退回默认值。"""
    raw = config.get("macro", {})
    raw = raw if isinstance(raw, dict) else {}
    mode = raw.get("mode")
    return {
        "binds": {k: KeyBind.from_dict(raw.get(k), DEFAULT_BINDS[k]) for k in DEFAULT_BINDS},
        "mode": unified.normalize_mode(mode),
    }


def describe(ev: dict) -> tuple[str, str]:
    """把一条事件翻译成「类型, 说明」，给事件流列表用。

    英文模式不能只翻类型列：说明列里的「左键按下」「相对」也得跟着换，
    否则列表就是半中半英，而且在等宽字体下更容易超出列宽。
    """
    kind = ev.get("k")
    en = i18n.is_en()
    gap = " " if en else ""
    if kind == "c":
        action = i18n.t("按下") if ev.get("p") else i18n.t("松开")
        btn = i18n.t(BUTTON_TEXT.get(ev.get("b"), "左键"))
        return i18n.t("鼠标"), f"{btn}{gap}{action}  ({ev.get('x')}, {ev.get('y')})"
    if kind == "m":
        return i18n.t("移动"), f"({ev.get('x')}, {ev.get('y')})"
    if kind == "r":
        # 鼠标相对位移：Raw Input delta，游戏里转镜头/压枪就是靠它
        dx = int(ev.get("dx") or 0)
        dy = int(ev.get("dy") or 0)
        return i18n.t("移动"), f"{i18n.t('相对')} ({dx:+d}, {dy:+d})"
    if kind == "s":
        direction = "↑" if ev.get("dy", 0) > 0 else "↓"
        return i18n.t("滚轮"), f"{direction}{abs(ev.get('dy', 0))}  ({ev.get('x')}, {ev.get('y')})"
    if kind == "k":
        from ..core.keys import KEY_LABELS

        name = ev.get("key", "")
        label = KEY_LABELS.get(name, name.upper() if len(name) == 1 else name)
        action = i18n.t("按下") if ev.get("p") else i18n.t("松开")
        return i18n.t("键盘"), f"{label}{gap}{action}"
    return i18n.t("其它"), ""


def parse_hotkey(text: str) -> KeyBind | None:
    if not text or ":" not in text:
        return None
    kind, value = text.split(":", 1)
    value = value.strip()
    if kind not in ("key", "mouse") or not value:
        return None
    # 统一小写：pynput 报上来的键名是 f7/a，旧配置里可能存成 F7/A，
    # 不归一化会导致热键看起来绑了、实际永远匹配不上。
    return KeyBind(kind, value.lower())


class MacroPage(ResponsivePage):
    record_toggled = Signal(bool)
    macro_saved = Signal(str)              # 保存后的 mid，主窗据此跳转脚本库
    open_library = Signal()
    pick_script = Signal()                 # 请求去脚本库选一条
    playing_changed = Signal(bool)
    binds_changed = Signal()
    title_hint = Signal(str)               # 窗口标题上的状态/进度，空串=复原

    def __init__(self, parent=None):
        super().__init__(parent)

        self.recorder = Recorder()
        self.player = Player()
        self.hud = RecordHud()
        self._closed = False                   # 主窗已关：别再驱动浮条/计时器
        saved = _load_saved()
        self._saved_binds: dict[str, KeyBind] = saved["binds"]
        self._trigger_mode: str = saved["mode"]       # toggle | hold
        self.watcher = BindWatcher(dict(self._saved_binds))
        # 每条脚本的独立热键走第二个监听器，和录制/回放键互不干扰
        self.macro_watcher = BindWatcher()
        self._macro_hotkeys: dict[str, macros.Macro] = {}

        self._state = "idle"          # idle | armed | recording | playing | paused
        # 目标窗口持久化到 config：以前只活在内存里，重启就丢，换入口也不认。
        self._target: WindowInfo | None = None
        self._target_chosen = False   # 选过「应用全局」也算选过，不再重复弹窗
        self._load_saved_target()
        self._rec_client_origin: tuple[int, int] | None = None
        self._prep = target_exec.PlayPreparer(self)   # 所有回放入口共用的目标准备器
        self._app = "桌面"
        self._macro: macros.Macro | None = None
        self._picked_mid = ""      # 由脚本库「选择」带进来的脚本 id
        self._events: list[dict] = []
        self._t0 = 0.0
        self._count = 0
        self._elapsed = 0
        self._picking = False     # 选择器开着时挡住重复触发，避免弹出一堆对话框
        self._hotkey_target: WindowInfo | None = None  # 热键按下瞬间的前台窗口
        self._started_outside = False  # 操作由外部程序的热键发起，结束后要把焦点还回去
        self._origin_hwnd = 0          # 发起操作的前台窗口 HWND
        self._starting = False    # 窗口正在让开、播放线程还没起来的那一小段
        self._win_hidden = False  # 窗口是不是被我们收起来的
        self._ev_cleared = False  # 用户按过「清空」，别让预览自动长回来
        self._preview_expanded = False     # 脚本预览是否已展开全部事件
        self._preview_expand_gen = 0       # 分批渲染代号：收起/切脚本/录制即作废未完成批次
        self._preview_toggle_btn = None    # 预览底部「展开 / 收起」按钮
        self._paused = False      # 按住模式松手停在断点
        self._pausing = False     # 正在切到暂停态，忽略这次 stopped
        self._resuming = False    # 这次启动是断点续接
        self._last_opts: dict = {}  # 定格参数，续接时原样复用
        self._watchers_suspended = False  # 键位捕获期间挂起监听，恢复时不覆盖支路开关

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)
        self._root = root
        root.addWidget(self._build_record_hero())

        cols = QBoxLayout(QBoxLayout.LeftToRight)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(16)
        cols.addWidget(self._build_main(), 112)
        cols.addWidget(self._build_side(), 100)
        root.addLayout(cols, 1)
        self._cols = cols

        self._toast = None
        self.hud.clicked.connect(self.stop_all)

        self.recorder.progress.connect(self._on_record_progress)
        self.recorder.batch.connect(self._on_event_batch)
        self.recorder.stopped.connect(self._on_recorded)
        self.recorder.failed.connect(lambda msg: self._fail(self._friendly_error(msg)))
        self.player.progress.connect(self._on_play_progress)
        self.player.stopped.connect(self._on_played)
        self.player.failed.connect(lambda msg: self._fail(self._friendly_error(msg)))
        self.watcher.matched.connect(self._on_hotkey)
        self.watcher.released.connect(self._on_hotkey_released)
        self.macro_watcher.matched.connect(self._on_macro_hotkey)
        self.watcher.start()
        self.macro_watcher.start()

        self._tick = QTimer(self)
        self._tick.setInterval(100)
        self._tick.timeout.connect(self._on_tick)
        self._app_tick = QTimer(self)
        self._app_tick.setInterval(400)
        self._app_tick.timeout.connect(self._poll_app)
        self._watchdog = QTimer(self)
        self._watchdog.setInterval(500)
        self._watchdog.timeout.connect(self._check_state)
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(self._refresh_hint)

        self._load_latest()
        self.refresh_macro_hotkeys()
        self._sync_target_row()
        self._sync_ui()
        self._refresh_hint()
        power.changed_signal().connect(self._on_power_changed_hint)
        power.branch_signal().connect(self._on_branch_changed)
        self._sync_branch_ui()

    def _on_power_changed_hint(self, on: bool) -> None:
        if not on and self._state != "idle":
            self.stop_all()
        self._hint_timer.stop()
        self._sync_branch_ui()
        self._refresh_hint()

    def _on_branch_changed(self, part: str, on: bool) -> None:
        active_branch = getattr(self, "_active_play_branch", "macro")
        if part == "macro":
            if not on:
                if self._state in ("recording", "armed"):
                    self.stop_all()
                elif self._state in ("playing", "paused") and active_branch == "macro":
                    self.stop_all()
            self._hint_timer.stop()
            self._sync_branch_ui()
            self._refresh_hint()
        elif part == "scripts":
            if not on and self._state in ("playing", "paused") and active_branch == "scripts":
                self.stop_all()
            self._sync_macro_watcher()
            self._sync_ui()

    def _on_macro_branch_bar(self, on: bool) -> None:
        power.set_branch_on("macro", on)

    def _sync_branch_ui(self) -> None:
        if hasattr(self, "branch_bar"):
            self.branch_bar.set_on(power.branch_on("macro"), emit=False)
            self.branch_bar.set_master_on(power.on())
        if hasattr(self, "btn_record"):
            self._sync_ui()
        self._sync_macro_watcher()

    def _sync_macro_watcher(self) -> None:
        self.macro_watcher.set_enabled(
            (not getattr(self, "_watchers_suspended", False))
            and self._state == "idle"
            and power.branch_on("scripts")
        )

    # ==================================================================
    # 左栏：录制
    # ==================================================================
    def _build_record_hero(self) -> QWidget:
        """顶部主控条：状态灯 + 摘要 + 唯一主控键（开始 / 取消 / 停止同位切换）。"""
        card = Card("录制", "未选择目标")
        self.record_card = card
        body = card.body()
        body.setSpacing(0)

        hero = QWidget()
        h = QHBoxLayout(hero)
        h.setContentsMargins(0, 2, 0, 0)
        h.setSpacing(20)

        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(0)

        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(10)
        self.state_led = QLabel()
        self.state_led.setFixedSize(10, 10)
        status_row.addWidget(self.state_led, 0, Qt.AlignVCenter)
        self.state_label = QLabel("已就绪")
        self.state_label.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY};"
            "font-size:20px; font-weight:700;"
        )
        status_row.addWidget(self.state_label)
        status_row.addStretch(1)

        self.hint_label = QLabel("")
        self.hint_label.setTextFormat(Qt.RichText)
        self.hint_label.setWordWrap(True)
        self.hint_label.setMinimumHeight(0)
        # 摘要文字会随状态变长，不能让它参与最小宽度计算；但纵向必须
        # 允许随换行长高，否则英文长句第二行会被硬裁掉。
        self.hint_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.MinimumExpanding)
        self.hint_label.setMinimumWidth(0)
        self.hint_label.setStyleSheet(f"font-size:13px; color:{theme.TEXT2};")

        stats = QHBoxLayout()
        stats.setContentsMargins(0, 8, 0, 0)
        stats.setSpacing(24)
        self.st_events = Stat("0", "事件")
        self.st_time = Stat("0.0s", "时长")
        self.st_target = Stat("—", "程序", theme.TEXT2)
        for s in (self.st_events, self.st_time, self.st_target):
            stats.addWidget(s)
        stats.addStretch(1)

        info.addLayout(status_row)
        info.addSpacing(4)
        info.addWidget(self.hint_label)
        info.addLayout(stats)

        acts = QVBoxLayout()
        acts.setContentsMargins(0, 0, 0, 0)
        acts.setSpacing(6)
        acts.addStretch(1)

        self.branch_bar = BranchSwitchBar(
            "macro", "宏支路",
            "宏支路：关闭后录制键、回放键与宏页开始不响应，防止键位误触")
        self.branch_bar.toggled.connect(self._on_macro_branch_bar)
        acts.addWidget(self.branch_bar)

        self.btn_record = QPushButton("开始录制")
        self.btn_record.setProperty("variant", "primary")
        self.btn_record.setCursor(Qt.PointingHandCursor)
        self.btn_record.setFixedHeight(40)
        self.btn_record.setMinimumWidth(186)   # 不锁死最大宽，英文 Start Recording 完整显示
        self.btn_record.clicked.connect(self._on_primary_action)
        self.btn_note = QLabel("")
        self.btn_note.setAlignment(Qt.AlignCenter)
        self.btn_note.setStyleSheet(
            f"color:{theme.TEXT3}; font-family:{theme.MONO}; font-size:11px;"
            "background:transparent; border:none;"
        )

        acts.addWidget(self.btn_record)
        acts.addWidget(self.btn_note)
        acts.addStretch(1)

        h.addLayout(info, 1)
        h.addLayout(acts)
        body.addWidget(hero)
        self._set_state_text("已就绪", theme.TEXT)
        return card

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cols = getattr(self, "_cols", None)
        if cols is None:
            return
        width = self.width()
        narrow = self._narrow
        if narrow is None:
            narrow = width < self.NARROW_AT
        elif narrow and width > self.WIDE_AT:
            narrow = False
        elif not narrow and width < self.NARROW_AT:
            narrow = True
        if narrow == self._narrow:
            return
        self._narrow = narrow
        if narrow:
            cols.setDirection(QBoxLayout.TopToBottom)
            cols.setStretch(0, 0)
            cols.setStretch(1, 0)
        else:
            cols.setDirection(QBoxLayout.LeftToRight)
            cols.setStretch(0, 112)
            cols.setStretch(1, 100)

    def _build_main(self) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)
        v.addWidget(self._build_record_card())
        v.addWidget(self._build_events(), 1)
        return box

    def _build_play_tips(self) -> QWidget:
        """回放说明：放在右栏底部，紧跟回放参数读完。"""
        tips = Block("回放说明")
        tv = tips.body()
        tv.setSpacing(4)
        for text in (
            "选定目标窗口后：自动切到该窗口前台执行，窗口挪动位置也会跟随",
            f"「应用全局」在当前屏幕执行；回放中按 {estop.hotkey().label} 可随时急停",
        ):
            t = QLabel(f'<span style="color:{theme.ACCENT};">·</span>&nbsp;&nbsp;{text}')
            t.setTextFormat(Qt.RichText)
            t.setWordWrap(True)
            t.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
            tv.addWidget(t)
        return tips

    def _build_record_card(self) -> QWidget:
        """录制选项卡：范围 / 目标 / 录制键（主开关已经在上方主卡）。"""
        card = Card("录制选项")
        self.record_options = card
        body = card.body()
        body.setSpacing(0)

        body.addWidget(self._build_scope())
        body.addWidget(hline())
        body.addWidget(self._build_target_row())
        body.addWidget(hline())

        self.rec_bind = BindField(self._saved_binds["record"], "绑定录制键",
                                  "按一下进入待命，再按一下开始 / 结束")
        self.rec_bind.bind_changed.connect(
            lambda bind: self._on_bind_changed(bind, "录制键")
        )
        self.rec_bind.capture_started.connect(self._suspend_watchers)
        self.rec_bind.capture_finished.connect(self._resume_watchers)
        body.addWidget(form_row("录制键", self.rec_bind, hint="再按一次结束"))
        return card

    def _build_scope(self) -> QWidget:
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 10, 0, 10)
        h.setSpacing(10)

        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(8)
        hl.addWidget(icon_badge("录制范围", 15))
        lab = QLabel("录制范围")
        lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:13px;")
        hl.addWidget(lab)
        hl.addStretch(1)
        holder.setFixedWidth(96)

        self.scope_chips = ToggleChips([("键盘", True), ("鼠标点击", True),
                                        ("鼠标移动", False)])
        self.scope_chips.changed.connect(self._on_scope_changed)

        self.sample = NumberBox(20, "ms", minimum=0, maximum=200, step=5)
        self.sample.setFixedWidth(132)
        self.sample.setEnabled(False)
        self.sample.setToolTip(i18n.t("鼠标移动的采样间隔，越小轨迹越细"))

        h.addWidget(holder)
        h.addWidget(self.scope_chips, 1)
        h.addWidget(self.sample)
        return box

    def _on_scope_changed(self) -> None:
        self.sample.setEnabled(self.scope_chips.is_checked(2))

    def _on_play_scope_changed(self) -> None:
        """回放范围全关时给个提示，但由 play() 拦下来并说明原因。"""
        if (hasattr(self, "play_scope") and
                not any(self.play_scope.is_checked(i) for i in range(3))):
            self._set_hint("回放范围全是关的，至少留一项", error=True)

    # ------------------------------------------------------------------
    # 全局回放设置：宏页改，录制库读，两边行为一致
    # ------------------------------------------------------------------
    def _shared_scope(self) -> list[str]:
        picked = []
        if self.play_scope.is_checked(0):
            picked.append("keyboard")
        if self.play_scope.is_checked(1):
            picked.append("clicks")
        if self.play_scope.is_checked(2):
            picked.append("moves")
        return picked

    def _sync_shared_settings(self) -> None:
        """把存下来的全局设置回填到界面（启动时调用一次）。"""
        data = playback.load()
        scope = data["scope"]
        for i, key in enumerate(("keyboard", "clicks", "moves")):
            self.play_scope.set_checked(i, key in scope)
        self.sw_tap.setChecked(data["tap_ms"] > 0)
        if data["tap_ms"] > 0:
            self.tap_ms.setValue(data["tap_ms"])
        self.sw_anchor.setChecked(data["anchor"])
        self.sw_follow.setChecked(data["follow"])
        self.sw_background.setChecked(bool(data.get("background", False)))
        self.sw_trim.setChecked(data["trim"])
        self.sw_loop.setChecked(data["loop"])
        self.gap.setValue(data["gap_ms"])
        try:
            self.speed.slider.setValue(int(round(data["speed"] * 10)))
        except Exception:                      # noqa: BLE001
            pass

    def _push_shared_settings(self, *_args) -> None:
        """界面变了就写回全局设置，录制库那边立刻跟着变。"""
        playback.save({
            "scope": self._shared_scope(),
            "tap_ms": int(self.tap_ms.value()) if self.sw_tap.isChecked() else 0,
            "anchor": self.sw_anchor.isChecked(),
            "follow": self.sw_follow.isChecked(),
            "background": self.sw_background.isChecked(),
            "speed": self.speed.slider.value() / 10.0,
            "trim": self.sw_trim.isChecked(),
            "gap_ms": int(self.gap.value()),
            "loop": self.sw_loop.isChecked(),
        })

    def _build_events(self) -> QWidget:
        extra = QWidget()
        eh = QHBoxLayout(extra)
        eh.setContentsMargins(0, 0, 0, 0)
        eh.setSpacing(8)
        self.ev_count = QLabel("0 条")
        self.ev_count.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")

        # 「清空」原来只是一行灰字，点了没反应也看不出来；做成有底的小胶囊，
        # 没东西可清的时候直接禁用，用户一眼就知道状态
        self.btn_clear = QPushButton("清空")
        self.btn_clear.setCursor(Qt.PointingHandCursor)
        self.btn_clear.setFixedHeight(24)
        self.btn_clear.setMinimumWidth(52)
        self.btn_clear.setStyleSheet(
            f"QPushButton{{background:{theme.TRACK}; border:none; border-radius:8px;"
            f"color:{theme.TEXT2}; font-size:11px; padding:0 10px;}}"
            f"QPushButton:hover{{background:{theme.ACCENT_SOFT}; color:{theme.ACCENT};}}"
            f"QPushButton:disabled{{background:transparent; color:{theme.TEXT3};}}"
        )
        self.btn_clear.clicked.connect(self._on_clear_clicked)
        eh.addWidget(self.ev_count)
        eh.addWidget(self.btn_clear)

        panel = Block("事件流", extra=extra)
        panel.setMinimumHeight(108)
        v = panel.body()
        v.setSpacing(6)

        # 空状态：既没录制也没选脚本时，居中给一句说明，别让大卡片空着
        self.event_empty = QWidget()
        ee = QVBoxLayout(self.event_empty)
        ee.setContentsMargins(0, 0, 0, 0)
        ee.setSpacing(7)
        ee.addStretch(1)
        eico = QLabel()
        eico.setAlignment(Qt.AlignHCenter)
        eico.setPixmap(icons.make_pixmap("keyboard", theme.TEXT3, 26))
        eico.setStyleSheet("background:transparent;")
        self.ev_empty_title = QLabel("还没有事件")
        self.ev_empty_title.setAlignment(Qt.AlignHCenter)
        self.ev_empty_title.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:13px; font-weight:600;")
        self.ev_empty_desc = QLabel("开始录制后，这里会逐条列出按键与鼠标落点")
        self.ev_empty_desc.setAlignment(Qt.AlignHCenter)
        self.ev_empty_desc.setWordWrap(True)
        self.ev_empty_desc.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        ee.addWidget(eico)
        ee.addWidget(self.ev_empty_title)
        ee.addWidget(self.ev_empty_desc)
        ee.addStretch(1)
        v.addWidget(self.event_empty, 1)

        self.event_scroll = QScrollArea()
        self.event_scroll.setWidgetResizable(True)
        self.event_scroll.setFrameShape(QFrame.NoFrame)
        self.event_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.event_scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        # 预览行数一变，QScrollArea 的 sizeHint 就跟着变，会把整页顶高；
        # 纵向用 Ignored，让高度只由外层布局分配
        self.event_scroll.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        self.event_scroll.setMinimumHeight(0)
        self.event_scroll.hide()

        holder = QWidget()
        holder.setAttribute(Qt.WA_StyledBackground, False)
        self.event_list = QVBoxLayout(holder)
        self.event_list.setContentsMargins(0, 0, 0, 0)
        self.event_list.setSpacing(1)
        self.event_list.addStretch(1)
        self.event_scroll.setWidget(holder)
        v.addWidget(self.event_scroll, 1)

        self._event_rows: list[QWidget] = []
        self._event_total = 0

        self.saved_bar = QWidget()
        sb = QHBoxLayout(self.saved_bar)
        sb.setContentsMargins(0, 6, 0, 0)
        sb.setSpacing(8)
        self.saved_label = QLabel("")
        self.saved_label.setStyleSheet(f"color:{theme.ACCENT}; font-size:11px;")
        self.saved_label.setWordWrap(True)
        link = QPushButton("查看")
        link.setCursor(Qt.PointingHandCursor)
        link.setFixedHeight(24)
        link.setStyleSheet(
            f"QPushButton{{background:{theme.HOVER}; border:none; border-radius:7px;"
            f"color:{theme.TEXT2}; font-size:11px; padding:0 10px;}}"
            f"QPushButton:hover{{background:{theme.ACCENT_SOFT}; color:{theme.ACCENT};}}"
        )
        link.clicked.connect(self.open_library.emit)
        sb.addWidget(self.saved_label, 1)
        sb.addWidget(link)
        self.saved_bar.hide()
        v.addWidget(self.saved_bar)
        return panel

    def _show_event_hint(self, text: str) -> None:
        text = i18n.t(text)
        label = QLabel(text)
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        label.setWordWrap(True)
        label.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; padding:2px 0 4px 0;"
        )
        self._event_rows.append(label)
        self.event_list.insertWidget(self.event_list.count() - 1, label)

    def _set_event_mode(self, empty: bool) -> None:
        """空状态和滚动列表互斥显示，别让同一块地方叠两层。"""
        self.event_empty.setVisible(empty)
        self.event_scroll.setVisible(not empty)

    def _clear_rows_widgets(self) -> None:
        """只清掉列表控件与未完成分批任务，不改动展开状态（供预览重排用）。"""
        self._preview_expand_gen = getattr(self, "_preview_expand_gen", 0) + 1
        self._preview_toggle_btn = None
        for row in self._event_rows:
            row.setParent(None)
            row.deleteLater()
        self._event_rows = []
        self._event_total = 0

    def _reset_event_rows(self, hint: str = "") -> None:
        self._clear_rows_widgets()
        self._preview_expanded = False
        if hint:
            self._show_event_hint(hint)
        self.ev_count.setText(i18n.t("0 条"))
        self._set_event_mode(not hint)
        self._sync_clear_button()

    def _sync_clear_button(self) -> None:
        """按钮身份跟着列表状态走：清空过就变「预览」，没东西可清就禁用。"""
        if self._ev_cleared:
            self.btn_clear.setText(i18n.t("预览"))
            self.btn_clear.setEnabled(bool(self._macro and self._macro.events))
        else:
            self.btn_clear.setText(i18n.t("清空"))
            self.btn_clear.setEnabled(bool(self._event_rows))

    def _clear_event_list(self) -> None:
        """真正的清空：录制中清掉已抓的；空闲清除预览。

        旧版空闲时会重新渲染一遍预览，看上去就是“点了没反应”。
        """
        if self._state == "recording":
            # 只清界面没用：录到的数据还在 Recorder 的缓冲里，停止时会照样保存。
            # 这里连引擎缓冲和计时一起重置，才是真的「从头录」。
            self.recorder.clear()
            self._t0 = time.perf_counter()
            self._count = 0
            self._elapsed = 0
            self.st_events.set_value("0")
            self.st_time.set_value("0.0s")
            self._reset_event_rows("已清空，继续录制中…")
            self._toast_msg("事件流已清空，从当前时刻重新计时")
            self._update_hud()
            return
        if not self._event_rows:
            return
        self._ev_cleared = True
        self._reset_event_rows()
        self.ev_empty_title.setText(i18n.t("已清空"))
        self.ev_empty_desc.setText(i18n.t(
            "想看回来就点右上角「预览」，选脚本或开始录制也会重新填上"))
        self.ev_count.setText(i18n.t("0 条"))
        self._sync_clear_button()

    def _restore_event_preview(self) -> None:
        self._ev_cleared = False
        self.ev_empty_title.setText(i18n.t("还没有事件"))
        self.ev_empty_desc.setText(i18n.t("开始录制后，这里会逐条列出按键与鼠标落点"))
        self._show_preview()
        self._sync_clear_button()

    def _on_clear_clicked(self) -> None:
        if self._ev_cleared:
            self._restore_event_preview()
        else:
            self._clear_event_list()

    def _clear_events(self) -> None:
        self._ev_cleared = False
        self.ev_empty_title.setText(i18n.t("还没有事件"))
        self.ev_empty_desc.setText(i18n.t("开始录制后，这里会逐条列出按键与鼠标落点"))
        self._reset_event_rows("准备抓取…")
        self._sync_clear_button()

    def _show_preview(self) -> None:
        """空闲时展示脚本预览：默认前 10 条；展开后在框内滚动显示全部事件。"""
        if self._state != "idle" or getattr(self, "_ev_cleared", False):
            return
        macro = self._macro
        self._clear_rows_widgets()
        if macro is None or not macro.events:
            self._preview_expanded = False
            self.ev_count.setText(i18n.t("0 条"))
            self._set_event_mode(True)
            self._sync_clear_button()
            return                      # 没有脚本就保持居中的空状态

        total = len(macro.events)
        expanded = bool(self._preview_expanded and total > 10)
        self._preview_expanded = expanded
        limit = total if expanded else min(10, total)
        events = macro.events
        self._show_event_hint(f"脚本预览 · {macro.name}")

        gen = self._preview_expand_gen
        batch_size = 150
        pos = 0

        def _render_batch():
            nonlocal pos
            # 切脚本 / 清空 / 收起 / 开始录制后，未完成批次直接作废
            if gen != self._preview_expand_gen or self._state != "idle":
                return
            if self._macro is not macro:
                return
            end = min(pos + batch_size, limit)
            for ev in events[pos:end]:
                self._append_event(ev, counting=False, cap=False, scroll=False)
            pos = end
            if pos < limit:
                QTimer.singleShot(0, _render_batch)
                return
            self._append_preview_toggle(total)
            self.ev_count.setText(i18n.t(f"{total} 条"))
            self._set_event_mode(False)
            self._sync_clear_button()

        _render_batch()

    def _append_preview_toggle(self, total: int) -> None:
        """底部可点的「展开全部 / 收起预览」按钮（替代原先写死的灰字尾行）。"""
        if total <= 10:
            return
        rest = max(0, total - 10)
        text = (i18n.t("收起预览 · 只看前 10 条") if self._preview_expanded
                else i18n.t(f"…… 还有 {rest} 条 · 点击展开"))
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setMinimumHeight(32)
        btn.setMinimumWidth(0)
        btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        btn.setToolTip(i18n.t("点击收起预览，只看前 10 条" if self._preview_expanded
                              else "点击展开查看全部事件，在框内上下滚动查看"))
        fg = theme.ACCENT if self._preview_expanded else theme.TEXT2
        btn.setStyleSheet(
            f"QPushButton{{background:{theme.INSET}; color:{fg}; border:1px solid {theme.LINE};"
            "border-radius:8px; font-size:11px; text-align:left; padding:4px 12px 4px 64px; margin-top:4px;}"
            f"QPushButton:hover{{background:{theme.HOVER}; color:{theme.ACCENT}; border-color:{theme.ACCENT};}}"
        )
        btn.clicked.connect(self._toggle_preview_expand)
        self.event_list.insertWidget(self.event_list.count() - 1, btn)
        self._event_rows.append(btn)
        self._preview_toggle_btn = btn

    def _toggle_preview_expand(self) -> None:
        """点击「还有 N 条」展开全部；展开后点底部按钮收起回前 10 条。"""
        if self._state != "idle" or self._macro is None:
            return
        expanding = not getattr(self, "_preview_expanded", False)
        self._preview_expanded = expanding
        self._show_preview()
        bar = self.event_scroll.verticalScrollBar()
        if not expanding:
            bar.setValue(0)

    def _append_event(self, ev: dict, counting: bool = True,
                      cap: bool = True, scroll: bool = True) -> None:
        kind, text = describe(ev)
        color = {"鼠标": theme.ACCENT, "键盘": theme.WARN,
                 "滚轮": theme.C_SCROLL, "移动": theme.TEXT3}.get(kind, theme.TEXT2)

        # 三列分开摆：时间固定宽右对齐、类型固定宽、内容占剩下，
        # 用富文本拼字符串的话时间位数一变整行就会错位
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 1, 0, 1)
        h.setSpacing(8)

        stamp = QLabel(f"{ev.get('t', 0) / 1000:.2f}s")
        stamp.setFixedWidth(56)
        stamp.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        stamp.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};"
        )

        # 类型列不能写死 28px：中文「鼠标」刚好，英文 Mouse / Wheel /
        # Keyboard 会被裁成「Mous」。按内容给最小宽度，让英文自然撑开。
        tag = QLabel(i18n.t(kind))
        tag.setMinimumWidth(28)
        tag.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
        tag.setStyleSheet(f"color:{color}; font-size:11px;")

        # 说明列原来不换行：坐标一长（相对 (+12, -8)）右边就被切掉。
        # 允许折行后行高自适应，窗口再窄也能看全。
        body = QLabel(i18n.t(text))
        body.setWordWrap(True)
        body.setMinimumWidth(0)
        # 这里必须是 Expanding：Ignored 会让横向 sizeHint 归零，
        # 布局把说明列压成 0 宽，文字换成十几行再被行高裁掉，
        # 表现就是事件流每行文字重叠成一坨。
        body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        body.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; font-family:{theme.MONO};"
        )

        h.addWidget(stamp)
        h.addWidget(tag)
        h.addWidget(body, 1)
        self.event_list.insertWidget(self.event_list.count() - 1, row)
        self._event_rows.append(row)
        if counting:
            self._event_total += 1
            self.ev_count.setText(i18n.t(f"{self._event_total} 条"))
        if cap:
            while len(self._event_rows) > 80:
                old = self._event_rows.pop(0)
                old.setParent(None)
                old.deleteLater()
        if scroll:
            bar = self.event_scroll.verticalScrollBar()
            bar.setValue(bar.maximum())
        if counting:
            self._sync_clear_button()

    # ==================================================================
    # 右栏：回放 + 目标
    # ==================================================================
    def _build_side(self) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        v.addWidget(self._build_playback_card(), 1)
        v.addWidget(self._build_hotkey_card())
        v.addWidget(self._build_play_tips())
        return box

    def _build_playback_card(self) -> QWidget:
        card = Card("回放", "未选择脚本")
        self.playback_card = card
        body = card.body()
        body.setSpacing(0)

        # ----- 当前脚本 -----
        frame = QFrame()
        frame.setObjectName("ScriptBox")
        frame.setAttribute(Qt.WA_StyledBackground, True)
        frame.setStyleSheet(
            f"QFrame#ScriptBox{{background:{theme.INSET}; border:none; border-radius:12px;}}"
        )
        v = QVBoxLayout(frame)
        v.setContentsMargins(14, 10, 10, 11)
        v.setSpacing(4)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.script_name = QLabel("还没有脚本")
        self.script_name.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")
        self.btn_pick = QPushButton("选择")
        self.btn_pick.setCursor(Qt.PointingHandCursor)
        self.btn_pick.setFixedHeight(26)
        self.btn_pick.setMinimumWidth(50)
        self.btn_pick.setStyleSheet(
            f"QPushButton{{background:{theme.HOVER}; border:none; border-radius:8px;"
            f"color:{theme.TEXT2}; font-size:12px; padding:0 6px;}}"
            f"QPushButton:hover{{background:{theme.ACCENT_SOFT}; color:{theme.ACCENT};}}"
        )
        self.btn_pick.clicked.connect(self.pick_script.emit)
        top.addWidget(self.script_name, 1)
        top.addWidget(self.btn_pick)

        self.script_meta = QLabel("到脚本库挑一个，或先录一段")
        self.script_meta.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        self.script_meta.setWordWrap(True)

        v.addLayout(top)
        v.addWidget(self.script_meta)
        body.addWidget(frame)
        body.addSpacing(8)

        # ----- 回放按钮 + 进度 -----
        self.btn_play = QPushButton("开始回放")
        self.btn_play.setProperty("variant", "primary")
        self.btn_play.setCursor(Qt.PointingHandCursor)
        self.btn_play.setFixedHeight(40)
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self._on_play_button)
        body.addWidget(self.btn_play)
        body.addSpacing(7)

        prow = QWidget()
        ph = QHBoxLayout(prow)
        ph.setContentsMargins(0, 0, 0, 0)
        ph.setSpacing(10)
        self.progress = ProgressLine()
        self.play_info = QLabel("—")
        self.play_info.setFixedWidth(92)
        self.play_info.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.play_info.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};"
        )
        ph.addWidget(self.progress, 1)
        ph.addWidget(self.play_info)
        body.addWidget(prow)

        # ----- 触发方式：点一下切换 / 按住重来 / 按住续接 -----
        self.mode_seg = Segmented([label for _k, label in TRIGGER_MODES],
                                  _mode_index(self._trigger_mode))
        self.mode_seg.changed.connect(self._on_trigger_mode)
        body.addWidget(ruled(form_row("触发方式", self.mode_seg, hint="松手后怎么办")))

        # ----- 回放设置 -----
        self.speed = SliderRow(5, 50, 10, suffix="x", scale=0.1, decimals=1)
        body.addWidget(ruled(form_row("回放速度", self.speed)))

        # 回放范围：和录制范围相互独立。录时可能开了点击（抓开火），
        # 回放却只想跑鼠标移动（看压枪轨迹）；切窗 w 不参与过滤，永远放行。
        scope_box = QWidget()
        # 英文是中文的两倍长：三个 chip 横排时最后一个会被卡片右边裁掉。
        # 改成「标签一行、chip 一行」，chip 拿满整行宽度就不会裁。
        sv = QVBoxLayout(scope_box)
        sv.setContentsMargins(0, 9, 0, 9)
        sv.setSpacing(6)
        lab = QLabel("回放范围")
        lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:13px;")
        lab.setMinimumWidth(68)
        self.play_scope = ToggleChips([("键盘", True), ("鼠标点击", True),
                                       ("鼠标移动", True)])
        self.play_scope.changed.connect(self._on_play_scope_changed)
        sv.addWidget(lab)
        sv.addWidget(self.play_scope)
        body.addWidget(ruled(scope_box))

        # 长按压短：任意键/鼠标键通用。录制时长按某键，回放想改成短点，
        # 就把按住压成一次短点；左键、键盘键同样生效，不限于右键。
        self.tap_ms = NumberBox(60, "ms", minimum=0, maximum=2000, step=10)
        self.tap_ms.setFixedWidth(120)
        self.tap_ms.setToolTip(i18n.t("按住超过这个时长的键，回放时压成一次短按"))
        wt, self.sw_tap = switch_row(
            "长按压短", "按住过久的按键压成一次短点，所有键通用", False,
            extra=self.tap_ms)
        body.addWidget(ruled(wt))

        # 轨迹重锚：回放前把指针归位到脚本记录的第一个落点，只管起点。
        wa, self.sw_anchor = switch_row(
            "轨迹重锚", "回放前指针归位到脚本起点，保证起点一致", True)
        body.addWidget(ruled(wa))

        # 全程跟随：把绝对移动转成相对位移，中途用户动了鼠标就从新位置
        # 继续，不被硬拉回录制坐标。和「轨迹重锚」配合：重锚管起点，跟随管过程。
        wf, self.sw_follow = switch_row(
            "全程跟随", "回放中移动鼠标，后续动作跟着新位置继续", False)
        body.addWidget(ruled(wf))

        self.gap = NumberBox(0, "ms", minimum=0, maximum=60000, step=50)
        body.addWidget(ruled(form_row("循环间隙", self.gap, hint="0 = 无间隔")))

        w1, self.sw_trim = switch_row("去除开头空白", "跳过第一个动作前的等待", True)
        body.addWidget(ruled(w1))
        w2, self.sw_loop = switch_row("循环回放", "一直重复，直到停止", False)
        body.addWidget(ruled(w2))
        wb, self.sw_background = switch_row(
            "后台投递（实验）", "不抢鼠标直接发消息；QQ/浏览器多不支持，默认关闭", False)
        body.addWidget(ruled(wb))

        # 这些开关是全局回放设置：录制库里点「回放」也用同一套参数，
        # 以前两边各走各的，用户在这边开了开关到那边回放完全没变化。
        self._sync_shared_settings()
        for sw in (self.sw_tap, self.sw_anchor, self.sw_follow,
                   self.sw_trim, self.sw_loop, self.sw_background):
            sw.toggled.connect(self._push_shared_settings)
        self.tap_ms.valueChanged.connect(self._push_shared_settings)
        self.speed.slider.valueChanged.connect(self._push_shared_settings)
        self.gap.valueChanged.connect(self._push_shared_settings)
        self.play_scope.changed.connect(self._push_shared_settings)

        # 说明已经移到左栏底部；这里留一个弹性空白，卡片高度随内容走
        body.addStretch(1)
        return card

    def _build_hotkey_card(self) -> QWidget:
        """回放键 / 停止键并排一行：和「回放怎么跑」分开，又不占整屏高度。"""
        card = Card("快捷键", "回放与停止", margins=(22, 14, 22, 16), spacing=8)
        self.hotkey_card = card
        body = card.body()
        body.setSpacing(0)

        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(12)
        self.play_bind = BindField(self._saved_binds["play"], "绑定回放键",
                                   "回放当前选中的脚本")
        self.play_bind.bind_changed.connect(
            lambda bind: self._on_bind_changed(bind, "回放键")
        )
        self.play_bind.capture_started.connect(self._suspend_watchers)
        self.play_bind.capture_finished.connect(self._resume_watchers)

        self.stop_bind = BindField(self._saved_binds["stop"], "绑定停止键",
                                   "录制、回放都能立刻中断（按 Esc 可绑回 Esc）",
                                   allow_esc=True)
        self.stop_bind.bind_changed.connect(
            lambda bind: self._on_bind_changed(bind, "停止键")
        )
        self.stop_bind.capture_started.connect(self._suspend_watchers)
        self.stop_bind.capture_finished.connect(self._resume_watchers)

        for caption, field in (("回放键", self.play_bind), ("停止键", self.stop_bind)):
            col = QVBoxLayout()
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(5)
            cap = QLabel(caption)
            cap.setObjectName("FieldHint")
            col.addWidget(cap)
            col.addWidget(field)
            row.addLayout(col, 1)
        body.addLayout(row)
        return card

    def _build_target_row(self) -> QWidget:
        """目标窗口一行：显示当前目标，右边一个小按钮随时换。"""
        pill = QFrame()
        pill.setObjectName("TargetPill")
        pill.setAttribute(Qt.WA_StyledBackground, True)
        pill.setFixedHeight(36)
        pill.setStyleSheet(
            f"QFrame#TargetPill{{background:{theme.INSET}; border:none; border-radius:10px;}}"
        )
        ph = QHBoxLayout(pill)
        ph.setContentsMargins(12, 0, 5, 0)
        ph.setSpacing(6)

        self.target_label = QLabel("还没选目标")
        self.target_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.target_label.setMinimumWidth(0)
        self.target_label.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px;")

        self.btn_target = QPushButton("选择")
        self.btn_target.setCursor(Qt.PointingHandCursor)
        self.btn_target.setFixedHeight(26)
        self.btn_target.setMinimumWidth(52)   # 英文 Choose / Change 自适应，不再截字
        self.btn_target.setStyleSheet(
            f"QPushButton{{background:{theme.HOVER}; border:none; border-radius:8px;"
            f"color:{theme.TEXT2}; font-size:12px; padding:0 10px;}}"
            f"QPushButton:hover{{background:{theme.ACCENT_SOFT}; color:{theme.ACCENT};}}"
        )
        self.btn_target.clicked.connect(self._pick_target_by_button)

        ph.addWidget(self.target_label, 1)
        ph.addWidget(self.btn_target)
        return form_row("目标窗口", pill, hint="录制与回放共用")

    # ------------------------------------------------------------------
    # 目标窗口
    # ------------------------------------------------------------------
    def _load_saved_target(self) -> None:
        """从 config 恢复上次选择的目标窗口（重启不丢）。"""
        try:
            data = config.get("macro_target", None)
            if not isinstance(data, dict) or not data.get("chosen"):
                return
            raw = data.get("target")
            if raw is None:
                self._target = None
                self._target_chosen = True
                return
            if isinstance(raw, dict):
                self._target = WindowInfo(
                    int(raw.get("hwnd") or 0),
                    str(raw.get("title") or ""),
                    str(raw.get("process") or ""),
                )
                self._target_chosen = True
        except Exception:                   # noqa: BLE001
            self._target = None
            self._target_chosen = False

    def _save_target(self) -> None:
        try:
            raw = None
            if self._target is not None:
                raw = {"hwnd": int(self._target.hwnd),
                       "title": self._target.title,
                       "process": self._target.process}
            config.put("macro_target", {"chosen": bool(self._target_chosen),
                                        "target": raw})
        except Exception:                   # noqa: BLE001
            pass

    def _current_client_origin(self) -> tuple[int, int] | None:
        """录制目标窗口当前客户区左上角屏幕坐标（供 Recorder 记录 rx/ry）。"""
        if self._target is not None and self._target.hwnd:
            if self._target.hwnd != int(getattr(self.window(), "winId", lambda: 0)()):
                return target_exec.client_origin(self._target.hwnd)
        return None

    def _pick_target_by_button(self) -> None:
        if self.choose_target():
            name = self._target.process if self._target else i18n.t("应用全局")
            self._toast_msg(f"目标已设为 {name}")

    def choose_target(self) -> bool:
        if self._picking or self._state != "idle":
            return False
        self._picking = True
        self._suspend_watchers()
        # 弹窗会把焦点抢回本程序；先在按键当下（或弹窗前）抓住真正的前台窗口
        fg = self._hotkey_target or foreground_window()
        self._hotkey_target = None
        try:
            dlg = WindowPicker(self.window(), self._target, hotkey_foreground=fg)
            if dlg.exec() != WindowPicker.Accepted:
                return False
            self._target = dlg.result_info
            self._target_chosen = True
            self._save_target()
            self._sync_target_row()
            return True
        finally:
            self._picking = False
            self._resume_watchers()

    def _sync_target_row(self) -> None:
        if not self._target_chosen:
            self.target_label.setText(i18n.t("还没选目标"))
            self.target_label.setToolTip(
                i18n.t("开始录制时会先让你挑一个窗口，也能选「应用全局」"))
            self.btn_target.setText(i18n.t("选择"))
            return
        if self._target is None:
            self.target_label.setText(i18n.t("应用全局"))
            self.target_label.setToolTip(
                i18n.t("等价真实鼠标键盘，会移动指针、抢焦点"))
        else:
            self.target_label.setText(self._target.process or self._target.title)
            self.target_label.setToolTip(self._target.title)
        self.btn_target.setText(i18n.t("更换"))

    # ------------------------------------------------------------------
    # 键位
    # ------------------------------------------------------------------
    def _on_bind_changed(self, bind=None, owner: str = "") -> None:
        # 冲突先挡：pynput 是钩子监听，系统不会告诉我们"这个键被占了"，
        # 真撞上了就是两个功能一起触发，或者开了立刻关。
        err = hotkeys.conflicts(bind, owner)
        note = hotkeys.warning(bind, owner)
        if err:
            field = {"录制键": self.rec_bind, "回放键": self.play_bind,
                     "停止键": self.stop_bind}.get(owner)
            if field is not None and bind is not None:
                old = self._saved_binds.get(
                    {"录制键": "record", "回放键": "play", "停止键": "stop"}[owner]
                )
                if old is not None:
                    field.set_bind(old)
            self._set_hint(err, error=True)
            self._toast_msg(err, "error")
            return
        if note:
            self._toast_msg(note, "error")
        # 先存旧键位快照：宏输出键撞热键时，弹窗的「恢复上一个键位」要用
        hotkeys.remember_current({
            "录制键": KeyBind.from_dict(self._saved_binds.get("record"),
                                        self.rec_bind.bind()),
            "回放键": KeyBind.from_dict(self._saved_binds.get("play"),
                                        self.play_bind.bind()),
            "停止键": KeyBind.from_dict(self._saved_binds.get("stop"),
                                        self.stop_bind.bind()),
        })
        self.watcher.set_binds({
            "record": self.rec_bind.bind(),
            "play": self.play_bind.bind(),
            "stop": self.stop_bind.bind(),
        })
        self._save_binds()
        self.refresh_macro_hotkeys()     # 保留键变了，排除表也要跟着变
        self.binds_changed.emit()
        self._refresh_hint()

    def _save_binds(self) -> None:
        """键位和触发方式都存下来：重启后不用重绑，备份里也有它们。"""
        config.put("macro", {
            "record": self.rec_bind.bind().as_dict(),
            "play": self.play_bind.bind().as_dict(),
            "stop": self.stop_bind.bind().as_dict(),
            "mode": self._trigger_mode,
        })

    def _on_trigger_mode(self, index: int) -> None:
        # 换模式会废弃当前断点：别让「接着上次」把上一种模式的进度捡回来。
        # 必须把界面也退回 idle —— 只清 _paused 会留下「paused 但没有断点」的
        # 状态，下一次按回放会 resume→play→resume 无限递归。
        if self._state == "paused":
            self.player.stop()
            self._reset_state()
            self._restore_stats()
            self._show_preview()
            self.playing_changed.emit(False)
        self._trigger_mode = TRIGGER_MODES[max(0, min(index, len(TRIGGER_MODES) - 1))][0]
        self._save_binds()
        self._refresh_hint()
        if self._trigger_mode == "restart":
            self._toast_msg(f"按住 {self.play_bind.bind().label} 回放，松手从头")
        elif self._trigger_mode == "resume":
            self._toast_msg(f"按住 {self.play_bind.bind().label} 回放，松手暂停、再按接着放")
        else:
            self._toast_msg(f"按一下 {self.play_bind.bind().label} 开始，再按一下停止")

    def _suspend_watchers(self) -> None:
        self._watchers_suspended = True
        self.watcher.set_enabled(False)
        self.macro_watcher.set_enabled(False)

    def _resume_watchers(self) -> None:
        self._watchers_suspended = False
        self.watcher.set_enabled(True)
        self._sync_macro_watcher()

    def reserved_tokens(self) -> set[str]:
        """已经被录制/回放/停止/统一触发/连点器占用的键，脚本热键要让位。"""
        tokens = {
            f"{field.bind().kind}:{field.bind().value}".lower()
            for field in (self.rec_bind, self.play_bind, self.stop_bind)
        }
        if unified.enabled():
            uni = unified.start()
            tokens.add(f"{uni.kind}:{uni.value}".lower())
        # 连点器的触发键也要让开：同一个键会被两套全局监听同时处理
        trig = unified.clicker_trigger()
        tokens.add(f"{trig.kind}:{trig.value}".lower())
        # 总开关热键是常驻监听，脚本热键撞上会同时切换开关
        pk = power.hotkey()
        tokens.add(f"{pk.kind}:{pk.value}".lower())
        # 全局急停键也是常驻监听，脚本热键绝不能占用它
        ek = estop.hotkey()
        tokens.add(f"{ek.kind}:{ek.value}".lower())
        return tokens

    def refresh_macro_hotkeys(self) -> None:
        """把每条脚本自己的热键注册进第二个监听器。"""
        reserved = self.reserved_tokens()

        binds: dict[str, KeyBind] = {}
        self._macro_hotkeys = {}
        for macro in macros.list_macros():
            bind = parse_hotkey(macro.hotkey)
            if bind is None:
                continue
            token = f"{bind.kind}:{bind.value}".lower()
            if token in reserved:
                continue                 # 和录制/回放/停止键冲突时让位
            name = f"macro:{macro.mid}"
            binds[name] = bind
            self._macro_hotkeys[name] = macro
        self.macro_watcher.set_binds(binds)

    def _remember_hotkey_origin(self) -> None:
        """记下热键按下瞬间的前台窗口。

        用户是在游戏里按 F8/F9 的，结束时必须把焦点还回去。
        信号从监听线程转进 GUI 线程时弹窗还没起，foreground_handle 仍是游戏。
        """
        hwnd = foreground_handle()
        try:
            own = int(self.window().winId()) if self.window() is not None else 0
        except Exception:
            own = 0
        if hwnd and hwnd != own and window_alive(hwnd):
            self._origin_hwnd = hwnd
            self._started_outside = True
            self._hotkey_target = foreground_window()
        else:
            self._origin_hwnd = 0
            self._started_outside = False

    def _on_hotkey(self, name: str) -> None:
        # 总开关或宏支路关掉时，录制/回放键都不启动；停止键永远放行。
        # 支路关闭多为「怕误触」，热键命中时静默忽略，不弹 toast 刷屏。
        if name in ("record", "play"):
            if not power.on():
                self._toast_msg(power.blocked_reason(), "error")
                return
            if not power.branch_on("macro"):
                return
        if name in ("record", "play"):
            self._remember_hotkey_origin()
        if name == "record":
            self.toggle_record()
        elif name == "play":
            self._on_play_hotkey()
        elif name == "stop":
            self.stop_all()

    def _on_play_hotkey(self) -> None:
        """回放键：切换模式点一下就开关；按住模式按下开、松开按模式停或暂停。"""
        if self._state == "paused":
            # 断点续接：只有「接着上次」会进 paused，再按就接着放
            self.resume_play()
            return
        if self._state == "playing":
            if self._trigger_mode == "toggle":
                self.stop_all()
            return
        if self._state != "idle":
            return
        self.play()

    def _on_hotkey_released(self, name: str) -> None:
        if name != "play":
            return
        if not _is_hold(self._trigger_mode):
            return
        if self._state == "playing":
            if self._trigger_mode == "resume":
                self.pause_play()
            else:
                self.stop_all()

    def _on_macro_hotkey(self, name: str) -> None:
        # 脚本独立热键归「脚本支路」管，不受「宏支路」开关影响
        if not power.can_run("scripts"):
            return
        if self._state != "idle":
            return
        macro = self._macro_hotkeys.get(name)
        if macro is None:
            return
        self._remember_hotkey_origin()
        self.set_macro(macro)
        self._toast_msg(f"回放 · {macro.name}")
        # 单宏热键优先按这条宏自己绑定的目标窗口执行（微信宏去微信、QQ 宏去 QQ）
        self.play(prefer_macro_target=True, _branch="scripts")

    # ==================================================================
    # 状态与文案
    # ==================================================================
    def _set_state_text(self, text: str, color: str) -> None:
        self.state_label.setText(i18n.t(text))
        self.state_label.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY};"
            "font-size:20px; font-weight:700;"
        )
        self.state_led.setStyleSheet(
            f"background:{theme.DANGER if color == theme.DANGER else theme.ACCENT};"
            "border-radius:2px; border:none;"
        )
        # 录制中：状态灯循环呼吸提醒；其余状态恢复静止
        motion.breathing(self.state_led, color == theme.DANGER, minimum=0.3, period=1300)

    def _set_hint(self, text: str, error: bool = False, accent: bool = False) -> None:
        text = i18n.t(text)
        color = theme.DANGER if error else theme.ACCENT if accent else theme.TEXT3
        self.hint_label.setText(f'<span style="color:{color};">{text}</span>')
        # 错误/拦截提示 5 秒后自动恢复常规提示；常规提示不触发定时器，避免自循环
        if error and hasattr(self, "_hint_timer"):
            self._hint_timer.start(5000)
        elif hasattr(self, "_hint_timer"):
            self._hint_timer.stop()

    def _refresh_hint(self) -> None:
        rec = self.rec_bind.bind().label
        play = self.play_bind.bind().label
        stop = self.stop_bind.bind().label
        if self._state == "idle" and not power.can_run("macro"):
            self._hint_timer.stop()
            color = theme.WARN
            self.hint_label.setText(
                f'<span style="color:{color};">'
                f'{i18n.t(power.branch_blocked_reason("macro"))}</span>')
            return
        if self._state == "idle":
            if not self._target_chosen:
                self._set_hint(f"点「开始录制」先选目标窗口，选好后按 <b>{rec}</b> 才开始抓取")
            else:
                name = self._target.process if self._target else i18n.t("应用全局")
                self._set_hint(f"目标 {name} · 按 <b>{rec}</b> 进入待命，再按一次才开始录制")
        elif self._state == "armed":
            self._set_hint(
                f"<b>现在还没有开始录制</b> —— 按 <b>{rec}</b> 开始，{stop} 或点顶部提示条取消",
                accent=True,
            )
        elif self._state == "recording":
            self._set_hint(f"按 <b>{rec}</b> 停止并保存 · {stop} 立即中断")
        elif self._state == "playing":
            if self._trigger_mode == "toggle":
                self._set_hint(
                    f"回放中 · 再按一次 <b>{play}</b> 停止，或按 {stop} / 点顶部提示条"
                )
            elif self._trigger_mode == "resume":
                self._set_hint(f"回放中 · 松开 <b>{play}</b> 暂停，再按接着放（{stop} 彻底停）")
            else:
                self._set_hint(f"回放中 · 松开 <b>{play}</b> 从头再来（{stop} 也能停）")
        elif self._state == "paused":
            self._set_hint(
                f"已停在断点 · 再按 <b>{play}</b> 接着回放，按 {stop} 彻底结束",
                accent=True,
            )

    def _sync_ui(self) -> None:
        s = self._state
        labels = {
            "idle": ("开始录制", "primary"),
            "armed": ("取消待命", "ghost"),
            "recording": ("停止并保存", "stop"),
            "playing": ("停止回放", "stop"),
            "paused": ("结束回放", "stop"),
        }
        text, variant = labels.get(s, ("开始录制", "primary"))
        self.btn_record.setText(i18n.t(text))
        if self.btn_record.property("variant") != variant:
            self.btn_record.setProperty("variant", variant)
            self.btn_record.style().unpolish(self.btn_record)
            self.btn_record.style().polish(self.btn_record)
        macro_ok = power.branch_on("macro")
        play_branch_ok = power.branch_on(getattr(self, "_active_play_branch", "macro"))
        self.btn_record.setEnabled(macro_ok or s != "idle")
        if hasattr(self, "btn_note") and hasattr(self, "rec_bind"):
            self.btn_note.setText(f"{i18n.t('录制')} {self.rec_bind.bind().label}")
        self.btn_play.setEnabled(
            s == "playing" or (s == "paused" and play_branch_ok)
            or (s == "idle" and self._macro is not None and macro_ok))
        if s == "playing":
            self.btn_play.setText(i18n.t("停止回放"))
        elif s == "paused":
            self.btn_play.setText(i18n.t("接着回放"))
        elif not macro_ok:
            self.btn_play.setText(i18n.t("支路已关闭"))
        elif self._macro is None:
            self.btn_play.setText(i18n.t("先选一个脚本"))   # 禁用态也把原因写清楚
        else:
            self.btn_play.setText(i18n.t("开始回放"))
        # 录制 / 回放期间屏蔽脚本热键，避免自己触发自己；脚本支路关闭时也保持关闭
        self._sync_macro_watcher()

    def _on_primary_action(self) -> None:
        """主控键按当前状态执行唯一动作：空闲开始流程，其余一律停止/取消。"""
        if self._state == "idle":
            self.toggle_record()
        else:
            self.stop_all()

    def _toast_msg(self, text: str, kind: str = "ok") -> None:
        text = i18n.t(text)
        if self._toast is None:
            self._toast = Toast(self.window())
        self._toast.show_message(text, kind)

    @staticmethod
    def _friendly_error(message: str) -> str:
        """底层异常只进日志，界面上只说人话。

        以前 ctypes 的 `argument 2: TypeError: expected LP_INPUT...` 会原样
        糊在录制面板上，用户完全看不懂还以为软件坏了。这类技术细节一律
        换成用户能操作的提示，原始文本仍可从日志/控制台查。
        """
        text = str(message or "")
        low = text.lower()
        if ("lp_input" in low or "sendinput" in low or "ctypes" in low
                or "argument 2" in low or "typeerror" in low):
            return "鼠标相对移动注入遇到兼容问题，已自动降级；如仍不生效请重启软件"
        if "pyhook" in low or "listener" in low or "hook" in low:
            return "键盘鼠标监听启动失败，请重启软件后再试"
        if not text.strip():
            return "操作未能完成，请重试一次"
        return text

    def _fail(self, message: str) -> None:
        feedback.play("error")
        self._set_hint(message, error=True)
        self._toast_msg(message, "error")
        self._reset_state()

    def _reset_state(self) -> None:
        self._starting = False
        self._resuming = False
        self._clear_pause()
        was_playing = self._state in ("playing", "paused")
        self._tick.stop()
        self._app_tick.stop()
        self._watchdog.stop()
        self.hud.hide_hud()
        # 热键在游戏里发起的：不管设置怎么配，都把焦点还给游戏，别甩回主界面。
        # 注意这里要走互斥分支——_show_window 会 raise/activate 主窗口。
        if self._started_outside and self._active_spec:
            # 本次明确切到了指定目标窗口（如从微信按热键去 QQ 发言）：
            # 结束后停留在目标窗口让用户直接看到结果，不抢回原软件、也不弹回面板。
            self._started_outside = False
            self._origin_hwnd = 0
            self._hotkey_target = None
        elif self._started_outside:
            self._restore_origin_focus()
        elif not was_playing or feedback.on("restore_after_play"):
            self._show_window()
        self._win_hidden = False
        self._state = "idle"
        self._set_state_text("已就绪", theme.TEXT)
        self._sync_ui()
        self._sync_title()

    def _check_state(self) -> None:
        """兜底：线程意外结束时把状态拉回可用，避免卡在"回放中"。"""
        if self._state == "paused":
            return                 # 暂停态本来就没有线程在跑，跳过兜底
        if self._state == "playing" and not self._starting and not self.player.is_running():
            self._reset_state()
            self._restore_stats()
            self._refresh_hint()
        elif self._state == "recording" and not self.recorder.is_recording():
            self._reset_state()
            self._refresh_hint()

    # ==================================================================
    # 录制
    # ==================================================================
    def toggle_record(self) -> None:
        if self._picking:
            return
        if self._state != "recording" and not power.can_run("macro"):
            reason = power.branch_blocked_reason("macro")
            self._set_hint(reason, error=True)
            self._toast_msg(reason, "error")
            self._sync_ui()
            return
        if self._state == "recording":
            self.finish_recording()
        elif self._state == "armed":
            self.begin_recording()
        elif self._state == "idle":
            if not self._target_chosen:
                # 热键是在游戏里按的：直接把那一刻的前台窗口当目标，不弹窗不抢焦点。
                # 用户想换成全局模式/别的窗口，回到主界面点「选择」即可。
                if self._hotkey_target is not None and self._hotkey_target.title:
                    self._target = self._hotkey_target
                    self._target_chosen = True
                    self._hotkey_target = None
                    self._save_target()
                    self._sync_target_row()
                    self._toast_msg(f"目标：{self._target.process or self._target.title}")
                elif not self.choose_target():
                    self._sync_ui()
                    return
            self.arm()
        else:
            self._sync_ui()
            self._set_hint("正在回放，先按停止", error=True)

    def arm(self) -> None:
        """进入「等待开始」：只是把监听架好，还没有抓任何东西。"""
        self._state = "armed"
        self._app = current_app()[0]
        self._count = 0
        self._elapsed = 0
        self.st_events.set_value("0")
        self.st_time.set_value("0.0s")
        self.st_target.set_value(
            (self._target.process or self._target.title[:10])
            if self._target else i18n.t("应用全局")
        )
        self.progress.reset()
        self.play_info.setText(f"0 / {len(self._events)}" if self._events else "—")
        self._set_state_text(i18n.t("等待开始"), theme.ACCENT)
        self._sync_ui()
        self._refresh_hint()
        self.record_card.set_sub(i18n.t("已架好 · 等录制键"))
        self._app_tick.start()
        self._watchdog.start()
        self._update_hud()

        name = self._target.process if self._target else i18n.t("应用全局")
        feedback.play("tick")
        self._toast_msg(f"目标：{name} · 再按一次录制键才开始")
        # 给提示留一点时间再收起窗口，免得用户以为已经开录了
        qtguard.after(1200, self._minimize_if_armed, self)

    def _minimize_if_armed(self) -> None:
        if self._state == "armed":
            self._hide_window()

    def begin_recording(self) -> None:
        opts = RecordOptions(
            keyboard=self.scope_chips.is_checked(0),
            mouse_clicks=self.scope_chips.is_checked(1),
            mouse_moves=self.scope_chips.is_checked(2),
            move_sample_ms=self.sample.value(),
        )
        if not (opts.keyboard or opts.mouse_clicks or opts.mouse_moves):
            self._set_hint("录制范围全是关的，至少开一项", error=True)
            return

        self._app = current_app()[0]
        self._state = "recording"
        exclude = {self.rec_bind.bind().value.lower(),
                   self.stop_bind.bind().value.lower(),
                   self.play_bind.bind().value.lower()}
        if unified.enabled():
            # 统一触发的开始键也别录进去，否则回放时会自己触发自己
            exclude.add(unified.start().value.lower())
        # 急停键（默认 Esc，改绑后按新键算）永远不录进宏；Recorder 内部也会再查一次
        exclude.update(estop.excluded_key_values())
        self.recorder.set_exclusions(self._own_rects(), exclude)
        self.recorder.client_origin_getter = self._current_client_origin
        self._rec_client_origin = self._current_client_origin()
        self._clear_events()
        self.saved_bar.hide()
        self._count = 0
        self._elapsed = 0
        self.st_events.set_value("0")
        self.st_time.set_value("0.0s")
        self._set_state_text("录制中", theme.DANGER)
        self._sync_ui()
        self._refresh_hint()
        self.record_card.set_sub(i18n.t(f"正在录制 · {self._app}"))
        self._t0 = time.perf_counter()
        self._tick.start()
        self.record_toggled.emit(True)
        self._update_hud()
        feedback.play("start")
        # 稍等一下再开始，避免把"启动录制"这一下按键的抬起也录进去
        QTimer.singleShot(140, lambda: self._start_recorder(opts))

    def _start_recorder(self, opts: RecordOptions) -> None:
        if self._state != "recording":
            return
        self.recorder.start(opts)

    def _own_rects(self) -> list[tuple[int, int, int, int]]:
        """本程序自己的窗口和悬浮条区域，录制时要跳过。

        只排除真正显示在屏幕上的窗口 —— 最小化后的窗口 rect 仍停在原位置，
        要是照排不误，用户点在那个位置的操作会被静默丢掉。
        """
        rects = []
        try:
            if self.hud.isVisible():
                geo = self.hud.frameGeometry()
                rects.append((geo.x(), geo.y(), geo.width(), geo.height()))
        except Exception:
            pass
        try:
            win = self.window()
            if win is not None and win.isVisible() and not win.isMinimized():
                geo = win.frameGeometry()
                rects.append((geo.x(), geo.y(), geo.width(), geo.height()))
        except Exception:
            pass
        return rects

    def finish_recording(self) -> None:
        if self.recorder.is_recording():
            self.recorder.stop()
            return
        # 按下开始后的 140ms 缓冲里还没真正架起监听；这时按停止不能让
        # _start_recorder 到点又把录制拉起来，直接把这次录制取消掉。
        self._reset_state()
        self._restore_stats()
        self.record_card.set_sub(i18n.t("已取消"))
        self._refresh_hint()
        self.record_toggled.emit(False)

    def _on_recorded(self, events: list, duration: int) -> None:
        self._tick.stop()
        self._app_tick.stop()
        self._watchdog.stop()
        self.hud.hide_hud()
        self._show_window()
        self._state = "idle"
        self.record_toggled.emit(False)

        if not events:
            self._set_state_text("已就绪", theme.TEXT)
            self._set_hint("这次没有抓到任何操作，检查一下录制范围", error=True)
            self.record_card.set_sub(i18n.t("未抓到事件"))
            self._sync_ui()
            return

        target = ({"kind": "global"} if self._target is None or not self._target_chosen
                  else {"kind": "window", "hwnd": self._target.hwnd,
                        "title": self._target.title,
                        "process": self._target.process,
                        "cx": self._rec_client_origin[0] if self._rec_client_origin else None,
                        "cy": self._rec_client_origin[1] if self._rec_client_origin else None})
        macro = macros.save_macro(
            macros.default_name(self._app), self._app, events, duration, target
        )
        self._macro = macro
        self._events = list(events)
        self._set_state_text("已保存", theme.ACCENT)
        self._set_hint(f"已保存：{macro.name} · 正在跳到脚本库")
        self.record_card.set_sub(i18n.t(f"已保存 · {macro.app}"))
        self.st_events.set_value(str(len(events)))
        self.st_time.set_value(macros.human_duration(duration))
        self.st_target.set_value(macro.app)
        self._sync_script()
        self._sync_ui()
        self._toast_msg(f"已保存 · {macro.name}")

        self.saved_label.setText(
            f"已保存 · {macro.name} · {macros.human_duration(duration)} · {len(events)} 事件"
        )
        self.saved_bar.show()
        self.progress.reset()
        self.play_info.setText(f"0 / {len(events)}")
        self.refresh_macro_hotkeys()
        feedback.play("stop")
        self.macro_saved.emit(macro.mid)

    def _on_record_progress(self, count: int, elapsed: int) -> None:
        self._count, self._elapsed = count, elapsed
        self.st_events.set_value(str(count))
        self.st_time.set_value(macros.human_duration(elapsed))
        self._update_hud()

    def _on_event_batch(self, events: list) -> None:
        for ev in events:
            self._append_event(ev)

    # ==================================================================
    # 回放
    # ==================================================================
    def _on_play_button(self) -> None:
        if self._state == "paused":
            self.resume_play()
        elif self._state == "playing":
            self.stop_all()
        else:
            self.play()

    def _ui_target_spec(self) -> dict | None:
        if self._target is None:
            return None
        return {"kind": "window", "hwnd": self._target.hwnd,
                "title": self._target.title, "process": self._target.process}

    def _resolve_play_spec(self, prefer_macro_target: bool = False) -> dict | None:
        """统一决定本次回放的目标窗口 spec（None 表示全局模式）。

        规则：
          - 单宏热键触发且宏自己绑定了窗口 → 用宏绑定的窗口（微信宏去微信、QQ 宏去 QQ）；
          - 用户在「目标窗口」行明确选了某个窗口 → 优先用这个窗口（宏页选了再执行必生效）；
          - 用户明确选了「应用全局」→ 走全局（外部热键发起时落回热键按下时的前台软件）；
          - 用户没动过目标行 → 用宏录制时保存的目标窗口；宏也是全局才走纯全局。
        """
        # 与脚本库共用 target_exec.resolve_play_spec（内部读 config.macro_target，
        # 与内存 _target/_target_chosen 通过 _save_target 实时同步，含 cx/cy 安全继承）。
        macro_target = (self._macro.target or {}) if self._macro is not None else {}
        return target_exec.resolve_play_spec(
            macro_target, prefer_macro_target=prefer_macro_target)

    def play(self, prefer_macro_target: bool = False, _branch: str = "macro") -> None:
        if self._state == "playing":
            return
        if not power.can_run(_branch):
            reason = power.branch_blocked_reason(_branch)
            self._set_hint(reason, error=True)
            self._toast_msg(reason, "error")
            self._sync_ui()
            return
        if self._state == "paused":
            # 有断点才叫续接；断点已经没了（换过脚本/模式、或在结尾松手）
            # 必须先把状态退回 idle，否则 resume_play 会再调回 play，形成死递归。
            if self.player.has_checkpoint():
                self.resume_play()
                return
            self._clear_pause()
            self._state = "idle"
            self._sync_ui()
        if self._state in ("recording", "armed"):
            self._set_hint("先结束录制再回放", error=True)
            return
        if self._macro is None or not self._macro.events:
            self._set_hint("还没有可回放的脚本，先选一个", error=True)
            self._toast_msg("先选一个脚本，或录一段", "error")
            return
        if not any(self.play_scope.is_checked(i) for i in range(3)):
            self._set_hint("回放范围全是关的，至少留一项", error=True)
            return

        # 真开跑了就不再是"待确认的选择"：此后取消选择不该清掉正在用的脚本
        self._picked_mid = ""
        self._events = list(self._macro.events)
        self._active_spec = self._resolve_play_spec(prefer_macro_target)

        self._state = "playing"
        self._active_play_branch = _branch
        self._sync_ui()
        self._set_state_text("回放中", theme.ACCENT)
        self._refresh_hint()
        self.playback_card.set_sub(
            i18n.t("后台投递 · 实验模式" if self.sw_background.isChecked()
                   else ("已绑定目标窗口" if self._active_spec else "全局输入"))
        )
        self.progress.reset()
        self.play_info.setText(f"0 / {len(self._events)}")
        self._t0 = time.perf_counter()
        self._tick.start()
        self._watchdog.start()
        self.playing_changed.emit(True)
        self._update_hud()
        feedback.play("start")

        # 参数先定格，免得准备窗口期间用户又改了开关
        kinds = set()
        if self.play_scope.is_checked(0):
            kinds.add("keyboard")
        if self.play_scope.is_checked(1):
            kinds.add("clicks")
        if self.play_scope.is_checked(2):
            kinds.add("moves")
        self._push_shared_settings()
        opts = playback.opts(
            speed=self.speed.slider.value() / 10.0,
            loops=999999 if self.sw_loop.isChecked() else 1,
            gap_ms=self.gap.value(),
            trim_lead=self.sw_trim.isChecked(),
            kinds=kinds,
            tap_ms=int(self.tap_ms.value()) if self.sw_tap.isChecked() else 0,
            anchor=self.sw_anchor.isChecked(),
            follow=self.sw_follow.isChecked(),
        )
        self._last_opts = opts
        self._resuming = False
        self._starting = True
        self._begin_play_sequence(self._events, resume=False)

    def _begin_play_sequence(self, events: list[dict], *, resume: bool) -> None:
        """所有回放（首次/续接）统一经过 PlayPreparer：先确认目标前台与坐标再开跑。"""
        self._starting = True
        self._prep.start(
            getattr(self, "_active_spec", None),
            events,
            on_ready=lambda info: self._on_prepared(info, resume),
            on_failed=self._on_prepare_failed,
            hide_cb=self._hide_window,
            origin_hwnd=self._origin_hwnd if self._started_outside else 0,
            background=self.sw_background.isChecked(),
            allow_fallback=bool(config.get("macro_allow_global_fallback", False)),
        )

    def _on_prepared(self, info: dict, resume: bool) -> None:
        if self._state != "playing":
            return                          # 准备期间已被用户停止/急停
        if info.get("fell_back"):
            self._toast_msg("目标窗口暂时不可用，本次按全局模式执行", "error")
        if info.get("mode") == "background":
            self.playback_card.set_sub(i18n.t("后台执行 · 不抢鼠标"))
        elif getattr(self, "_active_spec", None):
            self.playback_card.set_sub(i18n.t("前台执行 · 目标窗口"))
        else:
            self.playback_card.set_sub(i18n.t("全局输入"))
        opts = dict(self._last_opts)
        opts["target"] = info["target"]     # 前台真实输入为 None；后台模式为 WindowTarget
        self._resuming = bool(resume)
        self._launch(opts, info.get("events") or self._events)

    def _on_prepare_failed(self, message: str) -> None:
        self._starting = False
        self._fail(message)

    def _launch(self, opts: dict, events: list | None = None) -> None:
        if hasattr(self, "_launch_timer") and self._launch_timer is not None:
            self._launch_timer.stop()
        self._starting = False
        if self._state != "playing":
            return
        try:
            evs = self._events if events is None else events
            self.player.play(evs, **opts, resume=self._resuming)
            self._resuming = False
        except Exception as exc:                 # noqa: BLE001
            self._fail(f"回放启动失败：{exc}")

    # ------------------------------------------------------------------
    # 按住模式的松手暂停 / 断点续接
    # ------------------------------------------------------------------
    def pause_play(self) -> None:
        """松手：保住引擎断点，界面停在「已暂停」，进度数字不清。"""
        if self._state != "playing":
            return
        self._pausing = True         # 挡住这次 player.pause() 发出的 stopped
        if self._starting:
            # 还在准备窗口/播放线程没起来：取消这次启动，断点就当从头
            self._prep.cancel()
            if hasattr(self, "_launch_timer") and self._launch_timer is not None:
                self._launch_timer.stop()
            self._starting = False
            self.player.mark_start()
        else:
            self.player.pause()
        self._paused = True
        self._tick.stop()
        self._watchdog.stop()
        self.hud.hide_hud()
        self._show_window()          # 松手了就把面板叫回来，方便看进度
        self._win_hidden = False
        self._state = "paused"
        self._set_state_text("已暂停", theme.ACCENT)
        self._sync_ui()
        self.playing_changed.emit(False)
        self._set_hint(
            f"松手停在断点 · 再按 <b>{self.play_bind.bind().label}</b> 接着回放，"
            f"按 {self.stop_bind.bind().label} 彻底结束",
            accent=True,
        )
        self._sync_title()
        feedback.play("stop")
        self._pausing = False

    def resume_play(self) -> None:
        """再按：从上次停下的那条事件继续，速度和目标都沿用。"""
        if not power.can_run("macro"):
            reason = power.branch_blocked_reason("macro")
            self._set_hint(reason, error=True)
            self._toast_msg(reason, "error")
            self._sync_ui()
            return
        if self._state != "paused" or not self.player.has_checkpoint():
            # 断点没了（比如中途换过脚本、或在结尾松手）：退回普通播放，
            # 但先把 paused 状态清掉，别让 play() 又走回 resume_play。
            self._clear_pause()
            if self._state == "paused":
                self._state = "idle"
                self._sync_ui()
            self.play()
            return
        self._paused = False
        self._state = "playing"
        self._starting = True
        self._resuming = True
        self._sync_ui()
        self._set_state_text("回放中", theme.ACCENT)
        self._refresh_hint()
        self.playing_changed.emit(True)
        self._t0 = time.perf_counter() - self._elapsed / 1000.0
        self._tick.start()
        self._watchdog.start()
        feedback.play("start")
        # 续接同样要先收起本面板并切回目标窗口！
        # 以前续接直接在面板还在前台时起播，真实键鼠全打在自己软件界面上。
        self._begin_play_sequence(self._events, resume=True)

    def _clear_pause(self) -> None:
        self._paused = False

    def _on_play_progress(self, index: int, total: int, loop: int) -> None:
        total = max(1, total)
        self.progress.set_ratio(index / total)
        suffix = f" · 第{loop}轮" if loop > 1 else ""
        self.play_info.setText(f"{index} / {total}{suffix}")
        self.st_events.set_value(f"{index}/{total}")
        if 0 < index <= len(self._events):
            self.st_time.set_value(
                macros.human_duration(self._events[index - 1].get("t", 0))
            )
        self._count = index
        self._update_hud()

    def _on_played(self) -> None:
        if self._state != "playing" or self._pausing:
            return                 # 松手暂停 / 已经手动收尾的旧信号，别冲掉当前状态
        done = True
        try:
            done = bool(self.player.completed())
        except Exception:
            pass
        feedback.play("stop")
        self._reset_state()
        self._restore_stats()
        if done:
            self.progress.set_ratio(1.0)
            self.play_info.setText(f"{len(self._events)} / {len(self._events)}")
        # 中途停止时保留停下的进度，不能假装已经跑完
        self._show_preview()
        self._refresh_hint()
        if not done:
            total = max(1, len(self._events))
            pct = max(0, min(100, int(self._count * 100 / total)))
            self._set_hint(f"已停止 · 进度停在 {pct}%，再按开始会从头回放")
        self.playing_changed.emit(False)

    def _restore_stats(self) -> None:
        m = self._macro
        if m is None:
            self.st_events.set_value("0")
            self.st_time.set_value("0.0s")
            self.st_target.set_value("—")
            return
        self.st_events.set_value(str(len(m.events)))
        self.st_time.set_value(macros.human_duration(m.duration))
        self.st_target.set_value(m.app)

    # ==================================================================
    # 脚本选择
    # ==================================================================
    def _load_latest(self) -> None:
        items = macros.list_macros()
        self._ev_cleared = False
        self._preview_expanded = False
        self._macro = items[0] if items else None
        self._events = list(self._macro.events) if self._macro else []
        self._restore_stats()
        self._sync_script()
        self._show_preview()
        if self._macro is not None:
            self.progress.set_ratio(0.0)
            self.play_info.setText(f"0 / {len(self._events)}")

    def set_macro(self, macro: macros.Macro | None,
                  from_pick: bool = False) -> None:
        """只把脚本装进来，不自动开跑 —— 让用户先把参数调好。

        from_pick=True 表示是从脚本库「选择」带过来的：如果用户随后点了
        「取消选择」，clear_picked() 会把这份还没跑过的脚本卸载掉。
        """
        self._picked_mid = macro.mid if (from_pick and macro is not None) else ""
        if self._state in ("playing", "paused"):
            # 回放中换脚本：先真正停下来。否则进度用的是新脚本的事件表，
            # 实际跑的却是旧脚本，显示和动作会完全对不上。
            self.player.stop()
            self._reset_state()
            self._restore_stats()
            self.playing_changed.emit(False)
        self._ev_cleared = False
        self._preview_expanded = False
        self._macro = macro
        self._events = list(macro.events) if macro is not None else []
        self._restore_stats()
        self._sync_script()
        self._sync_ui()
        self.progress.reset()
        self.play_info.setText(f"0 / {len(self._events)}" if self._events else "—")
        self._show_preview()

    def clear_picked(self) -> None:
        """脚本库点了「取消选择」：把还没开始过的、由选择模式带进来的脚本卸掉。

        已经跑过/正在跑的不动 —— 那是用户真在用，不该被一次取消操作清掉。
        """
        mid = str(getattr(self, "_picked_mid", "") or "")
        if not mid:
            return
        if self._state in ("playing", "paused", "recording", "armed"):
            return
        if self._macro is None or self._macro.mid != mid:
            self._picked_mid = ""
            return
        self.set_macro(None)
        self._picked_mid = ""
        self._set_state_text("空闲", theme.TEXT3)
        self._set_hint("已取消选择，到脚本库挑一个或自己录一段")
        self._sync_ui()

    def prompt_ready(self) -> None:
        """从脚本库选完回来：明确告诉用户下一步怎么开跑。"""
        if self._macro is None:
            self._set_hint("没有选到脚本，回脚本库再挑一个", error=True)
            return
        self._set_state_text("待回放", theme.ACCENT)
        play = self.play_bind.bind().label
        if self._trigger_mode == "resume":
            how = f"按住 <b>{play}</b> 回放，松手暂停、再按接着放"
        elif self._trigger_mode == "restart":
            how = f"按住 <b>{play}</b> 回放，松手从头"
        else:
            how = f"按 <b>{play}</b> 开始，再按一次停止"
        self._set_hint(
            f"已选好 <b>{self._macro.name}</b> —— 把速度、间隙、循环调成你要的，"
            f"然后{how}，或点右边的「开始回放」",
            accent=True,
        )
        self._toast_msg(f"已选好 {self._macro.name} · 点「开始回放」才开跑")
        self.btn_play.setFocus()

    def _sync_script(self) -> None:
        m = self._macro
        if m is None:
            self.script_name.setText(i18n.t("还没有脚本"))
            self.script_meta.setText(i18n.t("到脚本库挑一个，或先录一段"))
            self.playback_card.set_sub(i18n.t("未选择脚本"))
            return
        metrics = QFontMetrics(self.script_name.font())
        self.script_name.setText(metrics.elidedText(m.name, Qt.ElideRight, 240))
        self.script_name.setToolTip(m.name)
        self.script_meta.setText(
            f"{m.app} · {macros.human_duration(m.duration)} · {len(m.events)} 事件"
        )
        self.playback_card.set_sub(m.app)

    # ==================================================================
    # 通用
    # ==================================================================
    def _on_tick(self) -> None:
        if self._state == "recording":
            self._elapsed = int((time.perf_counter() - self._t0) * 1000)
            self.st_time.set_value(macros.human_duration(self._elapsed))
            self._update_hud()
        elif self._state == "playing":
            self._elapsed = int((time.perf_counter() - self._t0) * 1000)
            self._update_hud()

    def _poll_app(self) -> None:
        if self._state not in ("armed", "recording"):
            return
        name = current_app()[0]
        if name != self._app:
            self._app = name
            self._update_hud()

    def _update_hud(self) -> None:
        # 主窗已经关了：录制/回放线程的停止、进度信号还会排队跑进来，
        # 这时候再 show_state 会把浮条重新拉起来（或撞上已销毁的对象）。
        if self._closed:
            return
        self._sync_title()
        if self._state == "idle":
            self.hud.hide_hud()
            return
        # 浮条按用户的选择显示：录制/回放各一个开关；暂停属于回放
        want = (feedback.on("hud_play") if self._state in ("playing", "paused")
                else feedback.on("hud_record"))
        if not want:
            self.hud.hide_hud()
            return
        rec = self.rec_bind.bind().label
        play = self.play_bind.bind().label
        target = (self._target.process if (self._target and self._target_chosen)
                  else i18n.t("应用全局"))
        # 前台应用和目标是同一个时不要重复显示成 "Chrome · Chrome"
        head = self._app if self._app == target else f"{self._app} → {target}"
        if self._state == "recording":
            self.hud.show_state("recording", head,
                                i18n.t(f"按 {rec} 停止并保存"),
                                self._count, self._elapsed)
        elif self._state == "playing":
            self.hud.show_state("playing", head,
                                i18n.t("正在回放 · 点这里停止"),
                                self._count, self._elapsed)
        elif self._state == "paused":
            self.hud.show_state("paused", head,
                                i18n.t(f"已暂停 · 再按 {play} 继续"),
                                self._count, self._elapsed)
        else:
            self.hud.show_state("armed", head,
                                i18n.t(f"再按一次 {rec} 才开始录制"))

    def _hide_window(self) -> None:
        win = self.window()
        if win is not None:
            self._win_hidden = True
            win.showMinimized()

    def _restore_origin_focus(self) -> bool:
        """热键从别的窗口发起时，结束把焦点还回去，不把用户甩回主界面。"""
        hwnd = self._origin_hwnd
        if not self._started_outside or not hwnd:
            return False
        ok = activate_hwnd(hwnd)
        self._started_outside = False
        self._origin_hwnd = 0
        self._hotkey_target = None
        return ok

    def _show_window(self) -> None:
        if self._restore_origin_focus():
            return
        win = self.window()
        if win is not None and win.isMinimized():
            win.showNormal()
        if win is not None:
            win.raise_()
            win.activateWindow()
        self._win_hidden = False

    def _sync_title(self) -> None:
        """标题栏是最省屏幕的提示：不挡任何东西，最小化时也能在任务栏看到。"""
        if not feedback.on("title_progress"):
            self.title_hint.emit("")
            return
        if self._state == "playing":
            total = max(1, len(self._events))
            pct = max(0, min(100, int(self._count * 100 / total)))
            name = self._macro.name if self._macro else ""
            self.title_hint.emit(f"▶ 回放 {pct}%  ·  {name}")
        elif self._state == "paused":
            total = max(1, len(self._events))
            pct = max(0, min(100, int(self._count * 100 / total)))
            name = self._macro.name if self._macro else ""
            self.title_hint.emit(f"⏸ 已暂停 {pct}%  ·  {name}")
        elif self._state == "recording":
            self.title_hint.emit(f"● 录制中  ·  {self._count} 事件")
        elif self._state == "armed":
            self.title_hint.emit("● 等待开始  ·  再按一次录制键")
        else:
            self.title_hint.emit("")

    def on_feedback_changed(self) -> None:
        """设置页改了开关：立刻按新规则重画，不用重启。"""
        self._update_hud()

    def stop_all(self) -> None:
        self._prep.cancel()         # 取消尚在准备阶段（等窗口切换）的起播，防止停了又起
        if self._state == "paused":
            # 彻底结束：清掉断点，下次从头
            self.player.stop()
            self._clear_pause()
            self._reset_state()
            self._restore_stats()
            self._show_preview()
            self._refresh_hint()
            self.playing_changed.emit(False)
        elif self._state == "recording":
            self.finish_recording()
        elif self._state == "armed":
            self._state = "idle"
            self._app_tick.stop()
            self._watchdog.stop()
            self.hud.hide_hud()
            self._show_window()
            self._set_state_text("已就绪", theme.TEXT)
            self._set_hint("已取消，没有录任何东西")
            self.record_card.set_sub(i18n.t("已取消"))
            self._restore_stats()
            self._sync_ui()
            self._show_preview()
        elif self._state == "playing":
            if self._starting:
                # 还在等窗口让开，播放线程没起来，直接收回状态
                self._reset_state()
                self._restore_stats()
                self._show_preview()
                self._refresh_hint()
                self.playing_changed.emit(False)
                return
            self.player.stop()
            if not self.player.is_running():
                # 播放线程已退出（或尚未真正起线程）：立即复位界面，不等异步回声
                self._on_played()
            else:
                self.playing_changed.emit(False)

    def shutdown(self) -> None:
        # 关窗走两次（用户连点关闭、Qt 退出时再补一次）不能重复操作已销毁的浮条
        if self._closed:
            return
        self._closed = True
        self._prep.cancel()
        for fn in (self.recorder.stop, self.player.stop,
                   self.watcher.stop, self.macro_watcher.stop):
            try:
                fn()
            except Exception:
                pass
        self.hud.hide_hud()
        self.hud.deleteLater()

    def is_playing(self) -> bool:
        # 暂停态也算「占用中」，统一触发松开时才知道要去停它
        return self._state in ("playing", "paused")

    def is_paused(self) -> bool:
        return self._state == "paused"

    def soft_stop(self, resume: bool = False) -> None:
        """统一触发松手调用：接着上次 -> 暂停，否则彻底停。"""
        if self._state == "playing":
            if resume:
                self.pause_play()
            else:
                self.stop_all()

    def soft_start(self) -> None:
        """统一触发按下调用：暂停态就续接，否则从头播。"""
        if not power.can_run("macro"):
            self._toast_msg(power.branch_blocked_reason("macro"), "error")
            return
        self._remember_hotkey_origin()
        if self._state == "paused":
            self.resume_play()
        else:
            self.play()

    def bind_label(self, name: str) -> str:
        field = {"record": self.rec_bind, "play": self.play_bind,
                 "stop": self.stop_bind}.get(name)
        return field.bind().label if field is not None else ""

    # 兼容旧接口
    def set_recording(self, on: bool) -> None:
        if on:
            self.arm()
        else:
            self.stop_all()
