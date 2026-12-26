# -*- coding: utf-8 -*-
"""O_X 宏 1.2.0 自绘安装前端。

外观参考主流桌面软件的一键安装器：深色流光背景、无边框圆角窗口、
居中品牌与标语、胶囊主按钮、协议链接、可展开的自定义设置面板。
安装、快捷方式、开机自启动与卸载仍交由内嵌的 Inno Setup 静默核心完成，
保证注册表/卸载器行为与标准 Windows 软件一致。
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
from PySide6.QtCore import (QByteArray, QEvent, QPropertyAnimation, QParallelAnimationGroup,
                            QRect, QRectF, QSize, Qt, QThread, Signal)
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QImage, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QProgressBar,
                               QPushButton, QSizePolicy, QStackedWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

APP = "O_X Macro"
APP_ZH = "O_X 宏"
VERSION = "1.2.0"
PROJECT_URL = "https://github.com/hxhdsg666/O_X-Macro"

TEXT = {
    "zh": {
        "title": f"{APP_ZH} —— 本机鼠标宏工作室",
        "tagline": "录制回放 · 连点 · 脚本库 · AI 宏，全在本机完成",
        "install": "立即安装",
        "installing": "正在安装…",
        "agree": "同意",
        "license": "许可协议",
        "privacy": "隐私说明",
        "source": "开源声明",
        "custom": "自定义设置",
        "path_label": "安装位置",
        "change": "更改位置",
        "need": "所需空间",
        "free": "可用空间",
        "opt_autostart": "开机启动",
        "opt_desktop": "创建桌面快捷方式",
        "opt_startmenu": "创建开始菜单快捷方式",
        "opt_taskbar": "添加到任务栏",
        "opt_launch": "安装完成后启动 O_X 宏",
        "agree_required": "请先阅读并勾选同意协议",
        "step_prepare": "正在准备安装文件…",
        "step_files": "正在安装程序文件…",
        "step_shortcut": "正在创建快捷方式与启动项…",
        "step_finish": "正在完成最后配置…",
        "done_title": "安装完成",
        "done_sub": f"{APP_ZH} {VERSION} 已准备就绪",
        "launch_now": "立即启动",
        "finish": "完成",
        "failed_title": "安装未完成",
        "failed_sub": "安装程序返回了错误，可查看日志后重试。",
        "retry": "重试",
        "view_log": "查看日志",
        "cancel_confirm": "正在安装，确定要取消吗？",
        "choose_dir": "选择安装目录",
        "invalid_dir": "安装路径无效或不可写，请重新选择",
        "taskbar_note": "Windows 11 可能限制自动固定任务栏，已为你创建快捷方式，可右键手动固定。",
        "license_body": (
            "O_X 宏是开源的本机鼠标宏工具，采用 MIT 许可证发布。\n\n"
            "本软件仅用于合法的本机桌面自动化，不实现驱动级输入、进程注入、"
            "反检测或绕过游戏反作弊，也不会采集或上传你的个人数据。\n\n"
            "完整许可证文本见仓库根目录 LICENSE 文件。"
        ),
        "privacy_body": (
            "隐私说明\n\n"
            "• 宏文件、配置、AI 会话、截图均保存在本机用户目录，不上传服务器。\n"
            "• AI 生成宏功能由你自行填写模型接口与密钥，请求直接发往你配置的端点。\n"
            "• 卸载只会移除程序本体与快捷方式/启动项，不会删除你的宏与设置。\n"
            "• 安装语言标记 install_lang.txt 仅用于首次启动时匹配界面语言。"
        ),
        "source_body": (
            "开源声明\n\n"
            "项目地址：https://github.com/hxhdsg666/O_X-Macro\n"
            "许可证：MIT\n\n"
            "欢迎提交 Issue 与 Pull Request。孩子头像仅作个人品牌视觉使用。"
        ),
    },
    "en": {
        "title": f"{APP} — Local Macro Studio",
        "tagline": "Record & replay, auto-click, script library, AI macros — all on this device",
        "install": "Install Now",
        "installing": "Installing…",
        "agree": "I agree to",
        "license": "License Agreement",
        "privacy": "Privacy",
        "source": "Open Source",
        "custom": "Custom settings",
        "path_label": "Install location",
        "change": "Change",
        "need": "Space required",
        "free": "Space available",
        "opt_autostart": "Start with Windows",
        "opt_desktop": "Create desktop shortcut",
        "opt_startmenu": "Create Start Menu shortcut",
        "opt_taskbar": "Add to taskbar",
        "opt_launch": "Launch O_X Macro when finished",
        "agree_required": "Please read and accept the agreement first",
        "step_prepare": "Preparing installation files…",
        "step_files": "Installing program files…",
        "step_shortcut": "Creating shortcuts and startup entry…",
        "step_finish": "Finishing up…",
        "done_title": "Installation complete",
        "done_sub": f"{APP} {VERSION} is ready to use",
        "launch_now": "Launch now",
        "finish": "Finish",
        "failed_title": "Installation failed",
        "failed_sub": "The installer returned an error. Check the log and try again.",
        "retry": "Retry",
        "view_log": "View log",
        "cancel_confirm": "Installation is in progress. Cancel anyway?",
        "choose_dir": "Choose install folder",
        "invalid_dir": "The selected folder is invalid or not writable",
        "taskbar_note": "Windows 11 may block automatic taskbar pinning; a shortcut was created so you can pin it manually.",
        "license_body": (
            "O_X Macro is an open-source local macro tool released under the MIT License.\n\n"
            "It is intended only for lawful local desktop automation. It does not include "
            "driver-level input, process injection, anti-detection or anti-cheat bypass, "
            "and it never collects or uploads your data.\n\n"
            "See the LICENSE file in the repository for the full text."
        ),
        "privacy_body": (
            "Privacy\n\n"
            "• Macros, settings, AI chats and screenshots stay in your user profile on this PC.\n"
            "• The AI macro feature sends requests only to the endpoint and API key you configure.\n"
            "• Uninstalling removes the program, shortcuts and startup entry, never your macros.\n"
            "• install_lang.txt only remembers the installer language for the first launch."
        ),
        "source_body": (
            "Open Source\n\n"
            "Repository: https://github.com/hxhdsg666/O_X-Macro\n"
            "License: MIT\n\n"
            "Issues and pull requests are welcome. The child portrait is used as personal branding only."
        ),
    },
}


def _res(name: str) -> Path:
    """读取 PyInstaller 打包进 _MEIPASS 的资源；开发态回退到 output / brand 目录。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for d in (base, Path(__file__).resolve().parent / "output",
              Path(__file__).resolve().parent.parent / "app/assets/brand",
              Path(__file__).resolve().parent.parent):
        p = d / name
        if p.exists():
            return p
    return base / name


def _register_fonts() -> None:
    """离屏/服务环境不会自动加载 Windows 系统字体，必须显式注册。"""
    win = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for f in ("msyh.ttc", "msyhbd.ttc", "Deng.ttf", "Dengb.ttf",
              "bahnschrift.ttf", "consola.ttf"):
        if (win / f).exists():
            QFontDatabase.addApplicationFont(str(win / f))


def _default_dir() -> str:
    return os.path.expandvars(r"%LOCALAPPDATA%\Programs\O_X Macro")


class RoundCheck(QWidget):
    """biubiu 风格的圆形勾选框。"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None, size: int = 20):
        super().__init__(parent)
        self._checked = bool(checked)
        self._hover = False
        self._alert = False
        self._size = size
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def is_checked(self) -> bool:
        return self._checked

    def set_checked(self, on: bool) -> None:
        if self._checked != bool(on):
            self._checked = bool(on)
            self._alert = False
            self.update()
            self.toggled.emit(self._checked)

    def set_alert(self, on: bool) -> None:
        self._alert = bool(on)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.set_checked(not self._checked)
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self._size
        r = QRectF(1, 1, s - 2, s - 2)
        if self._alert:
            ring = QColor("#FF5D5D")
        elif self._checked:
            ring = QColor("#00D9FF")
        else:
            ring = QColor("#76A8DC" if self._hover else "#4C6A94")
        p.setPen(ring)
        p.setBrush(QColor("#00D9FF") if self._checked else Qt.BrushStyle.NoBrush)
        p.drawEllipse(r)
        if self._checked:
            p.setPen(QPen(QColor("#041424"), 2.4, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            path = QPainterPath()
            path.moveTo(s * 0.28, s * 0.52)
            path.lineTo(s * 0.44, s * 0.68)
            path.lineTo(s * 0.73, s * 0.34)
            p.drawPath(path)
        p.end()


class PillButton(QPushButton):
    """青柠/青蓝胶囊按钮（qlineargradient + 圆角 + 按压反馈）。"""

    def __init__(self, text: str = "", parent=None, primary: bool = True, height: int = 54):
        super().__init__(text, parent)
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._primary = primary
        self._apply_style()

    def _apply_style(self) -> None:
        # Qt 样式表在 border-radius 超过控件半高时会退化为直角，故按实际高度取半
        rad = max(12, min(26, self.height() // 2))
        if self._primary:
            self.setStyleSheet(
                f"QPushButton {{ border: none; border-radius: {rad}px; color: #041424; "
                "font: 700 18px 'Microsoft YaHei UI'; "
                "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                "stop:0 #00E8FF, stop:0.55 #00C6FF, stop:1 #009BFF); }"
                "QPushButton:hover { "
                "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                "stop:0 #5BF4FF, stop:0.55 #26D6FF, stop:1 #12AEFF); }"
                "QPushButton:pressed { padding-top: 2px; "
                "background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                "stop:0 #00BFE0, stop:1 #0084DF); }"
                "QPushButton:disabled { background: #1E3553; color: #7292B5; }"
            )
        else:
            self.setStyleSheet(
                "QPushButton { border: 1px solid #2C4B73; border-radius: 22px; "
                "color: #C6DCF4; background: rgba(12,27,52,170); "
                "font: 700 15px 'Microsoft YaHei UI'; }"
                "QPushButton:hover { border-color: #4C8ED6; color: #FFFFFF; }"
                "QPushButton:pressed { padding-top: 1px; }"
            )


class Backdrop(QFrame):
    """带圆角与深色流光背景的窗口主体容器。"""

    def __init__(self, bg: QPixmap, parent=None):
        super().__init__(parent)
        self.bg = bg
        self.setObjectName("rootFrame")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 16, 16)
        p.setClipPath(path)
        if not self.bg.isNull():
            scaled = self.bg.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                    Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(self.rect(), scaled)
        else:
            p.fillRect(self.rect(), QColor("#07132B"))
        p.end()


class InfoDialog(QDialog):
    """深色协议阅读弹窗，避免系统白色 QMessageBox 破坏整体风格。"""

    def __init__(self, title: str, body: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(540, 400)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        card = QFrame(self)
        card.setObjectName("infoCard")
        card.setStyleSheet(
            "#infoCard { background: #0B1730; border: 1px solid #244064; border-radius: 14px; }"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 20, 22, 18)
        head = QHBoxLayout()
        t = QLabel(title)
        t.setStyleSheet("color: #31DEFF; font: 700 18px 'Microsoft YaHei UI'; background: transparent;")
        head.addWidget(t)
        head.addStretch()
        close = QPushButton("×")
        close.setFixedSize(30, 30)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setStyleSheet(
            "QPushButton { border: none; border-radius: 15px; color: #A9C2DF; "
            "background: #162B4B; font: 700 18px 'Segoe UI'; }"
            "QPushButton:hover { background: #254470; color: #FFFFFF; }"
        )
        close.clicked.connect(self.accept)
        head.addWidget(close)
        lay.addLayout(head)
        browser = QTextBrowser()
        browser.setPlainText(body)
        browser.setStyleSheet(
            "QTextBrowser { border: none; background: transparent; color: #C9DDF2; "
            "font: 400 13px 'Microsoft YaHei UI'; line-height: 1.6; }"
        )
        lay.addWidget(browser, 1)
        outer.addWidget(card)


class InstallWorker(QThread):
    """后台运行 Inno 静默核心，并按 /LOG 实时回报进度与阶段。"""

    progress = Signal(int, str)
    finished_ok = Signal(int, str)
    log_signal = Signal(str)

    def __init__(self, core: Path, target: str, tasks: list[str], lang: str, log_path: Path):
        super().__init__()
        self.core = core
        self.target = target
        self.tasks = tasks
        self.lang = lang
        self.log_path = log_path
        self._stopped = False
        self.proc: subprocess.Popen | None = None

    def stop(self) -> None:
        self._stopped = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def run(self) -> None:
        if self.log_path.exists():
            self.log_path.unlink()
        cmd = [
            str(self.core), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
            f"/DIR={self.target}", f"/LANG={'chinesesimplified' if self.lang == 'zh' else 'english'}",
            f"/LOG={self.log_path}",
        ]
        if self.tasks:
            cmd.append("/TASKS=" + ",".join(self.tasks))
        self.log_signal.emit(" ".join(f'"{c}"' if " " in c else c for c in cmd))
        try:
            self.proc = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception as exc:
            self.finished_ok.emit(-1, str(exc))
            return
        last_pct = 0
        stage = ""
        while True:
            rc = self.proc.poll()
            txt = ""
            if self.log_path.exists():
                try:
                    txt = self.log_path.read_text(encoding="utf-8-sig", errors="replace")
                except OSError:
                    txt = ""
            files = txt.count("Installing the file.")
            icons = txt.count("Creating the icon.")
            if "Saving uninstall information" in txt or "Saving uninstall" in txt:
                stage = "finish"
                pct = 92
            elif icons or "Registry entry" in txt:
                stage = "shortcut"
                pct = min(90, 74 + icons * 3)
            elif files:
                stage = "files"
                pct = min(80, 10 + int(files * 1.25))
            else:
                stage = "prepare"
                pct = 8
            if pct != last_pct or stage:
                last_pct = pct
                self.progress.emit(pct, stage)
            if rc is not None:
                break
            time.sleep(0.25)
        self.progress.emit(100 if rc == 0 else last_pct, "finish")
        self.finished_ok.emit(rc if not self._stopped else -2, str(self.log_path))


class SetupWindow(QWidget):
    COLLAPSED_H = 626
    EXPANDED_H = 784

    def __init__(self):
        super().__init__()
        self.lang = "zh" if self._system_zh() else "en"
        self.t = TEXT[self.lang]
        self.expanded = False
        self.worker: InstallWorker | None = None
        self.log_path = Path(tempfile.gettempdir()) / "ox_macro_install.log"

        self.setWindowTitle(f"{APP} {VERSION} Setup")
        self.setMinimumSize(740, self.COLLAPSED_H)
        self.setMaximumSize(740, self.COLLAPSED_H)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowSystemMenuHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._drag_pos = None

        self.bg = QPixmap(str(_res("setup_bg.png"))) if _res("setup_bg.png").exists() else QPixmap()
        logo = _res("logo.jpg")
        self.avatar = QPixmap(str(logo)) if logo.exists() else QPixmap()
        self.license_text = ""
        lic = _res("LICENSE")
        if lic.exists():
            self.license_text = lic.read_text(encoding="utf-8", errors="replace")

        self._build_ui()
        self.retranslate()
        self._anim_h = QParallelAnimationGroup(self)

    @staticmethod
    def _system_zh() -> bool:
        try:
            return (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 4
        except Exception:
            return True

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        self.frame = Backdrop(self.bg, self)
        outer.addWidget(self.frame)
        fl = QVBoxLayout(self.frame)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)

        # ---- 顶部标题栏（可拖动）----
        bar = QWidget(self.frame)
        bar.setFixedHeight(36)
        bar.setObjectName("titleBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(18, 0, 10, 0)
        self.title_label = QLabel(bar)
        self.title_label.setStyleSheet("color: #8FA8CA; font: 400 11px 'Microsoft YaHei UI'; background: transparent;")
        bl.addWidget(self.title_label)
        bl.addStretch()
        self.btn_zh = QPushButton("中")
        self.btn_en = QPushButton("EN")
        for b in (self.btn_zh, self.btn_en):
            b.setFixedSize(30, 22)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton { border: 1px solid #26436B; border-radius: 6px; color: #8FA8CA; "
                "background: transparent; font: 700 10px 'Segoe UI'; }"
                "QPushButton:hover { color: #D7EAFF; }"
            )
        bl.addWidget(self.btn_zh)
        bl.addWidget(self.btn_en)
        bl.addSpacing(8)
        self.btn_min = QPushButton("—")
        self.btn_close = QPushButton("×")
        for b in (self.btn_min, self.btn_close):
            b.setFixedSize(28, 26)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton { border: none; border-radius: 6px; color: #9DB6D6; "
                "background: transparent; font: 400 15px 'Segoe UI'; }"
                "QPushButton:hover { background: #1C3459; color: #FFFFFF; }"
            )
        bl.addWidget(self.btn_min)
        bl.addWidget(self.btn_close)
        fl.addWidget(bar)
        self.title_bar = bar

        # ---- 状态页容器 ----
        self.pages = QStackedWidget(self.frame)
        fl.addWidget(self.pages, 1)

        # ===== 欢迎页 =====
        welcome = QWidget()
        wl = QVBoxLayout(welcome)
        wl.setContentsMargins(40, 0, 40, 14)
        wl.setSpacing(0)
        wl.addStretch(1)

        self.avatar_lbl = QLabel(welcome)
        self.avatar_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.avatar_lbl.setFixedSize(74, 74)
        wl.addWidget(self.avatar_lbl, 0, Qt.AlignmentFlag.AlignHCenter)
        wl.addSpacing(12)

        self.wordmark = QLabel(welcome)
        self.wordmark.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.wordmark.setStyleSheet(
            "color: #22D6FF; font: 700 62px 'Bahnschrift'; background: transparent;"
        )
        wl.addWidget(self.wordmark)
        wl.addSpacing(4)

        self.tagline = QLabel(welcome)
        self.tagline.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.tagline.setStyleSheet(
            "color: #9FC3E8; font: 400 15px 'Microsoft YaHei UI'; background: transparent;"
        )
        wl.addWidget(self.tagline)
        wl.addStretch(2)

        self.btn_install = PillButton(height=56)
        self.btn_install.setFixedWidth(232)
        wl.addWidget(self.btn_install, 0, Qt.AlignmentFlag.AlignHCenter)
        wl.addSpacing(18)

        # 自定义设置面板
        self.settings = QFrame(welcome)
        self.settings.setObjectName("settingsPanel")
        self.settings.setMaximumHeight(0)
        self.settings.setStyleSheet(
            "#settingsPanel { background: rgba(10,23,45,205); border: 1px solid #243E63; "
            "border-radius: 14px; }"
        )
        sl = QVBoxLayout(self.settings)
        sl.setContentsMargins(18, 14, 18, 14)
        sl.setSpacing(10)

        path_row = QHBoxLayout()
        path_row.setSpacing(10)
        self.path_edit = QLineEdit(_default_dir())
        self.path_edit.setFixedHeight(36)
        self.path_edit.setStyleSheet(
            "QLineEdit { border: 1px solid #2A4770; border-radius: 8px; background: #0A1830; "
            "color: #D8E9FF; padding: 0 12px; font: 400 12px 'Microsoft YaHei UI'; }"
            "QLineEdit:focus { border-color: #00C6FF; }"
        )
        path_row.addWidget(self.path_edit, 1)
        self.btn_change = QPushButton()
        self.btn_change.setFixedWidth(74)
        self.btn_change.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_change.setStyleSheet(
            "QPushButton { border: none; color: #26D4FF; background: transparent; "
            "font: 700 12px 'Microsoft YaHei UI'; }"
            "QPushButton:hover { color: #7CEBFF; }"
        )
        path_row.addWidget(self.btn_change)
        sl.addLayout(path_row)

        self.space_label = QLabel()
        self.space_label.setStyleSheet("color: #7F9CC0; font: 400 11px 'Microsoft YaHei UI'; background: transparent;")
        sl.addWidget(self.space_label)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: #1F3556;")
        sl.addWidget(line)

        self.chk_autostart = RoundCheck(True)
        self.chk_desktop = RoundCheck(True)
        self.chk_startmenu = RoundCheck(True)
        self.chk_taskbar = RoundCheck(False)
        opt_row1 = QHBoxLayout()
        opt_row1.setSpacing(22)
        for chk, key in ((self.chk_autostart, "opt_autostart"), (self.chk_desktop, "opt_desktop")):
            wrapper = QWidget()
            h = QHBoxLayout(wrapper)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            h.addWidget(chk)
            lbl = QLabel()
            lbl.setObjectName(key)
            lbl.setStyleSheet("color: #C7DDF4; font: 400 12px 'Microsoft YaHei UI'; background: transparent;")
            h.addWidget(lbl)
            opt_row1.addWidget(wrapper)
        opt_row1.addStretch()
        sl.addLayout(opt_row1)

        opt_row2 = QHBoxLayout()
        opt_row2.setSpacing(22)
        for chk, key in ((self.chk_startmenu, "opt_startmenu"), (self.chk_taskbar, "opt_taskbar")):
            wrapper = QWidget()
            h = QHBoxLayout(wrapper)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            h.addWidget(chk)
            lbl = QLabel()
            lbl.setObjectName(key)
            lbl.setStyleSheet("color: #C7DDF4; font: 400 12px 'Microsoft YaHei UI'; background: transparent;")
            h.addWidget(lbl)
            opt_row2.addWidget(wrapper)
        opt_row2.addStretch()
        sl.addLayout(opt_row2)
        self.settings.setMinimumHeight(0)
        self.settings.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        wl.addWidget(self.settings)
        wl.addSpacing(12)

        # 协议行
        agree_row = QHBoxLayout()
        agree_row.setSpacing(0)
        self.chk_agree = RoundCheck(False)
        agree_row.addWidget(self.chk_agree)
        agree_row.addSpacing(8)
        self.lbl_agree = QLabel()
        self.lbl_agree.setOpenExternalLinks(False)
        self.lbl_agree.setStyleSheet(
            "QLabel { color: #9DB6D6; font: 400 12px 'Microsoft YaHei UI'; background: transparent; }"
            "QLabel a { color: #24CFFF; text-decoration: none; }"
            "QLabel a:hover { color: #7CEBFF; }"
        )
        self.lbl_agree.linkActivated.connect(self._on_link)
        agree_row.addWidget(self.lbl_agree)
        agree_row.addStretch()
        self.btn_custom = QPushButton()
        self.btn_custom.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_custom.setStyleSheet(
            "QPushButton { border: none; color: #24CFFF; background: transparent; "
            "font: 700 12px 'Microsoft YaHei UI'; }"
            "QPushButton:hover { color: #7CEBFF; }"
        )
        agree_row.addWidget(self.btn_custom)
        wl.addLayout(agree_row)
        self.pages.addWidget(welcome)

        # ===== 安装中页 =====
        prog = QWidget()
        pl = QVBoxLayout(prog)
        pl.setContentsMargins(70, 0, 70, 30)
        pl.addStretch(1)
        self.prog_word = QLabel()
        self.prog_word.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.prog_word.setStyleSheet("color: #22D6FF; font: 700 46px 'Bahnschrift'; background: transparent;")
        pl.addWidget(self.prog_word)
        pl.addSpacing(10)
        self.prog_step = QLabel()
        self.prog_step.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.prog_step.setStyleSheet("color: #B9D2EE; font: 400 15px 'Microsoft YaHei UI'; background: transparent;")
        pl.addWidget(self.prog_step)
        pl.addSpacing(28)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(8)
        self.bar.setTextVisible(False)
        self.bar.setStyleSheet(
            "QProgressBar { border: none; border-radius: 4px; background: #152B4C; }"
            "QProgressBar::chunk { border-radius: 4px; background: qlineargradient("
            "x1:0,y1:0,x2:1,y2:0,stop:0 #00E8FF,stop:1 #009BFF); }"
        )
        pl.addWidget(self.bar)
        pl.addSpacing(12)
        self.prog_pct = QLabel("0%")
        self.prog_pct.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.prog_pct.setStyleSheet("color: #7FA4CD; font: 400 12px 'Bahnschrift'; background: transparent;")
        pl.addWidget(self.prog_pct)
        pl.addStretch(3)
        self.pages.addWidget(prog)

        # ===== 完成页 =====
        done = QWidget()
        dl = QVBoxLayout(done)
        dl.setContentsMargins(60, 0, 60, 40)
        dl.addStretch(1)
        self.done_title = QLabel()
        self.done_title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.done_title.setStyleSheet("color: #22D6FF; font: 700 46px 'Microsoft YaHei UI'; background: transparent;")
        dl.addWidget(self.done_title)
        dl.addSpacing(8)
        self.done_sub = QLabel()
        self.done_sub.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.done_sub.setStyleSheet("color: #B9D2EE; font: 400 15px 'Microsoft YaHei UI'; background: transparent;")
        dl.addWidget(self.done_sub)
        dl.addSpacing(16)
        self.taskbar_note = QLabel()
        self.taskbar_note.setWordWrap(True)
        self.taskbar_note.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.taskbar_note.setStyleSheet("color: #E8B46C; font: 400 11px 'Microsoft YaHei UI'; background: transparent;")
        self.taskbar_note.hide()
        dl.addWidget(self.taskbar_note)
        dl.addStretch(2)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.btn_launch = PillButton(height=50)
        self.btn_launch.setFixedWidth(180)
        self.btn_finish = PillButton(primary=False, height=50)
        self.btn_finish.setFixedWidth(140)
        row.addStretch()
        row.addWidget(self.btn_launch)
        row.addWidget(self.btn_finish)
        row.addStretch()
        dl.addLayout(row)
        self.pages.addWidget(done)

        # ===== 失败页 =====
        err = QWidget()
        el = QVBoxLayout(err)
        el.setContentsMargins(60, 0, 60, 40)
        el.addStretch(1)
        self.err_title = QLabel()
        self.err_title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.err_title.setStyleSheet("color: #FF7A7A; font: 700 40px 'Microsoft YaHei UI'; background: transparent;")
        el.addWidget(self.err_title)
        el.addSpacing(8)
        self.err_sub = QLabel()
        self.err_sub.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.err_sub.setStyleSheet("color: #B9D2EE; font: 400 14px 'Microsoft YaHei UI'; background: transparent;")
        el.addWidget(self.err_sub)
        el.addStretch(2)
        erow = QHBoxLayout()
        self.btn_retry = PillButton(height=48)
        self.btn_retry.setFixedWidth(150)
        self.btn_log = PillButton(primary=False, height=48)
        self.btn_log.setFixedWidth(150)
        erow.addStretch()
        erow.addWidget(self.btn_retry)
        erow.addWidget(self.btn_log)
        erow.addStretch()
        el.addLayout(erow)
        self.pages.addWidget(err)

        # 信号绑定
        self.btn_zh.clicked.connect(lambda: self.set_lang("zh"))
        self.btn_en.clicked.connect(lambda: self.set_lang("en"))
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_close.clicked.connect(self._on_close)
        self.btn_install.clicked.connect(self._start_install)
        self.btn_custom.clicked.connect(self._toggle_settings)
        self.btn_change.clicked.connect(self._choose_dir)
        self.path_edit.textChanged.connect(self._refresh_space)
        self.chk_agree.toggled.connect(lambda _: self.chk_agree.set_alert(False))
        self.btn_launch.clicked.connect(self._launch_app)
        self.btn_finish.clicked.connect(self.close)
        self.btn_retry.clicked.connect(self._start_install)
        self.btn_log.clicked.connect(self._open_log)
        self._make_avatar()

    def _make_avatar(self) -> None:
        if self.avatar.isNull():
            return
        s = 70
        img = self.avatar.toImage()
        sq = min(img.width(), img.height())
        crop = img.copy((img.width() - sq) // 2, (img.height() - sq) // 2, sq, sq)
        crop = crop.scaled(s, s, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                           Qt.TransformationMode.SmoothTransformation)
        canvas = QImage(s + 4, s + 4, QImage.Format_ARGB32)
        canvas.fill(Qt.GlobalColor.transparent)
        p = QPainter(canvas)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addEllipse(QRectF(2, 2, s, s))
        p.setClipPath(path)
        p.drawImage(2, 2, crop)
        p.setClipping(False)
        p.setPen(QColor("#00D4FF"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(2, 2, s, s))
        p.end()
        self.avatar_lbl.setPixmap(QPixmap.fromImage(canvas))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.title_bar.geometry().contains(e.position().toPoint()):
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            self.move(e.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)

    def set_lang(self, lang: str) -> None:
        if lang not in TEXT or lang == self.lang:
            return
        self.lang = lang
        self.t = TEXT[lang]
        self.retranslate()

    def retranslate(self) -> None:
        t = self.t
        self.title_label.setText(t["title"])
        for b, active in ((self.btn_zh, self.lang == "zh"), (self.btn_en, self.lang == "en")):
            b.setStyleSheet(
                "QPushButton { border: 1px solid %s; border-radius: 6px; color: %s; "
                "background: %s; font: 700 10px 'Segoe UI'; }"
                % ("#00C6FF" if active else "#26436B", "#DFF8FF" if active else "#8FA8CA",
                   "rgba(0,198,255,45)" if active else "transparent")
            )
        self.wordmark.setText("O_X Macro")
        self.tagline.setText(t["tagline"])
        self.btn_install.setText(t["install"])
        self.btn_custom.setText((t["custom"] + ("  ⌄" if self.expanded else "  ⌃")))
        self.btn_change.setText(t["change"])
        self.lbl_agree.setText(
            f'{t["agree"]} <a href="license">{t["license"]}</a> · '
            f'<a href="privacy">{t["privacy"]}</a> · '
            f'<a href="source">{t["source"]}</a>'
        )
        for key, text in (("opt_autostart", t["opt_autostart"]), ("opt_desktop", t["opt_desktop"]),
                          ("opt_startmenu", t["opt_startmenu"]), ("opt_taskbar", t["opt_taskbar"])):
            self.settings.findChild(QLabel, key).setText(text)
        self.prog_word.setText("O_X")
        self.done_title.setText(t["done_title"])
        self.done_sub.setText(t["done_sub"])
        self.btn_launch.setText(t["launch_now"])
        self.btn_finish.setText(t["finish"])
        self.err_title.setText(t["failed_title"])
        self.err_sub.setText(t["failed_sub"])
        self.btn_retry.setText(t["retry"])
        self.btn_log.setText(t["view_log"])
        self.taskbar_note.setText(t["taskbar_note"])
        self._refresh_space()

    def _refresh_space(self, *_):
        p = Path(os.path.expandvars(self.path_edit.text().strip()))
        while not p.exists() and p.parent != p:
            p = p.parent
        try:
            free = shutil.disk_usage(str(p)).free / (1024 ** 3)
            self.space_label.setText(
                f'{self.t["need"]} ≈ 145 MB    {self.t["free"]} {free:.1f} GB'
            )
        except OSError:
            self.space_label.setText(self.t["invalid_dir"])

    def _choose_dir(self):
        chosen = QFileDialog.getExistingDirectory(self, self.t["choose_dir"], self.path_edit.text())
        if chosen:
            self.path_edit.setText(chosen)

    def _on_link(self, href: str):
        if href == "license" and self.license_text:
            InfoDialog(self.t["license"], self.license_text[:4000], self).exec()
        elif href == "privacy":
            InfoDialog(self.t["privacy"], self.t["privacy_body"], self).exec()
        elif href == "source":
            InfoDialog(self.t["source"], self.t["source_body"], self).exec()

    def _toggle_settings(self):
        self.expanded = not self.expanded
        self.btn_custom.setText(self.t["custom"] + ("  ⌄" if self.expanded else "  ⌃"))
        target_h = self.EXPANDED_H if self.expanded else self.COLLAPSED_H
        panel_h = self.settings.sizeHint().height() if self.expanded else 0
        self._anim_h.stop()
        self._anim_h.clear()
        for obj, prop, end in (
            (self, b"minimumHeight", target_h),
            (self, b"maximumHeight", target_h),
            (self.settings, b"maximumHeight", panel_h),
        ):
            a = QPropertyAnimation(obj, prop)
            a.setDuration(220)
            a.setEndValue(end)
            self._anim_h.addAnimation(a)
        self._anim_h.start()

    def _on_close(self):
        if self.worker and self.worker.isRunning():
            # 安装中关闭 = 取消安装
            self.worker.stop()
            self.worker.wait(5000)
        self.close()

    def _start_install(self):
        if not self.chk_agree.is_checked():
            self.chk_agree.set_alert(True)
            self.lbl_agree.setStyleSheet(
                "QLabel { color: #FF7A7A; font: 400 12px 'Microsoft YaHei UI'; background: transparent; }"
                "QLabel a { color: #24CFFF; text-decoration: none; }"
                "QLabel a:hover { color: #7CEBFF; }"
            )
            self.btn_install.setText(self.t["agree_required"])
            return
        self.lbl_agree.setStyleSheet(
            "QLabel { color: #9DB6D6; font: 400 12px 'Microsoft YaHei UI'; background: transparent; }"
            "QLabel a { color: #24CFFF; text-decoration: none; }"
            "QLabel a:hover { color: #7CEBFF; }"
        )
        self.btn_install.setText(self.t["install"])
        target = os.path.expandvars(self.path_edit.text().strip())
        if not target or os.path.splitdrive(target)[1] in ("\\", "/"):
            self._show_error(self.t["invalid_dir"])
            return
        tasks = []
        if self.chk_autostart.is_checked():
            tasks.append("autostart")
        if self.chk_desktop.is_checked():
            tasks.append("desktopicon")
        if self.chk_startmenu.is_checked():
            tasks.append("startmenuicon")
        if self.chk_taskbar.is_checked():
            tasks.append("taskbarpin")
        core = _res("O_X_Macro_Setup_core.exe")
        if not core.exists():
            self._show_error(f"Core installer not found: {core}")
            return
        self.pages.setCurrentIndex(1)
        self.bar.setValue(0)
        self.prog_step.setText(self.t["step_prepare"])
        self.prog_pct.setText("0%")
        self.worker = InstallWorker(core, target, tasks, self.lang, self.log_path)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.start()

    def _on_progress(self, pct: int, stage: str):
        self.bar.setValue(pct)
        self.prog_pct.setText(f"{pct}%")
        self.prog_step.setText(self.t.get("step_" + stage, self.t["step_prepare"]))

    def _on_finished(self, rc: int, log: str):
        if rc == 0:
            if self.chk_taskbar.is_checked():
                self._try_pin_taskbar()
            self.pages.setCurrentIndex(2)
        else:
            self._show_error(self.t["failed_sub"] + (f"\n{log}" if rc != -2 else ""))

    def _show_error(self, msg: str):
        self.err_sub.setText(msg)
        self.pages.setCurrentIndex(3)

    def _try_pin_taskbar(self):
        """尝试调用系统固定到任务栏谓词；Win11 限制时已由核心创建快捷方式并给出提示。"""
        exe = os.path.join(os.path.expandvars(self.path_edit.text().strip()), f"{APP}.exe")
        if not os.path.exists(exe):
            return
        try:
            r = ctypes.windll.shell32.ShellExecuteW(
                None, "taskbarpin", exe, None, None, 0
            )
            if r > 32:
                self.taskbar_note.hide()
                return
        except Exception:
            pass
        self.taskbar_note.show()

    def _launch_app(self):
        exe = os.path.join(os.path.expandvars(self.path_edit.text().strip()), f"{APP}.exe")
        if os.path.exists(exe):
            subprocess.Popen([exe], close_fds=True,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        self.close()

    def _open_log(self):
        if self.log_path.exists():
            os.startfile(str(self.log_path))


def main() -> None:
    try:
        # 高 DPI 缩放：PerMonitorV2 保证 100%~150% 下文字与圆角清晰
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    app = QApplication(sys.argv)
    _register_fonts()
    app.setFont(QFont("Microsoft YaHei UI", 10))
    w = SetupWindow()
    if "--lang" in sys.argv:
        i = sys.argv.index("--lang")
        if i + 1 < len(sys.argv):
            w.set_lang(sys.argv[i + 1])
    if "--expand" in sys.argv:
        w._toggle_settings()
    if "--preview-page" in sys.argv:
        i = sys.argv.index("--preview-page")
        if i + 1 < len(sys.argv):
            w.pages.setCurrentIndex(int(sys.argv[i + 1]))
    w.show()
    if "--shot" in sys.argv:
        i = sys.argv.index("--shot")
        if i + 1 < len(sys.argv):
            from PySide6.QtCore import QTimer
            def grab():
                pix = w.grab()
                pix.save(sys.argv[i + 1])
                print("shot saved", sys.argv[i + 1], pix.width(), pix.height(), flush=True)
                w.close()
            QTimer.singleShot(500, grab)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
