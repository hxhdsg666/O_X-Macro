# -*- coding: utf-8 -*-
"""主窗口：无边框外壳 + 侧栏导航 + 顶部标题条 + 状态栏。

切换主题时会整体重建界面（见 rebuild）：所有控件的内联配色都是
在构造时从 theme 读出来的，重建是让它们更新最省事也最可靠的方式。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction, QActionGroup, QColor, QIcon, QKeySequence, QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QGraphicsOpacityEffect, QMenu,
    QSystemTrayIcon,
    QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizeGrip, QStackedWidget,
    QSizePolicy, QVBoxLayout, QWidget,
)

from . import __app_name__, __release_name__, __version__, config, i18n, icons, motion, theme
from .core import backup, estop, feedback, hotkeys, power, qtguard, unified
from .core import wallpaper as wallpaper_core
from .core.recorder import BindWatcher
from .core.keys import KeyBind
from .dialogs import CornerNotice, Toast, TrayHint
from .wallpaper_view import WallpaperLayer
from .pages._common import mono
from .pages.page_ai import AIPage
from .pages.page_clicker import ClickerPage
from .pages.page_macro import MacroPage
from .pages.page_scripts import ScriptsPage
from .pages.page_settings import SettingsPage
from .power_switch import PowerSwitch
from .widgets import BrandLogo, NavItem, WindowTitleBar, WinButton


class WorkspaceWindow(QWidget):
    """多开工作区：一个独立的完整功能页窗口，拥有自己的引擎与状态。"""

    closed = Signal(int)

    def __init__(self, main, wid: int, index: int, title: str, content: QWidget, page: QWidget):
        super().__init__(None)
        self._main = main
        self.wid = wid
        self.index = index
        self.page = page
        self.setWindowTitle(f"{title} #{wid} · {__app_name__}")
        self._title_key = title
        self._title_num = wid
        self.setWindowIcon(icons.brand_icon())
        self.setStyleSheet(theme.qss())
        self.setMinimumSize(720, 520)
        self.resize(960, 720)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        bar = QWidget()
        bar.setObjectName("WorkspaceBar")
        bar.setFixedHeight(42)
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(14, 0, 10, 0)
        bh.setSpacing(8)
        lab = QLabel(f"{title} #{wid}")
        lab.setProperty("ws_role", "title")
        lab.setStyleSheet(
            f"color:{theme.TEXT}; font-size:14px; font-weight:700; background:transparent;")
        bh.addWidget(lab)
        self.lb_status = QLabel(i18n.t("空闲"))
        self.lb_status.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:11px; background:transparent;")
        bh.addWidget(self.lb_status)
        bh.addStretch(1)
        hint = QLabel(i18n.t("独立运行 · 全局热键由主窗管理"))
        hint.setProperty("ws_role", "hint")
        hint.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        bh.addWidget(hint)
        self.btn_top = QPushButton(i18n.t("置顶"))
        self.btn_top.setCheckable(True)
        self.btn_top.setCursor(Qt.PointingHandCursor)
        self.btn_top.setProperty("compact", True)
        self.btn_top.toggled.connect(self._on_top)
        self.btn_close = QPushButton(i18n.t("关闭窗口"))
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setProperty("compact", True)
        self.btn_close.clicked.connect(self.close)
        bh.addWidget(self.btn_top)
        bh.addWidget(self.btn_close)
        root.addWidget(bar)
        root.addWidget(content, 1)

    def retranslate(self) -> None:
        """语言切换后重翻独立窗口的固定文案（主窗 rebuild 不会经过这里）。"""
        title = i18n.t(self._title_key)
        self.setWindowTitle(f"{title} #{self._title_num} · {__app_name__}")
        for lab in self.findChildren(QLabel):
            if lab is self.lb_status:
                self.lb_status.setText(i18n.t(self.lb_status.text()))
            elif lab.property("ws_role") == "title":
                lab.setText(f"{title} #{self._title_num}")
            elif lab.property("ws_role") == "hint":
                lab.setText(i18n.t("独立运行 · 全局热键由主窗管理"))
        self.btn_top.setText(i18n.t("置顶"))
        self.btn_close.setText(i18n.t("关闭窗口"))

    def set_status(self, text: str, active: bool = False) -> None:
        self.lb_status.setText(i18n.t(str(text)) if text else i18n.t("空闲"))
        self.lb_status.setStyleSheet(
            f"color:{theme.ACCENT if active else theme.TEXT2}; font-size:11px; background:transparent;")
        motion.flash(self.lb_status)

    def _on_top(self, on: bool) -> None:
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(on))
        self.show()

    def closeEvent(self, e):
        self.closed.emit(self.wid)
        try:
            if hasattr(self.page, "shutdown"):
                self.page.shutdown()
        except Exception:
            pass
        super().closeEvent(e)

# 页面元信息：key -> (标题, 副标题)
PAGES = [
    ("clicker", "连点器", "毫秒级点击引擎 · 支持随机波动与热键触发"),
    ("macro", "宏录制", "录制鼠标键盘操作 · 按原始节奏回放"),
    ("scripts", "脚本库", "管理本地宏脚本 · 全部存储在本机"),
    ("settings", "设置", "外观、热键与运行选项"),
    ("ai", "AI 宏", "用自然语言生成宏脚本 · 结合本机环境与当前画面"),
]

NAV_EMOJI = {"clicker": "⚡", "macro": "🎬", "scripts": "📚",
             "settings": "⚙️", "ai": "✨"}
# 侧栏导航统一用矢量图标（与表单/按钮同一套线条语言，不依赖系统 emoji 字体）
NAV_ICON = {"clicker": "bolt", "macro": "macro", "scripts": "library",
            "settings": "sliders", "ai": "sparkle"}


def chat_veil_alpha(veil) -> int:
    """chatVeil(0~100) → 对话区薄纱的 0~255 不透明度。

    线性映射 0~100% 会让文字直接浮在壁纸上（用户报的「白边」），所以
    固定压到 72%~100%：拉到底仍是一张能读清字的卡片。抽成纯函数便于
    回归直接验证映射，不用靠截图像素（采样点落在卡片上会误导）。
    """
    value = int(max(0, min(100, float(veil or 0))))
    return int(255 * (0.72 + 0.28 * (value / 100.0)))


class MainWindow(QWidget):
    TITLE = "huXuh's Macro"

    # 首屏真正画出来时发一次：启动动画层靠它决定何时开始劈砍收尾
    first_ready = Signal()

    def __init__(self):
        super().__init__()
        # 英文模式在构造期被问上万次（每个 ChildAdded 都要判断），
        # 直接缓存成布尔，别每次都穿到 config.get / i18n.language。
        self._en = i18n.is_en()
        self.setWindowTitle(self.TITLE)
        self.setWindowIcon(icons.brand_icon())
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        if config.get("on_top", False):
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        # 中文模式下不挂全局事件过滤器：它会对应用里每一个事件都回调一次
        # Python（构造一个页面就被调用上万次，拖慢切页与动画）。
        # 只有英文模式需要它兜底翻译运行期动态创建的控件。
        self._i18n_filter_on = False
        self._sync_i18n_filter()
        self._fit_to_screen()

        theme.set_theme(config.get("theme", theme.THEMES[0].key))
        theme.set_custom_accent(str(config.get("accent") or ""))
        # 样式只作用在主窗口上，不设到 QApplication：
        # app.setStyleSheet 会遍历应用里所有控件重算样式（实测 1~4 秒），
        # 切主题时这一步就是"点一下卡几秒"的主因。
        # 主窗口是唯一的顶层窗体，所有页面都在它下面，效果完全一致。
        self.setStyleSheet(theme.qss())

        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._root: QWidget | None = None
        self._fade_overlay: QLabel | None = None
        self._fade_effect: QGraphicsOpacityEffect | None = None
        self._fade_anim: QPropertyAnimation | None = None
        self._new_fade_effect: QGraphicsOpacityEffect | None = None
        self._new_fade_anim: QPropertyAnimation | None = None
        self._theme_switching = False
        self._theme_accent_only = False   # 分帧重建时「仅改强调色、不切主题」
        # 真正退出的意图标记：托盘「退出」会先置 True 再 close()。
        # 否则 closeEvent 会把每一次关闭都当成「收进托盘」，进程永远退不掉。
        self._quitting = False
        self._workspaces: dict[int, WorkspaceWindow] = {}
        self._ws_seq = 0
        self._multi_menu: QMenu | None = None
        self._tray_hint = None
        self._corner_notice: CornerNotice | None = None

        # 壁纸层：直接挂在 MainWindow 上而不是 Root 里，这样换肤重建
        # Root / 各页面时它不会被销毁，播放状态也不中断。
        self.wallpaper = WallpaperLayer(self)
        self.wallpaper.error.connect(
            lambda msg: self._toast_msg(msg, "error"))

        self._build_ui()
        # 首屏也翻一遍：侧栏 / 状态栏这类控件不在任何「页」里，
        # 切页时只翻当前页会漏掉它们。
        self._translate_tree(self)
        self._build_tray()
        self._bind_shortcuts()
        self._switch_page(0)
        # 启动即应用壁纸（配置里开着就恢复）
        qtguard.after(0, self._apply_wallpaper, self)

        # 统一触发与应急恢复都是"窗口之外"的能力：挂在主窗上，
        # 页面重建（换主题）时不会被销毁
        self._toast: Toast | None = None
        self._build_guards()
        # 启动体检：配置里早就有撞键的话，别让用户按下去才发现
        qtguard.after(400, self._warn_hotkey_conflicts, self)

    def _sync_i18n_filter(self) -> None:
        """按当前语言挂/摘应用级事件过滤器（英文才需要兜底翻译）。"""
        app = QApplication.instance()
        if app is None:
            return
        want = bool(getattr(self, "_en", False))
        if want and not self._i18n_filter_on:
            app.installEventFilter(self)
            self._i18n_filter_on = True
        elif not want and self._i18n_filter_on:
            app.removeEventFilter(self)
            self._i18n_filter_on = False

    def eventFilter(self, obj, event):
        """轻量事件过滤。

        以前每个 ChildAdded 都查一次 cursor().shape()（会触发整棵控件树
        的样式重算），构造 AI 页几百个控件时切页要 12 秒。
        手型光标改由全局 QSS 统一设置，这里只在英文模式下做一次性翻译。

        注意这里**不能**用「翻过了」布尔标记：QLabel("") 这种空文案在
        构造时就被标记过了，之后 _sync_power_label 再填「已开启」就永远
        不会再翻 —— 侧栏那个「Master Switch 已关闭」半中半英就是这么来的。
        改成记「上次翻译后的文本」，文本一变就会重翻。
        """
        if event.type() == QEvent.ChildAdded and self._en:
            child = event.child()
            if isinstance(child, (QLabel, QAbstractButton)):
                try:
                    txt = child.text()
                    new = i18n.t(txt)
                    if new != txt:
                        child.setText(new)
                    child.setProperty(self._I18N_OUT, new)
                except Exception:
                    pass
        return super().eventFilter(obj, event)

    def _warn_hotkey_conflicts(self) -> None:
        try:
            problems = hotkeys.audit()
        except Exception:
            return
        if problems:
            self._toast_msg("热键冲突：" + problems[0] + " · 到「设置 / 宏录制」改键", "error")

    # ------------------------------------------------------------------
    # 系统托盘
    # ------------------------------------------------------------------
    def _build_tray(self) -> None:
        """托盘图标：双击恢复，右键菜单可切总开关 / 语言 / 退出。

        图标始终常驻（恢复窗口后不隐藏），否则用户下次点最小化时
        托盘里找不到图标，看起来像"运行时无托盘"。
        """
        self.tray = None
        self._tray_menu = None
        self._lang_group = None
        try:
            icon = icons.brand_icon()
            self.tray = QSystemTrayIcon(icon, self)
            self._rebuild_tray_menu()
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()
        except Exception:
            self.tray = None

    def _rebuild_tray_menu(self) -> None:
        """按当前语言重建托盘右键菜单。

        QAction 的文案不会跟着 i18n 自动变，切语言后必须重建；
        顺手把「总开关」做成能直接点的项 —— 收进托盘时最常用的就是它。
        """
        if self.tray is None:
            return
        en = i18n.is_en()
        menu = QMenu(self)

        act_show = menu.addAction("Show Window" if en else "显示主窗口")
        act_show.triggered.connect(self._restore_from_tray)

        menu.addSeparator()

        on = power.on()
        # 用括号而不是「· 已开启」：QMenu 是顶层窗口，走的是系统默认字体，
        # 某些字体缺 U+00B7 这个间隔号，会渲染成一个方块。
        if en:
            label = "Master Switch (ON)" if on else "Master Switch (OFF)"
        else:
            label = "总开关（已开启）" if on else "总开关（已关闭）"
        act_power = menu.addAction(label)
        # 不做成 checkable：文案里已经有 · ON / · OFF，
        # 再加一个勾选框是同一个信息说两遍。
        act_power.triggered.connect(self._toggle_power_from_tray)

        # 并联支路子菜单：收在托盘里也能单独开关某一路，防止误触
        branch_menu = menu.addMenu("支路开关" if not en else "Branch Switches")
        for key in power.BRANCHES:
            label = i18n.t(power.BRANCH_LABELS[key]) if not en else {
                "clicker": "Clicker branch",
                "macro": "Macro branch",
                "scripts": "Scripts branch",
                "unified": "Unified trigger",
            }[key]
            act_br = branch_menu.addAction(label)
            act_br.setCheckable(True)
            act_br.setChecked(power.branch_on(key))
            act_br.triggered.connect(
                lambda checked=False, k=key: self._on_branch_toggled_from_tray(k, checked))
        branch_menu.setStyleSheet(menu.styleSheet())

        menu.addSeparator()

        lang_menu = menu.addMenu("Language" if en else "界面语言")
        group = QActionGroup(self)
        group.setExclusive(True)
        cur = i18n.language()
        for text, code in (("中文", "zh"), ("English", "en")):
            act = lang_menu.addAction(text)
            act.setCheckable(True)
            act.setChecked(cur == code)
            act.triggered.connect(
                lambda _checked=False, c=code: self._set_lang_from_tray(c))
            group.addAction(act)
        self._lang_group = group      # 局部变量会被回收，勾选态就没了

        menu.addSeparator()
        act_quit = menu.addAction("Quit" if en else "退出")
        act_quit.triggered.connect(self._quit_from_tray)

        self._tray_menu = menu
        # 托盘菜单是顶层窗口，主窗口的样式表管不到它。
        # 不设样式的话，深色主题下会弹出一个系统白的菜单，很跳。
        menu.setStyleSheet(
            f"QMenu{{background:{theme.CARD2}; color:{theme.TEXT};"
            f" border:1px solid {theme.LINE2}; border-radius:10px;"
            f" padding:6px;}}"
            f"QMenu::item{{padding:7px 30px 7px 16px; border-radius:6px;"
            f" background:transparent;}}"
            f"QMenu::item:selected{{background:{theme.ACCENT_SOFT};"
            f" color:{theme.TEXT};}}"
            f"QMenu::separator{{height:1px; background:{theme.LINE};"
            f" margin:5px 8px;}}"
            f"QMenu::indicator{{width:14px; height:14px;"
            f" margin-left:6px;}}"
            f"QMenu::right-arrow{{width:8px; height:8px;"
            f" margin-right:8px;}}")
        self.tray.setContextMenu(menu)
        self.tray.setToolTip(self.TITLE)

    def _toggle_power_from_tray(self) -> None:
        """托盘里点总开关：走和侧栏开关同一条路径，行为完全一致。

        注意 PowerSwitch 是自绘控件（继承 QWidget，不是 QAbstractButton），
        没有 setChecked；状态入口叫 set_on(on, emit=)，只有 emit=True
        才会发出 toggled 让主窗口真正去停任务。
        """
        target = not power.on()
        sw = getattr(self, "power_switch", None)
        if sw is not None:
            try:
                sw.set_on(target, emit=True)
            except Exception:
                sw = None
        if power.on() != target:      # 开关没接上时兜底
            self._on_power_toggled(target)
        self._rebuild_tray_menu()

    def _set_lang_from_tray(self, code: str) -> None:
        """托盘里切语言：分帧重建界面后菜单也要重建，否则菜单还是旧语言。"""
        if i18n.language() == code:
            return
        i18n.set_language(code)
        self.rebuild_animated()
        self._rebuild_tray_menu()
        self._toast_msg("界面语言已切换为 English" if code == "en"
                        else "界面语言已切换为中文")

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        hint = getattr(self, "_tray_hint", None)
        if hint is not None:
            hint.hide()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        # 托盘图标常驻，下一次最小化还要用它；不在这里 hide()

    def _quit_from_tray(self) -> None:
        # 显式退出：先置标记，closeEvent 才不会又把它收进托盘。
        self._quitting = True
        hint = getattr(self, "_tray_hint", None)
        if hint is not None:
            hint.hide()
        if self.tray is not None:
            self.tray.hide()
        self.close()

    def _tray_notify(self, title: str, body: str) -> None:
        """窗口在托盘里时用系统气泡提示 —— toast 挂在隐藏窗口上等于没说。"""
        if self.tray is None:
            return
        try:
            self.tray.showMessage(title, body,
                                  QSystemTrayIcon.Information, 2200)
        except Exception:
            pass

    def _minimize_to_tray(self) -> None:
        if self.tray is None:
            self.showMinimized()
            return
        self.tray.show()
        self.hide()
        # 自绘小窗代替系统 Toast：说明去哪恢复，并给一个红叉直接完全退出
        self._show_tray_hint()

    def _show_tray_hint(self) -> None:
        if not bool(config.get("tray_hint_enabled", True)):
            return
        hint = getattr(self, "_tray_hint", None)
        if hint is None:
            hint = TrayHint()
            hint.restore_requested.connect(self._restore_from_tray)
            hint.quit_requested.connect(self._quit_from_tray)
            self._tray_hint = hint
        hint.popup(float(config.get("tray_hint_seconds", 4) or 4))

    # ------------------------------------------------------------------
    # 统一触发 / 应急恢复
    # ------------------------------------------------------------------
    def _build_guards(self) -> None:
        self._uni_watcher = BindWatcher({"start": unified.start()})
        self._uni_watcher.matched.connect(self._on_unified_press)
        self._uni_watcher.released.connect(self._on_unified_release)
        self._uni_watcher.set_enabled(unified.enabled())
        try:
            self._uni_watcher.start()
        except Exception:
            pass

        # 总开关热键常驻监听：关掉总开关时其它开始键都失效，但这一把必须
        # 还能按下去重新打开，否则用户就得回到窗口点开关（收进托盘时更麻烦）。
        # 只在「绑定新键」的捕获期间临时停一下，避免按下去就误触发。
        self._power_watcher = BindWatcher({"power": power.hotkey()})
        self._power_watcher.matched.connect(self._on_power_hotkey)
        try:
            self._power_watcher.start()
        except Exception:
            pass

        self._rescue = backup.RescueHotkey(self)
        self._rescue.triggered.connect(self._on_rescue)
        self._rescue.start()

        # 全局急停（默认 Esc，可在设置里改绑）：常驻全局监听，无论在哪个软件
        # 前台、哪一页在跑都能立刻全停。主窗前台也由它处理，不再另挂重复 QShortcut。
        self._estop_watcher = BindWatcher({"estop": estop.hotkey()})
        self._estop_watcher.matched.connect(lambda _name: self._global_estop())
        try:
            self._estop_watcher.start()
        except Exception:                       # noqa: BLE001
            pass

        # 支路/总开关外部变化（托盘、设置页、热键）统一同步主窗开关、统一触发监听与托盘菜单
        power.branch_signal().connect(self._on_branch_changed)
        power.changed_signal().connect(self._on_power_signal_sync)

    def _on_branch_toggled_from_tray(self, part: str, on: bool) -> None:
        if part == "unified" and on:
            sp = self.__dict__.get("page_settings")
            if sp is not None:
                # 走设置页同一套键位冲突 / 左键风险确认，失败会自动拨回
                sp._on_unified_enabled(True)
                self._sync_unified()
                self._rebuild_tray_menu()
                return
        power.set_branch_on(part, on)
        if part == "unified":
            self._sync_unified()
        self._rebuild_tray_menu()

    def _on_branch_changed(self, part: str, _state: bool) -> None:
        if part == "unified":
            self._sync_unified()
        if getattr(self, "tray", None) is not None:
            self._rebuild_tray_menu()

    def _on_power_signal_sync(self, on: bool) -> None:
        sw = getattr(self, "power_switch", None)
        if sw is not None:
            try:
                sw.set_on(on, emit=False)
            except RuntimeError:
                pass
        self._sync_power_label(on)
        if getattr(self, "tray", None) is not None:
            self._rebuild_tray_menu()

    def _sync_unified(self) -> None:
        if not hasattr(self, "_uni_watcher"):
            return
        self._uni_watcher.set_binds({"start": unified.start()})
        self._uni_watcher.set_enabled(unified.enabled())
        # 总开关键位也重新挂上（设置页改键后走这里同步）
        self._sync_power_hotkey()
        # 统一触发的键位优先，脚本热键要让位；只同步已建好的页面，不触发懒加载
        pm = self.__dict__.get("page_macro")
        if pm is not None:
            pm.refresh_macro_hotkeys()
        self._sync_reserved_hotkeys_safe()

    def _sync_power_hotkey(self) -> None:
        """总开关热键改绑后更新常驻监听；始终启用，不受开关状态影响。"""
        watcher = getattr(self, "_power_watcher", None)
        if watcher is not None:
            watcher.set_binds({"power": power.hotkey()})
        label = getattr(self, "power_key", None)
        if label is not None:
            try:
                label.setText(power.hotkey().label)
            except RuntimeError:
                pass

    def _on_power_hotkey(self) -> None:
        """按下总开关热键：翻转开关，走和面板开关完全一样的路径。"""
        self._on_power_toggled(not power.on())

    def _unified_running(self) -> bool:
        scope = unified.scope()
        clicker = unified.includes("clicker", scope) and self.page_clicker.is_running()
        macro = unified.includes("macro", scope) and self.page_macro.is_playing()
        return bool(clicker or macro)

    def _unified_paused(self) -> bool:
        scope = unified.scope()
        clicker = unified.includes("clicker", scope) and self.page_clicker.is_paused()
        macro = unified.includes("macro", scope) and self.page_macro.is_paused()
        return bool(clicker or macro)

    def _on_unified_press(self) -> None:
        if not power.can_run("unified"):
            return
        if unified.is_hold():
            if self._unified_paused():
                self._unified_resume()
            elif not self._unified_running():
                self._unified_start()
        elif self._unified_running():
            self._unified_stop()
        else:
            self._unified_start()

    def _on_unified_release(self) -> None:
        if unified.is_hold() and self._unified_running():
            self._unified_stop()

    def _unified_start(self) -> None:
        if not power.can_run("unified"):
            self._toast_msg(power.branch_blocked_reason("unified"), "error")
            return
        scope = unified.scope()
        want_ck = unified.includes("clicker", scope)
        want_mc = unified.includes("macro", scope)
        ck_ok = power.can_run("clicker")
        mc_ok = power.can_run("macro")
        started = False
        if want_ck and ck_ok and not self.page_clicker.is_running():
            self.page_clicker.soft_start()
            started = started or self.page_clicker.is_running()
        if want_mc and mc_ok and not self.page_macro.is_playing():
            self.page_macro.soft_start()
            started = started or self.page_macro.is_playing()
        if started:
            self._set_state("统一触发", True)
        else:
            skipped = []
            if want_ck and not ck_ok:
                skipped.append(i18n.t(power.BRANCH_LABELS["clicker"]))
            if want_mc and not mc_ok:
                skipped.append(i18n.t(power.BRANCH_LABELS["macro"]))
            if skipped:
                sep = "、 " if not i18n.is_en() else ", "
                self._toast_msg(i18n.t("支路已关闭，统一触发已跳过：") + sep.join(skipped), "warn")
            else:
                self._toast_msg("没启动起来，看看对应页面的提示", "error")

    def _unified_resume(self) -> None:
        """按住模式再按：把暂停的模块接回断点（跳过支路已关闭的模块）。"""
        if not power.can_run("unified"):
            return
        scope = unified.scope()
        if unified.includes("clicker", scope) and power.can_run("clicker") and self.page_clicker.is_paused():
            self.page_clicker.soft_start()
        if unified.includes("macro", scope) and power.can_run("macro") and self.page_macro.is_paused():
            self.page_macro.soft_start()
        if self._unified_running():
            self._set_state("统一触发", True)

    def _unified_stop(self) -> None:
        scope = unified.scope()
        resume = unified.mode() == "resume"
        if unified.includes("clicker", scope):
            self.page_clicker.soft_stop(resume)
        if unified.includes("macro", scope):
            self.page_macro.soft_stop(resume)

    def _sync_estop_hotkey(self) -> None:
        """急停键改绑后更新常驻全局监听，并刷新脚本库保留热键（不懒加载页面）。"""
        watcher = getattr(self, "_estop_watcher", None)
        if watcher is not None:
            watcher.set_binds({"estop": estop.hotkey()})
            watcher.set_enabled(True)
        self._sync_reserved_hotkeys_safe()

    def _sync_reserved_hotkeys_safe(self) -> None:
        """只同步已经建好的页面，避免在信号回调里触发 __getattr__ 懒加载整页。"""
        pm = self.__dict__.get("page_macro")
        ps = self.__dict__.get("page_scripts")
        if pm is not None and ps is not None:
            try:
                ps.set_reserved_hotkeys(pm.reserved_tokens())
            except Exception:
                pass

    def _on_guard_capture(self, on: bool) -> None:
        """任意「绑定键位」捕获期间，临时让开常驻的总开关与急停监听。

        只动这两个 watcher，不调 _on_unified_capture，避免宏页/连点页捕获
        信号进来时重复调用它们自己的 _suspend_watchers 造成状态打架。
        """
        for attr in ("_power_watcher", "_estop_watcher"):
            w = getattr(self, attr, None)
            if w is not None:
                try:
                    w.set_enabled(not on)
                except Exception:
                    pass

    def _on_unified_capture(self, on: bool) -> None:
        """绑定新键时先把全局监听都停一下，免得按下即触发。"""
        self._uni_watcher.set_enabled(not on and unified.enabled())
        # 总开关与急停监听常驻，但捕获键位时必须让开
        self._on_guard_capture(on)
        if on:
            self.page_macro._suspend_watchers()
            self.page_clicker.watcher.set_enabled(False)
        else:
            self.page_macro._resume_watchers()
            self.page_clicker.watcher.set_enabled(True)

    def _sync_power_label(self, on: bool) -> None:
        if not hasattr(self, "power_state"):
            return
        # 走 i18n.t：这个 label 的文本是构造后才填进去的，
        # 控件树遍历那次翻不到它（详见 eventFilter 的注释）。
        self.power_state.setText(i18n.t("已开启" if on else "已关闭"))
        self.power_state.setStyleSheet(
            f"color:{theme.ACCENT if on else theme.TEXT3};"
            "font-size:11px; font-weight:700; background:transparent; border:none;")

    def _on_power_toggled(self, on: bool) -> None:
        """总开关：关掉立刻停掉正在跑的东西，并让所有开始键失效。"""
        power.set_on(on)
        sw = getattr(self, "power_switch", None)
        if sw is not None:
            try:
                sw.set_on(on, emit=False)
            except RuntimeError:
                pass
        self._sync_power_label(on)
        if not on:
            # 正在跑的必须马上停：关开关的语义就是"现在别动了"
            # 只停已经建好的页面。这里绝不能走 self.page_xxx 的懒加载：
            # 在鼠标释放事件里现建三页控件/监听线程曾把 python314.dll 直接打崩。
            for name, method in (("page_macro", "stop_all"),
                                 ("page_clicker", "stop"),
                                 ("page_scripts", "stop_playback")):
                target = self.__dict__.get(name)
                fn = getattr(target, method, None) if target is not None else None
                try:
                    if fn is not None:
                        fn()
                except Exception:
                    pass
            title, msg, kind = "总开关已关闭", "所有开始键暂停，停止键仍可用", "warn"
        else:
            title, msg, kind = "总开关已开启", "开始键恢复可用", "ok"
        # 提示统一走与「最小化到托盘」同款的右下角自绘小窗：贴在屏幕右下角、
        # 不抢焦点、按设置秒数自动收起。设置里关掉「总开关提示」就完全不弹。
        if power.hint_enabled():
            self._show_corner_notice(title, msg, kind)

    def _on_rescue(self) -> None:
        """全局 Alt+回车。只在真的有东西在跑时才响应 ——
        平时在输入框里按 Alt+回车 不该把配置换掉。"""
        busy = (self.page_macro.is_playing()
                or self.page_macro.recorder.is_recording()
                or self.page_clicker.is_running()
                or self.page_scripts.is_playing())
        if not busy:
            # 以前这里直接 return，用户按了完全没反应，以为热键坏了
            self._toast_msg("Alt+Enter 已收到，但当前没有运行中的任务", "hint")
            return
        self._toast_msg("Alt+Enter 应急恢复：正在停止任务并还原备份", "hint")
        self._restore_backup()

    def _restore_backup(self) -> None:
        """Alt + 回车 / 设置页按钮：停掉一切 → 写回备份 → 重建界面。"""
        # 先把还在跑的东西停掉，再动配置文件
        for stop in (self.page_macro.stop_all, self.page_clicker.emergency_stop,
                     self.page_scripts.stop_playback):
            try:
                stop()
            except Exception:
                pass

        payload = backup.restore()
        if payload is None:
            self._toast_msg("没有可恢复的备份", "error")
            return

        feedback.reload()
        theme.set_theme(config.get("theme", theme.THEMES[0].key))
        theme.set_custom_accent(str(config.get("accent") or ""))
        # 不再 app.setStyleSheet：那是全应用重算样式（1~4 秒）。样式只挂在
        # 主窗口上，rebuild() 里会重新 setStyleSheet。
        self.rebuild()
        self._sync_unified()
        self._switch_page(3)
        self._set_state("已恢复", True)
        stamp = str(payload.get("created") or "").replace("T", " ")
        self._toast_msg(f"已恢复到 {stamp or '上一次'} 的配置")

    def _toast_msg(self, text: str, kind: str = "ok") -> None:
        text = i18n.t(text)
        if self._toast is None:
            self._toast = Toast(self)
        self._toast.show_message(text, kind)

    def _show_corner_notice(self, title: str, body: str, kind: str = "ok") -> None:
        """弹与最小化提示同款的右下角小窗（单例复用，绝不抢焦点、不崩主流程）。"""
        try:
            notice = getattr(self, "_corner_notice", None)
            if notice is None:
                notice = CornerNotice()
                self._corner_notice = notice
            seconds = float(config.get("tray_hint_seconds", 4) or 4)
            notice.popup(title, body, kind=kind, seconds=seconds)
        except Exception:
            pass

    def closeEvent(self, e):
        # 默认「点右上角 ✕ 收进托盘」：这工具是常驻型的，误关一次就得重开，
        # 而托盘图标一直都在，收起来比退出更符合预期。
        # 真正的退出只有两条路：托盘菜单「退出」，或设置里关掉「关闭到托盘」。
        # 系统关机 / 注销时不能拦 —— 那时 quit 是外部发起的，必须放行。
        quitting = (getattr(self, "_quitting", False)
                    or QApplication.closingDown()
                    or QApplication.instance() is None)
        if not quitting and config.get("minimize_to_tray", True):
            e.ignore()
            self._minimize_to_tray()
            return
        if quitting:
            self.close_all_workspaces()
        hint = getattr(self, "_tray_hint", None)
        if hint is not None:
            hint.hide()
        cnotice = getattr(self, "_corner_notice", None)
        if cnotice is not None:
            try:
                cnotice.hide()
            except Exception:
                pass
        # 关窗时必须把各页的引擎 / 录制器 / 浮条一起收掉。
        # 以前只停了主窗自己的两个监听：录制中关窗会留下一个可见的 HUD 顶层窗口，
        # Qt 认为还有窗口开着，进程就带着全局监听在后台继续跑。
        # 用 __dict__ 而不是 getattr：后者会触发懒加载，关窗时
        # 反而把没打开过的页都构造一遍。
        for fn in (getattr(self.__dict__.get("page_macro"), "stop_all", None),
                   getattr(self.__dict__.get("page_clicker"), "emergency_stop", None),
                   getattr(self.__dict__.get("page_scripts"), "stop_playback", None)):
            if fn is not None:
                try:
                    fn()
                except Exception:
                    pass
        for page in ("page_clicker", "page_macro", "page_scripts", "page_ai"):
            target = self.__dict__.get(page)
            if target is not None and hasattr(target, "shutdown"):
                try:
                    target.shutdown()
                except Exception:
                    pass
        for fn in (getattr(self, "_uni_watcher", None),
                   getattr(self, "_power_watcher", None),
                   getattr(self, "_estop_watcher", None),
                   getattr(self, "_rescue", None)):
            if fn is not None:
                try:
                    fn.stop()
                except Exception:
                    pass
        # 配置是合并写盘的（150ms 攒一次），关窗前必须把排队中的改动落盘，
        # 否则「刚改的设置 / 刚切的语言」下次启动就没了。
        try:
            config.flush()
        except Exception:
            pass
        super().closeEvent(e)
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _fit_to_screen(self) -> None:
        """按屏幕可用区域决定初始尺寸并居中，绝不让窗口撑出屏幕。"""
        screen = QApplication.primaryScreen()
        if screen is None:
            self.setMinimumSize(760, 520)
            self.resize(1240, 820)
            return

        avail = screen.availableGeometry()
        # 最小尺寸也不能大过屏幕，否则小屏上会被强行撑出边界
        # 最小宽度必须低于紧凑侧栏的断点，否则 1000px 以下根本无法触发折叠。
        min_w = max(560, min(760, avail.width() - 24))
        min_h = max(460, min(560, avail.height() - 24))
        self.setMinimumSize(min_w, min_h)

        w = max(min_w, min(1240, avail.width() - 72))
        h = max(min_h, min(880, avail.height() - 96))
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w) // 2,
                  avail.y() + (avail.height() - h) // 2)

    # ------------------------------------------------------------------
    # 整体结构
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self._scroll_layouts = []
        root = QWidget()
        root.setObjectName("Root")
        root.setAttribute(Qt.WA_StyledBackground, True)
        self._outer.addWidget(root)
        self._root = root

        # 顶栏画廊：品牌（用户照片）— 工作台导航 — 总开关 / 设置 / 窗口按钮。
        # 不再用左侧 236px 的常驻侧栏，内容横向多出 200px，页面也不像仪表盘模板。
        col = QVBoxLayout(root)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._build_topbar())
        col.addWidget(self._build_page_header())
        col.addWidget(self._build_stack(), 1)
        col.addWidget(self._build_statusbar())

        # 重建后外壳是全新的，折叠状态要重新套一遍
        self._compact = None
        self._apply_compact()
        self._sync_foot_keys()

    COMPACT_AT = 1120
    RAIL_AT = 780

    def _apply_compact(self) -> None:
        if not hasattr(self, "_topbar_lay"):
            return
        compact = self.width() < self.COMPACT_AT
        rail = self.width() <= self.RAIL_AT
        state = (compact, rail)
        if state == getattr(self, "_compact", None):
            return
        self._compact = state

        # 页面内容始终是一条左边缘（标题、卡片、状态栏共用它）。
        gutter = 24 if compact else 40
        header = getattr(self, "_header_v", None)
        if header is not None:
            header.setContentsMargins(gutter, 0, gutter, 10)
        for lay in getattr(self, "_scroll_layouts", []):
            lay.setContentsMargins(gutter, 0, gutter, 18 if compact else 24)
        top = getattr(self, "_topbar_lay", None)
        if top is not None:
            top.setContentsMargins(20 if compact else 28, 0, 8 if compact else 12, 0)
        status = getattr(self, "_status_lay", None)
        if status is not None:
            status.setContentsMargins(gutter, 0, 8 if compact else 12, 0)
        brand_text = getattr(self, "_brand_text", None)
        if brand_text is not None:
            brand_text.setVisible(not compact)
        for name in ("power_title", "power_state"):
            lbl = getattr(self, name, None)
            if lbl is not None:
                lbl.setVisible(not rail)
        brand_spacer = getattr(self, "_brand_spacer", None)
        if brand_spacer is not None:
            brand_spacer.setVisible(not compact)
        for b in self.nav_buttons:
            if b is not None:
                b.set_compact(rail)

    def rebuild(self) -> None:
        """同步重建整个界面并回到原来的页（兜底入口，日常走 rebuild_animated）。"""
        self._en = i18n.is_en()      # 语言可能刚被切过
        self._sync_i18n_filter()
        idx = self.stack.currentIndex() if hasattr(self, "stack") else 0
        # 旧页面持有全局监听线程，销毁前必须显式摘掉
        for page in ("page_clicker", "page_macro", "page_scripts", "page_ai"):
            target = self.__dict__.get(page)
            if target is not None and hasattr(target, "shutdown"):
                target.shutdown()
        old = self._root
        self._root = None
        # Root 换新对象了，QSS 缓存必须作废，否则 _apply_wallpaper 会以为
        # 「样式没变」而跳过设置，新 Root 就完全没有壁纸透出的底衬。
        self._wallpaper_css = None
        if old is not None:
            self._outer.removeWidget(old)
            old.setParent(None)
            old.deleteLater()
        self._build_ui()
        self._translate_tree(self)
        self._switch_page(idx)
        self._translate_tree(self)
        self._sync_unified()
        self._apply_wallpaper()           # Root 重建后恢复壁纸背景

    def rebuild_animated(self) -> None:
        """切语言后的重建：和换肤一样先定格旧画面、分帧重建再淡入。

        以前直接同步 rebuild()，整个界面要僵 0.5 秒；现在只重建当前页，
        其余页面仍是懒加载占位，切过去时才建。
        """
        self._en = i18n.is_en()
        self._sync_i18n_filter()
        self._begin_framed("plain", theme.CURRENT_KEY)

    # 翻译结果的指纹：记下「上次翻译后该控件显示的是什么」。
    # 下次遍历时当前文本若与指纹一致，说明没人改过它，翻译结果必然相同，
    # 直接跳过。切页时 1242 个控件里有 98% 命中这条捷径，
    # 全树翻译从 33ms 降到 2ms 以内。
    _I18N_OUT = "_ox_i18n_out"
    _I18N_TIP = "_ox_i18n_tip_out"

    def _translate_tree(self, widget: QWidget) -> None:
        """英文模式下遍历控件树翻译一次；中文模式不动，保持原文。

        之前只翻了 QLabel/QAbstractButton 的 text，于是占位符、tooltip、
        窗口标题、下拉选项全是中文残留——截图里「搜索名称 / 应用」就是
        其中一处。这里把界面上所有可能显示文字的属性一起过一遍。

        带指纹跳过：同一个控件只翻一次，除非它的文本被程序改过
        （状态行、进度、计数这类动态文案照常重翻）。
        """
        if not i18n.is_en():
            return
        from PySide6.QtWidgets import (
            QComboBox, QDialog, QGroupBox, QLineEdit, QTabWidget,
        )

        out_key, tip_key = self._I18N_OUT, self._I18N_TIP
        nodes = [widget] + list(widget.findChildren(QWidget))
        for w in nodes:
            try:
                tip = w.toolTip()
                if tip and w.property(tip_key) != tip:
                    new = i18n.t(tip)
                    if new != tip:
                        w.setToolTip(new)
                    w.setProperty(tip_key, new)
            except Exception:
                pass
            try:
                if isinstance(w, (QLabel, QAbstractButton)):
                    # 占位浮层有自己的翻译通道：它显示的可能是截断文本，
                    # 直接按 text 查词典翻不出来。交给 translate_hint 处理。
                    if w.property("_ox_no_i18n"):
                        continue
                    txt = w.text()
                    # 指纹命中：这条文本自上次翻译后没被动过，跳过
                    if w.property(out_key) == txt:
                        continue
                    new = i18n.t(txt)
                    if new != txt:
                        w.setText(new)
                    w.setProperty(out_key, new)
                elif isinstance(w, QLineEdit):
                    ph = w.placeholderText()
                    if ph:
                        new = i18n.t(ph)
                        if new != ph:
                            w.setPlaceholderText(new)
                elif isinstance(w, QGroupBox):
                    title = w.title()
                    new = i18n.t(title)
                    if new != title:
                        w.setTitle(new)
                elif isinstance(w, QTabWidget):
                    for i in range(w.count()):
                        tab = w.tabText(i)
                        new = i18n.t(tab)
                        if new != tab:
                            w.setTabText(i, new)
                elif isinstance(w, QDialog):
                    title = w.windowTitle()
                    new = i18n.t(title)
                    if new != title:
                        w.setWindowTitle(new)
                elif isinstance(w, QComboBox):
                    for i in range(w.count()):
                        item = w.itemText(i)
                        new = i18n.t(item)
                        if new != item:
                            w.setItemText(i, new)
            except Exception:
                pass
        # 对话框 / 独立窗口的标题不在控件树里，单独处理
        try:
            title = widget.windowTitle()
            if title:
                new = i18n.t(title)
                if new != title:
                    widget.setWindowTitle(new)
        except Exception:
            pass
        # 带专属翻译通道的控件（如聊天输入框的占位浮层）
        for w in nodes:
            fn = getattr(w, "translate_hint", None)
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # 换肤：旧画面定格 + 分帧重建 + 淡出
    # ------------------------------------------------------------------
    def _begin_framed(self, mode: str, theme_key: str = "") -> None:
        """启动一次分帧重建。mode: theme（换主题）/ accent（改强调色）/
        plain（切语言等纯重建，不动主题配置）。"""
        if getattr(self, "_theme_switching", False):
            if mode == "accent":
                self._pending_accent = theme_key
            return
        # 换肤/切语言时同步刷新多开窗口的样式
        self._refresh_workspaces()
        self._theme_switching = True
        self._theme_mode = mode
        self._theme_accent_only = (mode == "accent")
        self._theme_switching_to = theme_key or theme.CURRENT_KEY
        self._theme_index = self.stack.currentIndex() if hasattr(self, "stack") else 0
        self._theme_step = 0
        self._pending_accent = ""
        # 抓旧画面 + 盖住 + 换色放到下一帧：grab() 是同步渲染整窗，
        # 放在点击回调里会让"点下去"这一下明显发涩。
        QTimer.singleShot(0, self._theme_first_frame)

    def apply_theme(self, key: str) -> None:
        """切换主题：旧画面定格、分帧重建当前页、再淡出露出新界面。"""
        if key == theme.CURRENT_KEY or getattr(self, "_theme_switching", False):
            return
        self._begin_framed("theme", key)

    def apply_accent(self, color: str) -> None:
        """调色盘改主色：只换强调色一族，复用同一套分帧重建流程。"""
        color = str(color or "").strip()
        config.put("accent", color)
        theme.set_custom_accent(color)
        if getattr(self, "_theme_switching", False):
            # 上一轮重建还没结束：记下来，等它收尾后再补一轮，别丢掉这次改色
            self._pending_accent = color
            return
        self._begin_framed("accent", theme.CURRENT_KEY)

    def _theme_first_frame(self) -> None:
        """第一帧：抓旧画面并盖住。抓图单独占一帧，避免这一帧过长。"""
        try:
            old_pix = self.grab()
            self._theme_old_pix = old_pix
            self._show_fade_cover(old_pix)
        except Exception:
            self._theme_switching = False
            raise
        QTimer.singleShot(0, self._theme_next_frame)

    def _theme_next_frame(self) -> None:
        """每帧做一小步；帧末把事件循环还给系统，鼠标全程可动。"""
        try:
            step = self._theme_step
            self._theme_step += 1
            mode = getattr(self, "_theme_mode", "theme")

            if step == 0:
                # 先把旧控件树拆掉，再换样式：
                # setStyleSheet 会让窗口下所有控件重算样式，旧树还在时
                # 这一步要 119ms；树拆掉后只剩空壳，降到几毫秒。
                for page in ("page_clicker", "page_macro",
                             "page_scripts", "page_ai"):
                    target = self.__dict__.get(page)
                    if target is not None and hasattr(target, "shutdown"):
                        target.shutdown()
                old = self._root
                self._root = None
                self._wallpaper_css = None      # Root 换新，样式缓存作废
                if old is not None:
                    self._outer.removeWidget(old)
                    old.setParent(None)
                    old.deleteLater()
                if mode == "theme":
                    theme.set_theme(str(self._theme_switching_to))
                    config.put("theme", str(self._theme_switching_to))
                elif mode == "accent":
                    # 仅改强调色：re-publish 当前主题，让 set_custom_accent
                    # 覆盖到最新的 ACCENT 一族；不要改 theme 配置
                    theme.set_theme(theme.CURRENT_KEY)
                # plain：语言切换等，主题不动
                self._en = i18n.is_en()
                self._sync_i18n_filter()
                self.setStyleSheet(theme.qss())
            elif step == 1:
                self._build_shell()
            elif step == 2:
                # 只建当前页；其余页面保持懒加载，切过去时再建。
                # 以前一次重建 5 页要 1.1 秒，现在只建 1 页。
                self._build_page(self._theme_index)
            else:
                # 收尾：切回原来那一页，同步统一触发，然后开始淡出
                self._switch_page(self._theme_index)
                self._sync_unified()
                self._sync_reserved_hotkeys()
                self._apply_wallpaper()   # Root 被重建，重新套壁纸背景
                self._start_fade()
                self._theme_switching = False
                self._theme_accent_only = False
                pending = getattr(self, "_pending_accent", "")
                if pending:
                    self._pending_accent = ""
                    QTimer.singleShot(0, lambda c=pending: self.apply_accent(c))
                return

            QTimer.singleShot(0, self._theme_next_frame)
        except Exception:
            self._theme_switching = False
            raise

    def _build_shell(self) -> None:
        """只建外壳（顶栏 + 标题区 + 状态栏），页面留到后面分帧建。"""
        self._scroll_layouts = []
        root = QWidget()
        root.setObjectName("Root")
        root.setAttribute(Qt.WA_StyledBackground, True)
        self._outer.addWidget(root)
        self._root = root

        col = QVBoxLayout(root)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._build_topbar())
        col.addWidget(self._build_page_header())
        self.stack = QStackedWidget()
        for _ in range(len(PAGES)):
            self.stack.addWidget(QWidget())
        # 新 stack 全是占位页：必须清空指纹，否则分帧重建时 _build_page
        # 会因为「index 已在 _built_pages」全部跳过，页面永远是空白占位。
        self._built_pages = set()
        self._building = set()
        self._page_gen = getattr(self, "_page_gen", 0) + 1
        col.addWidget(self.stack, 1)
        col.addWidget(self._build_statusbar())

        self._compact = None
        self._apply_compact()
        self._sync_foot_keys()
        # 一次性套手型光标（不在 ChildAdded 里逐个查 cursor()）
        for btn in root.findChildren(QAbstractButton):
            btn.setCursor(Qt.PointingHandCursor)

    def _make_page(self, index: int):
        """创建第 index 个页面实例。"""
        if index == 0:
            self.page_clicker = ClickerPage()
            return self.page_clicker
        if index == 1:
            self.page_macro = MacroPage()
            return self.page_macro
        if index == 2:
            self.page_scripts = ScriptsPage()
            return self.page_scripts
        if index == 3:
            self.page_settings = SettingsPage()
            return self.page_settings
        if index == 4:
            self.page_ai = AIPage()
            return self.page_ai
        return None

    def _wire_page(self, index: int, page) -> None:
        """把页面信号接到主窗。分帧构建时按页接线。"""
        if index == 0:
            page.engine_toggled.connect(self._on_engine_toggled)
            for fld in (page.trigger_field, page.output_field):
                fld.capture_started.connect(lambda: self._on_guard_capture(True))
                fld.capture_finished.connect(lambda: self._on_guard_capture(False))
        elif index == 1:
            page.record_toggled.connect(self._on_record_toggled)
            page.macro_saved.connect(self._on_macro_saved)
            page.open_library.connect(self._open_library)
            page.pick_script.connect(self._begin_pick)
            page.playing_changed.connect(self._on_macro_playing)
            page.binds_changed.connect(self._sync_foot_keys)
            page.binds_changed.connect(self._sync_reserved_hotkeys)
            page.title_hint.connect(self._on_title_hint)
            for fld in (page.rec_bind, page.play_bind, page.stop_bind):
                fld.capture_started.connect(lambda: self._on_guard_capture(True))
                fld.capture_finished.connect(lambda: self._on_guard_capture(False))
        elif index == 2:
            page.script_picked.connect(self._on_script_picked)
            page.pick_cancelled.connect(self._on_pick_cancelled)
            page.macros_changed.connect(self.page_macro.refresh_macro_hotkeys)
            page.play_started.connect(self._on_lib_play_started)
            page.play_stopped.connect(self._on_lib_play_stopped)
            page.record_requested.connect(lambda: self._switch_page(1))
        elif index == 3:
            page.theme_requested.connect(self.apply_theme)
            page.accent_requested.connect(self.apply_accent)
            page.feedback_changed.connect(self.page_macro.on_feedback_changed)
            page.on_top_changed.connect(self.set_on_top)
            page.tray_changed.connect(self._on_tray_setting)
            page.language_changed.connect(self._on_language_changed)
            page.unified_changed.connect(self._sync_unified)
            page.unified_capture.connect(self._on_unified_capture)
            page.power_hotkey_changed.connect(self._sync_power_hotkey)
            page.estop_hotkey_changed.connect(self._sync_estop_hotkey)
            page.restore_requested.connect(self._restore_backup)
            page.wallpaper_changed.connect(self._apply_wallpaper)
            page.wallpaper_error.connect(
                lambda msg: self._toast_msg(msg, "hint"))
        elif index == 4:
            page.saved_macro.connect(self._on_macro_saved)
            page.status_message.connect(
                lambda text, active: self._set_state(text, active)
            )

    def _show_fade_cover(self, snapshot) -> None:
        """先把旧画面做成不透明覆盖层，供重建期间"定格"使用。"""
        if self._fade_overlay is not None:
            self._fade_overlay.deleteLater()
            self._fade_overlay = None
        if self._fade_anim is not None:
            self._fade_anim.stop()
            self._fade_anim = None

        overlay = QLabel(self)
        overlay.setPixmap(snapshot)
        overlay.setScaledContents(True)
        overlay.setGeometry(self.rect())
        overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        effect = QGraphicsOpacityEffect(overlay)
        effect.setOpacity(1.0)
        overlay.setGraphicsEffect(effect)
        overlay.show()
        overlay.raise_()
        self._fade_overlay = overlay
        self._fade_effect = effect

    def _start_fade(self) -> None:
        """新界面就绪后把定格的旧画面淡出，露出下面的新界面。

        只对旧画面这一张快照做透明度动画（单层位图，绘制极轻）。
        以前还给整个新 Root 挂 QGraphicsOpacityEffect，等于每一帧都把
        整棵控件树渲染进离屏缓冲，页面上控件一多就掉帧；新界面本身
        就在下面，淡出旧画面已经足够顺滑。
        """
        effect = getattr(self, "_fade_effect", None)
        if effect is None:
            return
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(160)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(self._clear_fade)
        self._fade_anim = anim
        anim.start()

    def _clear_fade(self) -> None:
        if self._fade_overlay is not None:
            self._fade_overlay.deleteLater()
            self._fade_overlay = None
        self._fade_effect = None
        self._fade_anim = None

    # ------------------------------------------------------------------
    # 壁纸
    # ------------------------------------------------------------------
    def _apply_wallpaper(self) -> None:
        """应用壁纸配置 + 让 Root 按遮罩浓度半透明，壁纸才透得出来。"""
        try:
            cfg = wallpaper_core.load()
            self.wallpaper.apply(cfg)
            root = getattr(self, "_root", None)
            if root is None:
                return
            # 每次配置变化递增代号：延后执行的 QSS 清空若已过期就跳过，
            # 避免「停用后立刻再启用」时被上一轮残留的清空覆盖。
            gen = getattr(self, "_wp_css_gen", 0) + 1
            self._wp_css_gen = gen
            enabled = bool(cfg.get("enabled")) and bool(cfg.get("current"))
            if not enabled:
                # setStyleSheet 会遍历整棵控件树重算样式（实测 100~500ms）。
                # 播放中点「停用」时先让点击与壁纸隐藏立刻生效，QSS 恢复
                # 投递到下一轮事件循环，彻底避免「点了停用直接卡死」。
                if getattr(self, "_wallpaper_css", None) is not None:
                    self._wallpaper_css = None
                    QTimer.singleShot(16, lambda: self._clear_wallpaper_css(gen))
                return
            # scrim = 遮罩浓度(0~1)：0 时 Root 全透明（壁纸完全透出来），
            # 越大遮罩越重。旧版写成了 1-scrim，方向正好反了：
            # 用户把遮罩调到 0 反而得到全黑底衬，这就是「壁纸被挡住」的根因。
            # 卡片本身也改成半透明，但按钮保持实底（QSS 里的 ghost/inset），
            # 这样壁纸看得见、文字和按钮又不会被花纹吃掉。
            scrim = max(0.0, min(1.0, float(cfg.get("scrim") or 0)))
            # 可读性下限：壁纸再透，正文底衬也保留至少 80% 不透明度。
            # 之前用 scrim 直接当 alpha，用户设 0.25 时页面标题/会话目录
            # 直接浮在动态视频上，字就「看不见」了。
            root_alpha = int(255 * (0.80 + 0.20 * scrim))
            c = theme.qc(theme.BG)
            c.setAlpha(root_alpha)
            card = theme.qc(theme.CARD)
            # 壁纸模式下卡片保持近乎实底（>=93% 不透明）：既能看到壁纸从
            # 卡片间隙透出来，又不会让花纹把正文对比度吃掉。
            card.setAlpha(int(255 - 18 * (1.0 - scrim)))
            inset = theme.qc(theme.INSET)
            inset.setAlpha(int(255 - 14 * (1.0 - scrim)))
            argb = QColor.NameFormat.HexArgb
            # 亮壁纸下顶栏/侧栏/状态栏若只压一层薄黑，白壁纸会透成
            # 一整条灰白「大白边」，标题字也看不清。这里改用主题底色
            # 做近乎实底的磨砂 chrome，只让中间内容区透壁纸。
            chrome = theme.qc(theme.SIDEBAR)
            chrome.setAlpha(int(238 - 12 * scrim))
            chrome_c = chrome.name(argb)
            # 对话区薄纱：配置项 chatVeil 以前只做了滑块却没接 UI，
            # 亮壁纸的白条会直接透到文字后面。这里按其浓度铺一层主题暗底。
            #
            # 但滑块不能线性映射到 0~100% 不透明：对话区是**阅读区**，
            # 透得太狠字就等于浮在壁纸上（用户报的「白边」就是这么来的）。
            # 所以映射到 72%~100% 区间 —— 拉到底也仍是一张能看清字的
            # 卡片，而不是「文字裸在壁纸上」。
            veil = int(max(0, min(100, float(cfg.get("chatVeil") or 0))))
            veil_alpha = chat_veil_alpha(veil)
            veil_c = theme.qc(theme.BG)
            veil_c.setAlpha(veil_alpha)
            veil_css = (
                f"QWidget#ChatCenter{{background:{veil_c.name(argb)};"
                f"border-radius:{theme.R_CARD}px;}}")

            # 只有真正影响外观的项（scrim / chatVeil）变了才重设样式表。
            # setStyleSheet 会遍历 Root 下全部控件重算样式，实测 1243 个
            # 控件要 100~500ms；而改「轮播间隔」「帧率上限」这类纯数值
            # 完全不影响 QSS —— 以前也照着重算一遍，就是「点啥都卡一下」。
            inner = max(0, theme.R_WINDOW - 1)
            css = (
                f"QWidget#Root{{background:{c.name(argb)};"
                f"border:1px solid {theme.LINE2};"
                f"border-radius:{theme.R_WINDOW}px;}}"
                f"QWidget#Sidebar{{background:{chrome_c};"
                f"border-top-left-radius:{inner}px;"
                f"border-bottom-left-radius:{inner}px;}}"
                f"QWidget#TopBar, QWidget#StatusBar, QWidget#PageHeader"
                f"{{background:{chrome_c};}}"
                f"{veil_css}"
                f"QFrame#Card{{background:{card.name(argb)};"
                f"border:1px solid {theme.LINE};"
                f"border-radius:{theme.R_CARD}px;}}"
                f"QFrame#Block{{background:{inset.name(argb)};"
                f"border:none;border-radius:{theme.R_BLOCK}px;}}")
            if css != getattr(self, "_wallpaper_css", None):
                self._wallpaper_css = css
                root.setStyleSheet(css)
            self.wallpaper.lower()
            self.wallpaper.setGeometry(self.rect())
        except Exception as exc:          # noqa: BLE001
            # 壁纸是装饰性功能，任何异常都不能拖垮主窗
            try:
                self.wallpaper.setVisible(False)
            except Exception:
                pass

    def _clear_wallpaper_css(self, gen: int) -> None:
        """延后恢复 Root 样式；若期间壁纸又被启用则跳过，避免样式被覆盖。"""
        if getattr(self, "_wp_css_gen", 0) != gen:
            return
        root = getattr(self, "_root", None)
        if root is None:
            return
        try:
            root.setStyleSheet("")     # 恢复 QSS 里的 @BG@
        except RuntimeError:
            pass

    def set_boot_content_visible(self, visible: bool) -> None:
        """启动动画期间把窗口内容整体藏起来 / 放回来。

        藏的是**内容**（壁纸层 + Root），窗口本身始终可见。
        之前试过直接 hide 整个窗口：任务栏图标会闪一下、焦点还会
        跳到别处，用户体验很差。改成只藏内容，窗口不参与显隐切换。
        """
        root = getattr(self, "_root", None)
        if root is not None:
            root.setVisible(visible)
        wp = getattr(self, "wallpaper", None)
        if wp is not None:
            try:
                if visible:
                    # 壁纸的显隐由 apply() 统一管，这里只恢复可见性
                    if bool(wallpaper_core.load().get("enabled")):
                        wp.setVisible(True)
                else:
                    wp.setVisible(False)
            except Exception:
                pass

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._on_resize_compact()
        if hasattr(self, "wallpaper"):
            self.wallpaper.setGeometry(self.rect())

    def _on_resize_compact(self) -> None:
        """窄窗口收紧顶栏与页边距；单独抽出，方便 resizeEvent 与重建后复用。"""
        self._apply_compact()

    # ------------------------------------------------------------------
    # 顶部：一条安静的拖拽区 + 窗口按钮；页面大标题另在 _build_page_header
    # ------------------------------------------------------------------
    def _build_topbar(self) -> QWidget:
        bar = WindowTitleBar(self)
        bar.setObjectName("TopBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setFixedHeight(54)

        h = QHBoxLayout(bar)
        h.setContentsMargins(28, 0, 12, 0)
        h.setSpacing(8)
        self._topbar_lay = h

        # 品牌位：用户的小胖孩子照片，不再用替身几何标记
        self._brand_logo = BrandLogo(32)
        h.addWidget(self._brand_logo)

        brand_text = QWidget()
        bv = QVBoxLayout(brand_text)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(0)
        b = QLabel("huXuh's Macro")
        b.setObjectName("Brand")
        s = QLabel(i18n.t("本地宏工作室"))
        s.setObjectName("BrandSub")
        bv.addWidget(b)
        bv.addWidget(s)
        self._brand_text = brand_text
        h.addWidget(brand_text)
        h.addSpacing(14)

        # 工作台：四个横向页签 + 右侧设置
        nav = QWidget()
        nh = QHBoxLayout(nav)
        nh.setContentsMargins(0, 0, 0, 0)
        nh.setSpacing(2)
        self.nav_buttons: list[NavItem] = [None] * len(PAGES)  # type: ignore[list-item]
        for i in (0, 1, 2, 4):
            key, title, _sub = PAGES[i]
            btn = NavItem(i18n.t(title), NAV_ICON.get(key, "dot"))
            btn.setFixedHeight(34)
            btn.setToolTip(i18n.t(title))
            btn.clicked.connect(lambda idx=i: self._switch_page(idx))
            btn.detached.connect(lambda idx=i: self.open_workspace(idx))
            nh.addWidget(btn)
            self.nav_buttons[i] = btn
        h.addWidget(nav)
        h.addStretch(1)

        def vline() -> QFrame:
            f = QFrame()
            f.setFixedSize(1, 22)
            f.setStyleSheet(f"background:{theme.LINE}; border:none;")
            return f

        h.addWidget(vline())
        h.addSpacing(2)

        # 总开关：一行横排「标签 · 开关 · 状态 · 热键」，不再上下叠两行文字。
        power_box = QWidget()
        ph = QHBoxLayout(power_box)
        ph.setContentsMargins(0, 0, 0, 0)
        ph.setSpacing(7)
        self.power_title = QLabel(i18n.t("总开关"))
        self.power_title.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:700;"
            "background:transparent; border:none;")
        self.power_switch = PowerSwitch(power.on())
        self.power_switch.toggled.connect(self._on_power_toggled)
        self.power_state = QLabel("")
        self.power_state.setStyleSheet(
            "font-size:11px; background:transparent; border:none;")
        ph.addWidget(self.power_title, 0, Qt.AlignVCenter)
        ph.addWidget(self.power_switch, 0, Qt.AlignVCenter)
        ph.addWidget(self.power_state, 0, Qt.AlignVCenter)
        # 总开关旁的键位提示：这一把键随时能开关，别让它藏进设置页
        self.power_key = QLabel(power.hotkey().label)
        self.power_key.setAlignment(Qt.AlignCenter)
        self.power_key.setFixedHeight(20)
        self.power_key.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.power_key.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:10px; font-family:{theme.MONO};"
            f"background:{theme.CARD}; border:1px solid {theme.LINE};"
            "border-radius:6px; padding:1px 7px;"
        )
        self.power_key.setToolTip(i18n.t("总开关快捷键"))
        ph.addWidget(self.power_key, 0, Qt.AlignVCenter)
        self._power_lay = ph
        self._sync_power_label(power.on())
        h.addWidget(power_box)
        h.addWidget(vline())

        # 设置：和四个工作台入口同一套语言
        key, title, _sub = PAGES[3]
        settings_btn = NavItem(i18n.t(title), NAV_ICON.get(key, "sliders"))
        settings_btn.setFixedHeight(34)
        settings_btn.setToolTip(i18n.t(title))
        settings_btn.clicked.connect(lambda: self._switch_page(3))
        self.nav_buttons[3] = settings_btn
        h.addWidget(settings_btn)
        h.addSpacing(2)

        # 三个按钮都是手绘线条，不依赖字体字形，缩放到 125% / 150% 也不会糊
        self.btn_min = WinButton("min")
        self.btn_max = WinButton("max")
        self.btn_close = WinButton("close")
        self.btn_min.clicked.connect(self._on_min_clicked)
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(self.close)
        for b in (self.btn_min, self.btn_max, self.btn_close):
            h.addWidget(b)

        return bar

    def _build_page_header(self) -> QWidget:
        """紧凑两行页头：标题在上、完整副标题在下，右侧键位提示垂直居中。"""
        box = QWidget()
        box.setObjectName("PageHeader")
        box.setAttribute(Qt.WA_StyledBackground, True)
        self._page_header = box
        outer = QHBoxLayout(box)
        outer.setContentsMargins(40, 2, 40, 10)
        outer.setSpacing(16)
        self._header_v = outer

        self.crumb_label = QLabel("工作台  /  连点器")
        self.crumb_label.setVisible(False)  # 保留属性供切页同步，版面不再单列一行

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(2)
        self.title_label = QLabel("连点器")
        self.title_label.setObjectName("H1")
        self.sub_label = QLabel("")
        self.sub_label.setObjectName("Sub")
        self.sub_label.setWordWrap(False)
        self.sub_label.setMinimumWidth(0)
        left.addWidget(self.title_label)
        left.addWidget(self.sub_label)
        outer.addLayout(left, 1)

        self.btn_multi = QPushButton(i18n.t("多开"))
        self.btn_multi.setCursor(Qt.PointingHandCursor)
        self.btn_multi.setProperty("compact", True)
        self.btn_multi.setFixedHeight(26)
        self._multi_menu = QMenu(self)
        self.btn_multi.clicked.connect(self._show_multi_menu)

        # 键位提示跟着配置实时更新，不再藏在侧栏底部的便签里
        hint_box = QWidget()
        hint_box.setStyleSheet("background:transparent;")
        hv = QHBoxLayout(hint_box)
        hv.setContentsMargins(0, 0, 0, 2)
        hv.setSpacing(8)
        hv.addWidget(self.btn_multi, 0, Qt.AlignVCenter)
        hv.addWidget(self._sep(), 0, Qt.AlignVCenter)
        cap = QLabel(i18n.t("快捷键"))
        cap.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        hv.addWidget(cap, 0, Qt.AlignVCenter)
        keys_row = QHBoxLayout()
        keys_row.setContentsMargins(0, 0, 0, 0)
        keys_row.setSpacing(14)
        self._foot_keys: dict[str, QLabel] = {}
        for name, key in (("录制", "record"), ("回放", "play"), ("急停", "stop")):
            pair = QWidget()
            pair.setStyleSheet("background:transparent;")
            pr = QHBoxLayout(pair)
            pr.setContentsMargins(0, 0, 0, 0)
            pr.setSpacing(5)
            n = QLabel(i18n.t(name))
            n.setStyleSheet(
                f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
            k = QLabel("—")
            k.setAlignment(Qt.AlignCenter)
            k.setMinimumWidth(30)
            k.setStyleSheet(
                f"color:{theme.TEXT2}; font-size:11px; font-family:{theme.MONO};"
                f"background:{theme.CARD}; border:1px solid {theme.LINE};"
                "border-radius:6px; padding:0 7px;"
            )
            k.setFixedHeight(20)
            pr.addWidget(n)
            pr.addWidget(k)
            keys_row.addWidget(pair)
            self._foot_keys[key] = k
        hv.addLayout(keys_row)
        self._foot = hint_box
        outer.addWidget(hint_box, 0, Qt.AlignVCenter)
        return box

    def _on_language_changed(self, lang: str) -> None:
        """切语言后分帧重建界面（定格旧画面 → 重建当前页 → 淡出）。"""
        self.rebuild_animated()
        # 独立工作区窗口不在重建树里，逐个重翻
        for w in list(self._workspaces.values()):
            w.retranslate()
        # 托盘菜单是顶层 QMenu，不在重建的控件树里，得单独重建
        self._rebuild_tray_menu()
        self._toast_msg("界面语言已切换为 English" if lang == "en"
                        else "界面语言已切换为中文")

    def _on_tray_setting(self, on: bool) -> None:
        """关掉托盘选项时立即撤掉托盘图标；开着则确保图标在。"""
        if on:
            if self.tray is not None and not self.tray.isVisible():
                self.tray.show()
        elif self.tray is not None:
            hint = getattr(self, "_tray_hint", None)
            if hint is not None:
                hint.hide()
            self.tray.hide()

    def _on_min_clicked(self) -> None:
        if config.get("minimize_to_tray", True):
            self._minimize_to_tray()
        else:
            self.showMinimized()

    def _toggle_max(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self._sync_max_icon()

    def _sync_max_icon(self) -> None:
        btn = getattr(self, "btn_max", None)
        if btn is not None:
            btn.set_kind("restore" if self.isMaximized() else "max")

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            self._sync_max_icon()

    def __getattr__(self, name: str):
        """懒加载透明兜底：首次访问 page_xxx 时自动构建该页。

        大量既有代码直接写 self.page_macro.xxx，改成懒加载后这些页
        可能还没构造。这里按名字映射索引，访问即构建，调用方无感。
        """
        mapping = {
            "page_clicker": 0, "page_macro": 1, "page_scripts": 2,
            "page_settings": 3, "page_ai": 4,
        }
        if name in mapping:
            # 访问即构建，必须同步完成；不能走排队版本
            self._build_page(mapping[name])
            value = self.__dict__.get(name)
            if value is not None:
                return value
        raise AttributeError(name)

    # ------------------------------------------------------------------
    # 页面栈
    # ------------------------------------------------------------------
    def _build_stack(self) -> QWidget:
        """懒加载：启动时只建首页，其余页首次切到时才构造。

        实测一次性建 5 页要 18 秒（设置页 3.7s、AI 页 8.4s），
        启动加载页结束前全堵在 GUI 线程。改成按需构建后启动 ~1 秒。
        """
        self.stack = QStackedWidget()
        for _ in range(len(PAGES)):
            self.stack.addWidget(QWidget())   # 占位，切到时替换
        self._built_pages: set[int] = set()
        self._building: set[int] = set()
        self._page_gen = getattr(self, "_page_gen", 0) + 1
        return self.stack

    def _ensure_page(self, index: int) -> None:
        """排一页的构建：先把占位页显示出来，下一帧再真正构造。

        直接同步构造的话，点侧栏后界面要僵住 0.3~1.4 秒才有反应；
        先让占位页上屏，用户马上看到「切过去了」，构建在下一轮事件循环跑。
        """
        if not hasattr(self, "stack") or index in getattr(self, "_built_pages", set()):
            return
        if index < 0 or index >= self.stack.count():
            return
        building = getattr(self, "_building", None)
        if building is None:
            building = self._building = set()
        if index in building:
            return
        building.add(index)
        gen = getattr(self, "_page_gen", 0)
        QTimer.singleShot(0, lambda: self._build_page(index, gen))

    def _build_page(self, index: int, gen: int | None = None) -> None:
        """真正构造第 index 页并替换占位页（幂等）。"""
        building = getattr(self, "_building", None)
        if building is not None:
            building.discard(index)
        if gen is not None and gen != getattr(self, "_page_gen", 0):
            return
        if not hasattr(self, "stack") or index in getattr(self, "_built_pages", set()):
            return
        if index < 0 or index >= self.stack.count():
            return
        # 构造大页面时先让壁纸让出 GUI 线程：视频每帧解码 + 新控件树
        # 布局重算叠在一起，实测切到 AI 页要 10 秒；暂停后约 1 秒。
        wp = getattr(self, "wallpaper", None)
        was_playing = False
        if wp is not None and hasattr(wp, "is_playing"):
            try:
                was_playing = wp.is_playing()
                if was_playing:
                    wp.pause_for_build()
            except Exception:
                was_playing = False
        try:
            # 构建 + 插入期间冻结页面栈重绘：新控件树会触发多次中间态布局，
            # 全部画出来再扔掉纯属浪费，一次冻结能省掉几十毫秒。
            self.stack.setUpdatesEnabled(False)
            page = self._make_page(index)
            if page is None:
                return
            holder = self.stack.widget(index)
            # removeWidget 会让 currentIndex 自动跳到相邻页；替换完成后
            # 必须回到用户正在看的那一页，否则会出现「标题是 AI、内容是设置」。
            was_current = (getattr(self, "_current_index", -1) == index
                           or self.stack.currentIndex() == index)
            self.stack.removeWidget(holder)
            holder.deleteLater()
            # AI 页自己就是「对话流 + 输入区」，再套一层 QScrollArea 会多出
            # 24/10 的透明边距：亮壁纸下就是聊天区四周那圈白边，而且两层
            # 滚动会互相抢滚轮。这里直接铺满页面栈。
            if isinstance(page, AIPage):
                self.stack.insertWidget(index, page)
            else:
                self.stack.insertWidget(index, self._wrap_scroll(page))
            self._wire_page(index, page)
            # 一次性给这页的按钮套手型光标；逐控件 ChildAdded 时查 cursor()
            # 会反复触发样式重算，是切页卡顿的主要来源。
            for btn in page.findChildren(QAbstractButton):
                btn.setCursor(Qt.PointingHandCursor)
            self._built_pages.add(index)
            if was_current:
                self.stack.setCurrentIndex(index)
            if i18n.is_en():
                # 只翻刚建出来的这一页：全窗口扫一遍是切页卡顿的主要来源
                # （1242 个控件 / 33ms），而其它页早就翻过了。
                self._translate_tree(page)
            # 首屏画完后通知外部（启动动画层据此开始收尾动画）
            if index == 0 and not getattr(self, "_first_ready_sent", False):
                self._first_ready_sent = True
                QTimer.singleShot(0, self.first_ready.emit)
        finally:
            try:
                self.stack.setUpdatesEnabled(True)
            except RuntimeError:
                pass
            if was_playing and wp is not None and hasattr(wp, "resume_after_build"):
                try:
                    wp.resume_after_build()
                except Exception:
                    pass

    def _sync_reserved_hotkeys(self) -> None:
        """把录制/回放/停止/统一触发/急停/总开关的键同步给脚本库（不触发懒加载）。"""
        self._sync_reserved_hotkeys_safe()

    def _wrap_scroll(self, page: QWidget) -> QWidget:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # QScrollArea 自带 viewport 默认 palette.base=#ffffff 且自动填充，
        # 只设上层背景没用——壁纸下就是一条条白边。这里彻底关掉。
        vp = sa.viewport()
        vp.setObjectName("qt_scrollarea_viewport")
        vp.setAutoFillBackground(False)
        vp.setAttribute(Qt.WA_StyledBackground, True)
        from PySide6.QtGui import QPalette
        pal = vp.palette()
        pal.setColor(QPalette.Base, Qt.transparent)
        pal.setColor(QPalette.Window, Qt.transparent)
        vp.setPalette(pal)

        holder = QWidget()
        holder.setAttribute(Qt.WA_StyledBackground, False)
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(40, 0, 40, 24)
        lay.addWidget(page)
        self._scroll_layouts.append(lay)
        sa.setWidget(holder)
        return sa

    # ------------------------------------------------------------------
    # 状态栏：唯一的状态显示位置
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # 状态栏：唯一的状态显示位置
    # ------------------------------------------------------------------
    def _build_statusbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("StatusBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setFixedHeight(34)

        h = QHBoxLayout(bar)
        h.setContentsMargins(34, 0, 14, 0)
        h.setSpacing(7)
        self._status_lay = h

        self.dot = QLabel()
        self.dot.setFixedSize(6, 6)
        self.dot.setStyleSheet(f"background:{theme.TEXT3}; border-radius:3px;")

        self.st_state = QLabel("空闲")
        self.st_state.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; font-weight:400;"
        )
        self.st_count = QLabel("0")
        self.st_count.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:700;"
        )
        self.st_loop = QLabel("0 / 1")
        self.st_loop.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:700;"
        )
        self.st_speed = QLabel("1.0x")
        self.st_speed.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:700;"
        )
        self.st_multi = QLabel(i18n.t("多开") + " 0")
        self.st_multi.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:11px; background:transparent;"
        )

        h.addWidget(self.dot)
        h.addWidget(self.st_state)
        h.addSpacing(4)
        for name, widget in (("事件", self.st_count),
                             ("循环", self.st_loop),
                             ("速度", self.st_speed)):
            sep = QLabel("·")
            sep.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
            lab = QLabel(name)
            lab.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
            h.addWidget(sep)
            h.addWidget(lab)
            h.addWidget(widget)
        sep = QLabel("·")
        sep.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        h.addWidget(sep)
        h.addWidget(self.st_multi)
        h.addStretch(1)

        brand_name = __app_name__
        theme_name = theme.current().en.title() if self._en else theme.current().name
        right = QLabel(f"{brand_name}  ·  {theme_name}  ·  v{__version__}")
        right.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        h.addWidget(right)

        grip = QSizeGrip(bar)
        grip.setFixedSize(14, 14)
        h.addWidget(grip, 0, Qt.AlignBottom)
        return bar

    @staticmethod
    def _sep() -> QWidget:
        s = QFrame()
        s.setFixedSize(1, 10)
        s.setStyleSheet(f"background:{theme.LINE2}; border:none;")
        return s

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def showEvent(self, e):
        """主窗首次亮相：230ms 淡入登场（托盘唤回不再重复播）。"""
        super().showEvent(e)
        if getattr(self, "_hx_shown_once", False):
            return
        self._hx_shown_once = True
        if not motion.enabled():
            return
        self.setWindowOpacity(0.0)
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(230)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        self._hx_show_anim = anim
        anim.start()

    def _switch_page(self, index: int) -> None:
        self._current_index = index
        self._ensure_page(index)
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
        _key, title, sub = PAGES[index]
        self.title_label.setText(i18n.t(title))
        self.sub_label.setText(i18n.t(sub))
        if hasattr(self, "crumb_label"):
            self.crumb_label.setText(
                f"{i18n.t('工作台')}   /   {i18n.t(title)}")
        # 页面首次切到时才构建控件，事件过滤器未必覆盖到全部；
        # 切页后补一次翻译，保证英文模式没有中文残留。
        # 只翻当前页：其它页在构建时已翻过，全窗口重扫纯属白烧 30ms。
        if i18n.is_en():
            page = self.stack.currentWidget()
            if page is not None:
                self._translate_tree(page)
        self._animate_page_in()

    # ------------------------------------------------------------------
    # 多开：新建独立功能页窗口
    # ------------------------------------------------------------------
    def _new_standalone_page(self, index: int, win_ref: list):
        """创建一个全新的页面实例，不占用主窗引用，也不抢全局热键。"""
        if index == 0:
            page = ClickerPage()
            page.watcher._standalone = True
            page.watcher.set_enabled(False)
            page.watcher.stop()
            page.engine_toggled.connect(
                lambda on: self._ws_status(win_ref[0], "连点中…" if on else "空闲", on))
        elif index == 1:
            page = MacroPage()
            for watcher in (page.watcher, page.macro_watcher):
                watcher._standalone = True
                watcher.set_enabled(False)
                watcher.stop()
            page.record_toggled.connect(
                lambda on: self._ws_status(win_ref[0], "录制中…" if on else "空闲", on))
            page.playing_changed.connect(
                lambda on: self._ws_status(win_ref[0], "回放中…" if on else "空闲", on))
        elif index == 2:
            page = ScriptsPage()
        elif index == 4:
            page = AIPage()
            page.status_message.connect(
                lambda text, active: self._ws_status(win_ref[0], text, active))
        else:
            return None
        if i18n.is_en():
            self._translate_tree(page)
        return page

    @staticmethod
    def _ws_status(win, text: str, active: bool) -> None:
        if win is not None:
            try:
                win.set_status(text, active)
            except RuntimeError:
                pass

    def open_workspace(self, index: int) -> None:
        """多开一个独立功能页窗口；主窗页面保持不动。"""
        if index not in (0, 1, 2, 4) or not hasattr(self, "stack"):
            return
        win_ref = [None]
        page = self._new_standalone_page(index, win_ref)
        if page is None:
            return
        self._ws_seq += 1
        wid = self._ws_seq
        _key, title, _sub = PAGES[index]
        content = page if isinstance(page, AIPage) else self._wrap_scroll(page)
        win = WorkspaceWindow(self, wid, index, i18n.t(title), content, page)
        win_ref[0] = win
        win.closed.connect(self.close_workspace)
        self._workspaces[wid] = win
        pos = self.geometry().topRight()
        offset = (len(self._workspaces) - 1) % 6 * 28
        win.move(max(0, pos.x() + 24 + offset), max(0, pos.y() - 20 + offset))
        win.show()
        win.layout().activate()
        content.show()
        self._sync_multi_ui()

    def close_workspace(self, wid: int) -> None:
        win = self._workspaces.pop(wid, None)
        if win is None:
            return
        if win.isVisible():
            win.hide()
        win.deleteLater()
        self._sync_multi_ui()

    def close_all_workspaces(self) -> None:
        for wid in list(self._workspaces):
            self.close_workspace(wid)

    def _refresh_workspaces(self) -> None:
        """换肤 / 切语言时同步刷新所有多开窗口的样式与文案。"""
        for win in self._workspaces.values():
            try:
                win.setStyleSheet(theme.qss())
                if i18n.is_en():
                    self._translate_tree(win)
            except RuntimeError:
                pass

    def _sync_multi_ui(self) -> None:
        n = len(self._workspaces)
        btn = getattr(self, "btn_multi", None)
        if btn is not None:
            btn.setText(i18n.t("多开") + (f" {n}" if n else ""))
        lab = getattr(self, "st_multi", None)
        if lab is not None:
            lab.setText(i18n.t("多开") + f" {n}")
        self._build_multi_menu()

    def _build_multi_menu(self) -> None:
        menu = getattr(self, "_multi_menu", None)
        if menu is None:
            return
        menu.clear()
        for idx in (0, 1, 2, 4):
            _key, title, _sub = PAGES[idx]
            act = menu.addAction(i18n.t("新建") + " " + i18n.t(title))
            act.triggered.connect(lambda _c=False, i=idx: self.open_workspace(i))
        if self._workspaces:
            menu.addSeparator()
            for wid, win in self._workspaces.items():
                status = win.lb_status.text()
                label = f"{win.windowTitle()}" + (f" · {status}" if status else "")
                act = menu.addAction(label)
                act.triggered.connect(lambda _c=False, w=wid: self.close_workspace(w))
                act.setToolTip(i18n.t("点击关闭该窗口"))
            menu.addSeparator()
            act = menu.addAction(i18n.t("全部置顶 / 取消置顶"))
            act.triggered.connect(self._toggle_all_top)
            act = menu.addAction(i18n.t("关闭全部多开窗口"))
            act.triggered.connect(lambda _c=False: self.close_all_workspaces())

    def _toggle_all_top(self) -> None:
        wins = list(self._workspaces.values())
        if not wins:
            return
        target = not any(w.btn_top.isChecked() for w in wins)
        for w in wins:
            w.btn_top.setChecked(target)

    def _show_multi_menu(self) -> None:
        menu = getattr(self, "_multi_menu", None)
        btn = getattr(self, "btn_multi", None)
        if menu is None or btn is None:
            return
        self._build_multi_menu()
        pos = btn.mapToGlobal(QPoint(0, btn.height() + 4))
        menu.exec(pos)

    def _animate_page_in(self) -> None:
        """切页给 180ms 轻淡入确认；结束后立刻卸下透明位图，文字保持锐利。"""
        if (not self.isVisible() or getattr(self, "_theme_switching", False)
                or not motion.enabled()):
            return
        target = self.stack.currentWidget()
        if target is None:
            return
        prev = getattr(self, "_page_fade_widget", None)
        if prev is not None and prev is not target:
            try:
                prev.setGraphicsEffect(None)
            except RuntimeError:
                pass
        anim = getattr(self, "_page_fade_anim", None)
        if anim is not None:
            anim.stop()
        eff = QGraphicsOpacityEffect(target)
        eff.setOpacity(0.35)
        target.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(180)
        anim.setStartValue(0.35)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)

        def _done(w=target):
            try:
                w.setGraphicsEffect(None)
            except RuntimeError:
                pass
            if getattr(self, "_page_fade_anim", None) is anim:
                self._page_fade_anim = None

        anim.finished.connect(_done)
        self._page_fade_widget = target
        self._page_fade_anim = anim
        anim.start()

    def _set_state(self, text: str, active: bool = False) -> None:
        color = theme.ACCENT if active else theme.TEXT2
        # 底栏状态是运行时反复重设的（空闲 / 录制中 / 回放中），
        # 不走 _translate_tree 的兜底，必须当场翻。
        self.st_state.setText(i18n.t(text))
        self.st_state.setStyleSheet(
            f"color:{color}; font-size:11px; font-weight:600;"
        )
        self.dot.setStyleSheet(
            f"background:{color}; border-radius:3px;"
        )

    def _sync_foot_keys(self) -> None:
        if not hasattr(self, "_foot_keys"):
            return
        macro = self.__dict__.get("page_macro")
        if macro is not None:
            labels = {key: macro.bind_label(key) for key in self._foot_keys}
        else:
            # 未去过宏页时也从已保存的键位读出，侧栏不再是一排「—」。
            from .pages.page_macro import _load_saved
            binds = _load_saved()["binds"]
            labels = {key: bind.label for key, bind in binds.items()}
        for key, label in self._foot_keys.items():
            # 键位标签（鼠标右键/空格/回车…）是中文词条，显示前必须过 t()，
            # 否则英文界面会漏出中文键名。
            text = i18n.t(labels.get(key, "") or "未绑定")
            label.setText(text)
            label.ensurePolished()
            label.setMinimumWidth(max(30, label.sizeHint().width()))

    # ------------------------------------------------------------------
    # 录制 / 脚本库的联动
    # ------------------------------------------------------------------
    def _on_macro_saved(self, mid: str) -> None:
        """录完自动跳到脚本库，并定位到刚保存的那一条。"""
        self.page_scripts.focus(mid)        # 内部会 reload 并滚到这一行
        self._switch_page(2)
        self._set_state("已保存", True)
        qtguard.after(2600, self._clear_saved_state, self)

    def _clear_saved_state(self) -> None:
        try:
            if self.st_state.text() == "已保存":
                self._set_state("空闲", False)
        except RuntimeError:                # 窗口已经关掉了
            pass

    def _open_library(self) -> None:
        self._switch_page(2)
        self.page_scripts.focus_latest()

    def _begin_pick(self) -> None:
        self.page_scripts.begin_pick()
        self._switch_page(2)
        self.sub_label.setText(
            i18n.t("选择要回放的脚本 · 选中后回宏页面调参数，再点「开始回放」"))

    def _on_script_picked(self, macro) -> None:
        self.page_scripts.end_pick()
        # 这里只装载脚本，不替用户按开始 —— 回放要等他自己点
        self.page_macro.set_macro(macro, from_pick=True)
        self._switch_page(1)
        self.page_macro.prompt_ready()
        self._set_state("已选择", True)

    def _on_pick_cancelled(self) -> None:
        # 取消选择不能只关掉脚本库的横幅：宏页里"刚带过去、还没跑过"的脚本
        # 也要卸掉，否则用户按开始键照样会执行，看起来就是取消没生效。
        self.page_macro.clear_picked()
        self._switch_page(1)
        self._set_state("空闲", False)

    def _on_lib_play_started(self) -> None:
        self.page_macro.stop_all()
        self._set_state("回放中", True)
        feedback.play("start")

    def _on_lib_play_stopped(self) -> None:
        feedback.play("stop")
        if not (self.page_macro.is_playing() or self.page_clicker.is_running()):
            self._set_state("空闲", False)

    def _on_title_hint(self, text: str) -> None:
        """标题栏写回放进度：不占屏幕，任务栏悬浮也能看见。"""
        self.setWindowTitle(text or self.TITLE)

    def set_on_top(self, on: bool) -> None:
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(on))
        self.show()                     # setWindowFlag 会隐藏窗口，要重新显示

    def _on_macro_playing(self, on: bool) -> None:
        if on:
            self.page_scripts.stop_playback()
            self._set_state("回放中", True)
        elif not (self.page_scripts.is_playing() or self.page_clicker.is_running()):
            self._set_state("空闲", False)

    def _on_engine_toggled(self, on: bool) -> None:
        if on:
            self._set_state("连点中", True)
        elif not (self.page_macro.is_playing() or self.page_scripts.is_playing()):
            # 宏还在回放时，不能因为连点器停了就把状态栏改成空闲
            self._set_state("空闲", False)

    def _on_record_toggled(self, on: bool) -> None:
        if on:
            self._set_state("录制中", True)
        elif not (self.page_clicker.is_running() or self.page_macro.is_playing()
                  or self.page_scripts.is_playing()):
            self._set_state("空闲", False)

    def _bind_shortcuts(self) -> None:
        # 连点器的触发键走 TriggerWatcher，急停走常驻 _estop_watcher（全局钩子，
        # 主窗前台同样生效，且跟随设置改绑）。这里不再挂写死 Esc 的 QShortcut，
        # 否则急停改绑后按 Esc 仍会触发急停，或同一次急停被执行两遍。
        pass

    def _hotkey_record(self) -> None:
        self.page_macro.toggle_record()

    def _hotkey_estop(self) -> None:
        self._global_estop()

    def _global_estop(self) -> None:
        """全局急停：立即停掉所有宏录制/回放（含准备阶段）、脚本库回放与连点。

        用 __dict__.get 取已建好的页面，绝不为了急停去懒加载构造新页面。
        不抢焦点、不弹主窗口，只更新状态栏、给一声短提示音，并按设置弹右下角小窗。
        """
        pages = self.__dict__
        pm = pages.get("page_macro")
        ps = pages.get("page_scripts")
        pc = pages.get("page_clicker")
        busy = False
        stopped_labels: list[str] = []

        def _flag(fn) -> bool:
            try:
                return bool(fn())
            except Exception:                   # noqa: BLE001
                return False

        if pm is not None:
            if _flag(lambda: pm.recorder.is_recording()):
                stopped_labels.append("宏录制任务")
            if _flag(lambda: pm.is_playing() or pm._prep.is_busy()):
                stopped_labels.append("宏回放任务")
        if ps is not None and _flag(lambda: ps.is_playing() or ps._prep.is_busy()):
            stopped_labels.append("脚本库回放")
        if pc is not None and _flag(lambda: pc.is_running()):
            stopped_labels.append("自动连点")

        for target, method in ((pm, "stop_all"), (ps, "stop_playback"),
                               (pc, "emergency_stop")):
            fn = getattr(target, method, None) if target is not None else None
            if fn is not None:
                try:
                    fn()
                except Exception:               # noqa: BLE001
                    pass
        busy = bool(stopped_labels)
        # 空闲时按急停键只是普通按键，不该把状态栏改成「已急停」也不弹提示
        if busy:
            try:
                self._set_state("已急停", False)
            except Exception:                   # noqa: BLE001
                pass
            try:
                feedback.play("stop")
            except Exception:                   # noqa: BLE001
                pass
            if estop.hint_enabled():
                show_fn = getattr(self, "_show_corner_notice", None)
                if callable(show_fn):
                    try:
                        items = " · ".join(stopped_labels) or "全部运行任务"
                        show_fn("已急停", f"已停止：{items}", "estop")
                    except Exception:           # noqa: BLE001
                        pass
