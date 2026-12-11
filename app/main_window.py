# -*- coding: utf-8 -*-
"""主窗口：无边框外壳 + 侧栏导航 + 顶部标题条 + 状态栏。

切换主题时会整体重建界面（见 rebuild）：所有控件的内联配色都是
在构造时从 theme 读出来的，重建是让它们更新最省事也最可靠的方式。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction, QActionGroup, QColor, QIcon, QKeySequence, QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QGraphicsOpacityEffect, QMenu,
    QSystemTrayIcon,
    QHBoxLayout, QLabel, QScrollArea, QSizeGrip, QStackedWidget,
    QVBoxLayout, QWidget,
)

from . import __release_name__, __version__, config, i18n, icons, theme
from .core import backup, feedback, hotkeys, power, qtguard, unified
from .core import wallpaper as wallpaper_core
from .core.recorder import BindWatcher
from .dialogs import Toast
from .wallpaper_view import WallpaperLayer
from .pages._common import mono
from .pages.page_ai import AIPage
from .pages.page_clicker import ClickerPage
from .pages.page_macro import MacroPage
from .pages.page_scripts import ScriptsPage
from .pages.page_settings import SettingsPage
from .power_switch import PowerSwitch
from .widgets import NavItem, WindowTitleBar, WinButton, hline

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


class MainWindow(QWidget):
    TITLE = f"O_X宏 · 多功能宏 v{__version__}"

    # 首屏真正画出来时发一次：启动动画层靠它决定何时开始劈砍收尾
    first_ready = Signal()

    def __init__(self):
        super().__init__()
        # 英文模式在构造期被问上万次（每个 ChildAdded 都要判断），
        # 直接缓存成布尔，别每次都穿到 config.get / i18n.language。
        self._en = i18n.is_en()
        self.setWindowTitle(self.TITLE)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        if config.get("on_top", False):
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        # 所有按钮统一手型光标：换肤/重建页面时新按钮也会自动套上
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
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
            # 优先用用户指定的品牌图片；缺文件时退回矢量图标
            brand = Path(__file__).resolve().parent / "assets" / "brand" / "logo.jpg"
            if brand.exists():
                icon = QIcon(icons.round_pixmap(str(brand), 64, 14))
            else:
                icon = icons.make_icon("macro", theme.ACCENT, 64)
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
        self.tray.setToolTip(
            f"{self.TITLE} · " + ("double-click to restore" if en
                                  else "双击恢复"))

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
        """托盘里切语言：重建界面后菜单也要重建，否则菜单还是旧语言。"""
        if i18n.language() == code:
            return
        i18n.set_language(code)
        self.rebuild()
        self._rebuild_tray_menu()
        self._toast_msg("界面语言已切换为 English" if code == "en"
                        else "界面语言已切换为中文")

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        # 托盘图标常驻，下一次最小化还要用它；不在这里 hide()

    def _quit_from_tray(self) -> None:
        # 显式退出：先置标记，closeEvent 才不会又把它收进托盘。
        self._quitting = True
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
        # 直接最小化时任务栏没有可见窗口，给一条气泡提示告诉用户去哪找
        if i18n.is_en():
            self._tray_notify("Minimized to tray",
                              "Double-click the tray icon to restore; "
                              "right-click to quit.")
        else:
            self._tray_notify("已最小化到托盘",
                              "双击托盘图标恢复窗口；右键可退出。")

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

        self._rescue = backup.RescueHotkey(self)
        self._rescue.triggered.connect(self._on_rescue)
        self._rescue.start()

    def _sync_unified(self) -> None:
        if not hasattr(self, "_uni_watcher"):
            return
        self._uni_watcher.set_binds({"start": unified.start()})
        self._uni_watcher.set_enabled(unified.enabled())
        # 统一触发的键位优先，脚本热键要让位
        self.page_macro.refresh_macro_hotkeys()
        self._sync_reserved_hotkeys()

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
        scope = unified.scope()
        started = False
        if unified.includes("clicker", scope) and not self.page_clicker.is_running():
            self.page_clicker.soft_start()
            started = started or self.page_clicker.is_running()
        if unified.includes("macro", scope) and not self.page_macro.is_playing():
            self.page_macro.soft_start()
            started = started or self.page_macro.is_playing()
        if started:
            self._set_state("统一触发", True)
        else:
            self._toast_msg("没启动起来，看看对应页面的提示", "error")

    def _unified_resume(self) -> None:
        """按住模式再按：把暂停的模块接回断点。"""
        scope = unified.scope()
        if unified.includes("clicker", scope) and self.page_clicker.is_paused():
            self.page_clicker.soft_start()
        if unified.includes("macro", scope) and self.page_macro.is_paused():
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

    def _on_unified_capture(self, on: bool) -> None:
        """绑定新键时先把全局监听都停一下，免得按下即触发。"""
        self._uni_watcher.set_enabled(not on and unified.enabled())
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
            f"color:{theme.ACCENT if on else theme.WARN};"
            "font-size:10px; background:transparent;")

    def _on_power_toggled(self, on: bool) -> None:
        """总开关：关掉立刻停掉正在跑的东西，并让所有开始键失效。"""
        power.set_on(on)
        self._sync_power_label(on)
        if not on:
            # 正在跑的必须马上停：关开关的语义就是"现在别动了"
            for fn in (getattr(self.page_macro, "stop_all", None),
                       getattr(self.page_clicker, "stop", None),
                       getattr(self.page_scripts, "stop_playback", None)):
                try:
                    if fn is not None:
                        fn()
                except Exception:
                    pass
            msg, kind = "总开关已关闭 · 所有开始键暂停，停止键仍可用", "warn"
        else:
            msg, kind = "总开关已开启 · 开始键恢复", "ok"
        # 窗口收在托盘里时 toast 挂在一个隐藏窗口上，用户根本看不见，
        # 这种情况改用系统气泡。
        if self.isVisible():
            self._toast_msg(msg, kind)
        else:
            self._tray_notify(i18n.t("总开关"), i18n.t(msg))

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
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.qss())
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

    def _fit_to_screen(self) -> None:
        """按屏幕可用区域决定初始尺寸并居中，绝不让窗口撑出屏幕。"""
        screen = QApplication.primaryScreen()
        if screen is None:
            self.setMinimumSize(760, 520)
            self.resize(1240, 820)
            return

        avail = screen.availableGeometry()
        # 最小尺寸也不能大过屏幕，否则小屏上会被强行撑出边界
        min_w = max(640, min(900, avail.width() - 24))
        min_h = max(460, min(600, avail.height() - 24))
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
        root = QWidget()
        root.setObjectName("Root")
        root.setAttribute(Qt.WA_StyledBackground, True)
        self._outer.addWidget(root)
        self._root = root

        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        row.addWidget(self._build_sidebar())

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        main.addWidget(self._build_topbar())
        main.addWidget(self._build_stack(), 1)
        main.addWidget(self._build_statusbar())

        row.addLayout(main, 1)

        # 重建后侧栏是全新的，折叠状态要重新套一遍
        self._compact = None
        self._apply_compact()
        self._sync_foot_keys()

    COMPACT_AT = 1000

    def _apply_compact(self) -> None:
        if not hasattr(self, "sidebar"):
            return
        compact = self.width() < self.COMPACT_AT
        if compact == getattr(self, "_compact", None):
            return
        self._compact = compact

        self.sidebar.setFixedWidth(68 if compact else 196)
        self._side_lay.setContentsMargins(*((8, 18, 8, 14) if compact else (12, 18, 12, 14)))
        self._brand.setVisible(not compact)
        self._nav_cap.setVisible(not compact)
        # 折叠成 68px 图标栏时，文字标签会挤爆，只留开关本体
        for name in ("power_title", "power_state"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(not compact)
        if hasattr(self, "_power_lay"):
            self._power_lay.setContentsMargins(
                *((2, 0, 2, 10) if compact else (10, 0, 10, 14)))
        self._foot.setVisible(not compact)
        for b in self.nav_buttons:
            b.set_compact(compact)

    def rebuild(self) -> None:
        """主题变化后重建整个界面，并回到原来的页。"""
        self._en = i18n.is_en()      # 语言可能刚被切过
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
    # 换肤：真交叉渐变 + 分帧重建
    # ------------------------------------------------------------------
    def apply_theme(self, key: str) -> None:
        """点一下立刻有反馈，界面分帧重建，全程鼠标不僵。

        之前的两大毛病都出在"同步重建"上：
        1) 卡 —— app.setStyleSheet 会遍历 QApplication 下所有控件重算样式
           （实测 1.0~3.9 秒），rebuild 又是另一个 600ms，全堵在 GUI 线程，
           表现为点下去鼠标停住几秒才切过来；
        2) 没有渐变 —— 只有一层遮罩淡出，视觉上是"闪一下"。

        现在改成：
        - 样式只作用在主窗口上（95ms，而不是全局的 1~4 秒）；
        - 五个页面分帧构建，每帧只建一个（~70ms），帧与帧之间把事件循环
          还给系统，鼠标随时能动；
        - 旧画面与新画面两层叠放，交叉淡入淡出，是真正的渐变而非硬切。
        """
        if key == theme.CURRENT_KEY or getattr(self, "_theme_switching", False):
            return
        self._theme_switching = True
        try:
            # 换主题是完整重建，不能残留上一次「仅改色」的标志
            self._theme_accent_only = False
            # 1) 记下起点页与目标主题
            self._theme_switching_to = key
            self._theme_index = self.stack.currentIndex() if hasattr(self, "stack") else 0
            self._theme_step = 0

            # 2) 抓旧画面 + 盖住 + 换色，全部放到下一帧执行：
            #    grab() 是同步渲染整窗（实测 100ms+），放在点击回调里会
            #    让"点下去"这一下明显发涩。挪到帧里，点击立刻返回。
            QTimer.singleShot(0, self._theme_first_frame)
        except Exception:
            self._theme_switching = False
            raise

    def apply_accent(self, color: str) -> None:
        """调色盘改主色。

        之前直接 self.setStyleSheet() + self.rebuild() 同步重建：
        实测 490ms 全堵在 GUI 线程，而且重建先把 stack 换成占位 QWidget、
        页面要等下一帧才异步建好——那一瞬间整块内容区是空白的（壁纸透出），
        看起来就像「界面没了」。现在复用主题切换那套「抓旧画面盖住 + 分帧
        重建 + 交叉淡入」的流程：全程看到定格的旧画面，无空白、无卡顿感。
        """
        color = str(color or "").strip()
        config.put("accent", color)
        theme.set_custom_accent(color)
        if getattr(self, "_theme_switching", False):
            # 上一轮重建还没结束：只更新全局量，等它那一帧读到的就是新色
            return
        self._theme_switching = True
        try:
            # accent_only=True：分帧流程里不切主题，只换强调色
            self._theme_accent_only = True
            self._theme_switching_to = theme.CURRENT_KEY
            self._theme_index = self.stack.currentIndex() if hasattr(self, "stack") else 0
            self._theme_step = 0
            QTimer.singleShot(0, self._theme_first_frame)
        except Exception:
            self._theme_switching = False
            self._theme_accent_only = False
            raise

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
                if getattr(self, "_theme_accent_only", False):
                    # 仅改强调色：re-publish 当前主题，让 set_custom_accent
                    # 覆盖到最新的 ACCENT 一族；不要改 theme 配置
                    theme.set_theme(str(self._theme_switching_to))
                else:
                    theme.set_theme(str(self._theme_switching_to))
                    config.put("theme", str(self._theme_switching_to))
                self.setStyleSheet(theme.qss())
            elif step == 1:
                self._build_shell()
            elif step <= 6:
                # 五个页面一页一帧
                self._build_page(step - 2)
            else:
                # 收尾：切回原来那一页，同步统一触发，然后开始交叉渐变
                self._switch_page(self._theme_index)
                self._sync_unified()
                self._sync_reserved_hotkeys()
                self._apply_wallpaper()   # Root 被重建，重新套壁纸背景
                self._start_fade()
                self._theme_switching = False
                self._theme_accent_only = False
                return

            QTimer.singleShot(0, self._theme_next_frame)
        except Exception:
            self._theme_switching = False
            raise

    def _build_shell(self) -> None:
        """只建外壳（侧栏 + 顶栏 + 状态栏），页面留到后面分帧建。"""
        root = QWidget()
        root.setObjectName("Root")
        root.setAttribute(Qt.WA_StyledBackground, True)
        self._outer.addWidget(root)
        self._root = root

        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_sidebar())

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        main.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        for _ in range(len(PAGES)):
            self.stack.addWidget(QWidget())
        # 新 stack 全是占位页：必须清空指纹，否则分帧重建时 _build_page
        # 会因为「index 已在 _built_pages」全部跳过，页面永远是空白占位。
        self._built_pages = set()
        self._building = set()
        main.addWidget(self.stack, 1)
        main.addWidget(self._build_statusbar())
        row.addLayout(main, 1)

        self._compact = None
        self._apply_compact()
        self._sync_foot_keys()
        # 一次性套手型光标（不在 ChildAdded 里逐个查 cursor()）
        for btn in root.findChildren(QAbstractButton):
            btn.setCursor(Qt.PointingHandCursor)

    def _build_page(self, index: int) -> None:
        """按索引建一个页面并放进 stack。"""
        page = self._make_page(index)
        if page is None:
            return
        holder = self.stack.widget(index)
        self.stack.removeWidget(holder)
        holder.deleteLater()
        self.stack.insertWidget(index, self._wrap_scroll(page))
        self._wire_page(index, page)
        if not hasattr(self, "_built_pages"):
            self._built_pages = set()
        self._built_pages.add(index)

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
        elif index == 1:
            page.record_toggled.connect(self._on_record_toggled)
            page.macro_saved.connect(self._on_macro_saved)
            page.open_library.connect(self._open_library)
            page.pick_script.connect(self._begin_pick)
            page.playing_changed.connect(self._on_macro_playing)
            page.binds_changed.connect(self._sync_foot_keys)
            page.binds_changed.connect(self._sync_reserved_hotkeys)
            page.title_hint.connect(self._on_title_hint)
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
        """新界面就绪后做交叉渐变：旧画面淡出，新画面同时淡入。

        之前只有"旧画面淡出"一层，新界面是硬切出现的，所以看起来是闪一下。
        现在给新界面也挂一个透明度效果，两层一起动，中间自然过渡。
        """
        effect = getattr(self, "_fade_effect", None)
        if effect is None:
            return
        # 新界面从稍微透明开始，慢慢变实
        self._apply_new_fade_in()
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(320)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.InOutCubic)
        anim.finished.connect(self._clear_fade)
        self._fade_anim = anim
        anim.start()

    def _apply_new_fade_in(self) -> None:
        """给新界面加一层淡入效果，与旧画面的淡出同步进行。"""
        self._new_fade_effect = None
        root = self._root
        if root is None:
            return
        try:
            eff = QGraphicsOpacityEffect(root)
            eff.setOpacity(0.25)
            root.setGraphicsEffect(eff)
            self._new_fade_effect = eff
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(320)
            anim.setStartValue(0.25)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.InOutCubic)
            self._new_fade_anim = anim
            anim.start()
        except RuntimeError:
            self._new_fade_effect = None

    def _clear_fade(self) -> None:
        if self._fade_overlay is not None:
            self._fade_overlay.deleteLater()
            self._fade_overlay = None
        self._fade_effect = None
        self._fade_anim = None
        # 新界面淡入结束后摘掉效果，恢复正常绘制（挂着重绘效果会拖慢界面）
        if getattr(self, "_new_fade_anim", None) is not None:
            self._new_fade_anim.stop()
            self._new_fade_anim = None
        if getattr(self, "_new_fade_effect", None) is not None:
            root = self._root
            if root is not None:
                try:
                    root.setGraphicsEffect(None)
                except RuntimeError:
                    pass
            self._new_fade_effect = None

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
            enabled = bool(cfg.get("enabled")) and bool(cfg.get("current"))
            if not enabled:
                # 只在「之前确实铺过壁纸样式」时才清空。
                # setStyleSheet 会遍历整棵控件树重算样式（实测 100~500ms），
                # 壁纸本来就没开的时候每次点击都白跑一遍，就是「点啥都卡」。
                if getattr(self, "_wallpaper_css", None) is not None:
                    root.setStyleSheet("")     # 恢复 QSS 里的 @BG@
                    self._wallpaper_css = None
                return
            # scrim = 遮罩浓度(0~1)：0 时 Root 全透明（壁纸完全透出来），
            # 越大遮罩越重。旧版写成了 1-scrim，方向正好反了：
            # 用户把遮罩调到 0 反而得到全黑底衬，这就是「壁纸被挡住」的根因。
            # 卡片本身也改成半透明，但按钮保持实底（QSS 里的 ghost/inset），
            # 这样壁纸看得见、文字和按钮又不会被花纹吃掉。
            scrim = max(0.0, min(1.0, float(cfg.get("scrim") or 0)))
            alpha = int(255 * scrim)
            c = theme.qc(theme.BG)
            c.setAlpha(alpha)
            card = theme.qc(theme.CARD)
            card.setAlpha(int(255 - 35 * (1.0 - scrim)))
            inset = theme.qc(theme.INSET)
            inset.setAlpha(int(255 - 28 * (1.0 - scrim)))
            argb = QColor.NameFormat.HexArgb
            # 亮壁纸下顶栏/侧栏/状态栏若只压一层薄黑，白壁纸会透成
            # 一整条灰白「大白边」，标题字也看不清。这里改用主题底色
            # 做近乎实底的磨砂 chrome，只让中间内容区透壁纸。
            chrome = theme.qc(theme.SIDEBAR)
            chrome.setAlpha(int(224 - 18 * scrim))
            chrome_c = chrome.name(argb)
            # 对话区薄纱：配置项 chatVeil 以前只做了滑块却没接 UI，
            # 亮壁纸的白条会直接透到文字后面。这里按其浓度铺一层主题暗底。
            #
            # 但滑块不能线性映射到 0~100% 不透明：对话区是**阅读区**，
            # 透得太狠字就等于浮在壁纸上（用户报的「白边」就是这么来的）。
            # 所以映射到 72%~100% 区间 —— 拉到底也仍是一张能看清字的
            # 卡片，而不是「文字裸在壁纸上」。
            veil = int(max(0, min(100, float(cfg.get("chatVeil") or 0))))
            veil_alpha = int(255 * (0.72 + 0.28 * (veil / 100.0)))
            veil_c = theme.qc(theme.BG)
            veil_c.setAlpha(veil_alpha)
            veil_css = (
                f"QWidget#ChatCenter{{background:{veil_c.name(argb)};"
                f"border-radius:{theme.R_CARD}px;}}")

            # 只有真正影响外观的项（scrim / chatVeil）变了才重设样式表。
            # setStyleSheet 会遍历 Root 下全部控件重算样式，实测 1243 个
            # 控件要 100~500ms；而改「轮播间隔」「帧率上限」这类纯数值
            # 完全不影响 QSS —— 以前也照着重算一遍，就是「点啥都卡一下」。
            css = (
                f"QWidget#Root{{background:{c.name(argb)};"
                f"border:1px solid {theme.LINE2};"
                f"border-radius:{theme.R_WINDOW}px;}}"
                f"QWidget#Sidebar, QWidget#TopBar, QWidget#StatusBar{{"
                f"background:{chrome_c};}}{veil_css}"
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
        """窄窗口折叠侧栏；单独抽出，方便 resizeEvent 与重建后复用。"""
        self._apply_compact()

    # ------------------------------------------------------------------
    # 侧栏
    # ------------------------------------------------------------------
    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setAttribute(Qt.WA_StyledBackground, True)
        side.setFixedWidth(196)
        self.sidebar = side

        v = QVBoxLayout(side)
        v.setContentsMargins(12, 18, 12, 14)
        v.setSpacing(0)
        self._side_lay = v

        logo = QWidget()
        lh = QHBoxLayout(logo)
        lh.setContentsMargins(6, 0, 6, 22)
        lh.setSpacing(10)

        mark = QLabel()
        mark.setFixedSize(36, 36)
        mark.setAlignment(Qt.AlignCenter)
        logo_path = Path(__file__).resolve().parent / "assets" / "brand" / "logo.jpg"
        pm = icons.round_pixmap(str(logo_path), 36, 10)
        if pm.isNull():
            mark.setText("O_X")
            mark.setStyleSheet(
                f"background:{theme.ACCENT_SOFT};"
                f"border-radius:12px; color:{theme.ACCENT}; font-size:12px; font-weight:600;"
            )
        else:
            mark.setPixmap(pm)
            mark.setToolTip(i18n.t("本机品牌图片（assets/brand/logo.jpg）"))

        txt = QVBoxLayout()
        txt.setContentsMargins(0, 0, 0, 0)
        txt.setSpacing(2)
        b = QLabel("O_X 宏")
        b.setObjectName("Brand")
        s = QLabel(i18n.t("多功能宏"))
        s.setObjectName("BrandSub")
        txt.addWidget(b)
        txt.addWidget(s)

        self._brand = QWidget()
        self._brand.setLayout(txt)

        lh.addWidget(mark)
        lh.addWidget(self._brand, 1)
        v.addWidget(logo)

        # 总开关：放在品牌下方，一眼能看到"现在能不能开始"
        power_row = QWidget()
        ph = QHBoxLayout(power_row)
        ph.setContentsMargins(10, 0, 10, 14)
        ph.setSpacing(6)
        # 直接取翻译结果：侧栏这行只有 176px（标题 + 状态 + 开关并排），
        # 等控件树的遍历来翻会晚一步，中间那一瞬是「总开关 已开启」。
        self.power_title = QLabel(i18n.t("总开关"))
        self.power_title.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; font-weight:600;"
            "background:transparent;")
        self.power_state = QLabel("")
        self.power_state.setStyleSheet(
            "font-size:10px; background:transparent;")
        self.power_switch = PowerSwitch(power.on())
        self.power_switch.toggled.connect(self._on_power_toggled)
        ph.addWidget(self.power_title)
        ph.addWidget(self.power_state)
        ph.addStretch(1)
        ph.addWidget(self.power_switch)
        self._sync_power_label(power.on())
        self._power_row = power_row
        self._power_lay = ph
        v.addWidget(power_row)

        self._nav_cap = QLabel("功能")
        cap = self._nav_cap
        cap.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; letter-spacing:1.4px;"
            "padding:0 10px 8px 10px;"
        )
        v.addWidget(cap)

        self.nav_buttons: list[NavItem] = []
        for i, (key, title, _sub) in enumerate(PAGES):
            btn = NavItem(title, NAV_EMOJI[key])
            btn.clicked.connect(lambda idx=i: self._switch_page(idx))
            v.addWidget(btn)
            v.addSpacing(2)
            self.nav_buttons.append(btn)

        v.addStretch(1)

        foot = QWidget()
        fv = QVBoxLayout(foot)
        fv.setContentsMargins(6, 12, 6, 0)
        fv.setSpacing(0)
        fv.addWidget(hline())
        self._foot_keys: dict[str, QLabel] = {}
        for name, key in (
            ("录制 / 开始", "record"),
            ("回放 / 停止", "play"),
            ("紧急停止", "stop"),
        ):
            r = QWidget()
            rh = QHBoxLayout(r)
            rh.setContentsMargins(0, 6, 0, 6)
            n = QLabel(name)
            n.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
            k = QLabel("—")
            k.setStyleSheet(
                f"color:{theme.TEXT2}; font-size:10px; font-family:{theme.MONO};"
                f"background:{theme.HOVER}; border-radius:5px; padding:1px 6px;"
            )
            rh.addWidget(n)
            rh.addStretch(1)
            rh.addWidget(k)
            fv.addWidget(r)
            self._foot_keys[key] = k
        v.addWidget(foot)
        self._foot = foot
        return side

    # ------------------------------------------------------------------
    # 顶部：只留标题 + 窗口按钮
    # ------------------------------------------------------------------
    def _build_topbar(self) -> QWidget:
        bar = WindowTitleBar(self)
        bar.setObjectName("TopBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setFixedHeight(70)

        h = QHBoxLayout(bar)
        h.setContentsMargins(26, 0, 14, 0)
        h.setSpacing(8)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(3)
        self.title_label = QLabel("连点器")
        self.title_label.setObjectName("H1")
        self.sub_label = QLabel("")
        self.sub_label.setObjectName("Sub")
        left.addWidget(self.title_label)
        left.addWidget(self.sub_label)

        h.addLayout(left, 1)
        h.addSpacing(4)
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

    def _on_language_changed(self, lang: str) -> None:
        """切语言后重建界面，让所有文案重新走一遍翻译。"""
        self.rebuild()
        # 托盘菜单是顶层 QMenu，不在 rebuild 的控件树里，得单独重建
        self._rebuild_tray_menu()
        self._toast_msg("界面语言已切换为 English" if lang == "en"
                        else "界面语言已切换为中文")

    def _on_tray_setting(self, on: bool) -> None:
        """关掉托盘选项时立即撤掉托盘图标；开着则确保图标在。"""
        if on:
            if self.tray is not None and not self.tray.isVisible():
                self.tray.show()
        elif self.tray is not None:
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
        QTimer.singleShot(0, lambda: self._build_page(index))

    def _build_page(self, index: int) -> None:
        """真正构造第 index 页并替换占位页（幂等）。"""
        building = getattr(self, "_building", None)
        if building is not None:
            building.discard(index)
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
            if was_playing and wp is not None and hasattr(wp, "resume_after_build"):
                try:
                    wp.resume_after_build()
                except Exception:
                    pass

    def _sync_reserved_hotkeys(self) -> None:
        """把录制/回放/停止/统一触发的键同步给脚本库，保存热键前先查冲突。"""
        if hasattr(self, "page_scripts") and hasattr(self, "page_macro"):
            self.page_scripts.set_reserved_hotkeys(self.page_macro.reserved_tokens())

    @staticmethod
    def _wrap_scroll(page: QWidget) -> QWidget:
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
        lay.setContentsMargins(24, 10, 24, 10)
        lay.addWidget(page)
        sa.setWidget(holder)
        return sa

    # ------------------------------------------------------------------
    # 状态栏：唯一的状态显示位置
    # ------------------------------------------------------------------
    def _build_statusbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("StatusBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setFixedHeight(36)

        h = QHBoxLayout(bar)
        h.setContentsMargins(24, 0, 10, 0)
        h.setSpacing(9)

        self.dot = QLabel()
        self.dot.setFixedSize(7, 7)
        self.dot.setStyleSheet(f"background:{theme.TEXT3}; border-radius:3.5px;")

        self.st_state = QLabel("空闲")
        self.st_state.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; font-weight:600;"
        )
        self.st_count = QLabel("0")
        self.st_count.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:600;"
        )
        self.st_loop = QLabel("0 / 1")
        self.st_loop.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:600;"
        )
        self.st_speed = QLabel("1.0x")
        self.st_speed.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:600;"
        )

        h.addWidget(self.dot)
        h.addWidget(self.st_state)
        for name, widget in (("事件", self.st_count),
                             ("循环", self.st_loop),
                             ("速度", self.st_speed)):
            h.addWidget(self._sep())
            h.addWidget(mono(name, theme.TEXT3, 11))
            h.addWidget(widget)
        h.addStretch(1)

        right = QLabel(f"{theme.current().name} · v{__version__} · {__release_name__}")
        right.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px; font-family:{theme.MONO};")
        h.addWidget(right)

        grip = QSizeGrip(bar)
        grip.setFixedSize(14, 14)
        h.addWidget(grip, 0, Qt.AlignBottom)
        return bar

    @staticmethod
    def _sep() -> QWidget:
        s = QFrame()
        s.setFixedSize(1, 11)
        s.setStyleSheet(f"background:{theme.LINE2}; border:none;")
        return s

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def _switch_page(self, index: int) -> None:
        self._current_index = index
        self._ensure_page(index)
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
        _key, title, sub = PAGES[index]
        self.title_label.setText(i18n.t(title))
        self.sub_label.setText(i18n.t(sub))
        # 页面首次切到时才构建控件，事件过滤器未必覆盖到全部；
        # 切页后补一次翻译，保证英文模式没有中文残留。
        # 只翻当前页：其它页在构建时已翻过，全窗口重扫纯属白烧 30ms。
        if i18n.is_en():
            page = self.stack.currentWidget()
            if page is not None:
                self._translate_tree(page)

    def _set_state(self, text: str, active: bool = False) -> None:
        color = theme.ACCENT if active else theme.TEXT2
        # 底栏状态是运行时反复重设的（空闲 / 录制中 / 回放中），
        # 不走 _translate_tree 的兜底，必须当场翻。
        self.st_state.setText(i18n.t(text))
        self.st_state.setStyleSheet(
            f"color:{color}; font-size:12px; font-weight:600;"
        )
        self.dot.setStyleSheet(
            f"background:{color}; border-radius:3.5px;"
        )

    def _sync_foot_keys(self) -> None:
        if not hasattr(self, "_foot_keys") or "page_macro" not in self.__dict__:
            return
        for key, label in self._foot_keys.items():
            text = self.page_macro.bind_label(key)
            if text:
                label.setText(text)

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
        # 连点器的触发键走全局监听（连点器页自带的 TriggerWatcher），
        # 这里只保留录制相关的窗口级热键，避免同一个键被处理两次
        QShortcut(QKeySequence("Esc"), self, activated=self._hotkey_estop)

    def _hotkey_record(self) -> None:
        self.page_macro.toggle_record()

    def _hotkey_estop(self) -> None:
        busy = (self.page_macro.is_playing()
                or self.page_macro.recorder.is_recording()
                or self.page_clicker.is_running()
                or self.page_scripts.is_playing())
        self.page_macro.stop_all()
        self.page_clicker.emergency_stop()
        # 空闲时按 Esc 只是普通按键，不该把状态栏改成「已急停」
        if busy:
            self._set_state("已急停", False)
