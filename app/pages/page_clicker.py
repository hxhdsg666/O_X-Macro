# -*- coding: utf-8 -*-
"""连点器：真正会点的那一页。

左栏是"节奏参数"（间隔 / 位置 / 曲线 / 次数 / 延迟），
右栏是"触发与输出"（触发键、输出键、按住时长）和坐标预设。
键位绑定、屏幕取点、预设管理都在这一层串起来。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .. import config, i18n, icons, motion, theme
from ..core import estop, hotkeys, power, unified
from ..core.clicker import ClickConfig, ClickerEngine, TriggerWatcher
from ..core.keys import DEFAULT_OUTPUT, DEFAULT_TRIGGER, KeyBind
from ..core.picker import (
    MultiPointPicker, NameCoordDialog, NameSchemeDialog, PointMarksOverlay, ScreenPicker,
)
from ..core.presets import PresetStore, SchemeStore
from ..power_switch import BranchSwitchBar
from ..widgets import (
    Block, Card, ChipRow, NumberBox, Segmented, SliderRow, Stat, hline,
)
from ._common import (
    BindField, ResponsivePage, form_row, form_row_wide, left_output_guard, ruled,
)

RHYTHMS = [("steady", "稳定"), ("ramp", "越点越快"), ("wave", "呼吸节奏")]


def _num(cfg: dict, key: str, default, low, high):
    """从配置读数值，越界或坏值都夹回合法区间（保留 0.1ms 这类小数）。"""
    try:
        v = cfg.get(key, default)
        return max(low, min(high, float(v))) if isinstance(v, float) else max(
            int(low), min(int(high), int(v)))
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 复合控件
# ---------------------------------------------------------------------------
class IntervalField(QWidget):
    """数值 + 单位切换（毫秒 / 秒），对外一律以毫秒汇报。"""

    valueChanged = Signal(float)

    def __init__(self, ms: float = 50, parent=None):
        super().__init__(parent)
        self._unit = "ms"

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)

        # 点击间隔最低 0.1ms；宏录制那边的 ms 参数允许 0
        self.num = NumberBox(max(0.1, float(ms)), "ms", 0.1, 600000, 0.1, 1)
        # 单位由右边的 ms/秒 分段控件表达，数值框里不再重复显示「ms」
        self.num._unit_label.hide()
        self.unit = Segmented(["ms", "秒"], 0)
        self.unit.setFixedWidth(96)

        h.addWidget(self.num, 1)
        h.addWidget(self.unit)

        self.num.valueChanged.connect(lambda _v: self.valueChanged.emit(self.ms()))
        self.unit.changed.connect(self._on_unit)

    def ms(self) -> float:
        v = self.num.valueFloat()
        return round(v if self._unit == "ms" else v * 1000, 3)

    def _on_unit(self, idx: int) -> None:
        new_unit = "ms" if idx == 0 else "s"
        if new_unit == self._unit:
            return
        ms = max(0.1, self.ms())
        self._unit = new_unit
        if new_unit == "ms":
            self.num.configure(0.1, 600000, 0.1, 1, "ms")
            self.num.setValue(ms)
        else:
            self.num.configure(0.0001, 600, 0.0001, 4, "s")
            self.num.setValue(ms / 1000.0)
        self.valueChanged.emit(self.ms())


class CoordRow(QFrame):
    """坐标预设的一行；套用中的预设会高亮，按钮可再次点击取消套用。"""

    apply_clicked = Signal(object)
    cancel_clicked = Signal(object)
    delete_clicked = Signal(object)

    def __init__(self, preset, parent=None):
        super().__init__(parent)
        self._preset = preset
        self._active = False
        self.setObjectName("CoordRow")
        self.setFixedHeight(40)

        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 6, 0)
        h.setSpacing(8)

        self.name = QLabel(preset.name)
        self.name.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")

        self.coord = QLabel(f"{preset.x}, {preset.y}")
        self.coord.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:12px; font-family:{theme.MONO};"
        )
        self.coord.setFixedWidth(96)
        self.coord.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.apply_btn = QPushButton(i18n.t("套用"))
        self.apply_btn.setCursor(Qt.PointingHandCursor)
        # 两种状态同宽，避免套用/取消切换时整行控件跳动；
        # 必须显式清零全局 QPushButton 的 7px 14px 内边距，
        # 否则「取消套用」四个字会被压进 34x10px 的绘制区而变形裁切。
        self.apply_btn.setFixedSize(78, 26)
        self.apply_btn.setToolTip(i18n.t("用这个坐标作为点击位置"))
        self.apply_btn.clicked.connect(self._on_apply_clicked)

        del_btn = QPushButton("×")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setFixedSize(24, 24)
        del_btn.setToolTip(i18n.t("删除这个预设"))
        del_btn.setStyleSheet(
            f"QPushButton{{background:transparent; border:none; color:{theme.TEXT3};"
            "font-size:14px; padding:0;}"
            f"QPushButton:hover{{color:{theme.DANGER};}}"
        )
        del_btn.clicked.connect(lambda: self.delete_clicked.emit(self._preset))

        h.addWidget(self.name, 1)
        h.addWidget(self.coord)
        h.addWidget(self.apply_btn)
        h.addWidget(del_btn)
        self._restyle()

    def _on_apply_clicked(self) -> None:
        # 生效中的那一行，按钮变成「取消」；同一个按钮承担套用 / 取消两个动作
        (self.cancel_clicked if self._active else self.apply_clicked).emit(self._preset)

    def set_active(self, active: bool) -> None:
        """标出正在生效的坐标；按钮同时切成可取消的状态。"""
        if active == self._active:
            return
        self._active = active
        self._restyle()

    def _restyle(self) -> None:
        lay = self.layout()
        if lay is not None:
            # 激活态多了 3px 左边框，把左边距扣掉 3px，文字不跟着右移
            lay.setContentsMargins(7 if self._active else 10, 0, 6, 0)
        if self._active:
            self.setStyleSheet(
                f"QFrame#CoordRow{{background:{theme.ACCENT_SOFT}; border:none;"
                f"border-left:3px solid {theme.ACCENT}; border-radius:7px;}}"
            )
            # 13px 下 font-weight:600 会走合成粗体，字形倾斜；这里只用颜色区分
            self.name.setStyleSheet(f"color:{theme.ACCENT}; font-size:13px;")
            self.coord.setStyleSheet(
                f"color:{theme.ACCENT}; font-size:12px; font-family:{theme.MONO};"
            )
            self.apply_btn.setText(i18n.t("取消套用"))
            self.apply_btn.setCursor(Qt.PointingHandCursor)
            self.apply_btn.setToolTip(i18n.t("取消使用这个坐标，回到跟随鼠标"))
            self.apply_btn.setStyleSheet(
                f"QPushButton{{background:transparent; border:1px solid {theme.ACCENT};"
                f"border-radius:7px; color:{theme.ACCENT}; font-size:12px; padding:0 8px;}}"
                f"QPushButton:hover{{background:{theme.ACCENT_SOFT};}}"
            )
        else:
            self.setStyleSheet(
                "QFrame#CoordRow{background:transparent; border:none; border-radius:7px;}"
            )
            self.name.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")
            self.coord.setStyleSheet(
                f"color:{theme.TEXT3}; font-size:12px; font-family:{theme.MONO};"
            )
            self.apply_btn.setText(i18n.t("套用"))
            self.apply_btn.setCursor(Qt.PointingHandCursor)
            self.apply_btn.setToolTip(i18n.t("用这个坐标作为点击位置"))
            self.apply_btn.setStyleSheet(
                f"QPushButton{{background:{theme.ACCENT_SOFT}; border:none; border-radius:7px;"
                f"color:{theme.ACCENT}; font-size:12px; padding:0 8px;}}"
                f"QPushButton:hover{{background:{theme.ACCENT}; color:{theme.ON_ACCENT};}}"
            )


class PointRow(QFrame):
    """多点位列表的一行：序号圆圈 + 物理坐标 + 前移 / 后移 / 删除。"""

    def __init__(self, index: int, total: int, x: int, y: int, on_move, on_del, parent=None):
        super().__init__(parent)
        self.setFixedHeight(34)
        h = QHBoxLayout(self)
        h.setContentsMargins(4, 0, 2, 0)
        h.setSpacing(6)

        badge = QLabel(str(index + 1))
        badge.setFixedSize(22, 22)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            "QLabel{background:" + theme.ACCENT + "; color:" + theme.ON_ACCENT + "; border-radius:11px; font-size:12px; font-weight:700;}"
        )
        h.addWidget(badge, 0)

        coord = QLabel(f"{x}, {y}")
        coord.setStyleSheet("color:" + theme.TEXT + "; font-size:12px; font-family:" + theme.MONO + "; background:transparent;")
        h.addWidget(coord, 1)

        for label, tip, d, enabled in (
            ("↑", i18n.t("前移"), -1, index > 0),
            ("↓", i18n.t("后移"), 1, index < total - 1),
        ):
            b = QPushButton(label)
            b.setProperty("variant", "ghost")
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedSize(26, 26)
            b.setToolTip(tip)
            b.setEnabled(enabled)
            b.setStyleSheet("QPushButton{padding:0; font-size:13px;}")
            b.clicked.connect(lambda _c=False, ii=index, dd=d: on_move(ii, dd))
            h.addWidget(b, 0)

        del_btn = QPushButton("×")
        del_btn.setProperty("variant", "ghost")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setFixedSize(26, 26)
        del_btn.setToolTip(i18n.t("删除"))
        del_btn.setStyleSheet("QPushButton{padding:0; font-size:13px; color:" + theme.DANGER + ";}")
        del_btn.clicked.connect(lambda _c=False, ii=index: on_del(ii))
        h.addWidget(del_btn, 0)


class SchemeRow(QFrame):
    """点位方案的一行：点数徽章 + 名称 + 概要（SEQ/PAR/轮数）+ 套用 / 删除。"""

    apply_clicked = Signal(object)
    cancel_clicked = Signal(object)
    delete_clicked = Signal(object)

    def __init__(self, scheme, parent=None):
        super().__init__(parent)
        self._scheme = scheme
        self._active = False
        self.setObjectName("SchemeRow")
        self.setFixedHeight(34)

        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 6, 0)
        h.setSpacing(8)

        badge = QLabel(str(len(scheme.points)))
        badge.setFixedSize(22, 22)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(
            "QLabel{background:" + theme.ACCENT_SOFT + "; color:" + theme.ACCENT
            + "; border-radius:11px; font-size:11px; font-weight:700;}"
        )
        h.addWidget(badge, 0)

        self.name = QLabel(scheme.name)
        self.name.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")

        seq = "SEQ" if scheme.multi_mode == "sequence" else "PAR"
        self.meta = QLabel(f"{seq} · ×{int(scheme.multi_cycles)}")
        self.meta.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};"
        )
        self.meta.setFixedWidth(84)
        self.meta.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.meta.setToolTip(i18n.t("套用这套方案（点位、顺序与循环次数一起恢复）"))

        self.apply_btn = QPushButton(i18n.t("套用"))
        self.apply_btn.setCursor(Qt.PointingHandCursor)
        self.apply_btn.setFixedSize(78, 26)
        self.apply_btn.setToolTip(i18n.t("套用这套方案（点位、顺序与循环次数一起恢复）"))
        self.apply_btn.clicked.connect(self._on_apply_clicked)

        del_btn = QPushButton("×")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setFixedSize(24, 24)
        del_btn.setToolTip(i18n.t("删除这个方案"))
        del_btn.setStyleSheet(
            f"QPushButton{{background:transparent; border:none; color:{theme.TEXT3};"
            "font-size:14px; padding:0;}"
            f"QPushButton:hover{{color:{theme.DANGER};}}"
        )
        del_btn.clicked.connect(lambda: self.delete_clicked.emit(self._scheme))

        h.addWidget(self.name, 1)
        h.addWidget(self.meta)
        h.addWidget(self.apply_btn)
        h.addWidget(del_btn)
        self._restyle()

    def _on_apply_clicked(self) -> None:
        # 生效中的那一行，按钮变成「取消套用」；同一个按钮承担套用 / 取消两个动作
        (self.cancel_clicked if self._active else self.apply_clicked).emit(self._scheme)

    def set_active(self, active: bool) -> None:
        if active == self._active:
            return
        self._active = active
        self._restyle()

    def _restyle(self) -> None:
        lay = self.layout()
        if lay is not None:
            lay.setContentsMargins(7 if self._active else 10, 0, 6, 0)
        if self._active:
            self.setStyleSheet(
                f"QFrame#SchemeRow{{background:{theme.ACCENT_SOFT}; border:none;"
                f"border-left:3px solid {theme.ACCENT}; border-radius:7px;}}"
            )
            self.name.setStyleSheet(f"color:{theme.ACCENT}; font-size:13px;")
            self.meta.setStyleSheet(
                f"color:{theme.ACCENT}; font-size:11px; font-family:{theme.MONO};"
            )
            self.apply_btn.setText(i18n.t("取消套用"))
            self.apply_btn.setToolTip(i18n.t("取消套用这个方案，点位保持不变"))
            self.apply_btn.setStyleSheet(
                f"QPushButton{{background:transparent; border:1px solid {theme.ACCENT};"
                f"border-radius:7px; color:{theme.ACCENT}; font-size:12px; padding:0 8px;}}"
                f"QPushButton:hover{{background:{theme.ACCENT_SOFT};}}"
            )
        else:
            self.setStyleSheet(
                "QFrame#SchemeRow{background:transparent; border:none; border-radius:7px;}"
            )
            self.name.setStyleSheet(f"color:{theme.TEXT}; font-size:13px;")
            self.meta.setStyleSheet(
                f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};"
            )
            self.apply_btn.setText(i18n.t("套用"))
            self.apply_btn.setToolTip(i18n.t("套用这套方案（点位、顺序与循环次数一起恢复）"))
            self.apply_btn.setStyleSheet(
                f"QPushButton{{background:{theme.ACCENT_SOFT}; border:none; border-radius:7px;"
                f"color:{theme.ACCENT}; font-size:12px; padding:0 8px;}}"
                f"QPushButton:hover{{background:{theme.ACCENT}; color:{theme.ON_ACCENT};}}"
            )


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
class ClickerPage(ResponsivePage):
    engine_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)

        # 上次用的参数要留着：统一触发的备份、Alt+回车 恢复都以它为准
        saved = config.get("clicker", {})
        self._cfg = saved if isinstance(saved, dict) else {}

        self._trigger = KeyBind.from_dict(self._cfg.get("trigger"), DEFAULT_TRIGGER)
        self._output = KeyBind.from_dict(self._cfg.get("output"), DEFAULT_OUTPUT)
        mode = self._cfg.get("mode")
        self._hold_mode = "hold" if mode in ("hold", "restart", "resume") else "toggle"

        self.engine = ClickerEngine()
        self.watcher = TriggerWatcher(self._trigger)
        self.store = PresetStore()
        self._active_preset = self.store.get(str(self._cfg.get("preset") or ""))
        self.schemes = SchemeStore()
        self._active_scheme = self.schemes.get(str(self._cfg.get("scheme") or ""))
        self._points = self._load_points(self._cfg.get("points"))
        self._multi_mode = "parallel" if self._cfg.get("multi_mode") == "parallel" else "sequence"
        self._point_cursor = max(0, int(self._cfg.get("point_cursor", 0) or 0))
        self._marks_overlay = None
        self._last_hit_seq = 0
        self._mark_timer = QTimer(self)
        self._mark_timer.setInterval(40)
        self._mark_timer.timeout.connect(self._poll_hit_marks)

        self._last_click = 0
        self._last_elapsed = 0.0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)
        self._root = root
        root.addWidget(self._build_hero())

        cols = QBoxLayout(QBoxLayout.LeftToRight)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(16)
        cols.addWidget(self._build_engine(), 104)
        cols.addWidget(self._build_side(), 100)
        root.addLayout(cols, 1)
        self._cols = cols

        self.engine.started.connect(self._on_engine_started)
        self.engine.stopped.connect(self._on_engine_stopped)
        self.engine.tick.connect(self._on_tick)
        self.engine.failed.connect(self._on_failed)

        self.watcher.trigger_pressed.connect(self._on_trigger_pressed)
        self.watcher.trigger_released.connect(self._on_trigger_released)
        self.watcher.estop.connect(self.emergency_stop)
        self.watcher.start()

        self._refresh_presets()
        self._refresh_summary()
        self._wire_autosave()
        self._refresh_point_rows()
        self._refresh_schemes()
        self._note_timer = QTimer(self)
        self._note_timer.setSingleShot(True)
        self._note_timer.setInterval(5000)
        self._note_timer.timeout.connect(self._refresh_summary)
        power.changed_signal().connect(self._on_power_changed)
        power.branch_signal().connect(self._on_branch_changed)
        self.watcher.set_trigger_enabled(power.branch_on("clicker"))
        self._sync_branch_ui()

    def _on_power_changed(self, on: bool) -> None:
        """总开关切换：总闸断开立即停连点，并同步支路条与门控提示。"""
        if not on and self.engine.is_running():
            self.stop()
        self._sync_branch_ui()
        self._refresh_summary()

    def _on_branch_bar_toggled(self, on: bool) -> None:
        power.set_branch_on("clicker", on)

    def _on_branch_changed(self, part: str, on: bool) -> None:
        if part != "clicker":
            return
        if not on and self.engine.is_running():
            # 只停连点这一支路，不牵连宏/脚本支路
            self.stop()
        if hasattr(self, "_note_timer"):
            self._note_timer.stop()
        self._sync_branch_ui()
        self._refresh_summary()

    def _sync_branch_ui(self) -> None:
        ok = power.branch_on("clicker")
        if hasattr(self, "branch_bar"):
            self.branch_bar.set_on(ok, emit=False)
            self.branch_bar.set_master_on(power.on())
        running = self.engine.is_running()
        # 触发键随支路开关通断；监听本体保持开启，Esc 急停永远有效
        if not running:
            # 空闲时只要支路开着就允许触发（触发键==输出键只在运行期间临时屏蔽）
            self.watcher.set_trigger_enabled(ok)
        if not running:
            off_labels = (i18n.t("总开关已关"), i18n.t("支路已关闭"),
                          "总开关已关", "支路已关闭")
            if not power.on():
                self._set_state("总开关已关", False)
            elif not ok:
                self._set_state("支路已关闭", False)
            elif self.state_label.text() in off_labels:
                self._set_state("已就绪", False)
        if hasattr(self, "btn_start"):
            self.btn_start.setEnabled(running or ok)

    # ------------------------------------------------------------------
    # 配置存取
    # ------------------------------------------------------------------
    @staticmethod
    def _load_points(raw) -> list[tuple[int, int]]:
        out = []
        if not isinstance(raw, list):
            return out
        for item in raw:
            try:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    out.append((int(item[0]), int(item[1])))
                elif isinstance(item, dict) and "x" in item and "y" in item:
                    out.append((int(item["x"]), int(item["y"])))
            except Exception:
                continue
        return out

    def _save_config(self) -> None:
        """每次改动就落盘；字段名保持短，备份文件里也好读。"""
        pos_idx = self.pos_seg.index() if hasattr(self, "pos_seg") else 0
        pos_mode = "multi" if pos_idx == 2 else ("fixed" if pos_idx == 1 else "follow")
        config.put("clicker", {
            "trigger": self._trigger.as_dict(),
            "output": self._output.as_dict(),
            "mode": self._hold_mode,
            "interval_ms": self.interval.ms() if hasattr(self, "interval") else 50,
            "hold_ms": self.hold.value() if hasattr(self, "hold") else 0,
            "repeat": self.repeat.value() if hasattr(self, "repeat") else 0,
            "delay_ms": self.delay.value() if hasattr(self, "delay") else 0,
            "jitter": self.jitter.value() if hasattr(self, "jitter") else 0,
            "rhythm": RHYTHMS[max(0, self.rhythm_seg.index())][0] if hasattr(self, "rhythm_seg") else "steady",
            "pos_mode": pos_mode,
            "preset": self._active_preset.pid if self._active_preset else "",
            "scheme": self._active_scheme.sid if self._active_scheme else "",
            "points": [[int(x), int(y)] for x, y in self._points],
            "multi_mode": self._multi_mode,
            "multi_cycles": int(self.multi_cycles.value()) if hasattr(self, "multi_cycles") else 0,
            "multi_resume": bool(self.multi_resume_chk.isChecked()) if hasattr(self, "multi_resume_chk") else False,
            "show_point_marks": bool(self.show_marks_chk.isChecked()) if hasattr(self, "show_marks_chk") else True,
            "point_cursor": int(self._point_cursor),
        })

    def _wire_autosave(self) -> None:
        """参数区的每个控件都接到保存上，省得每个 handler 里写一遍。"""
        self.interval.valueChanged.connect(lambda _v: self._save_config())
        self.rhythm_seg.changed.connect(lambda _i: self._save_config())
        self.jitter.changed.connect(lambda _v: self._save_config())
        boxes = [self.repeat, self.delay, self.hold]
        if hasattr(self, "multi_cycles"):
            boxes.append(self.multi_cycles)
        for box in boxes:
            box.valueChanged.connect(lambda _v: self._save_config())

    # ------------------------------------------------------------------
    # 左栏：节奏参数
    # ------------------------------------------------------------------
    def _build_hero(self) -> QWidget:
        """顶部主控条：状态灯 + 摘要 + 唯一主控键（开始 / 停止同位切换）。"""
        card = Card("点击引擎", "未运行")
        self.card_left = card
        body = card.body()
        body.setSpacing(0)

        hero = QWidget()
        hh = QHBoxLayout(hero)
        hh.setContentsMargins(0, 2, 0, 0)
        hh.setSpacing(20)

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
        self.hint_label.setStyleSheet(f"font-size:13px; color:{theme.TEXT2};")
        # 摘要文字会随选项变长，不能让它把卡片最小宽度撑大
        self.hint_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.hint_label.setWordWrap(True)
        self.hint_label.setMinimumWidth(0)

        stats = QHBoxLayout()
        stats.setContentsMargins(0, 8, 0, 0)
        stats.setSpacing(24)
        self.st_clicks = Stat("0", "已点击")
        self.st_rate = Stat("—", "实际频率")
        self.st_time = Stat("0.0s", "运行时长", theme.TEXT2)
        for s in (self.st_clicks, self.st_rate, self.st_time):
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
            "clicker", "连点支路",
            "连点支路：关闭后即使总开关开着，连点热键与开始也不会触发")
        self.branch_bar.toggled.connect(self._on_branch_bar_toggled)
        acts.addWidget(self.branch_bar)

        self.btn_start = QPushButton("开始连点")
        self.btn_start.setProperty("variant", "primary")
        self.btn_start.setCursor(Qt.PointingHandCursor)
        self.btn_start.setFixedHeight(40)
        self.btn_start.setMinimumWidth(186)   # 英文 Start Clicking 与支路条对齐不截字
        self.btn_start.clicked.connect(self.toggle)
        self.btn_note = QLabel("")
        self.btn_note.setAlignment(Qt.AlignCenter)
        self.btn_note.setStyleSheet(
            f"color:{theme.TEXT3}; font-family:{theme.MONO}; font-size:11px;"
            "background:transparent; border:none;"
        )
        self.btn_note.setText(f"{i18n.t('触发')} {self._trigger.label}")

        acts.addWidget(self.btn_start)
        acts.addWidget(self.btn_note)
        acts.addStretch(1)

        hh.addLayout(info, 1)
        hh.addLayout(acts)
        body.addWidget(hero)
        self._set_state("已就绪", False)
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
            cols.setStretch(0, 104)
            cols.setStretch(1, 100)

    def _build_engine(self) -> QWidget:
        """节奏参数卡：间隔、节奏曲线、次数、延迟。"""
        card = Card("节奏参数")
        self.card_params = card
        body = card.body()
        body.setSpacing(0)

        self.interval = IntervalField(_num(self._cfg, "interval_ms", 50, 1, 600000))
        body.addWidget(ruled(form_row("点击间隔", self.interval)))

        self._quick_value = str(self.interval.ms())
        self.quick = ChipRow(["10", "50", "100", "200"], self._quick_value)
        self.quick.changed.connect(self._on_quick_interval)
        self.interval.valueChanged.connect(self._sync_quick)
        body.addWidget(ruled(form_row("快捷间隔", self.quick)))

        pos_saved = self._cfg.get("pos_mode")
        pos_idx = 2 if pos_saved == "multi" else (1 if pos_saved == "fixed" else 0)
        self.pos_seg = Segmented(["跟随鼠标", "固定坐标", "多点位"], pos_idx)
        self.pos_seg._group.button(0).setToolTip(i18n.t("点击位置跟随当前鼠标指针"))
        self.pos_seg._group.button(1).setToolTip(i18n.t("固定在下方套用的坐标上点击，需先选一个预设"))
        self.pos_seg._group.button(2).setToolTip(i18n.t("按顺序轮流点击多个点位，或每个节拍同时点全部点位"))
        self.pos_seg.changed.connect(self._on_pos_mode)
        body.addWidget(ruled(form_row("点击位置", self.pos_seg)))

        rhythm_keys = [k for k, _label in RHYTHMS]
        rhythm = self._cfg.get("rhythm")
        self.rhythm_seg = Segmented(
            [label for _k, label in RHYTHMS],
            rhythm_keys.index(rhythm) if rhythm in rhythm_keys else 0,
        )
        self.rhythm_seg.changed.connect(lambda _i: self._refresh_summary())
        body.addWidget(ruled(form_row("节奏曲线", self.rhythm_seg)))

        self.jitter = SliderRow(0, 30, _num(self._cfg, "jitter", 15, 0, 30), suffix="%")
        self.jitter.changed.connect(lambda _v: self._refresh_summary())
        body.addWidget(ruled(form_row("抖动幅度", self.jitter)))

        self.repeat = NumberBox(_num(self._cfg, "repeat", 0, 0, 999999), "次",
                                minimum=0, maximum=999999, step=1)
        self._repeat_row = form_row("点击次数", self.repeat, hint="0次即为无限循环")
        self._repeat_hint = self._repeat_row.findChild(QLabel, "FieldHint")
        body.addWidget(ruled(self._repeat_row))

        self.delay = NumberBox(_num(self._cfg, "delay_ms", 300, 0, 60000), "ms",
                               minimum=0, maximum=60000, step=100)
        body.addWidget(form_row("启动延迟", self.delay, hint="留出挪开手的时间"))

        wrap = QWidget()
        wv = QVBoxLayout(wrap)
        wv.setContentsMargins(0, 0, 0, 0)
        wv.setSpacing(14)
        wv.addWidget(card)
        self.card_points = self._build_points_card()
        self.card_points.setVisible(self.pos_seg.index() == 2)
        wv.addWidget(self.card_points)
        wv.addStretch(1)
        self._sync_repeat_row()
        return wrap

    def _build_points_card(self) -> Card:
        card = Card("多点位坐标", "按先后顺序或同时点")
        self.points_card = card
        body = card.body()
        body.setSpacing(0)

        self.multi_seg = Segmented(["先后顺序", "同时点"],
                                   1 if self._multi_mode == "parallel" else 0)
        self.multi_seg.changed.connect(self._on_multi_mode)
        body.addWidget(ruled(form_row("点位方式", self.multi_seg)))

        self.multi_cycles = NumberBox(_num(self._cfg, "multi_cycles", 0, 0, 999999), "轮",
                                      minimum=0, maximum=999999, step=1)
        self.multi_cycles.setToolTip(i18n.t("多点位专用循环次数：0 为无限循环；先后顺序下 1 轮 = 所有点按顺序各点一次"))
        body.addWidget(ruled(form_row(
            "循环次数", self.multi_cycles, hint="0 = 无限循环；1 = 所有点完整走一遍")))

        body.addWidget(form_row_wide(
            "点位方案", self._build_scheme_bar(),
            hint="保存整套点位与循环设置，随时一键套用"))

        inner = QWidget()
        iv = QVBoxLayout(inner)
        iv.setContentsMargins(14, 10, 14, 12)
        iv.setSpacing(8)

        self.points_scroll = QScrollArea()
        self.points_scroll.setWidgetResizable(True)
        self.points_scroll.setFrameShape(QFrame.NoFrame)
        self.points_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.points_scroll.setMinimumHeight(112)
        self.points_scroll.setMaximumHeight(180)
        self.points_scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        holder = QWidget()
        holder.setAttribute(Qt.WA_StyledBackground, False)
        self.points_list = QVBoxLayout(holder)
        self.points_list.setContentsMargins(0, 0, 0, 0)
        self.points_list.setSpacing(2)
        self.points_list.addStretch(1)
        self.points_scroll.setWidget(holder)
        iv.addWidget(self.points_scroll)

        br = QHBoxLayout()
        br.setSpacing(8)
        self.btn_multi_pick = QPushButton("＋ 屏幕取点")
        self.btn_multi_pick.setProperty("variant", "ghost")
        self.btn_multi_pick.setCursor(Qt.PointingHandCursor)
        self.btn_multi_pick.setFixedHeight(32)
        self.btn_multi_pick.setToolTip(i18n.t("在屏幕上连续点选多个位置，圆圈带序号，确认后保存"))
        self.btn_multi_pick.clicked.connect(self.pick_multi_points)
        br.addWidget(self.btn_multi_pick, 1)
        self.btn_multi_clear = QPushButton("清空")
        self.btn_multi_clear.setProperty("variant", "ghost")
        self.btn_multi_clear.setCursor(Qt.PointingHandCursor)
        self.btn_multi_clear.setFixedSize(64, 32)
        self.btn_multi_clear.clicked.connect(self._clear_multi_points)
        br.addWidget(self.btn_multi_clear)
        iv.addLayout(br)

        self.show_marks_chk = QCheckBox("屏幕上显示点位圆圈与序号")
        self.show_marks_chk.setChecked(self._cfg.get("show_point_marks", True) is not False)
        self.show_marks_chk.toggled.connect(self._on_marks_toggled)
        iv.addWidget(self.show_marks_chk)

        self.multi_resume_chk = QCheckBox("顺序模式接着上次位置点")
        self.multi_resume_chk.setChecked(bool(self._cfg.get("multi_resume", False)))
        self.multi_resume_chk.toggled.connect(lambda _on: self._save_config())
        iv.addWidget(self.multi_resume_chk)

        self.points_hint = QLabel("")
        self.points_hint.setWordWrap(True)
        self.points_hint.setStyleSheet("color:" + theme.TEXT3 + "; font-size:11px; background:transparent;")
        iv.addWidget(self.points_hint)
        body.addWidget(inner)
        return card

    def _build_scheme_bar(self) -> QWidget:
        """点位方案区：已保存方案列表 + 「存为方案 / 更新方案」按钮。"""
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 2, 0, 0)
        v.setSpacing(8)

        self.scheme_scroll = QScrollArea()
        self.scheme_scroll.setWidgetResizable(True)
        self.scheme_scroll.setFrameShape(QFrame.NoFrame)
        self.scheme_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scheme_scroll.setMinimumHeight(76)
        self.scheme_scroll.setMaximumHeight(118)
        self.scheme_scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        holder = QWidget()
        holder.setAttribute(Qt.WA_StyledBackground, False)
        self.scheme_list = QVBoxLayout(holder)
        self.scheme_list.setContentsMargins(0, 0, 0, 0)
        self.scheme_list.setSpacing(2)
        self.scheme_list.addStretch(1)
        self.scheme_scroll.setWidget(holder)
        v.addWidget(self.scheme_scroll)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.btn_scheme_save = QPushButton("＋ 存为方案")
        self.btn_scheme_save.setProperty("variant", "ghost")
        self.btn_scheme_save.setCursor(Qt.PointingHandCursor)
        self.btn_scheme_save.setFixedHeight(30)
        self.btn_scheme_save.setToolTip(i18n.t("保存当前点位与循环设置为一个新的方案"))
        self.btn_scheme_save.clicked.connect(self._save_scheme_as)
        btns.addWidget(self.btn_scheme_save, 1)
        self.btn_scheme_update = QPushButton("更新方案")
        self.btn_scheme_update.setProperty("variant", "ghost")
        self.btn_scheme_update.setCursor(Qt.PointingHandCursor)
        self.btn_scheme_update.setFixedHeight(30)
        self.btn_scheme_update.setToolTip(i18n.t("把当前点位与循环设置写回套用的方案"))
        self.btn_scheme_update.clicked.connect(self._update_scheme)
        btns.addWidget(self.btn_scheme_update, 1)
        v.addLayout(btns)
        return w

    # -- 点位方案 -----------------------------------------------------------
    def _next_scheme_name(self) -> str:
        return f"{i18n.t('方案')} {len(self.schemes.items) + 1}"

    def _scheme_summary(self) -> str:
        cyc = int(self.multi_cycles.value()) if hasattr(self, "multi_cycles") else 0
        mode = i18n.t("先后顺序") if self._multi_mode == "sequence" else i18n.t("同时点")
        return (f"{len(self._points)} {i18n.t('个点位')} · {mode}"
                f" · {i18n.t('循环')} {cyc} {i18n.t('轮')}")

    def _refresh_schemes(self) -> None:
        if not hasattr(self, "scheme_list"):
            return
        while self.scheme_list.count() > 1:
            item = self.scheme_list.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        active_sid = self._active_scheme.sid if self._active_scheme else None
        for i, scheme in enumerate(self.schemes.items):
            row = SchemeRow(scheme)
            row.set_active(scheme.sid == active_sid)
            row.apply_clicked.connect(self._on_scheme_row_clicked)
            row.cancel_clicked.connect(self._on_scheme_row_clicked)
            row.delete_clicked.connect(self._delete_scheme)
            self.scheme_list.insertWidget(self.scheme_list.count() - 1, row)
            motion.pop_in(row, dy=8, delay=i * 45)
        if not self.schemes.items:
            empty = QLabel(i18n.t("还没有方案：调好点位后点「＋ 存为方案」保存一套，随时套用"))
            empty.setWordWrap(True)
            empty.setStyleSheet("color:" + theme.TEXT3 + "; font-size:12px; padding:4px 2px; background:transparent;")
            self.scheme_list.insertWidget(0, empty)
        if hasattr(self, "btn_scheme_update"):
            self.btn_scheme_update.setEnabled(self._active_scheme is not None)

    def _find_scheme_row(self, sid: str):
        if not hasattr(self, "scheme_list"):
            return None
        for i in range(self.scheme_list.count()):
            it = self.scheme_list.itemAt(i)
            w = it.widget() if it is not None else None
            if isinstance(w, SchemeRow) and getattr(w, "_scheme", None) is not None \
                    and w._scheme.sid == sid:
                return w
        return None

    def _on_scheme_row_clicked(self, scheme) -> None:
        if self._active_scheme is not None and scheme.sid == self._active_scheme.sid:
            # 再点一次取消套用：高亮清掉，点位保持不变
            self._active_scheme = None
            self._refresh_schemes()
            self._save_config()
            return
        self._apply_scheme(scheme)

    def _apply_scheme(self, scheme) -> None:
        self._points = [(int(x), int(y)) for x, y in scheme.points]
        self._multi_mode = scheme.multi_mode
        self.multi_seg.setIndex(0 if scheme.multi_mode == "sequence" else 1)
        self.multi_cycles.setValue(int(scheme.multi_cycles))
        self.multi_resume_chk.setChecked(bool(scheme.multi_resume))
        self._point_cursor = 0
        self._active_scheme = scheme
        self.pos_seg.setIndex(2)
        self._on_pos_mode(2)
        self._refresh_schemes()
        row = self._find_scheme_row(scheme.sid)
        if row is not None:
            motion.glow(row, theme.ACCENT)
        self._note(i18n.t("已套用方案") + " " + scheme.name)

    def _save_scheme_as(self) -> None:
        if not self._points:
            self._note("还没有点位，先「＋ 屏幕取点」添加再保存方案", error=True)
            return
        dlg = NameSchemeDialog(self.window(), self._next_scheme_name(), self._scheme_summary())
        if dlg.exec() != QDialog.Accepted:
            return
        scheme = self.schemes.add(
            dlg.name, self._points, self._multi_mode,
            int(self.multi_cycles.value()) if hasattr(self, "multi_cycles") else 0,
            bool(self.multi_resume_chk.isChecked()) if hasattr(self, "multi_resume_chk") else False,
        )
        self._active_scheme = scheme
        self._refresh_schemes()
        self._save_config()
        row = self._find_scheme_row(scheme.sid)
        if row is not None:
            motion.glow(row, theme.ACCENT)
        self._note(i18n.t("已保存方案") + " " + scheme.name)

    def _update_scheme(self) -> None:
        if self._active_scheme is None:
            self._note("先套用一个方案，再点「更新方案」把当前点位写回去", error=True)
            return
        if not self._points:
            self._note("当前没有点位，无法更新方案", error=True)
            return
        self.schemes.update(
            self._active_scheme.sid, self._points, self._multi_mode,
            int(self.multi_cycles.value()) if hasattr(self, "multi_cycles") else 0,
            bool(self.multi_resume_chk.isChecked()) if hasattr(self, "multi_resume_chk") else False,
        )
        self._refresh_schemes()
        row = self._find_scheme_row(self._active_scheme.sid)
        if row is not None:
            motion.glow(row, theme.ACCENT)
        self._note(i18n.t("已更新方案") + " " + self._active_scheme.name)

    def _delete_scheme(self, scheme) -> None:
        row = self._find_scheme_row(scheme.sid)
        if row is not None:
            motion.fade_out(row, on_done=lambda: self._finish_delete_scheme(scheme))
            return
        self._finish_delete_scheme(scheme)

    def _finish_delete_scheme(self, scheme) -> None:
        self.schemes.remove(scheme.sid)
        if self._active_scheme is not None and self._active_scheme.sid == scheme.sid:
            self._active_scheme = None
        self._refresh_schemes()
        self._save_config()

    def _on_marks_toggled(self, _on: bool) -> None:
        self._save_config()
        self._refresh_marks_overlay()

    def _on_multi_mode(self, idx: int) -> None:
        self._multi_mode = "sequence" if idx == 0 else "parallel"
        self._save_config()
        self._refresh_point_rows()
        self._refresh_summary()

    def _refresh_point_rows(self, stagger: bool = True) -> None:
        if not hasattr(self, "points_list"):
            return
        while self.points_list.count() > 1:
            item = self.points_list.takeAt(0)
            w = item.widget() if item is not None else None
            if w is not None:
                # 立即隐藏并从父容器摘除，避免 deleteLater 延迟到下一轮事件循环时旧行叠画在新行上
                w.hide()
                w.setParent(None)
                w.deleteLater()
        total = len(self._points)
        for i, (x, y) in enumerate(self._points):
            row = PointRow(i, total, x, y, self._move_point, self._delete_point)
            self.points_list.insertWidget(self.points_list.count() - 1, row)
            if stagger:
                # 每行错落 40ms 依次入场：淡入 + 轻微上移落位
                motion.pop_in(row, dy=8, delay=i * 40)
        if not self._points:
            empty = QLabel(i18n.t("还没有点位，点下方「＋ 屏幕取点」在屏幕上点选"))
            empty.setWordWrap(True)
            empty.setStyleSheet("color:" + theme.TEXT3 + "; font-size:12px; padding:6px 2px; background:transparent;")
            self.points_list.insertWidget(0, empty)
        self.points_card.set_sub(str(total) + " " + i18n.t("个点位") + " · " + (i18n.t("先后顺序") if self._multi_mode == "sequence" else i18n.t("同时点")))
        self.points_hint.setText(i18n.t(
            "先后顺序：每拍点 1 个位置，按 1→2→… 循环；循环次数 1 = 所有点各点一次，0 = 无限（可用 ↑↓ 调序）"
            if self._multi_mode == "sequence" else
            "同时点：每拍一次点完全部点位；循环次数 1 = 点一轮，0 = 无限"
        ))
        self._sync_repeat_row()
        self._refresh_marks_overlay()

    def _sync_repeat_row(self) -> None:
        """多点位模式下改用专属「循环次数」（轮数），停用按单点累计的「点击次数」避免混淆。"""
        if not hasattr(self, "repeat") or not hasattr(self, "pos_seg"):
            return
        is_multi = self.pos_seg.index() == 2
        if hasattr(self, "_repeat_row"):
            self._repeat_row.setEnabled(not is_multi)
        self.repeat.setToolTip(
            i18n.t("多点位模式请用下方「循环次数」（0 = 无限）") if is_multi else ""
        )
        if getattr(self, "_repeat_hint", None) is not None:
            zh = "多点位请用「循环次数」（0 = 无限）" if is_multi else "0次即为无限循环"
            self._repeat_hint.setText(i18n.t(zh))

    def _move_point(self, idx: int, delta: int) -> None:
        j = int(idx) + int(delta)
        if 0 <= idx < len(self._points) and 0 <= j < len(self._points):
            self._points[idx], self._points[j] = self._points[j], self._points[idx]
            self._point_cursor = 0
            self._save_config()
            self._refresh_point_rows(stagger=False)

    def _point_row_at(self, idx: int):
        """按列表顺序取第 idx 个点位行（与 _points 顺序一致）。"""
        if not hasattr(self, "points_list"):
            return None
        rows = []
        for i in range(self.points_list.count()):
            it = self.points_list.itemAt(i)
            w = it.widget() if it is not None else None
            if isinstance(w, PointRow):
                rows.append(w)
        return rows[idx] if 0 <= idx < len(rows) else None

    def _delete_point(self, idx: int) -> None:
        if getattr(self, "_deleting_point", False):
            return  # 删除动画进行中：等这一行播完再接受下一次删除，避免索引错位
        if not (0 <= idx < len(self._points)):
            return
        self._pending_delete_idx = idx
        row = self._point_row_at(idx)
        if row is not None:
            self._deleting_point = True
            motion.fade_out(row, on_done=self._finish_delete_point)
            return
        self._finish_delete_point()

    def _finish_delete_point(self) -> None:
        self._deleting_point = False
        # 动画期间可能已经改过 _points（例如清空按钮），这里只在还有数据时弹出最后标记的下标
        idx = getattr(self, "_pending_delete_idx", None)
        if idx is not None:
            self._pending_delete_idx = None
            if 0 <= idx < len(self._points):
                self._points.pop(idx)
        self._point_cursor = 0
        self._save_config()
        self._refresh_point_rows(stagger=False)
        self._refresh_summary()

    def _clear_multi_points(self) -> None:
        self._points = []
        self._point_cursor = 0
        # 清空属于整体替换：取消套用高亮，避免误导「更新方案」把空点位写回去
        self._active_scheme = None
        self._refresh_schemes()
        self._save_config()
        self._refresh_point_rows()
        self._refresh_summary()

    def pick_multi_points(self) -> None:
        """隐藏主窗口 → 全屏多点位取点（圆圈序号/顺序/拖动）→ 确认后写入多点位。"""
        if self.engine.is_running():
            self._note("请先停止连点再编辑多点位", error=True)
            return
        window = self.window()
        was_visible = window.isVisible()
        if was_visible:
            window.hide()
        picker = MultiPointPicker(self._points, self._multi_mode)
        ok = picker.exec() == QDialog.Accepted
        if was_visible:
            window.show()
            window.raise_()
            window.activateWindow()
        if ok:
            self._points = [(int(x), int(y)) for x, y in picker.points]
            self._multi_mode = picker.multi_mode
            self._active_scheme = None
            self.multi_seg.setIndex(0 if self._multi_mode == "sequence" else 1)
            self._point_cursor = 0
            self.pos_seg.setIndex(2)
            self._on_pos_mode(2)
            self._refresh_point_rows()
            self._refresh_schemes()
            self._save_config()

    # -- 常驻屏幕点位圆圈标记层 ---------------------------------------------
    def _refresh_marks_overlay(self) -> None:
        if self.pos_seg.index() != 2 or not self._points or (
                hasattr(self, "show_marks_chk") and not self.show_marks_chk.isChecked()):
            if self._marks_overlay is not None:
                self._marks_overlay.hide()
            if hasattr(self, "_mark_timer") and self._mark_timer.isActive():
                self._mark_timer.stop()
            return
        if self._marks_overlay is None:
            self._marks_overlay = PointMarksOverlay()
        self._marks_overlay.set_points(self._points, self._multi_mode)
        self._marks_overlay.show()
        if not self._mark_timer.isActive():
            self._mark_timer.start()

    def _poll_hit_marks(self) -> None:
        if self._marks_overlay is None or not self._marks_overlay.isVisible():
            return
        seq = getattr(self.engine, "hit_seq", 0)
        if seq != self._last_hit_seq:
            self._last_hit_seq = seq
            for x, y in list(getattr(self.engine, "last_hits", []) or [])[-4:]:
                self._marks_overlay.pulse(x, y)

    def _build_tips(self) -> QWidget:
        panel = Block("使用提示")
        panel.setMaximumHeight(96)
        v = panel.body()
        v.setSpacing(6)
        # 只留两条最容易被忽略的：侧键也能绑、Esc 随时能停
        for text in (
            "点「绑定」后按任意键或鼠标侧键，侧键同样能绑",
            f"{estop.hotkey().label} 是全局急停，任何时候都能立刻停下",
        ):
            t = QLabel(f'<span style="color:{theme.ACCENT};">·</span>&nbsp;&nbsp;{text}')
            t.setTextFormat(Qt.RichText)
            t.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
            t.setWordWrap(True)
            v.addWidget(t)
        v.addStretch(1)
        return panel

    def _on_quick_interval(self, text: str) -> None:
        if self.interval.num.valueFloat() != float(text):
            self.interval.num.setValue(float(text))

    def _sync_quick(self, ms: float) -> None:
        for b in self.quick._group.buttons():
            b.setChecked(abs(float(b.text()) - float(ms)) < 0.0001)

    # ------------------------------------------------------------------
    # 右栏：触发 / 输出 / 预设
    # ------------------------------------------------------------------
    def _build_side(self) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)

        trig = Card("触发与输出", "键盘与鼠标按键都能绑")
        tb = trig.body()
        tb.setSpacing(0)

        self.trigger_field = BindField(self._trigger, "绑定触发键", "按下这个键开始连点")
        self.trigger_field.bind_changed.connect(self._on_trigger_bind)
        self.trigger_field.capture_started.connect(lambda: self.watcher.set_enabled(False))
        self.trigger_field.capture_finished.connect(self._resume_watcher)
        tb.addWidget(ruled(form_row("触发键位", self.trigger_field)))

        self.mode_seg = Segmented(["按一下切换", "按住才连点"],
                                  0 if self._hold_mode == "toggle" else 1)
        self.mode_seg.changed.connect(self._on_mode)
        tb.addWidget(ruled(form_row("触发方式", self.mode_seg)))

        self.output_field = BindField(self._output, "绑定输出键", "按下要被连点的那个键")
        self.output_field.bind_changed.connect(self._on_output_bind)
        self.output_field.capture_started.connect(lambda: self.watcher.set_enabled(False))
        self.output_field.capture_finished.connect(self._resume_watcher)
        tb.addWidget(ruled(form_row("输出键位", self.output_field)))

        self.hold = NumberBox(_num(self._cfg, "hold_ms", 0, 0, 2000), "ms",
                              minimum=0, maximum=2000, step=10)
        tb.addWidget(form_row("按住时长", self.hold, hint="0 = 瞬按"))

        presets = Card("坐标预设", "固定坐标模式使用")
        self.presets_card = presets
        pb = presets.body()
        pb.setSpacing(8)

        self.preset_scroll = QScrollArea()
        self.preset_scroll.setWidgetResizable(True)
        self.preset_scroll.setFrameShape(QFrame.NoFrame)
        self.preset_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # 空态（图标+标题+描述）需要约 96px 视口，否则内容溢出叠画到取点按钮上
        self.preset_scroll.setMinimumHeight(96)
        self.preset_scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")

        holder = QWidget()
        holder.setAttribute(Qt.WA_StyledBackground, False)
        self.preset_list = QVBoxLayout(holder)
        self.preset_list.setContentsMargins(0, 0, 0, 0)
        self.preset_list.setSpacing(2)
        self.preset_list.addStretch(1)
        self.preset_scroll.setWidget(holder)
        pb.addWidget(self.preset_scroll, 1)

        self.btn_pick = QPushButton("＋ 屏幕取点")
        self.btn_pick.setProperty("variant", "ghost")
        self.btn_pick.setCursor(Qt.PointingHandCursor)
        self.btn_pick.setFixedHeight(36)
        self.btn_pick.setToolTip(i18n.t("在屏幕上点一个位置，保存为新的坐标预设"))
        self.btn_pick.clicked.connect(self.pick_point)
        pb.addWidget(self.btn_pick)

        v.addWidget(trig)
        v.addWidget(self._build_tips())
        v.addWidget(presets, 1)
        return box

    # ------------------------------------------------------------------
    # 预设
    # ------------------------------------------------------------------
    def _set_presets_sub(self, text: str, tone: str = "normal") -> None:
        """卡片副标题按状态着色：普通说明 / 生效中 / 待处理警示。"""
        colors = {"normal": theme.TEXT3, "active": theme.ACCENT, "warn": theme.WARN}
        self.presets_card.set_sub(text)
        if self.presets_card.sub_label is not None:
            self.presets_card.sub_label.setStyleSheet(
                f"color:{colors[tone]}; font-size:12px;"
            )

    def _refresh_presets(self) -> None:
        while self.preset_list.count() > 1:
            item = self.preset_list.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

        fixed = self.pos_seg.index() == 1
        active_pid = (self._active_preset.pid
                      if fixed and self._active_preset is not None else None)
        for preset in self.store.items:
            row = CoordRow(preset)
            row.set_active(preset.pid == active_pid)
            row.apply_clicked.connect(self._apply_preset)
            row.cancel_clicked.connect(self._cancel_preset)
            row.delete_clicked.connect(self._delete_preset)
            self.preset_list.insertWidget(self.preset_list.count() - 1, row)

        if not self.store.items:
            box = QWidget()
            ev = QVBoxLayout(box)
            ev.setContentsMargins(0, 0, 0, 0)
            ev.setSpacing(8)
            ev.addStretch(1)
            ico = QLabel()
            ico.setAlignment(Qt.AlignHCenter)
            ico.setPixmap(icons.make_pixmap("pin", theme.TEXT3, 26))
            ico.setStyleSheet("background:transparent;")
            title = QLabel("还没有预设")
            title.setAlignment(Qt.AlignHCenter)
            title.setStyleSheet(f"color:{theme.TEXT2}; font-size:13px; font-weight:600;")
            desc = QLabel("点下面的「屏幕取点」，去屏幕上点一个位置")
            desc.setAlignment(Qt.AlignHCenter)
            desc.setWordWrap(True)
            desc.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
            ev.addWidget(ico)
            ev.addWidget(title)
            ev.addWidget(desc)
            ev.addStretch(1)
            self.preset_list.insertWidget(0, box, 1)

        if self.pos_seg.index() == 2:
            self._set_presets_sub("当前为多点位模式（左侧多点位坐标生效）", "active")
        elif fixed and self._active_preset is not None:
            self._set_presets_sub(
                i18n.t(f"● 已锁定 {self._active_preset.name}（{self._active_preset.x}, {self._active_preset.y}）"),
                "active",
            )
        elif fixed:
            self._set_presets_sub("⚠ 当前未选坐标，点击「套用」或「屏幕取点」", "warn")
        else:
            self._set_presets_sub("切到「固定坐标」后可套用", "normal")

    def _apply_preset(self, preset) -> None:
        self._active_preset = preset
        self.pos_seg.setIndex(1)
        self._refresh_presets()
        self._refresh_summary()
        self._save_config()

    def _cancel_preset(self, preset) -> None:
        """取消套用，回到跟随鼠标；预设本身保留，随时可以再套用。"""
        if self._active_preset is None or self._active_preset.pid != preset.pid:
            return
        self._active_preset = None
        self.pos_seg.setIndex(0)
        self._refresh_presets()
        self._refresh_summary()
        self._save_config()

    def _delete_preset(self, preset) -> None:
        self.store.remove(preset.pid)
        if self._active_preset is not None and self._active_preset.pid == preset.pid:
            self._active_preset = None
        self._refresh_presets()
        self._refresh_summary()
        self._save_config()

    def pick_point(self) -> None:
        """隐藏主窗口 → 全屏取点 → 命名 → 存为预设。"""
        window = self.window()
        was_visible = window.isVisible()
        if was_visible:
            window.hide()

        picker = ScreenPicker()
        captured = {}

        def on_pick(x, y):
            captured["xy"] = (x, y)

        picker.picked.connect(on_pick)
        picker.exec()

        if "xy" not in captured:
            if was_visible:
                window.show()
            return

        x, y = captured["xy"]
        dlg = NameCoordDialog(window, x, y, self.store.default_name())
        ok = dlg.exec() == QDialog.Accepted
        if was_visible:
            window.show()
            window.raise_()
            window.activateWindow()

        if ok:
            preset = self.store.add(dlg.name, x, y)
            self._active_preset = preset
            self.pos_seg.setIndex(1)
            self._refresh_presets()
            self._refresh_summary()
            self._save_config()

    # ------------------------------------------------------------------
    # 状态同步
    # ------------------------------------------------------------------
    def _on_pos_mode(self, idx: int) -> None:
        if hasattr(self, "card_points"):
            self.card_points.setVisible(idx == 2)
        self._sync_repeat_row()
        self._refresh_presets()
        self._refresh_summary()
        self._save_config()
        self._refresh_point_rows()

    def _on_mode(self, idx: int) -> None:
        self._hold_mode = "toggle" if idx == 0 else "hold"
        self._save_config()

    def _on_trigger_bind(self, bind: KeyBind) -> None:
        # 同一个键被两套监听同时处理，就会"开了立刻关"；统一在这里拦。
        err = hotkeys.conflicts(bind, "连点器触发键")
        note = hotkeys.warning(bind, "连点器触发键")
        if err:
            self.trigger_field.set_bind(self._trigger)
            self._note(err, error=True)
            return
        if note:
            self._note(note, error=True)
        self._trigger = bind
        self.watcher.set_bind(bind)
        self._refresh_summary()
        self._save_config()

    def _on_output_bind(self, bind: KeyBind) -> None:
        prev = self._output
        # 只在统一触发真的接管连点器时才拦：单纯用连点器点左键是正常需求，
        # 不该每次改输出都弹一次警告
        risky = (unified.enabled() and unified.includes("clicker")
                 and unified.is_left(bind))
        self._output = bind
        if risky and not left_output_guard(self.window(), output=bind):
            # 用户点了取消：输出键退回原样，配置不动
            self._output = prev
            self.output_field.set_bind(prev)
            self._refresh_summary()
            self._note(f"已取消，输出键保持 {prev.label}", error=True)
            return
        self._refresh_summary()
        self._save_config()
        if not risky:
            # 风险解除了就把确认记录清掉：下次再绑左键要重新提醒
            unified.put("ack", "")

    def _note(self, text: str, error: bool = False) -> None:
        """摘要行临时换成一句提示；改参数或 5 秒后自动恢复，不会一直挂着。"""
        text = i18n.t(text)
        color = theme.DANGER if error else theme.ACCENT
        self.hint_label.setText(f'<span style="color:{color};">{text}</span>')
        motion.flash(self.hint_label)
        if hasattr(self, "_note_timer"):
            self._note_timer.start(5000)

    def _resume_watcher(self) -> None:
        self.watcher.set_enabled(True)

    def _refresh_summary(self) -> None:
        if not hasattr(self, "rhythm_seg"):
            return
        if hasattr(self, "_note_timer"):
            self._note_timer.stop()
        if hasattr(self, "btn_note"):
            self.btn_note.setText(
                f"{i18n.t('触发')} {self._trigger.label}  ·  {estop.hotkey().label} {i18n.t('急停')}"
            )
        if not power.can_run("clicker") and not self.engine.is_running():
            self.hint_label.setText(
                f'<span style="color:{theme.WARN};">'
                f'{i18n.t(power.branch_blocked_reason("clicker"))}</span>'
            )
            return
        rhythm = i18n.t(RHYTHMS[self.rhythm_seg.index()][1])
        pos = i18n.t("固定坐标") if self.pos_seg.index() == 1 else i18n.t("跟随鼠标")
        if self.pos_seg.index() == 1 and self._active_preset is not None:
            pos = f"{self._active_preset.name}"
        elif self.pos_seg.index() == 2:
            pos = i18n.t("多点位") + f" {len(self._points)} (" + (i18n.t("同时") if self._multi_mode == "parallel" else i18n.t("顺序")) + ")"
        self.hint_label.setText(i18n.t(
            f'<span style="color:{theme.TEXT};">{self._trigger.label}</span> 触发 · '
            f'输出 {self._output.label} · '
            f"<span style='color:{theme.TEXT3}'>{self.interval.ms()}ms · {rhythm} · {pos}</span>"
        ))

    def _build_config(self) -> ClickConfig:
        fixed = None
        if self.pos_seg.index() == 1 and self._active_preset is not None:
            fixed = (self._active_preset.x, self._active_preset.y)
        pts = tuple(self._points) if self.pos_seg.index() == 2 else ()
        m_resume = bool(self.multi_resume_chk.isChecked()) if hasattr(self, "multi_resume_chk") else False
        start_idx = (self._point_cursor % len(pts)) if (pts and m_resume and self._multi_mode == "sequence") else 0
        is_multi = bool(pts)
        return ClickConfig(
            interval_ms=self.interval.ms(),
            output=self._output,
            hold_ms=self.hold.value(),
            # 多点位模式下由专属 multi_cycles（完整轮数）控制停止，避免 repeat=1 只点第 1 个点就停
            repeat=0 if is_multi else self.repeat.value(),
            delay_ms=self.delay.value(),
            jitter=self.jitter.value(),
            rhythm=RHYTHMS[self.rhythm_seg.index()][0],
            fixed_pos=fixed,
            points=pts,
            multi_mode=self._multi_mode,
            multi_cycles=(self.multi_cycles.value() if is_multi and hasattr(self, "multi_cycles") else 0),
            multi_resume=m_resume,
            start_point_idx=start_idx,
        )

    # ------------------------------------------------------------------
    # 启停
    # ------------------------------------------------------------------
    def start(self) -> None:
        if self.engine.is_running():
            return
        if not power.can_run("clicker"):
            self._note(power.branch_blocked_reason("clicker"), error=True)
            return
        if self.pos_seg.index() == 1 and self._active_preset is None:
            self._set_presets_sub("⚠ 固定坐标还没选坐标，先取点或套用一个", "warn")
            return
        if self.pos_seg.index() == 2 and not self._points:
            self._note("多点位还没有坐标，先点「＋ 屏幕取点」添加点位", error=True)
            return
        if self._multi_mode != "sequence" or not (hasattr(self, "multi_resume_chk") and self.multi_resume_chk.isChecked()):
            self._point_cursor = 0
        self._last_hit_seq = getattr(self.engine, "hit_seq", 0)

        self._last_click = 0
        self._last_elapsed = 0.0
        same = (self._trigger == self._output)
        if same and self._hold_mode == "hold":
            # 按住模式下引擎自己按下的输出键会被监听器当成"用户还按着"，
            # 松开时又会被当成"用户松手"——同一个键根本无法区分，直接拒绝。
            self._note("按住模式下触发键不能和输出键相同，换成切换模式或改一个键位", error=True)
            return
        # 输出键和触发键相同时，运行期间屏蔽触发，否则会自己触发自己
        self.watcher.set_trigger_enabled(not same)
        if same:
            self._note(f"触发键与输出键相同，运行期间触发键已临时屏蔽；按 {estop.hotkey().label} 或「停止」结束")

        self.engine.start(self._build_config())
        self._refresh_marks_overlay()

    def stop(self) -> None:
        self.engine.stop()

    def is_running(self) -> bool:
        """给统一触发 / 主窗看状态用。"""
        return self.engine.is_running()

    def is_paused(self) -> bool:
        return False

    def soft_start(self) -> None:
        self.start()

    def soft_stop(self, resume: bool = False) -> None:
        self.stop()

    def toggle(self) -> None:
        if self.engine.is_running():
            self.stop()
        else:
            self.start()

    def emergency_stop(self) -> None:
        was_running = self.engine.is_running()
        self.engine.stop()
        self.watcher.set_trigger_enabled(power.branch_on("clicker"))
        self.watcher.set_enabled(True)
        if was_running:
            # 空闲时按 Esc 不该把「已就绪」改成「已停止」。
            # 引擎线程的 stopped 信号稍后才到，_on_engine_stopped 会把它
            # 覆盖回「已就绪」；这里立个标记让它保留「已停止」。
            self._estop = True
            self._set_state("已停止", False)
            self.card_left.set_sub(i18n.t("已停止"))
        self._sync_branch_ui()

    def shutdown(self) -> None:
        """重建界面前必须摘掉全局监听，否则会留下野线程。"""
        try:
            self.engine.stop()
        except Exception:
            pass
        try:
            self.watcher.stop()
        except Exception:
            pass
        try:
            if self._mark_timer.isActive():
                self._mark_timer.stop()
            if self._marks_overlay is not None:
                self._marks_overlay.hide()
                self._marks_overlay.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 引擎回调
    # ------------------------------------------------------------------
    def _set_state(self, text: str, running: bool) -> None:
        # 状态文案是运行时反复重设的，控件树兜底翻译赶不上，必须当场翻。
        self.state_label.setText(i18n.t(text))
        self.state_label.setStyleSheet(
            f"color:{theme.TEXT};"
            f"font-family:{theme.DISPLAY}; font-size:20px; font-weight:700;"
        )
        self.state_led.setStyleSheet(
            f"background:{theme.ACCENT if running else theme.TEXT3};"
            "border-radius:2px; border:none;"
        )
        variant = "stop" if running else "primary"
        self.btn_start.setText(i18n.t("停止连点" if running else "开始连点"))
        if self.btn_start.property("variant") != variant:
            self.btn_start.setProperty("variant", variant)
            self.btn_start.style().unpolish(self.btn_start)
            self.btn_start.style().polish(self.btn_start)
        self.btn_start.setEnabled(running or power.branch_on("clicker"))
        self.card_left.set_sub(i18n.t("运行中" if running else "未运行"))

    def _on_engine_started(self) -> None:
        self._estop = False
        self._set_state("连点中…", True)
        self._refresh_marks_overlay()
        self.engine_toggled.emit(True)

    def _on_engine_stopped(self) -> None:
        if getattr(self, "_estop", False):
            self._estop = False
            self._set_state("已停止", False)
        else:
            self._set_state("已就绪", False)
        self.watcher.set_trigger_enabled(power.branch_on("clicker"))
        self._sync_branch_ui()
        self._refresh_summary()
        self._point_cursor = int(getattr(self.engine, "last_point_idx", self._point_cursor) or 0)
        self._save_config()
        self._refresh_marks_overlay()
        self.engine_toggled.emit(False)

    def _on_tick(self, clicks: int, elapsed: float) -> None:
        self._last_click, self._last_elapsed = clicks, elapsed
        self.st_clicks.set_value(str(clicks))
        self.st_rate.set_value(f"{clicks / elapsed:.0f}/s" if elapsed > 0.2 else "—")
        self.st_time.set_value(f"{elapsed:.1f}s")

    def _on_failed(self, message: str) -> None:
        self.hint_label.setText(
            f'<span style="color:{theme.DANGER};">{i18n.t(message)}</span>'
        )

    # ------------------------------------------------------------------
    # 触发
    # ------------------------------------------------------------------
    def _on_trigger_pressed(self) -> None:
        if not power.can_run("clicker"):
            # 支路或总开关关闭：触发键静默忽略，绝不误触
            return
        if self._hold_mode == "toggle":
            self.toggle()
        else:
            if not self.engine.is_running():
                self.start()

    def _on_trigger_released(self) -> None:
        if self._hold_mode == "hold" and self.engine.is_running():
            self.stop()
