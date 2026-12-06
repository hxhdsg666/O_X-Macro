# -*- coding: utf-8 -*-
"""设置页面：外观（主题）/ 热键 / 运行 / 安全 / 关于。"""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QBoxLayout, QColorDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import __release_name__, __version__, config, i18n, sysdlg, theme
from ..core import backup, feedback, hotkeys, unified
from ..widgets import Card, LineTabs, Segmented, SliderRow, Switch, hline, icon_badge
from ._common import (BindField, form_row, form_row_wide, left_output_guard,
                       ruled, switch_row)
from .page_wallpaper import WallpaperSettings


def _form_row(title: str, hint: str, right: QWidget) -> QWidget:
    """左标题+说明，右侧控件的表单行。"""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 8, 0, 8)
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
    if hint:
        d = QLabel(hint)
        d.setWordWrap(True)
        d.setMinimumWidth(0)
        d.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        box.addWidget(d)

    h.addLayout(box, 1)
    # 右侧控件不能被压成 0 宽：分段控件的语言切换曾经只有 9px 宽，
    # 肉眼看不见，用户以为「换不了语言」。这里给一个下限。
    # 但已经被 setFixedWidth 固定过的控件不要再动，
    # 否则会把固定宽度改回可调（最小/最大宽度不一致）。
    if right.maximumWidth() >= 16777215:      # QWIDGETSIZE_MAX
        right.setMinimumWidth(max(right.minimumSizeHint().width(), 96))
    h.addWidget(right, 0)
    return w


# Qt 系统颜色对话框的默认文案是英文；这里按控件文本做一次汉化，
# 不依赖 Qt 翻译文件，跨机器都能保持一致。
# 具体规则见 app/sysdlg.py（那里同时处理英文模式）。


def _kbd(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setAlignment(Qt.AlignCenter)
    lab.setFixedSize(36, 23)
    lab.setStyleSheet(
        f"color:{theme.TEXT2}; background:{theme.HOVER};"
        f"border:1px solid {theme.LINE2}; border-radius:6px;"
        f"font-size:11px; font-family:{theme.MONO};"
    )
    return lab


def _value(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px; font-family:{theme.MONO};")
    return lab


class ThemeSwatch(QWidget):
    """主题色卡：用该主题自己的颜色画一个迷你预览。"""

    clicked = Signal(str)

    def __init__(self, t: theme.Theme, selected: bool, parent=None):
        super().__init__(parent)
        self._t = t
        self._selected = selected
        self.setFixedHeight(52)
        self.setMinimumWidth(74)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self._t.key)
        super().mousePressEvent(e)

    def paintEvent(self, e):
        t = self._t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()

        # 底板
        p.setBrush(QColor(t.bg))
        if self._selected:
            p.setPen(QPen(QColor(t.accent), 2))
        else:
            p.setPen(QPen(theme.qc(t.line2), 1))
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 13, 13)

        # 迷你卡片 + 两个色点
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.card))
        p.drawRoundedRect(QRectF(10, 7, w - 20, 20), 7, 7)
        p.setBrush(QColor(t.accent))
        p.drawEllipse(QPointF(22, 17), 3.8, 3.8)
        p.setBrush(QColor(t.danger))
        p.drawEllipse(QPointF(34.5, 17), 3.0, 3.0)

        # 名称
        f = QFont(theme.FONT.strip('"'))
        f.setPixelSize(11)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(t.text))
        # 主题名是自绘文字，i18n 遍历控件树翻不到；英文直接用主题自带
        # 的 en 名（DAYLIGHT → Daylight），别指望词库里刚好有「晨白」。
        label = (str(t.en).title() if i18n.is_en() else t.name)
        p.drawText(QRectF(11, 30, w - 40, 18),
                   Qt.AlignLeft | Qt.AlignVCenter, label)

        # 选中勾
        if self._selected:
            pen = QPen(QColor(t.accent), 1.8)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(w - 21, 39), QPointF(w - 17, 43))
            p.drawLine(QPointF(w - 17, 43), QPointF(w - 10, 34))


class SettingsPage(QWidget):
    theme_requested = Signal(str)
    feedback_changed = Signal()
    on_top_changed = Signal(bool)
    tray_changed = Signal(bool)         # 最小化时是否收进系统托盘
    unified_changed = Signal()          # 统一触发配置变了，主窗要重新挂监听
    unified_capture = Signal(bool)      # 绑定过程中暂停全局监听
    restore_requested = Signal()        # 应急恢复：走主窗的统一下场流程
    wallpaper_changed = Signal()        # 壁纸设置变了，主窗刷新壁纸层
    wallpaper_error = Signal(str)       # 壁纸操作错误/提示
    accent_requested = Signal(str)      # 自定义强调色；空串恢复主题默认
    language_changed = Signal(str)      # 界面语言 zh / en

    def __init__(self, parent=None):
        super().__init__(parent)

        # 音量滑块拖动时每一步都会触发 valueChanged：直接试听会连放几十声、
        # 每声还合成一个临时 WAV。停下来 180ms 再试听一次即可。
        self._vol_preview = QTimer(self)
        self._vol_preview.setSingleShot(True)
        self._vol_preview.setInterval(180)
        self._vol_preview.timeout.connect(feedback.preview)

        # 顶层：常规 / 壁纸引擎 两个页签。壁纸引擎对齐原插件五个子页签，
        # 但用项目现有控件与主题，切页不重建、不闪。
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        self.settings_tabs = LineTabs(
            [("⊞", "常规"), ("▧", "壁纸引擎")], parent=self)
        outer.addWidget(self.settings_tabs)
        self.settings_stack = QStackedWidget()
        outer.addWidget(self.settings_stack, 1)
        self.settings_tabs.changed.connect(self.settings_stack.setCurrentIndex)

        general = QWidget()
        root = QVBoxLayout(general)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)
        self.settings_stack.addWidget(general)

        # ---------------- 外观 ----------------
        look = Card("外观", "点击色卡即时切换")
        grid = QGridLayout()
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setSpacing(6)
        self._theme_grid = grid
        self._theme_swatches: list[ThemeSwatch] = []
        self._theme_cols = 0
        for t in theme.THEMES:
            sw = ThemeSwatch(t, t.key == theme.CURRENT_KEY)
            sw.clicked.connect(self.theme_requested.emit)
            self._theme_swatches.append(sw)
        look.body().addLayout(grid)

        # 调色盘：预设 + 自定义，主色一改按钮/光晕/轨迹一起走
        palette = QHBoxLayout()
        palette.setContentsMargins(0, 4, 0, 0)
        palette.setSpacing(5)
        lb_pal = QLabel("主色调")
        lb_pal.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        palette.addWidget(lb_pal)
        self._accent_dots: list[QPushButton] = []
        for color, tip in (
            ("", "跟随主题默认色"), ("#8B7CF6", "雾紫"), ("#6B9BFF", "钢蓝"),
            ("#4FD1A5", "松绿"), ("#F08CB0", "樱粉"), ("#F0A45C", "暖橙"),
            ("#E8526B", "绛红"),
        ):
            b = QPushButton()
            b.setFixedSize(20, 20)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tip)
            b.setProperty("accent", color)
            b.clicked.connect(lambda _=False, c=color: self.accent_requested.emit(c))
            palette.addWidget(b)
            self._accent_dots.append(b)
        btn_pick = QPushButton("自定义…")
        btn_pick.setFixedHeight(24)
        btn_pick.setCursor(Qt.PointingHandCursor)
        btn_pick.setToolTip(i18n.t("打开系统调色盘选任意主色"))
        btn_pick.clicked.connect(self._on_pick_accent)
        palette.addWidget(btn_pick)
        palette.addStretch(1)
        look.body().addLayout(palette)
        self._sync_accent_dots()
        root.addWidget(look)

        # ---------------- 语言 ----------------
        lang_card = Card("界面语言", "中文为默认；英文便于 GitHub 上交流")
        lg = lang_card.body()
        self.seg_lang = Segmented(["中文", "English"],
                                  1 if i18n.is_en() else 0)
        lg.addWidget(_form_row("显示语言", "切换后界面立即重建", self.seg_lang))
        self.seg_lang.changed.connect(self._on_lang_changed)
        root.addWidget(lang_card)

        # ---------------- 左右两列 ----------------
        cols = QBoxLayout(QBoxLayout.LeftToRight)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(14)
        self._cols = cols

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(14)

        run = Card("运行")
        rb = run.body()
        rb.setSpacing(0)

        self.sw_on_top = Switch(bool(config.get("on_top", False)))
        self.sw_on_top.toggled.connect(self._on_top_toggled)
        rb.addWidget(_form_row("窗口置顶", "面板一直压在别的窗口上",
                               self.sw_on_top))
        rb.addWidget(hline())

        self.sw_tray = Switch(bool(config.get("minimize_to_tray", True)))
        self.sw_tray.toggled.connect(self._on_tray_toggled)
        rb.addWidget(_form_row("最小化到托盘",
                               "点右上角 ✕ 或最小化都收进托盘，"
                               "用托盘菜单「退出」才真正关闭",
                               self.sw_tray))
        rb.addWidget(hline())

        self.sw_restore = Switch(feedback.on("restore_after_play"))
        self.sw_restore.toggled.connect(lambda v: self._save("restore_after_play", v))
        rb.addWidget(_form_row("回放后回到窗口", "全局回放结束后把面板叫回来",
                               self.sw_restore))
        rb.addWidget(hline())

        self.restore_label = QLabel(backup.latest_label())
        self.restore_label.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};"
        )
        self.btn_restore = QPushButton("恢复")
        self.btn_restore.setCursor(Qt.PointingHandCursor)
        self.btn_restore.setFixedSize(58, 28)
        self.btn_restore.setToolTip(i18n.t("把最近一份备份写回来，并重载界面"))
        self.btn_restore.setStyleSheet(
            f"QPushButton{{background:{theme.HOVER}; border:none; border-radius:8px;"
            f"color:{theme.TEXT2}; font-size:12px;}}"
            f"QPushButton:hover{{background:{theme.DANGER_SOFT}; color:{theme.DANGER};}}"
        )
        self.btn_restore.clicked.connect(self.restore_requested.emit)
        restore_box = QWidget()
        rh = QHBoxLayout(restore_box)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(8)
        rh.addWidget(self.restore_label)
        rh.addWidget(self.btn_restore)
        rb.addWidget(_form_row("应急恢复", "Alt + 回车 也能随时恢复", restore_box))

        # 左：统一触发 + 运行；右：提示 + 关于
        left.addWidget(self._build_unified_card())
        left.addWidget(run)
        left.addStretch(1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(14)

        about = Card("关于")
        ab = about.body()
        ab.setSpacing(0)
        for i, (k, v) in enumerate(
            (
                ("版本", f"v{__version__} · {__release_name__}"),
                ("界面引擎", "PySide6 6.12"),
                ("数据存储", "本机 JSON · 不上传"),
            )
        ):
            ab.addWidget(_form_row(k, "", _value(v)))
            if i < 2:
                ab.addWidget(hline())

        right.addWidget(self._build_feedback_card())
        right.addWidget(about)
        right.addStretch(1)

        left_box = QWidget()
        left_box.setLayout(left)
        right_box = QWidget()
        right_box.setLayout(right)
        cols.addWidget(left_box, 1)
        cols.addWidget(right_box, 1)
        root.addLayout(cols, 1)
        self._reflow_themes(9 if self.width() >= 900 else 5)

        # 壁纸引擎页：五个子页签，改完即存并通知主窗刷新
        self.wallpaper_page = WallpaperSettings(self)
        self.settings_stack.addWidget(self.wallpaper_page)
        self.wallpaper_page.changed.connect(self.wallpaper_changed.emit)
        self.wallpaper_page.error.connect(self.wallpaper_error.emit)

    # ------------------------------------------------------------------
    # 统一触发
    # ------------------------------------------------------------------
    def _build_unified_card(self) -> QWidget:
        card = Card("统一触发", "一个开始键同时管宏与连点器")
        self.unified_card = card
        body = card.body()
        body.setSpacing(0)

        row, self.sw_unified = switch_row(
            "启用统一触发", "关掉时各页仍用自己的热键", unified.enabled())
        self.sw_unified.toggled.connect(self._on_unified_enabled)
        body.addWidget(row)
        body.addWidget(hline())

        self.scope_seg = Segmented(
            [i18n.t(label) for _key, label in unified.SCOPES], self._scope_index())
        self.scope_seg.setFixedWidth(212)
        self.scope_seg.changed.connect(self._on_scope_changed)
        body.addWidget(ruled(_form_row("作用范围", "全部 = 宏 + 连点器", self.scope_seg)))

        self.uni_bind = BindField(unified.start(), "绑定开始键",
                                  "按一下开始，再按一下全部停止")
        self.uni_bind.setFixedWidth(212)
        self.uni_bind.bind_changed.connect(self._on_unified_bind)
        self.uni_bind.capture_started.connect(lambda: self.unified_capture.emit(True))
        self.uni_bind.capture_finished.connect(lambda: self.unified_capture.emit(False))
        body.addWidget(ruled(_form_row("开始键", "全部的范围不能用左键", self.uni_bind)))

        self.uni_mode = Segmented(
            [i18n.t(label) for _key, label in unified.MODE_SHORT],
            next((i for i, (k, _l) in enumerate(unified.MODE_SHORT)
                  if k == unified.mode()), 0))
        # 212px 塞三个英文按钮会互相压字（Hold to Restart 一个就要 90px+），
        # 改成标签一行、分段控件独占整行。
        self.uni_mode.setMinimumWidth(0)
        self.uni_mode.changed.connect(self._on_unified_mode)
        body.addWidget(ruled(form_row_wide(
            "触发方式", self.uni_mode, "按住松手后怎么办")))

        # 硬开关：用户确实想用被占用/游戏常用的键位时，打开后不再拦截。
        # Esc 是全局急停，仍然永远让不出来。
        row_allow, self.sw_allow_conflicts = switch_row(
            "允许键位冲突", "确认要用这些键时打开，之后只提醒不拦截",
            hotkeys.allow_conflicts())
        self.sw_allow_conflicts.setToolTip(
            "打开后可以把任意键绑到多个功能上；Esc 仍保留给全局急停")
        self.sw_allow_conflicts.toggled.connect(self._on_allow_conflicts)
        body.addWidget(ruled(row_allow))

        self.uni_note = QLabel()
        self.uni_note.setWordWrap(True)
        self.uni_note.setStyleSheet(f"font-size:11px; color:{theme.TEXT3};")
        wrap = QWidget()
        wv = QVBoxLayout(wrap)
        wv.setContentsMargins(0, 9, 0, 2)
        wv.setSpacing(0)
        wv.addWidget(self.uni_note)
        body.addWidget(wrap)
        body.addStretch(1)

        self._sync_unified_note()
        return card

    def _on_allow_conflicts(self, on: bool) -> None:
        hotkeys.set_allow_conflicts(bool(on))
        self._sync_unified_note(
            "已允许键位冲突：撞键不再拦截，Esc 仍保留急停" if on else "")

    def _scope_index(self, scope: str | None = None) -> int:
        value = scope or unified.scope()
        keys = [key for key, _label in unified.SCOPES]
        return keys.index(value) if value in keys else 0

    def _uni_revert_switch(self, on: bool) -> None:
        """把开关拨回去，且不让这次拨动再走一遍校验。"""
        self._uni_syncing = True
        try:
            self.sw_unified.setChecked(on, animate=False)
        finally:
            self._uni_syncing = False

    def _sync_unified_note(self, error: str = "") -> None:
        if not hasattr(self, "uni_note"):
            return
        self.refresh_restore_label()
        if error:
            self.uni_note.setText(f'<span style="color:{theme.DANGER};">{error}</span>')
            return
        if not unified.enabled():
            self.uni_note.setText(
                "关着的时候各页仍用自己的热键；打开后这一个键接管所选范围，"
                "按 Alt + 回车 可恢复上一次备份。"
            )
            return
        m = unified.mode()
        stop = ("再按一下全部停止" if m == "toggle" else
                "松开即停，再按从头" if m == "restart" else
                "松开暂停，再按接着")
        self.uni_note.setText(i18n.t(
            f"{i18n.t(unified.summary())} · {i18n.t(stop)} · 出问题按 Alt + 回车 恢复"
        ))

    def _on_unified_enabled(self, on: bool) -> None:
        if getattr(self, "_uni_syncing", False):
            return
        if on:
            error = (unified.check_start(unified.start())
                     or hotkeys.conflicts(unified.start(), "统一触发开始键"))
            if error:
                self._uni_revert_switch(False)
                self._sync_unified_note(error)
                return
            if not left_output_guard(self.window()):
                self._uni_revert_switch(False)
                self._sync_unified_note("已取消：输出键含左键，先改掉再开启")
                return
        unified.put("enabled", bool(on))
        self._sync_unified_note()
        self.unified_changed.emit()

    def _on_scope_changed(self, index: int) -> None:
        keys = [key for key, _label in unified.SCOPES]
        new_scope = keys[index] if 0 <= index < len(keys) else keys[0]
        prev = unified.scope()
        error = unified.check_start(unified.start(), new_scope)
        if not error and unified.enabled():
            error = hotkeys.conflicts(unified.start(), "统一触发开始键")
        if error:
            self.scope_seg.setIndex(self._scope_index(prev))
            self._sync_unified_note(error)
            return
        # 「全部」包含连点器：输出含左键时先备份再确认
        if unified.enabled() and not left_output_guard(self.window(), scope=new_scope):
            self.scope_seg.setIndex(self._scope_index(prev))
            self._sync_unified_note("已取消，作用范围没变")
            return
        unified.put("scope", new_scope)
        if not unified.includes("clicker", new_scope):
            unified.put("ack", "")       # 不含连点器就没有左键输出风险
        self._sync_unified_note()
        self.unified_changed.emit()

    def _on_unified_bind(self, bind) -> None:
        error = unified.check_start(bind) or hotkeys.conflicts(bind, "统一触发开始键")
        note = hotkeys.warning(bind, "统一触发开始键")
        if error:
            self.uni_bind.set_bind(unified.start())
            self._sync_unified_note(error)
            return
        unified.put("start", bind)
        # 鼠标键在游戏里会误触：提示但不拦，用户确实要用也允许
        self._sync_unified_note(note or "")
        self.unified_changed.emit()

    def _on_unified_mode(self, index: int) -> None:
        keys = [key for key, _label in unified.MODE_SHORT]
        unified.put("mode", keys[index] if 0 <= index < len(keys) else keys[0])
        self._sync_unified_note()
        self.unified_changed.emit()

    def refresh_restore_label(self) -> None:
        if hasattr(self, "restore_label"):
            self.restore_label.setText(backup.latest_label())

    # ------------------------------------------------------------------
    def _build_volume(self) -> QWidget:
        """音量与总开关放同一行：滑块拉到头也不会点错别的。"""
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)

        self.vol = SliderRow(0, 100, int(feedback.get("volume", 55)), suffix="%")
        self.vol.setFixedWidth(132)
        self.vol.changed.connect(self._on_volume)
        self.vol.setEnabled(feedback.on("sound"))

        h.addWidget(self.vol)
        h.addWidget(self.sw_sound)
        return box

    def _on_volume(self, value: int) -> None:
        feedback.put("volume", int(value))
        self.feedback_changed.emit()
        if int(value) > 0:
            self._vol_preview.start()      # 重新计时，松手后只响一次
        else:
            self._vol_preview.stop()

    def _build_feedback_card(self) -> QWidget:
        card = Card("提示", "回放 / 录制时怎么提醒你 · 每项都能单独关")

        self.sw_hud_rec = Switch(feedback.on("hud_record"))
        self.sw_hud_play = Switch(feedback.on("hud_play"))
        self.sw_sound = Switch(feedback.on("sound"))
        self.sw_title = Switch(feedback.on("title_progress"))

        body = card.body()
        body.setSpacing(0)
        body.addWidget(_form_row("录制浮条", "屏幕顶部显示「等待开始 / 录制中」",
                                 self.sw_hud_rec))
        body.addWidget(hline())
        body.addWidget(_form_row("回放浮条", "默认关闭，不挡你要点的东西",
                                 self.sw_hud_play))
        body.addWidget(hline())
        body.addWidget(_form_row("提示音与音量", "0 = 静音 · 拖动可试听",
                                 self._build_volume()))
        body.addWidget(hline())
        body.addWidget(_form_row("标题栏进度", "回放时在窗口标题显示百分比",
                                 self.sw_title))

        self.sw_hud_rec.toggled.connect(lambda v: self._save("hud_record", v))
        self.sw_hud_play.toggled.connect(lambda v: self._save("hud_play", v))
        self.sw_title.toggled.connect(lambda v: self._save("title_progress", v))
        self.sw_sound.toggled.connect(self._on_sound_toggled)
        return card

    def _on_top_toggled(self, on: bool) -> None:
        config.put("on_top", bool(on))
        self.on_top_changed.emit(bool(on))

    def _on_lang_changed(self, idx: int) -> None:
        lang = "en" if idx == 1 else "zh"
        if lang == i18n.language():
            return
        i18n.set_language(lang)
        self.language_changed.emit(lang)

    def _on_tray_toggled(self, on: bool) -> None:
        config.put("minimize_to_tray", bool(on))
        self.tray_changed.emit(bool(on))

    def _save(self, key: str, value) -> None:
        feedback.put(key, value)
        self.feedback_changed.emit()

    # -- 调色盘 ----------------------------------------------------------
    def _on_pick_accent(self) -> None:
        initial = QColor(theme.custom_accent() or theme.ACCENT)
        dlg = QColorDialog(initial, self)
        # 标题走 i18n：英文模式下不能还写着「选择主色」
        dlg.setWindowTitle(i18n.t("选择主色"))
        dlg.setOption(QColorDialog.ShowAlphaChannel, True)
        # 系统调色盘内部是写死的英文标签，按当前语言改写一遍
        sysdlg.localize_dialog(dlg)
        dlg.exec()
        color = dlg.selectedColor()
        if color.isValid() and color.alpha() > 0:
            self.accent_requested.emit(color.name())

    def _sync_accent_dots(self) -> None:
        """给每个色点画真实颜色，当前色加白圈选中标记。"""
        cur = (theme.custom_accent() or "").lower()
        for b in getattr(self, "_accent_dots", []):
            value = str(b.property("accent") or "").lower()
            color = value if value else theme.ACCENT
            b.setStyleSheet(
                f"QPushButton{{background:{color}; border:1px solid {theme.LINE2};"
                "border-radius:10px; min-width:20px; min-height:20px;}"
                f"QPushButton:hover{{border:2px solid {theme.TEXT};}}"
            )
            b.setChecked(value == cur) if b.isCheckable() else None
            if value == cur:
                b.setStyleSheet(
                    f"QPushButton{{background:{color}; border:2px solid {theme.TEXT};"
                    "border-radius:10px; min-width:20px; min-height:20px;}")

    def _on_sound_toggled(self, on: bool) -> None:
        self._save("sound", on)
        self.vol.setEnabled(on)
        if on:
            feedback.play("start")

    def resizeEvent(self, e):
        """窄窗口下改成上下单列；色卡也按宽度在 9 列 / 5 列之间重排。"""
        super().resizeEvent(e)
        self._reflow_themes(9 if self.width() >= 900 else 5)
        narrow = self.width() < 840
        prev = getattr(self, "_narrow", None)
        if prev is True and self.width() > 872:
            narrow = False
        elif prev is not None and prev == narrow:
            return
        self._narrow = narrow
        self._cols.setDirection(
            QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight
        )

    def _reflow_themes(self, cols: int) -> None:
        """按可用宽度重排色卡：宽屏一行 9 个，窄屏 5×2，避免最右侧被裁掉。"""
        cols = max(1, min(cols, len(self._theme_swatches)))
        if not self._theme_swatches or cols == self._theme_cols:
            return
        self._theme_cols = cols
        for c in range(len(self._theme_swatches)):
            self._theme_grid.setColumnStretch(c, 0)
        for i, sw in enumerate(self._theme_swatches):
            row, col = divmod(i, cols)
            self._theme_grid.addWidget(sw, row, col)
            self._theme_grid.setColumnStretch(col, 1)
