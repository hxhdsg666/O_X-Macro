# -*- coding: utf-8 -*-
"""设置页面：外观（主题）/ 热键 / 运行 / 安全 / 关于。"""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QBoxLayout, QColorDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import __release_name__, __version__, config, i18n, motion, sysdlg, theme
from ..core import autostart, backup, estop, feedback, hotkeys, power, unified
from ..widgets import Card, LineTabs, NumberBox, Segmented, SliderRow, Switch, hline, icon_badge
from ._common import (BindField, form_row, form_row_wide, left_output_guard,
                       ruled, switch_row)
from .page_wallpaper import WallpaperSettings


def _form_row(title: str, hint: str, right: QWidget) -> QWidget:
    """左标题+说明，右侧控件的表单行。"""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 9, 0, 9)
    h.setSpacing(12)

    box = QVBoxLayout()
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(3)
    t = QLabel(title)
    t.setObjectName("FieldLabel")
    box.addWidget(t)
    if hint:
        d = QLabel(hint)
        d.setObjectName("FieldHint")
        d.setWordWrap(True)
        d.setMinimumWidth(0)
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
        self._hover = False
        self.setFixedHeight(52)
        self.setMinimumWidth(78)
        self.setCursor(Qt.PointingHandCursor)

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
            self.clicked.emit(self._t.key)
        super().mousePressEvent(e)

    def paintEvent(self, e):
        t = self._t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()

        # 底板用主题自身颜色；选中用当前主题的青柠细框，不做白底大圆环。
        p.setBrush(QColor(t.bg))
        if self._selected:
            p.setPen(QPen(theme.qc(theme.ACCENT), 2.0))
        elif self._hover:
            p.setPen(QPen(theme.qc(t.text3), 1.2))
        else:
            p.setPen(QPen(theme.qc(t.line2), 1.0))
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 4, 4)

        # 迷你面板预览：小方角色块 + 细条，跟操作台面板结构一致
        p.setPen(Qt.NoPen)
        p.setPen(QPen(theme.qc(t.line), 1))
        p.setBrush(QColor(t.card))
        p.drawRoundedRect(QRectF(9.5, 7.5, w - 19, 17), 2, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.accent))
        p.drawRect(14, 13, 6, 6)
        line = QColor(t.text)
        line.setAlpha(80)
        p.setBrush(line)
        p.drawRect(25, 13, max(12, w - 52), 3)
        line.setAlpha(38)
        p.setBrush(line)
        p.drawRect(25, 19, max(8, w - 66), 2)

        # 名称
        f = QFont(theme.FONT.strip('"'))
        f.setPixelSize(11)
        f.setWeight(QFont.Bold if self._selected else QFont.Normal)
        p.setFont(f)
        p.setPen(QColor(t.text))
        # 主题名是自绘文字，i18n 遍历控件树翻不到；英文直接用主题自带
        # 的 en 名（DAYLIGHT → Daylight），别指望词库里刚好有「晨白」。
        label = (str(t.en).title() if i18n.is_en() else t.name)
        p.drawText(QRectF(10, 27, w - 36, 18),
                   Qt.AlignLeft | Qt.AlignVCenter, label)

        # 选中勾
        if self._selected:
            pen = QPen(QColor(t.accent), 2.0)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(w - 23, 34), QPointF(w - 19, 38))
            p.drawLine(QPointF(w - 19, 38), QPointF(w - 12, 30))


class SettingsPage(QWidget):
    theme_requested = Signal(str)
    feedback_changed = Signal()
    on_top_changed = Signal(bool)
    tray_changed = Signal(bool)         # 最小化时是否收进系统托盘
    unified_changed = Signal()          # 统一触发配置变了，主窗要重新挂监听
    unified_capture = Signal(bool)      # 绑定过程中暂停全局监听（含总开关热键）
    power_hotkey_changed = Signal()     # 总开关键位变了，主窗要重新挂常驻监听
    estop_hotkey_changed = Signal()     # 急停键位变了，主窗要重新挂全局急停监听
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

        # 顶层三页：外观 / 运行 / 壁纸引擎。原先所有分组挤在一张长页里，
        # 现在把最常改的「外观」单独成页，运行设置两列摆放，页面不再过密。
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.settings_tabs = LineTabs(["外观", "运行", "壁纸引擎"], parent=self)
        outer.addWidget(self.settings_tabs)
        self.settings_stack = QStackedWidget()
        outer.addWidget(self.settings_stack, 1)
        self.settings_tabs.changed.connect(self._on_settings_tab)

        self.settings_stack.addWidget(self._build_appearance_tab())
        self.settings_stack.addWidget(self._build_runtime_tab())

        # 壁纸引擎页首次点开时才构建：它带 4 个滚动区、上百个控件，
        # 一上来就建要 250ms+，而多数人打开设置只看外观。
        self.wallpaper_page = None
        self._wp_placeholder = QWidget()
        self.settings_stack.addWidget(self._wp_placeholder)
        self._apply_runtime_narrow(self.width() < 900)
        self._reflow_themes(9 if self.width() >= 900 else 5)

    # ------------------------------------------------------------------
    # 外观页：主题、强调色、语言
    # ------------------------------------------------------------------
    def _build_appearance_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 4, 0, 0)
        root.setSpacing(14)

        look = Card("外观", "点击色卡即时切换")
        grid = QGridLayout()
        grid.setContentsMargins(0, 4, 0, 2)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self._theme_grid = grid
        self._theme_swatches: list[ThemeSwatch] = []
        self._theme_cols = 0
        for t in theme.THEMES:
            sw = ThemeSwatch(t, t.key == theme.CURRENT_KEY)
            sw.clicked.connect(self.theme_requested.emit)
            self._theme_swatches.append(sw)
        look.body().addLayout(grid)
        look.body().addWidget(hline())

        palette = QHBoxLayout()
        palette.setContentsMargins(0, 2, 0, 0)
        palette.setSpacing(8)
        pal_text = QVBoxLayout()
        pal_text.setContentsMargins(0, 0, 0, 0)
        pal_text.setSpacing(2)
        lb_pal = QLabel("主色调")
        lb_pal.setObjectName("FieldLabel")
        pal_hint = QLabel("只标记状态与主操作，其余保持中性色")
        pal_hint.setObjectName("FieldHint")
        pal_text.addWidget(lb_pal)
        pal_text.addWidget(pal_hint)
        palette.addLayout(pal_text)
        palette.addSpacing(12)
        self._accent_dots: list[QPushButton] = []
        for color, tip in (
            ("", "跟随主题默认色"), ("#B8E356", "信号青柠"), ("#5FB8D9", "仪表青"),
            ("#E58A63", "铜橙"), ("#F0B24A", "琥珀黄"), ("#8FA6B2", "钢蓝"),
        ):
            b = QPushButton()
            b.setFixedSize(26, 26)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(i18n.t(tip))
            b.setProperty("accent", color)
            b.clicked.connect(lambda _=False, c=color: self.accent_requested.emit(c))
            palette.addWidget(b)
            self._accent_dots.append(b)
        btn_pick = QPushButton("自定义…")
        btn_pick.setProperty("variant", "ghost")
        btn_pick.setProperty("compact", True)
        btn_pick.setFixedHeight(30)
        btn_pick.setCursor(Qt.PointingHandCursor)
        btn_pick.setToolTip(i18n.t("打开系统调色盘选任意主色"))
        btn_pick.clicked.connect(self._on_pick_accent)
        self._btn_pick = btn_pick
        palette.addSpacing(4)
        palette.addWidget(btn_pick)
        palette.addStretch(1)
        look.body().addLayout(palette)
        self._sync_accent_dots()
        root.addWidget(look)

        lang_card = Card("界面语言", "切换后界面立即重建")
        lg = lang_card.body()
        self.seg_lang = Segmented(["中文", "English"],
                                  1 if i18n.is_en() else 0)
        self.seg_lang.setFixedWidth(180)
        lg.addWidget(_form_row("显示语言", "中文为默认；英文便于 GitHub 上交流",
                               self.seg_lang))
        self.seg_lang.changed.connect(self._on_lang_changed)
        root.addWidget(lang_card)
        root.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # 运行页：统一触发 / 提示 / 运行 / 关于
    # ------------------------------------------------------------------
    def _build_runtime_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 4, 0, 0)
        root.setSpacing(0)

        cols = QBoxLayout(QBoxLayout.LeftToRight)
        cols.setContentsMargins(0, 0, 0, 0)
        cols.setSpacing(14)
        self._cols = cols

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(14)
        left.addWidget(self._build_branch_card())
        left.addWidget(self._build_unified_card())
        left.addWidget(self._build_feedback_card())
        left.addStretch(1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(14)

        run = Card("运行")
        rb = run.body()
        rb.setSpacing(0)

        # 总开关热键：常驻监听，关掉时也能用它重新打开。绑到已占用的键
        # 会走 hotkeys.conflicts() 提示，和录制/回放/统一触发同一套规则。
        self.power_bind = BindField(power.hotkey(), "绑定总开关键",
                                    "按一下切换总开关；关掉时也能用它打开")
        self.power_bind.setFixedWidth(212)
        self.power_bind.bind_changed.connect(self._on_power_bind)
        self.power_bind.capture_started.connect(
            lambda: self.unified_capture.emit(True))
        self.power_bind.capture_finished.connect(
            lambda: self.unified_capture.emit(False))
        rb.addWidget(_form_row("总开关键", "一键切换总开关，关着也能按开",
                               self.power_bind))

        self.power_note = QLabel()
        self.power_note.setWordWrap(True)
        self.power_note.setStyleSheet(f"font-size:11px; color:{theme.TEXT3};")
        rb.addWidget(self.power_note)
        self._sync_power_note()
        rb.addWidget(hline())

        # 全局急停键：默认 Esc，可在任意软件前台立即停下录制/回放/连点。
        # allow_esc=True 让用户改绑后还能把急停键绑回 Esc。
        self.estop_bind = BindField(
            estop.hotkey(), "绑定急停键",
            "按下立即急停所有任务；按 Esc 可直接绑回 Esc",
            allow_esc=True)
        self.estop_bind.setFixedWidth(212)
        self.estop_bind.bind_changed.connect(self._on_estop_bind)
        self.estop_bind.capture_started.connect(
            lambda: self.unified_capture.emit(True))
        self.estop_bind.capture_finished.connect(
            lambda: self.unified_capture.emit(False))
        rb.addWidget(_form_row(
            "急停键", "全局立即急停所有宏与连点任务，默认 Esc，可改绑",
            self.estop_bind))
        self.estop_note = QLabel()
        self.estop_note.setWordWrap(True)
        self.estop_note.setStyleSheet(f"font-size:11px; color:{theme.TEXT3};")
        rb.addWidget(self.estop_note)
        self._sync_estop_note()
        rb.addWidget(hline())

        self.sw_ui_motion = Switch(bool(config.get("ui_motion", True)))
        self.sw_ui_motion.toggled.connect(self._on_ui_motion_toggled)
        rb.addWidget(_form_row(
            "界面动效",
            "弹窗弹出与收回动画、右下角提示滑入滑出、切页淡入与开关过渡",
            self.sw_ui_motion))
        rb.addWidget(hline())

        self.sw_on_top = Switch(bool(config.get("on_top", False)))
        self.sw_on_top.toggled.connect(self._on_top_toggled)
        rb.addWidget(_form_row("窗口置顶", "面板一直压在别的窗口上",
                               self.sw_on_top))
        rb.addWidget(hline())

        # 开机自启动：直接读写 HKCU Run 项，和安装程序的「开机自启动」勾选同一处；
        # 状态以注册表实际值为准（安装时可能已经写入）。非 Windows 不显示这一行。
        self.sw_autostart = None
        if autostart.supported():
            self.sw_autostart = Switch(autostart.is_enabled())
            self.sw_autostart.toggled.connect(self._on_autostart_toggled)
            rb.addWidget(_form_row("开机自启动", "登录 Windows 后自动启动 huXuh's Macro",
                                   self.sw_autostart))
            rb.addWidget(hline())

        self.sw_tray = Switch(bool(config.get("minimize_to_tray", True)))
        self.sw_tray.toggled.connect(self._on_tray_toggled)
        rb.addWidget(_form_row("最小化到托盘",
                               "点右上角 ✕ 或最小化都收进托盘，"
                               "右下角小窗点红叉即可完全退出",
                               self.sw_tray))
        rb.addWidget(hline())

        # 托盘提示小窗：可关闭，也可改显示秒数（单位 s）
        self.sw_tray_hint = Switch(bool(config.get("tray_hint_enabled", True)))
        self.sw_tray_hint.toggled.connect(self._on_tray_hint_enabled)
        rb.addWidget(_form_row("托盘提示小窗",
                               "最小化时右下角提示，红叉点一下即可完全退出",
                               self.sw_tray_hint))
        rb.addWidget(hline())

        # 总开关 / 急停提示：与最小化提示同款右下角自绘小窗，不抢焦点、自动收起。
        # 小叉只关闭提示，不会退出软件；三者共用下方的「提示显示时长」。
        self.sw_power_hint = Switch(power.hint_enabled())
        self.sw_power_hint.toggled.connect(self._on_power_hint_enabled)
        rb.addWidget(_form_row(
            "总开关提示", "切换总开关时在屏幕右下角弹出提示小窗，与最小化提示同款",
            self.sw_power_hint))
        rb.addWidget(hline())

        self.sw_estop_hint = Switch(estop.hint_enabled())
        self.sw_estop_hint.toggled.connect(self._on_estop_hint_enabled)
        rb.addWidget(_form_row(
            "急停提示", "按急停键停下任务时在屏幕右下角弹出已急停提示，不抢焦点",
            self.sw_estop_hint))
        rb.addWidget(hline())

        self.num_tray_hint_seconds = NumberBox(
            float(config.get("tray_hint_seconds", 4)), unit="s",
            minimum=1, maximum=30, step=1, decimals=0)
        self.num_tray_hint_seconds.valueChanged.connect(self._on_tray_hint_seconds)
        rb.addWidget(_form_row(
            "提示显示时长", "最小化 / 总开关 / 急停提示共用；无人操作自动收起，移开鼠标快速收起",
            self.num_tray_hint_seconds))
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
        self.btn_restore.setFixedSize(76, 30)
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
        right.addWidget(run)

        about = Card("关于")
        ab = about.body()
        ab.setSpacing(0)
        for i, (k, v) in enumerate(
            (
                ("版本", f"v{__version__} · "
                         + ("huXuh's Macro" if i18n.is_en() else __release_name__)),
                ("界面引擎", "PySide6 6.12"),
                ("数据存储", "本机 JSON · 不上传"),
            )
        ):
            ab.addWidget(_form_row(k, "", _value(v)))
            if i < 2:
                ab.addWidget(hline())
        right.addWidget(about)
        right.addStretch(1)

        left_box = QWidget()
        left_box.setLayout(left)
        right_box = QWidget()
        right_box.setLayout(right)
        cols.addWidget(left_box, 1)
        cols.addWidget(right_box, 1)
        root.addLayout(cols, 1)
        return page

    def _set_runtime_narrow(self, narrow: bool) -> None:
        if getattr(self, "_cols", None) is None:
            return
        self._narrow = narrow
        if narrow:
            self._cols.setDirection(QBoxLayout.TopToBottom)
            self._cols.setStretch(0, 0)
            self._cols.setStretch(1, 0)
        else:
            self._cols.setDirection(QBoxLayout.LeftToRight)
            self._cols.setStretch(0, 1)
            self._cols.setStretch(1, 1)

    def _apply_runtime_narrow(self, narrow: bool) -> None:
        if getattr(self, "_cols", None) is None:
            return
        prev = getattr(self, "_narrow", None)
        if prev is None:
            self._set_runtime_narrow(bool(narrow))
            return
        # 展开阈值比折叠阈值晚 32px，避免在临界宽度来回抖动
        target = (self.width() <= 920 or narrow) if prev else narrow
        if target != prev:
            self._set_runtime_narrow(target)

    def _on_settings_tab(self, idx: int) -> None:
        if idx == 2:
            self._ensure_wallpaper_page()
        self.settings_stack.setCurrentIndex(idx)

    def _ensure_wallpaper_page(self) -> None:
        """懒构建壁纸引擎页（幂等）。"""
        if self.wallpaper_page is not None:
            return
        page = WallpaperSettings(self)
        page.changed.connect(self.wallpaper_changed.emit)
        page.error.connect(self.wallpaper_error.emit)
        holder = self._wp_placeholder
        self.settings_stack.removeWidget(holder)
        holder.deleteLater()
        self.settings_stack.insertWidget(2, page)
        self.wallpaper_page = page
        # 壁纸页是首次点开时才构建的；主窗的整树翻译发生在此之前。
        win = self.window()
        if win is not None and hasattr(win, "_translate_tree") and i18n.is_en():
            win._translate_tree(page)

    # ------------------------------------------------------------------
    # 并联支路开关总览 / 界面动效
    # ------------------------------------------------------------------
    def _build_branch_card(self) -> QWidget:
        card = Card("支路开关（并联）", "总开关管全部，支路各管一路")
        self.branch_card = card
        body = card.body()
        body.setSpacing(0)

        self.branch_master_hint = QLabel()
        self.branch_master_hint.setWordWrap(True)
        self.branch_master_hint.setStyleSheet(
            f"font-size:11px; color:{theme.TEXT3}; padding-bottom:4px;")
        wrap = QWidget()
        wv = QVBoxLayout(wrap)
        wv.setContentsMargins(0, 0, 0, 4)
        wv.addWidget(self.branch_master_hint)
        body.addWidget(wrap)
        body.addWidget(hline())

        specs = (
            ("clicker", "连点支路", "连点触发键与连点页开始连点"),
            ("macro", "宏支路", "录制键、回放键与宏页录制/回放"),
            ("scripts", "脚本支路", "脚本库回放与每条脚本的独立热键"),
            ("unified", "统一触发支路", "统一触发开始键（同步下方启用统一触发）"),
        )
        self.sw_branches = {}
        for i, (key, title, hint) in enumerate(specs):
            row, sw = switch_row(title, hint, power.branch_on(key))
            sw.setToolTip(i18n.t("关闭后该支路立即停下，热键不再触发；总开关与停止键不受影响"))
            sw.toggled.connect(lambda on, k=key: self._on_branch_toggled(k, on))
            self.sw_branches[key] = sw
            body.addWidget(ruled(row) if i < len(specs) - 1 else row)

        power.branch_signal().connect(self._on_branch_signal)
        power.changed_signal().connect(lambda _on: self._sync_branch_switches())
        self._sync_branch_switches()
        return card

    def _on_ui_motion_toggled(self, on: bool) -> None:
        config.put("ui_motion", bool(on))

    def _on_branch_signal(self, part: str, _on: bool) -> None:
        if part == "unified":
            # 外部（托盘 / 支路总览卡）改了统一触发：同步「启用统一触发」开关
            self._uni_revert_switch(unified.enabled())
            self._sync_unified_note()
        self._sync_branch_switches()

    def _on_branch_toggled(self, part: str, on: bool) -> None:
        if part == "unified":
            # 复用统一触发的键位冲突与左键风险确认；内部会 notify_branch_changed
            self._on_unified_enabled(bool(on))
            self._sync_branch_switches()
            return
        power.set_branch_on(part, bool(on))
        self._sync_branch_switches()

    def _sync_branch_switches(self) -> None:
        if not hasattr(self, "sw_branches"):
            return
        for key, sw in self.sw_branches.items():
            target = power.branch_on(key)
            if sw.isChecked() != target:
                sw.blockSignals(True)
                try:
                    sw.setChecked(target, animate=motion.enabled())
                finally:
                    sw.blockSignals(False)
        if hasattr(self, "sw_unified"):
            target_u = unified.enabled()
            if self.sw_unified.isChecked() != target_u:
                self.sw_unified.blockSignals(True)
                try:
                    self.sw_unified.setChecked(target_u, animate=motion.enabled())
                finally:
                    self.sw_unified.blockSignals(False)
        if hasattr(self, "branch_master_hint"):
            if power.on():
                txt = i18n.t("总开关当前已开启：只有对应支路也打开，该功能的热键和开始按钮才会执行。")
                color = theme.TEXT3
            else:
                txt = i18n.t("总开关当前已关闭：所有支路都不会启动；打开总开关后按各支路开关决定谁能运行。")
                color = theme.WARN
            self.branch_master_hint.setText(txt)
            self.branch_master_hint.setStyleSheet(
                f"font-size:11px; color:{color}; padding-bottom:4px;")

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
        # 当前全局急停键仍受保护，不能被其它功能占用。
        row_allow, self.sw_allow_conflicts = switch_row(
            "允许键位冲突", "确认要用这些键时打开，之后只提醒不拦截",
            hotkeys.allow_conflicts())
        self.sw_allow_conflicts.setToolTip(
            "打开后可以把任意键绑到多个功能上；急停键仍受保护，不能被其它功能占用")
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
            "已允许键位冲突：撞键不再拦截，全局急停键仍受保护" if on else "")

    def _scope_index(self, scope: str | None = None) -> int:
        value = scope or unified.scope()
        keys = [key for key, _label in unified.SCOPES]
        return keys.index(value) if value in keys else 0

    def _uni_revert_switch(self, on: bool) -> None:
        """把开关拨回去，且不让这次拨动再走一遍校验。"""
        self._uni_syncing = True
        try:
            self.sw_unified.setChecked(on, animate=False)
            if hasattr(self, "sw_branches") and "unified" in self.sw_branches:
                sw = self.sw_branches["unified"]
                sw.blockSignals(True)
                try:
                    sw.setChecked(bool(on), animate=False)
                finally:
                    sw.blockSignals(False)
        finally:
            self._uni_syncing = False

    def _sync_unified_note(self, error: str = "") -> None:
        if not hasattr(self, "uni_note"):
            return
        self.refresh_restore_label()
        if error:
            self.uni_note.setText(
                f'<span style="color:{theme.DANGER};">{i18n.t(error)}</span>')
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
        self._uni_revert_switch(bool(on))
        self._sync_unified_note()
        power.notify_branch_changed("unified")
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

    # ------------------------------------------------------------------
    # 总开关键
    # ------------------------------------------------------------------
    def _sync_power_note(self, message: str = "", warn: bool = False) -> None:
        if not hasattr(self, "power_note"):
            return
        if message:
            color = theme.WARN if warn else theme.DANGER
            self.power_note.setText(
                f'<span style="color:{color};">{i18n.t(message)}</span>')
            return
        # 绑定不同键时把「已被谁占用」直接写出来，用户不用猜为什么被拒
        bind = power.hotkey()
        owners = [label for label, other in hotkeys.all_binds().items()
                  if label != "总开关键" and hotkeys.token(other) == hotkeys.token(bind)]
        if owners:
            self.power_note.setText(i18n.t(
                f"当前键与「{owners[0]}」相同，可以改绑"))
        else:
            self.power_note.setText(i18n.t(
                "关掉总开关后，录制 / 回放 / 连点 / 统一触发的开始键都失效；"
                "这一把键随时能把开关打开"))

    def _on_power_bind(self, bind) -> None:
        error = hotkeys.conflicts(bind, "总开关键")
        note = hotkeys.warning(bind, "总开关键")
        if error:
            self.power_bind.set_bind(power.hotkey())
            self._sync_power_note(error)
            return
        hotkeys.remember_current({"总开关键": power.hotkey()})
        power.set_hotkey(bind)
        self.power_bind.set_bind(bind)
        self._sync_power_note(note or "", warn=bool(note))
        self.power_hotkey_changed.emit()
        # 总开关键也是保留键，脚本热键要让位
        self._sync_reserved_hotkeys()

    # ------------------------------------------------------------------
    # 全局急停键 & 提示开关
    # ------------------------------------------------------------------
    def _sync_estop_note(self, message: str = "", warn: bool = False) -> None:
        if not hasattr(self, "estop_note"):
            return
        if message:
            color = theme.WARN if warn else theme.DANGER
            self.estop_note.setText(f'<span style="color:{color};">{i18n.t(message)}</span>')
            return
        eb = estop.hotkey()
        self.estop_note.setText(i18n.t(
            f"当前急停键 {eb.label}：在任意软件前台按下立即全停；录制宏时自动跳过这一键"))

    def _on_estop_bind(self, bind) -> None:
        error = hotkeys.conflicts(bind, "急停键")
        note = hotkeys.warning(bind, "急停键")
        if error:
            self.estop_bind.set_bind(estop.hotkey())
            self._sync_estop_note(error)
            return
        hotkeys.remember_current({"急停键": estop.hotkey()})
        estop.set_hotkey(bind)
        self.estop_bind.set_bind(bind)
        self._sync_estop_note(note or "", warn=bool(note))
        self.estop_hotkey_changed.emit()
        self._sync_reserved_hotkeys()

    def _on_power_hint_enabled(self, on: bool) -> None:
        power.set_hint_enabled(bool(on))

    def _on_estop_hint_enabled(self, on: bool) -> None:
        estop.set_hint_enabled(bool(on))

    def _sync_reserved_hotkeys(self) -> None:
        win = self.window()
        # 顶层独立运行时 self.window() 返回自身，必须排除自身防止无限递归
        if win is not None and win is not self and hasattr(win, "_sync_reserved_hotkeys"):
            win._sync_reserved_hotkeys()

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

    def _on_autostart_toggled(self, on: bool) -> None:
        """写 HKCU Run 项；失败就把开关拨回去，别留下假状态。"""
        if not autostart.set_enabled(bool(on)):
            self.sw_autostart.blockSignals(True)
            self.sw_autostart.setChecked(not bool(on), animate=True)
            self.sw_autostart.blockSignals(False)

    def _on_tray_hint_enabled(self, on: bool) -> None:
        config.put("tray_hint_enabled", bool(on))

    def _on_tray_hint_seconds(self, value: float) -> None:
        config.put("tray_hint_seconds", int(max(1, min(30, round(float(value))))))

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
        known: set[str] = set()
        for b in getattr(self, "_accent_dots", []):
            value = str(b.property("accent") or "").lower()
            known.add(value)
            color = value if value else theme.INSET
            edge = color if value else theme.LINE2
            b.setStyleSheet(
                f"QPushButton{{background:{color}; border:2px solid {edge};"
                "border-radius:8px; min-width:26px; min-height:26px;}"
                f"QPushButton:hover{{border:2px solid {theme.TEXT};}}"
            )
            if value == cur:
                b.setStyleSheet(
                    f"QPushButton{{background:{color}; border:2px solid {theme.TEXT};"
                    "border-radius:8px; min-width:26px; min-height:26px;}")
        # 用户从系统调色盘选了一个自定义色：把「自定义…」描成选中态，
        # 否则预设圆点里没有任何一个是亮的，看不出当前主色在哪。
        pick = getattr(self, "_btn_pick", None)
        if pick is not None:
            custom = bool(cur) and cur not in known
            pick.setStyleSheet(
                f"QPushButton{{background:{theme.CARD2}; color:{theme.TEXT};"
                f"border:1px solid {theme.ACCENT if custom else theme.LINE2};"
                "border-radius:8px; font-size:12px; padding:0 12px;}"
                f"QPushButton:hover{{background:{theme.HOVER};}}"
            )

    def _on_sound_toggled(self, on: bool) -> None:
        self._save("sound", on)
        self.vol.setEnabled(on)
        if on:
            feedback.play("start")

    def resizeEvent(self, e):
        """窄窗口下改成上下单列；色卡也按宽度在 9 列 / 5 列之间重排。"""
        super().resizeEvent(e)
        self._reflow_themes(9 if self.width() >= 900 else 5)
        self._apply_runtime_narrow(self.width() < 900)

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
