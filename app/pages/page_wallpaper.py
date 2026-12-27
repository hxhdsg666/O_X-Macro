# -*- coding: utf-8 -*-
"""壁纸引擎设置面板：对齐原插件 dsh-wallpaper-engine 的设置结构。

壁纸库（含本机 Wallpaper Engine 识别）/ 外观 / 效果 / 高级。
控件全部复用项目现有 widgets，样式随主题自动切换，不引入新的视觉语言。
任何改动立即写 wallpaper.json，并通过 changed 信号通知主窗口刷新壁纸层。
"""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QFileInfo, QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QBoxLayout, QFileDialog, QFileIconProvider, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QListView,
    QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import i18n, sysdlg, theme
from ..core import thumb, wallpaper
from ..widgets import Card, LineTabs, NumberBox, Segmented, SliderRow, Switch, hline
from ._common import switch_row

TABS = ["壁纸库", "外观", "效果", "高级"]

WE_TYPE_LABELS = {
    "video": "视频", "scene": "场景", "picture": "图片", "web": "网页",
    "gif": "动图", "image": "图片", "application": "应用",
}


def _icon_for(path: str, preview: str = "") -> QIcon:
    """WE 预览图优先；视频取第一帧并缓存，绝不留一个空白文件图标。"""
    pm = thumb.loader().get(path, preview)
    if pm is not None and not pm.isNull():
        return QIcon(pm)
    if path:
        thumb.loader().request(path)      # 解码完通过 ready 信号回填
    try:
        return QFileIconProvider().icon(QFileInfo(path))
    except Exception:
        return QIcon()


def _action_button(text: str, slot, tip: str = "", variant: str = "ghost",
                   width: int = 92) -> QPushButton:
    """紧凑动作按钮：必须带 variant，否则全局 QSS 里没有可匹配的规则。"""
    b = QPushButton(text)
    b.setProperty("variant", variant)
    b.setProperty("compact", True)
    b.setFixedHeight(30)
    b.setMinimumWidth(max(width, b.sizeHint().width() + 6))
    b.setToolTip(tip or text.replace("＋", "添加").replace("✕", "移除"))
    # 常驻可见的细边框 + 悬浮/按下时跟随主题信号色，交互状态一眼可辨
    b.setStyleSheet(
        f"QPushButton{{border:1px solid {theme.LINE2}; border-radius:8px;"
        f"background:{theme.CARD2}; color:{theme.TEXT2}; padding:0 10px;"
        f"font-family:'{theme.FONT}'; font-size:12px;}}"
        f"QPushButton:hover{{border:1px solid {theme.ACCENT}; color:{theme.TEXT};"
        f"background:{theme.ACCENT_SOFT};}}"
        f"QPushButton:pressed{{border:1px solid {theme.ACCENT}; background:{theme.TRACK};}}"
        f"QPushButton:focus-visible{{border:1px solid {theme.ACCENT};}}"
    )
    b.clicked.connect(slot)
    return b


def _grid_list(widget: QListWidget) -> None:
    """缩略图网格：图标在上、名字在下，尺寸固定，不撑爆面板。"""
    widget.setViewMode(QListView.IconMode)
    widget.setResizeMode(QListView.Adjust)
    widget.setMovement(QListView.Static)
    widget.setWrapping(True)
    widget.setSpacing(6)
    widget.setIconSize(QSize(132, 78))
    widget.setGridSize(QSize(146, 108))
    widget.setUniformItemSizes(True)
    widget.setWordWrap(False)
    widget.setTextElideMode(Qt.ElideRight)
    widget.setSelectionMode(QAbstractItemView.SingleSelection)
    widget.setStyleSheet(
        "QListWidget{background:transparent; border:none; outline:none;}"
        f"QListWidget::item{{padding:3px; border-radius:10px; color:{theme.TEXT2};}}"
        f"QListWidget::item:hover{{background:{theme.HOVER}; color:{theme.TEXT};}}"
        f"QListWidget::item:selected{{background:{theme.INSET};"
        f"color:{theme.TEXT}; border:1px solid {theme.LINE2};}}")


class _WallpaperScanWorker(QObject):
    done = Signal(int, object)

    def __init__(self, scan_id: int, root: str | None):
        super().__init__()
        self._scan_id = scan_id
        self._root = root

    def start(self) -> None:
        threading.Thread(target=self.run, name="wallpaper-we-scan", daemon=True).start()

    def run(self) -> None:
        try:
            result = wallpaper.scan_wallpaper_engine(self._root)
        except Exception as exc:  # noqa: BLE001 - surface scan failures in the page
            result = (False, [], f"扫描失败：{exc}")
        try:
            self.done.emit(self._scan_id, result)
        except RuntimeError:
            # 页面已随主题/语言重建销毁，直接丢弃过期结果。
            pass


class WallpaperSettings(QWidget):
    """壁纸引擎设置：所有控件从 wallpaper.load() 回填，改完即存。"""

    changed = Signal()          # 通知主窗口 apply 新配置
    error = Signal(str)         # 需要用户知道的错误

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cfg = wallpaper.load()
        self._loading = False
        self._we_items: list[dict] = []
        self._we_scan_id = 0
        self._we_scan_worker = None
        thumb.loader().ready.connect(self._on_thumb)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        self.tabs = LineTabs(TABS, spacing=28, parent=self)
        head.addWidget(self.tabs)
        root.addLayout(head)

        # 顶部常驻控制条：启用 / 暂停 / 清除 / 预设。原先它在四个内页签的
        # 滚动区下面，用户要滚到底才能看见「启用壁纸」。
        bar = QFrame()
        bar.setObjectName("WallpaperBar")
        bar.setAttribute(Qt.WA_StyledBackground, True)
        bar.setStyleSheet(
            f"QFrame#WallpaperBar{{background:{theme.CARD2}; border:1px solid {theme.LINE};"
            "border-radius:16px;}")
        row = QHBoxLayout(bar)
        row.setContentsMargins(18, 10, 12, 10)
        row.setSpacing(8)
        self.sw_enable = Switch(bool(self._cfg.get("enabled")))
        self.sw_enable.toggled.connect(self._on_enable)
        lbl_enable = QLabel("启用壁纸")
        lbl_enable.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:600; background:transparent;")
        row.addWidget(lbl_enable)
        row.addWidget(self.sw_enable)
        row.addSpacing(8)
        self.btn_play = _action_button("暂停", self._on_play, "暂停 / 继续播放", width=70)
        row.addWidget(self.btn_play)
        btn_clear = _action_button("清除当前", self._on_clear, "关闭壁纸并清空当前选择", width=88)
        row.addWidget(btn_clear)
        row.addStretch(1)
        self._btn_export = _action_button("导出预设", self._on_export, "把当前设置存成 JSON", width=88)
        row.addWidget(self._btn_export)
        self._btn_import = _action_button("导入预设", self._on_import, "从 JSON 恢复设置", width=88)
        row.addWidget(self._btn_import)
        root.addWidget(bar)

        self.stack = QStackedWidget()
        for maker in (self._tab_library, self._tab_appearance, self._tab_effects,
                      self._tab_advanced):
            self.stack.addWidget(self._scroll(maker()))
        root.addWidget(self.stack, 1)
        self.tabs.changed.connect(self.stack.setCurrentIndex)
        self._lib_narrow = None
        self._apply_lib_layout(self.width() < 900)

        # 壁纸再亮，正文也不该被花纹吃掉；让卡片保持近乎实底。
        card_bg = theme.qc(theme.CARD)
        card_bg.setAlpha(238)
        card_qss = (
            f"QFrame#Card{{background:{card_bg.name(QColor.NameFormat.HexArgb)};"
            f"border:1px solid {theme.LINE};border-radius:{theme.R_CARD}px;}}")
        for card in self.findChildren(QFrame):
            if card.objectName() == "Card":
                card.setStyleSheet(card_qss)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_lib_layout(self.width() < 900)

    def _apply_lib_layout(self, narrow: bool) -> None:
        pair = getattr(self, "_lib_pair", None)
        if pair is None or narrow == getattr(self, "_lib_narrow", None):
            return
        self._lib_narrow = narrow
        pair.setDirection(QBoxLayout.TopToBottom if narrow else QBoxLayout.LeftToRight)
        # 窄屏把预设按钮收成两字，别把顶部控制条撑出右边界
        if hasattr(self, "_btn_export"):
            self._btn_export.setText(i18n.t("导出" if narrow else "导出预设"))
            self._btn_import.setText(i18n.t("导入" if narrow else "导入预设"))

    # ------------------------------------------------------------------
    # 页签构造
    # ------------------------------------------------------------------
    def _scroll(self, widget: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setStyleSheet("background:transparent; border:none;")
        sa.setWidget(widget)
        return sa

    def _page(self) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 4, 0)
        v.setSpacing(10)
        return w, v

    def _tab_library(self) -> QWidget:
        w, v = self._page()

        card = Card("壁纸库", "仅存本机，不会上传",
                    margins=(16, 12, 16, 12), spacing=8)
        b = card.body()
        self.list_wall = QListWidget()
        self.list_wall.setFixedHeight(228)
        _grid_list(self.list_wall)
        self.list_wall.itemDoubleClicked.connect(self._on_pick)
        b.addWidget(self.list_wall)
        self.lb_lib_info = QLabel("")
        self.lb_lib_info.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
        b.addWidget(self.lb_lib_info)
        row = QGridLayout()
        row.setSpacing(8)
        for i, (text, slot, tip) in enumerate((
            ("添加文件", self._on_add_files, "从本机选择图片 / GIF / 视频"),
            ("添加文件夹", self._on_add_dir, "扫描文件夹并批量加入"),
            ("设为当前", self._on_pick, "把选中的壁纸应用到底层"),
            ("隐藏", self._on_hide, "从列表隐藏，原文件不动"),
            ("恢复隐藏", self._on_restore, "恢复一个被隐藏的壁纸"),
            ("移除", self._on_remove, "从库中移除，原文件不动"),
        )):
            row.addWidget(_action_button(text, slot, tip), i // 3, i % 3)
        b.addLayout(row)

        we = Card("本机 Wallpaper Engine", "只读扫描本机 Steam / WE 项目",
                  margins=(16, 12, 16, 12), spacing=8)
        wb = we.body()
        wr = QHBoxLayout()
        wr.setSpacing(8)
        wr.addWidget(_action_button("扫描本机", self._on_scan_we,
                                    "自动找 Steam 创意工坊与 WE 项目", width=88))
        wr.addWidget(_action_button("指定目录", self._on_we_root,
                                    "手动指定项目 / 工坊 / Steam 目录", width=88))
        wr.addWidget(_action_button("加入壁纸库", self._on_add_we,
                                    "把选中的本机壁纸加入壁纸库", width=100))
        wr.addStretch(1)
        wb.addLayout(wr)
        self.list_we = QListWidget()
        self.list_we.setFixedHeight(228)
        _grid_list(self.list_we)
        self.list_we.itemDoubleClicked.connect(self._on_add_we)
        self.list_we.itemSelectionChanged.connect(self._on_we_selection)
        wb.addWidget(self.list_we)
        self.lb_we = QLabel("还没扫描。点「扫描本机」找已安装的壁纸。")
        self.lb_we.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
        self.lb_we.setWordWrap(True)
        wb.addWidget(self.lb_we)
        self.lb_we_sel = QLabel("选中一张壁纸，这里显示完整名称与来源")
        self.lb_we_sel.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px;")
        self.lb_we_sel.setWordWrap(True)
        wb.addWidget(self.lb_we_sel)

        # 左右双栏：本机识别结果和当前壁纸库并排；窄屏自动改上下
        pair = QBoxLayout(QBoxLayout.LeftToRight)
        pair.setSpacing(14)
        pair.addWidget(card, 1)
        pair.addWidget(we, 1)
        self._lib_pair = pair
        v.addLayout(pair)

        rot = Card("自动轮播", "按间隔顺序切换；只有一张时不转")
        rb = rot.body()
        wr, self.sw_rot = switch_row(
            "开启轮播", "按顺序在壁纸库里切换", bool(self._cfg.get("rotationEnabled")))
        self.sw_rot.toggled.connect(lambda on: self._set("rotationEnabled", on))
        rb.addWidget(wr)
        rb.addWidget(hline())
        self.rot_interval = NumberBox(self._cfg.get("rotationInterval") or 30,
                                      "秒", minimum=1, maximum=86400, step=5)
        self.rot_interval.valueChanged.connect(
            lambda v: self._set("rotationInterval", int(v)))
        rb.addWidget(self._row("切换间隔", "每张停留多久", self.rot_interval))
        rb.addWidget(hline())
        wr2, self.sw_seed = switch_row(
            "随机顺序", "打开打乱顺序，关闭按添加顺序",
            bool(self._cfg.get("rotationSeeded")))
        self.sw_seed.toggled.connect(lambda on: self._set("rotationSeeded", on))
        rb.addWidget(wr2)
        v.addWidget(rot)

        # 来源说明不再是一条压在页面顶上的深色横幅，收到页尾变成一行小字
        src = QLabel()
        src.setObjectName("WallpaperSource")
        self.lb_source = src
        src.setText(
            f'功能与设置结构移植自 <a href="https://github.com/elysia395/dsh-wallpaper-engine" '
            f'style="color:{theme.TEXT2};">dsh-wallpaper-engine</a>'
            f' · 本机 Python / PySide6 实现')
        src.setOpenExternalLinks(True)
        src.setTextInteractionFlags(Qt.TextBrowserInteraction)
        src.setToolTip(i18n.t("点击打开原项目仓库"))
        src.setStyleSheet(
            f"QLabel#WallpaperSource{{color:{theme.TEXT3}; font-size:11px;"
            "background:transparent; padding:2px 4px;}")
        v.addWidget(src)
        self._refresh_library()
        return w

    def _tab_appearance(self) -> QWidget:
        w, v = self._page()
        card = Card("外观", "只影响显示，不改动壁纸文件")
        b = card.body()

        def pct(key, title, hint, mx=100, scale=1.0, dec=0):
            s = SliderRow(0, mx, int(self._cfg.get(key) or 0),
                          suffix="%" if dec == 0 else "", scale=scale, decimals=dec)
            s.changed.connect(lambda val: self._set(key, val * scale))
            b.addWidget(self._row(title, hint, s))
            b.addWidget(hline())
            return s

        self.s_opacity = pct("wallpaperOpacity", "壁纸不透明度", "0% 全透明，100% 完全显示")
        self.s_scrim = pct("scrim", "遮罩浓度", "0% 壁纸全透，100% 完全遮住",
                           mx=100, scale=0.01, dec=2)
        self.s_bright = pct("backgroundBrightness", "亮度", "50% 减半，150% 增亮", mx=200)
        self.s_contrast = pct("backgroundContrast", "对比度", "100% 原样", mx=200)
        self.s_saturate = pct("backgroundSaturate", "饱和度", "0% 灰度，100% 原样", mx=200)
        self.s_veil = pct("chatVeil", "对话区薄纱", "给内容区再盖一层半透明", mx=100)
        self.s_blurwp = SliderRow(0, 40, int(self._cfg.get("wallpaperBlur") or 0), suffix="px")
        self.s_blurwp.changed.connect(lambda val: self._set("wallpaperBlur", val))
        b.addWidget(self._row("壁纸模糊", "虚化壁纸本身", self.s_blurwp))
        b.addWidget(hline())
        self.s_border = SliderRow(0, 100, int(float(self._cfg.get("border") or 0) * 100),
                                  suffix="%")
        self.s_border.changed.connect(lambda val: self._set("border", val / 100.0))
        b.addWidget(self._row("边框强度", "卡片描边浓度", self.s_border))
        v.addWidget(card)

        fit = Card("填充与镜像")
        fb = fit.body()
        self.seg_fit = Segmented(["铺满", "完整显示", "拉伸"], self._fit_index())
        self.seg_fit.changed.connect(
            lambda i: self._set("objectFit", ("cover", "contain", "stretch")[i]))
        fb.addWidget(self._row("填充方式", "铺满会裁切，完整显示会留边", self.seg_fit))
        fb.addWidget(hline())
        wf, self.sw_flip = switch_row("水平镜像", "把画面左右翻转",
                                      bool(self._cfg.get("flip")))
        self.sw_flip.toggled.connect(lambda on: self._set("flip", on))
        fb.addWidget(wf)
        v.addWidget(fit)
        return w

    def _tab_effects(self) -> QWidget:
        w, v = self._page()
        card = Card("播放", "视频与 GIF 的播放控制")
        b = card.body()
        self.s_rate = SliderRow(20, 300, int(float(self._cfg.get("playbackRate") or 1) * 100),
                                suffix="x", scale=0.01, decimals=2)
        self.s_rate.changed.connect(lambda val: self._set("playbackRate", val * 0.01))
        b.addWidget(self._row("播放倍速", "0.2x ~ 3.0x", self.s_rate))
        b.addWidget(hline())
        wp, self.sw_startpaused = switch_row("启动暂停", "启动时先暂停，不自动播放",
                                             bool(self._cfg.get("startPaused")))
        self.sw_startpaused.toggled.connect(lambda on: self._set("startPaused", on))
        b.addWidget(wp)
        b.addWidget(hline())
        wl, self.sw_loop = switch_row(
            "循环播放", "只播当前这张，播完从头继续（不切下一张）",
            bool(self._cfg.get("loopWallpaper", True)))
        self.sw_loop.toggled.connect(lambda on: self._set("loopWallpaper", on))
        b.addWidget(wl)
        b.addWidget(hline())
        self.fps = NumberBox(self._cfg.get("fpsCap") or 0, "fps", minimum=0, maximum=240, step=5)
        self.fps.valueChanged.connect(lambda val: self._set("fpsCap", int(val)))
        b.addWidget(self._row("帧率上限", "0 = 不限制", self.fps))
        v.addWidget(card)

        sound = Card("声音", "视频壁纸的音轨可以按需开启")
        sb = sound.body()
        wr, self.sw_audio = switch_row(
            "静音", "默认静音，取消后按下面的音量播放",
            bool(self._cfg.get("audioMuted")))
        self.sw_audio.toggled.connect(lambda on: self._set("audioMuted", on))
        sb.addWidget(wr)
        sb.addWidget(hline())
        self.s_volume = SliderRow(
            0, 100, int(self._cfg.get("audioVolume") or 70), suffix="%")
        self.s_volume.changed.connect(
            lambda val: self._set("audioVolume", int(val)))
        sb.addWidget(self._row("音量", "部分壁纸本身没有音轨，开启后也可能无声",
                               self.s_volume))
        v.addWidget(sound)

        trans = Card("切换动画", "轮播换壁纸时的过场")
        tb = trans.body()
        self.seg_trans = Segmented(["切换", "淡入淡出", "滑动"],
                                   ["cut", "fade", "slide"].index(
                                       str(self._cfg.get("switchTransition")) or "cut"))
        self.seg_trans.changed.connect(
            lambda i: self._set("switchTransition", ("cut", "fade", "slide")[i]))
        tb.addWidget(self._row("过场效果", "切 / 淡 / 滑", self.seg_trans))
        tb.addWidget(hline())
        self.seg_dir = Segmented(["左", "右", "上", "下"],
                                 ["left", "right", "up", "down"].index(
                                     str(self._cfg.get("switchTransitionDir")) or "left"))
        self.seg_dir.changed.connect(
            lambda i: self._set("switchTransitionDir", ("left", "right", "up", "down")[i]))
        tb.addWidget(self._row("滑动方向", "只在滑动过场下生效", self.seg_dir))
        tb.addWidget(hline())
        self.seg_speed = Segmented(["慢", "中", "快"],
                                   {"slow": 0, "normal": 1, "fast": 2}.get(
                                       str(self._cfg.get("switchTransitionSpeed")), 1))
        self.seg_speed.changed.connect(
            lambda i: self._set("switchTransitionSpeed", ("slow", "normal", "fast")[i]))
        tb.addWidget(self._row("过场时长", "慢 / 中 / 快", self.seg_speed))
        v.addWidget(trans)
        return w

    def _tab_advanced(self) -> QWidget:
        w, v = self._page()
        card = Card("暂停策略", "省电与避免打扰")
        b = card.body()
        for key, title, hint in (
            ("pauseOnHidden", "遮挡暂停", "窗口被挡住时暂停播放"),
            ("pauseOnBlur", "失焦暂停", "切到别的程序时暂停"),
            ("pauseOnBattery", "电池暂停", "使用电池时暂停"),
            ("edgeCompat", "边缘兼容", "兼容无边框与多显示器"),
        ):
            wrow, sw = switch_row(title, hint, bool(self._cfg.get(key)))
            sw.toggled.connect(lambda on, k=key: self._set(k, on))
            b.addWidget(wrow)
            b.addWidget(hline())
        v.addWidget(card)

        misc = Card("其它")
        mb = misc.body()
        self.slide = NumberBox(self._cfg.get("pictureSlideSeconds") or 0, "秒",
                               minimum=0, maximum=3600, step=5)
        self.slide.valueChanged.connect(lambda val: self._set("pictureSlideSeconds", int(val)))
        mb.addWidget(self._row("幻灯片间隔", "0 = 按壁纸库设置", self.slide))
        v.addWidget(misc)
        return w

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def _row(self, title: str, hint: str, right: QWidget) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 6, 0, 6)
        h.setSpacing(10)
        box = QVBoxLayout()
        box.setSpacing(2)
        t = QLabel(title)
        t.setStyleSheet(f"color:{theme.TEXT}; font-size:13px; font-weight:400;")
        box.addWidget(t)
        if hint:
            d = QLabel(hint)
            d.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
            d.setWordWrap(True)
            d.setMinimumWidth(0)
            box.addWidget(d)
        h.addLayout(box, 1)
        right.setFixedWidth(max(224, right.sizeHint().width()))
        h.addWidget(right)
        return w

    def _set(self, key: str, value) -> None:
        if self._loading:
            return
        cur = wallpaper.load()
        cur[key] = value
        wallpaper.save(cur)
        self._cfg = cur
        layer = getattr(self.window(), "wallpaper", None)
        if key == "playbackRate" and layer is not None and hasattr(layer, "set_rate"):
            layer.set_rate(float(value))
        if key == "loopWallpaper" and layer is not None and hasattr(layer, "_apply_loop"):
            layer._cfg = cur
            layer._apply_loop()
        self.changed.emit()

    def _fit_index(self) -> int:
        return {"cover": 0, "contain": 1, "stretch": 2}.get(
            str(self._cfg.get("objectFit")), 0)

    # -- 壁纸库 --------------------------------------------------------
    def _refresh_library(self) -> None:
        self.list_wall.clear()
        cfg = wallpaper.load()
        self._cfg = cfg
        cur = str(cfg.get("current") or "")
        hidden_ids = set(cfg.get("hidden_ids") or [])
        labels = cfg.get("labels") or {}
        previews = cfg.get("previews") or {}
        shown = 0
        for p in (cfg.get("library") or []):
            if p in hidden_ids:
                continue
            name = str(labels.get(p) or Path(p).name)
            it = QListWidgetItem(f"{'● ' if p == cur else ''}{name}")
            it.setIcon(_icon_for(p, str(previews.get(p) or "")))
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            it.setData(Qt.UserRole, p)
            it.setData(Qt.UserRole + 1, p)   # 缩略图回填用
            it.setToolTip(f"{name}\n{p}")
            self.list_wall.addItem(it)
            shown += 1
        hidden = len(hidden_ids)
        self.lb_lib_info.setText(
            f"共 {shown} 张可用" + (f" · {hidden} 张已隐藏" if hidden else ""))

    def _selected(self) -> str:
        it = self.list_wall.currentItem()
        return str(it.data(Qt.UserRole) or "") if it else ""

    def _on_add_files(self) -> None:
        dlg = sysdlg.make_file_dialog(
            self, "open_files", i18n.t("选择壁纸（图片 / GIF / 视频）"), "",
            i18n.t("壁纸 (*.jpg *.jpeg *.png *.webp *.bmp *.gif *.mp4 *.webm "
                   "*.avi *.mkv *.mov)"),
        )
        if not dlg.exec():
            return
        files = dlg.selectedFiles()
        if not files:
            return
        added, errs = wallpaper.add_paths(files)
        self._cfg = wallpaper.load()
        self._refresh_library()
        self.changed.emit()
        msg = f"已添加 {added} 张壁纸"
        if errs:
            msg += "；" + "；".join(errs[:2])
        self.error.emit(msg)

    def _on_add_dir(self) -> None:
        dlg = sysdlg.make_file_dialog(
            self, "dir", i18n.t("选择壁纸文件夹"))
        if not dlg.exec():
            return
        dirs = dlg.selectedFiles()
        d = dirs[0] if dirs else ""
        if not d:
            return
        ok, paths, info = wallpaper.scan_directory(d)
        if not ok or not paths:
            self.error.emit(info)
            return
        added, errs = wallpaper.add_paths(paths)
        self._cfg = wallpaper.load()
        self._refresh_library()
        self.changed.emit()
        self.error.emit(f"已从文件夹添加 {added} 张壁纸")

    def _on_pick(self, *args) -> None:
        path = self._selected()
        if not path:
            return
        self._cfg["current"] = path
        wallpaper.update(current=path, enabled=True)
        self.sw_enable.setChecked(True)
        self._refresh_library()
        self.changed.emit()

    def _after_library_changed(self) -> None:
        """删/隐藏壁纸后同步播放层：库空时立刻停播，不让失效路径继续解码。"""
        self._cfg = wallpaper.load()
        self._refresh_library()
        self.sw_enable.setChecked(bool(self._cfg.get("enabled")))
        if not wallpaper.visible_library(self._cfg):
            layer = getattr(self.window(), "wallpaper", None)
            if layer is not None and hasattr(layer, "clear"):
                layer.clear()
                self._cfg = wallpaper.load()
                self.sw_enable.setChecked(False)
        self.changed.emit()

    def _on_hide(self) -> None:
        path = self._selected()
        if not path:
            return
        wallpaper.remove_path(path, hard=False)
        self._after_library_changed()

    def _on_restore(self) -> None:
        hidden = list(self._cfg.get("hidden_ids") or [])
        if not hidden:
            self.error.emit("没有被隐藏的壁纸")
            return
        for p in hidden:
            wallpaper.restore_hidden(p)
        self._cfg = wallpaper.load()
        self._refresh_library()
        self.changed.emit()
        self.error.emit(f"已恢复 {len(hidden)} 张隐藏壁纸")

    def _on_remove(self) -> None:
        path = self._selected()
        if not path:
            return
        wallpaper.remove_path(path, hard=False)
        self._after_library_changed()
        self.error.emit("已从库中移除，原文件未删除")

    # -- 本机 Wallpaper Engine -----------------------------------------
    def _on_scan_we(self) -> None:
        self._we_scan_id += 1
        root = str(self._cfg.get("weRoot") or "").strip() or None
        self.lb_we.setText(i18n.t("正在扫描本机 Wallpaper Engine…"))
        worker = _WallpaperScanWorker(self._we_scan_id, root)
        worker.done.connect(self._on_we_scan_done)
        self._we_scan_worker = worker
        worker.start()

    def _on_we_scan_done(self, scan_id: int, result: object) -> None:
        # Ignore an older scan when the user has started a newer reload.
        if scan_id != self._we_scan_id:
            return
        self._we_scan_worker = None
        ok, items, msg = result
        self._we_items = items if ok else []
        self.list_we.clear()
        for idx, item in enumerate(items):
            tag = WE_TYPE_LABELS.get(item["type"], item["type"])
            flag = "●" if item["usable"] else "○"
            short = item["reason"].replace("（本机不渲染 WebGL/网页）", "")
            it = QListWidgetItem(f"{flag} {item['name']}\n{tag} · {short}")
            it.setIcon(_icon_for(item["media"] or item["path"], item["preview"]))
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            it.setData(Qt.UserRole, idx)
            it.setData(Qt.UserRole + 1, item["media"] or item["preview"])
            it.setToolTip(f"{item['name']}\n{item['path']}\n{item['reason']}")
            self.list_we.addItem(it)
        self._on_we_selection()
        root = str(self._cfg.get("weRoot") or "")
        self.lb_we.setText(msg + (f" · 指定目录：{root}" if root else ""))
        self.error.emit(msg)

    def _on_we_root(self) -> None:
        dlg = sysdlg.make_file_dialog(
            self, "dir",
            i18n.t("选择 Wallpaper Engine 项目 / 工坊目录"),
            str(Path.home()),
        )
        if not dlg.exec():
            return
        dirs = dlg.selectedFiles()
        d = dirs[0] if dirs else ""
        if not d:
            return
        wallpaper.update(weRoot=d)
        self._cfg = wallpaper.load()
        self._on_scan_we()

    def _on_add_we(self, *args) -> None:
        rows = self.list_we.selectedItems()
        if not rows:
            self.error.emit("先选一个本机壁纸，再点「加入壁纸库」")
            return
        paths: list[str] = []
        labels: dict[str, str] = {}
        previews: dict[str, str] = {}
        skipped = 0
        for row in rows:
            raw_idx = row.data(Qt.UserRole)
            idx = int(raw_idx) if raw_idx is not None else -1  # 0 是合法下标
            if not (0 <= idx < len(self._we_items)):
                continue
            item = self._we_items[idx]
            src = item["media"] or item["preview"]
            if not src:
                skipped += 1
                continue
            paths.append(src)
            labels[src] = item["name"]      # 保留 WE 项目标题，不用 Edited.mp4
            if item["preview"]:
                previews[src] = item["preview"]
        if not paths:
            self.error.emit("选中的壁纸没有可播放的画面" if skipped
                            else "没有选中的壁纸")
            return
        added, errs = wallpaper.add_paths(paths, labels=labels, previews=previews)
        if added:
            # 加进来就直接用上，省得用户再点一次「设为当前」
            resolved = {str(Path(src).resolve()) for src in paths}
            visible = wallpaper.visible_library()
            target = next((p for p in visible if p in resolved), visible[-1] if visible else "")
            if target:
                wallpaper.update(current=target, enabled=True)
                self.sw_enable.setChecked(True)
        self._cfg = wallpaper.load()
        self._refresh_library()
        self.changed.emit()
        msg = f"已从本机加入 {added} 张壁纸"
        if skipped:
            msg += f"；{skipped} 张没有可用画面"
        if errs:
            msg += "；" + "；".join(errs[:2])
        self.error.emit(msg)

    # -- 缩略图回填 / 详情 ---------------------------------------------
    def _on_thumb(self, path: str, pm: QPixmap) -> None:
        if pm.isNull() or not hasattr(self, "list_wall"):
            return
        icon = QIcon(pm)
        for lst in (self.list_wall, self.list_we):
            for i in range(lst.count()):
                it = lst.item(i)
                if str(it.data(Qt.UserRole + 1) or "") == path:
                    it.setIcon(icon)

    def _on_we_selection(self, *args) -> None:
        rows = self.list_we.selectedItems() if hasattr(self, "list_we") else []
        if not rows or not self._we_items:
            self.lb_we_sel.setText(
                i18n.t("选中一张壁纸，这里显示完整名称与来源"))
            return
        raw = rows[0].data(Qt.UserRole)
        idx = int(raw) if raw is not None else -1
        if not (0 <= idx < len(self._we_items)):
            return
        item = self._we_items[idx]
        tag = WE_TYPE_LABELS.get(item["type"], item["type"])
        self.lb_we_sel.setText(
            f"{item['name']}  ·  {tag}  ·  {item['reason']}\n{item['path']}")

    # -- 顶部条 --------------------------------------------------------
    def _on_enable(self, on: bool) -> None:
        cur = wallpaper.load()
        cur["enabled"] = bool(on)
        if on and not cur.get("current"):
            items = wallpaper.visible_library(cur)
            cur["current"] = items[0] if items else ""
            if not cur["current"]:
                self.sw_enable.setChecked(False)
                self.error.emit("壁纸库是空的，先添加图片或视频")
                return
        wallpaper.save(cur)
        self._cfg = cur
        self._refresh_library()
        self.changed.emit()

    def _on_play(self) -> None:
        parent = self.window()
        layer = getattr(parent, "wallpaper", None)
        if layer is not None and hasattr(layer, "toggle"):
            playing = layer.toggle()
            self.btn_play.setText(i18n.t("暂停" if playing else "播放"))

    def _on_clear(self) -> None:
        parent = self.window()
        layer = getattr(parent, "wallpaper", None)
        if layer is not None and hasattr(layer, "clear"):
            layer.clear()
        self._cfg = wallpaper.load()
        self.sw_enable.setChecked(False)
        self._refresh_library()
        self.changed.emit()

    def _on_export(self) -> None:
        dlg = sysdlg.make_file_dialog(
            self, "save", i18n.t("导出壁纸预设"), "wallpaper-preset.json",
            i18n.t("JSON (*.json)"))
        if not dlg.exec():
            return
        files = dlg.selectedFiles()
        path = files[0] if files else ""
        if not path:
            return
        ok, msg = wallpaper.export_preset(path)
        self.error.emit(msg)

    def _on_import(self) -> None:
        dlg = sysdlg.make_file_dialog(
            self, "open", i18n.t("导入壁纸预设"), "", i18n.t("JSON (*.json)"))
        if not dlg.exec():
            return
        files = dlg.selectedFiles()
        path = files[0] if files else ""
        if not path:
            return
        wallpaper.backup_current()
        ok, msg = wallpaper.import_preset(path)
        if ok:
            self._cfg = wallpaper.load()
            self._sync_controls()
            self._refresh_library()
            self.changed.emit()
        self.error.emit(msg)

    def _sync_controls(self) -> None:
        """导入预设后把控件回填到新配置。"""
        self._loading = True
        try:
            c = self._cfg
            self.sw_enable.setChecked(bool(c.get("enabled")))
            self.sw_rot.setChecked(bool(c.get("rotationEnabled")))
            self.sw_seed.setChecked(bool(c.get("rotationSeeded")))
            self.sw_flip.setChecked(bool(c.get("flip")))
            self.sw_startpaused.setChecked(bool(c.get("startPaused")))
            self.sw_loop.setChecked(bool(c.get("loopWallpaper", True)))
            self.sw_audio.setChecked(bool(c.get("audioMuted")))
            self.s_volume.slider.setValue(int(c.get("audioVolume") or 70))
            self.rot_interval.setValue(float(c.get("rotationInterval") or 30))
            self.s_opacity.slider.setValue(int(c.get("wallpaperOpacity") or 0))
            self.s_bright.slider.setValue(int(c.get("backgroundBrightness") or 100))
            self.s_contrast.slider.setValue(int(c.get("backgroundContrast") or 100))
            self.s_saturate.slider.setValue(int(c.get("backgroundSaturate") or 100))
            self.s_blurwp.slider.setValue(int(c.get("wallpaperBlur") or 0))
            self.s_rate.slider.setValue(int(float(c.get("playbackRate") or 1) * 100))
            self.fps.setValue(float(c.get("fpsCap") or 0))
            self.slide.setValue(float(c.get("pictureSlideSeconds") or 0))
            self.seg_fit.setIndex(self._fit_index())
            self.seg_trans.setIndex(["cut", "fade", "slide"].index(
                str(c.get("switchTransition")) or "cut"))
            self.seg_dir.setIndex(["left", "right", "up", "down"].index(
                str(c.get("switchTransitionDir")) or "left"))
            self.seg_speed.setIndex({"slow": 0, "normal": 1, "fast": 2}.get(
                str(c.get("switchTransitionSpeed")), 1))
        finally:
            self._loading = False
