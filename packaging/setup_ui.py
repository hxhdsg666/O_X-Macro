# -*- coding: utf-8 -*-
"""huXuh's Macro 1.2.2 自绘安装前端（石墨黑仪器面板 / 信号触发海报）。

设计方向（遵循 anti-ai-slop / unslop 规范，并满足用户明确的视觉要求）：
  - Product：本机鼠标键盘宏工具，把重复操作录下来按脚本回放。
  - Character：精准、安静、像顺手的键鼠仪器（precise, quiet, tactile）。
  - World：延续主程序 app/theme.py 的石墨机身（#1B1D1F 系）+ 青柠信号色（#B8E356）
    与键帽/参数读数语言；表面层级靠深灰明度阶梯与 8%~10% 细线（hairline），不用发光、
    不用彩色渐变晕染、不用噪点纸纹、不撒爱心叉号等无意义涂鸦。
  - Moments：舞台正中为完整全身小孩圆形照片徽章（从蓝帽顶到拖鞋完整保留，不裁成脸）；
    左右各 5 个功能简介词按严格镜像对称的等差网格排布（全部水平 0°、左右对齐列线统一）。
    一枚青柠信号游标沿外圈细轨道缓慢流转，依次触发对应功能词点亮并拉出一条细信号线，
    像宏正在按事件流回放——动效解释产品本身，而不是随机乱飘。
  - Signature：每个功能词下方配一行真实参数注脚（Consolas 等宽，如 0.1ms、0.5–5x、F8），
    中文用微软雅黑 UI / 楷体 / 等线三种清晰字族区分气质，英文用 Bahnschrift 几何窄体 /
    Georgia 衬线正体（不用潦草花体与假斜体），保证「字体多样且 100% 清晰」。
  - 底部严格沿用 v1.2.0 结构：居中胶囊「立即安装」主按钮 → 下方可平滑展开/收起的自定义设置
    面板（路径 + 更改、空间、两排四个圆形勾选）→ 底部协议勾选链接行（右侧「自定义设置」文字按钮）；
    完成页与失败页为居中胶囊按钮组。

安装、快捷方式、开机自启动与卸载交给内嵌的 Inno Setup 静默核心完成，
保证注册表与卸载器行为符合 Windows 标准；普通用户权限安装，无需管理员。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
from PySide6.QtCore import (QAbstractAnimation, Property, QEasingCurve, QPointF, QPropertyAnimation,
                            QRectF, Qt, QThread, QTimer, Signal)
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetrics, QFontMetricsF,
                           QGuiApplication, QIcon, QPainter, QPainterPath, QPen,
                           QPixmap, QPolygonF, QTransform)
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QProgressBar,
                               QPushButton, QScrollArea, QSizePolicy,
                               QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

APP = "huXuh's Macro"
APP_ZH = "huXuh's Macro"
VERSION = "1.3.0"
PROJECT_URL = "https://github.com/hxhdsg666/huXuh-Macro"

# 石墨黑 + 暖白 + 青柠信号色：与 app/theme.py 默认石墨主题同源（色板下沉一级增强纵深）
BG = "#131416"          # 窗口主底：深邃石墨黑
CARD_BG = "#1B1D20"     # 面板/卡片底（主程序 body 色阶）
RAISED = "#24262B"      # 浮起输入框/次级按钮底（主程序 card2 色阶）
SHELL_LINE = "rgba(237,234,226,0.10)"
PANEL_LINE = "rgba(237,234,226,0.09)"
BORDER_STRONG = "rgba(237,234,226,0.16)"
INK = "#F3F2EE"         # 一级暖白主字（高对比白字）
INK_SOFT = "#B5B3AC"    # 二级说明字（与主程序 text2 同源）
INK_MUTED = "#8E8D88"   # 三级注脚/meta 字（在黑底上对比度 >5:1）
ACCENT = "#B8E356"      # 品牌青柠信号色（克制用于游标、激活信号点、进度）
ACCENT_DARK = "#17210A" # 青柠底上的深色勾/字
DANGER = "#E86850"      # 主程序警示色

FONT_UI = "Microsoft YaHei UI"
FONT_DISPLAY = "Microsoft YaHei UI"
FONT_MONO = "Consolas"
FONT_BRAND = "Bahnschrift"

TEXT = {
    "zh": {
        "title": f"{APP_ZH} {VERSION} 安装程序",
        "brand": APP_ZH,
        "title_suffix": "安装程序",
        "poster_brand": "huXuh's Macro",
        "poster_sub": f"v{VERSION} · 本机宏工具",
        "headline": f"安装 {APP_ZH}",
        "installing_headline": f"正在安装 {APP_ZH}",
        "desc": "录制鼠标与键盘操作，在本机按原节奏或倍速回放",
        "install": "立即安装",
        "installing": "正在安装",
        "agree": "我已阅读并同意",
        "license": "许可协议",
        "privacy": "隐私说明",
        "source": "开源声明",
        "dlg_license": "许可协议",
        "dlg_privacy": "隐私说明",
        "dlg_source": "开源声明",
        "dlg_ok": "知道了",
        "custom": "自定义设置",
        "path_label": "安装位置",
        "change": "更改",
        "need": "所需空间",
        "free": "可用空间",
        "opt_autostart": "开机启动",
        "opt_desktop": "桌面快捷方式",
        "opt_startmenu": "开始菜单快捷方式",
        "opt_taskbar": "固定到任务栏",
        "agree_required": "请先勾选同意协议",
        "step_prepare": "正在准备安装文件…",
        "step_files": "正在写入程序文件…",
        "step_shortcut": "正在创建快捷方式与启动项…",
        "step_finish": "正在完成最后配置…",
        "step_s_prepare": "准备",
        "step_s_files": "写入",
        "step_s_shortcut": "快捷方式",
        "step_s_finish": "完成",
        "install_hint": "安装过程中可以最小化，请不要关闭窗口",
        "done_headline": "安装完成",
        "done_sub": f"{APP_ZH} {VERSION} 已准备就绪",
        "installed_to": "安装位置",
        "launch_now": f"启动 {APP_ZH}",
        "finish": "完成",
        "failed_headline": "安装未完成",
        "failed_sub": "安装程序返回了错误，可查看日志后重试",
        "retry": "重试",
        "view_log": "查看日志",
        "cancel_confirm": "正在安装，确定要取消吗？",
        "choose_dir": "选择安装目录",
        "invalid_dir": "安装路径无效或不可写，请重新选择",
        "taskbar_note": "Windows 11 可能限制自动固定任务栏，已创建快捷方式，可右键手动固定",
        "badge_tip": "全部功能本机运行，数据不上传",
        "license_body": (
            "huXuh's Macro是开源的本机鼠标宏工具，采用 MIT 许可证发布。\n\n"
            "本软件仅用于合法的本机桌面自动化，不实现驱动级输入、进程注入、"
            "反检测或绕过游戏反作弊，也不会采集或上传你的个人数据。\n\n"
            "完整许可证文本见项目仓库根目录 LICENSE 文件。"
        ),
        "privacy_body": (
            "隐私说明\n\n"
            "• 宏文件、配置、AI 会话与截图均保存在本机用户目录，不上传服务器。\n"
            "• AI 生成宏由你自行填写模型接口与密钥，请求直接发往你配置的端点。\n"
            "• 卸载只移除程序本体与快捷方式/启动项，不会删除你的宏与设置。\n"
            "• install_lang.txt 仅用于首次启动时匹配界面语言。"
        ),
        "source_body": (
            "开源声明\n\n"
            f"项目地址：{PROJECT_URL}\n"
            "许可证：MIT\n\n"
            "欢迎提交 Issue 与 Pull Request。小孩照片仅作个人品牌视觉使用。"
        ),
    },
    "en": {
        "title": f"{APP} {VERSION} Setup",
        "brand": APP,
        "title_suffix": "Setup",
        "poster_brand": "huXuh's Macro",
        "poster_sub": f"v{VERSION} · Local macro studio",
        "headline": f"Install {APP}",
        "installing_headline": f"Installing {APP}",
        "desc": "Record mouse and keyboard actions, then replay them locally",
        "install": "Install now",
        "installing": "Installing",
        "agree": "I agree to the",
        "license": "License",
        "privacy": "Privacy",
        "source": "Source",
        "dlg_license": "License Agreement",
        "dlg_privacy": "Privacy",
        "dlg_source": "Open Source",
        "dlg_ok": "OK",
        "custom": "Custom settings",
        "path_label": "Location",
        "change": "Change",
        "need": "Required",
        "free": "Free",
        "opt_autostart": "Start with Windows",
        "opt_desktop": "Desktop shortcut",
        "opt_startmenu": "Start Menu shortcut",
        "opt_taskbar": "Pin to taskbar",
        "agree_required": "Accept the agreement first",
        "step_prepare": "Preparing installation files…",
        "step_files": "Copying program files…",
        "step_shortcut": "Creating shortcuts and startup entry…",
        "step_finish": "Finishing setup…",
        "step_s_prepare": "Prepare",
        "step_s_files": "Files",
        "step_s_shortcut": "Shortcuts",
        "step_s_finish": "Finish",
        "install_hint": "You can minimize this window while installing",
        "done_headline": "Installation complete",
        "done_sub": f"{APP} {VERSION} is ready to use",
        "installed_to": "Installed to",
        "launch_now": f"Launch {APP}",
        "finish": "Finish",
        "failed_headline": "Installation failed",
        "failed_sub": "The installer returned an error. Check the log and try again",
        "retry": "Retry",
        "view_log": "View log",
        "cancel_confirm": "Installation is in progress. Cancel anyway?",
        "choose_dir": "Choose install folder",
        "invalid_dir": "The selected folder is invalid or not writable",
        "taskbar_note": "Windows 11 may block auto-pinning. You can pin it from the desktop shortcut",
        "badge_tip": "100% local. Nothing uploaded",
        "license_body": (
            "huXuh's Macro is an open-source local macro tool released under the MIT License.\n\n"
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
            f"Repository: {PROJECT_URL}\n"
            "License: MIT\n\n"
            "Issues and pull requests are welcome. The child portrait is used as personal branding only."
        ),
    },
}

# 左右镜像对称的 5 对（共 10 个）精选功能简介：3 个内列高点 (y=56,164,272) + 2 个外列凹位 (y=110,218)。
# 列线距中心 dx：内列 148、外列 312；信号点位于文字靠圆一侧 16px 处。
# 字体全部清晰易读：中文雅黑 UI（现代）/ 楷体（书体）/ 等线（几何）；英文 Bahnschrift（窄体）/ Georgia（衬线正体，无斜体）。
_FEATURE_SPECS = [
    # 左侧（文字右对齐，信号点在右侧）
    dict(side="l", col="in", y=56, pair=0, meta="F8 · 0.5–5x",
         zh="宏录制回放", en="Macro Replay",
         tip_zh="鼠标键盘录制，原速或倍速回放",
         tip_en="Record and replay mouse & keyboard",
         zh_font=("Microsoft YaHei UI", 23, 600),
         en_font=("Bahnschrift", 22, 600)),
    dict(side="l", col="out", y=110, pair=1, meta="LOCAL",
         zh="脚本库", en="Script Library",
         tip_zh="本地脚本集中管理与一键回放",
         tip_en="Manage and replay local scripts",
         zh_font=("KaiTi", 24, 400),
         en_font=("Georgia", 20, 400)),
    dict(side="l", col="in", y=164, pair=2, meta="PROMPT",
         zh="AI 生成宏", en="AI Macros",
         tip_zh="一句话描述需求，自动生成宏脚本",
         tip_en="Describe a task, generate a macro",
         zh_font=("Microsoft YaHei UI", 22, 600),
         en_font=("Georgia", 22, 400)),
    dict(side="l", col="out", y=218, pair=3, meta="GLOBAL",
         zh="全局热键", en="Hotkeys",
         tip_zh="自定义热键启停录制与回放",
         tip_en="Global hotkeys to record and stop",
         zh_font=("DengXian", 22, 600),
         en_font=("Bahnschrift", 21, 600)),
    dict(side="l", col="in", y=272, pair=4, meta="ESC",
         zh="一键急停", en="E-Stop",
         tip_zh="急停键可改绑，立即停下所有任务",
         tip_en="Rebindable key stops every task",
         zh_font=("Microsoft YaHei UI", 22, 600),
         en_font=("Bahnschrift", 21, 600)),

    # 右侧（文字左对齐，信号点在左侧；与左侧逐对共享 y 形成水平对齐）
    dict(side="r", col="in", y=56, pair=0, meta="0.1ms",
         zh="自动连点器", en="Auto Clicker",
         tip_zh="0.1ms 毫秒级连点与节奏控制",
         tip_en="0.1ms clicks with rhythm control",
         zh_font=("Microsoft YaHei UI", 23, 600),
         en_font=("Bahnschrift", 22, 600)),
    dict(side="r", col="out", y=110, pair=1, meta="0.5–5x",
         zh="倍速循环", en="Speed & Loop",
         tip_zh="0.5–5x 倍速、定次循环与倒计时",
         tip_en="0.5–5x speed, loops and countdown",
         zh_font=("DengXian", 22, 600),
         en_font=("Georgia", 20, 400)),
    dict(side="r", col="in", y=164, pair=2, meta="TARGET",
         zh="目标窗口", en="Target Window",
         tip_zh="自动切到目标窗口并跟随位置",
         tip_en="Focus and follow target window",
         zh_font=("Microsoft YaHei UI", 22, 600),
         en_font=("Bahnschrift", 21, 600)),
    dict(side="r", col="out", y=218, pair=3, meta="JITTER",
         zh="随机波动", en="Rhythm",
         tip_zh="三种节奏曲线与间隔随机波动",
         tip_en="Rhythm curves and interval jitter",
         zh_font=("KaiTi", 23, 400),
         en_font=("Georgia", 20, 400)),
    dict(side="r", col="in", y=272, pair=4, meta="LOCAL",
         zh="数据不上传", en="100% Local",
         tip_zh="宏与配置仅存本机，无需驱动",
         tip_en="Local-only data, no drivers needed",
         zh_font=("Microsoft YaHei UI", 22, 600),
         en_font=("Bahnschrift", 21, 600)),
]


def _res(name: str) -> Path:
    """读取 PyInstaller 打包进 _MEIPASS 的资源；开发态回退到 brand 目录。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for d in (base, Path(__file__).resolve().parent / "output",
              Path(__file__).resolve().parent.parent / "app/assets/brand",
              Path(__file__).resolve().parent.parent):
        p = d / name
        if p.exists():
            return p
    return base / name


def apply_window_icon(app: QApplication, win: QWidget) -> None:
    """给安装窗口绑定真实多尺寸 ICO，修复任务栏 / Alt-Tab 显示空图标。

    PyInstaller 的 --icon 只写进 EXE 资源，Qt 窗口若未显式 setWindowIcon，
    任务栏仍会用 Qt 默认空白图标；再补发 WM_SETICON 保证 16/32/256 各尺寸
    均来自我们生成的 app.ico，而不是被 Qt 二次缩放的位图。
    """
    ico = _res("app.ico")
    if not ico.exists():
        return
    icon = QIcon(str(ico))
    if icon.isNull():
        return
    app.setWindowIcon(icon)
    win.setWindowIcon(icon)
    if sys.platform != "win32":
        return
    try:
        u32 = ctypes.windll.user32
        u32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u32.LoadImageW.restype = wintypes.HANDLE
        u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                     wintypes.LPARAM]
        u32.SendMessageW.restype = wintypes.LPARAM
        hwnd = int(win.winId())
        for kind, size in ((1, 256), (0, 32)):  # ICON_BIG / ICON_SMALL
            hicon = u32.LoadImageW(None, str(ico), 1, size, size, 0x0010)  # IMAGE_ICON / LR_LOADFROMFILE
            if hicon:
                u32.SendMessageW(hwnd, 0x0080, kind, hicon)  # WM_SETICON
    except Exception:
        pass


def _register_fonts() -> None:
    """显式注册中文书体/几何体与英文几何/衬线字体文件。

    离屏渲染与服务环境不会自动加载全部系统字体；显式注册后 KaiTi、DengXian、
    Bahnschrift、Georgia、Consolas 等字族都能命中真实字形，不会回退成方框或缺字。
    """
    win = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    files = (
        "msyh.ttc", "msyhbd.ttc", "Deng.ttf", "Dengb.ttf",
        "simkai.ttf", "bahnschrift.ttf",
        "georgia.ttf", "georgiab.ttf",
        "consola.ttf", "consolab.ttf",
        "segoeui.ttf", "segoeuib.ttf",
    )
    for f in files:
        fp = win / f
        if fp.exists():
            try:
                QFontDatabase.addApplicationFont(str(fp))
            except Exception:
                pass


def _make_font(spec: tuple, fams: set[str]) -> QFont:
    """按字体族构造字体；若目标族缺失则回退到微软雅黑 UI 保证不缺字。"""
    family, px, weight = spec
    fam = family if family in fams else FONT_UI
    f = QFont(fam)
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(weight))
    f.setItalic(False)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def _default_dir() -> str:
    return os.path.expandvars(r"%LOCALAPPDATA%\Programs\huXuh's Macro")


def _norm_lang(raw: str) -> str | None:
    """把安装器/命令行传来的语言别名归一到 zh / en。"""
    v = raw.strip().lower()
    if v in ("zh", "zh-cn", "zh_cn", "chinese", "chinesesimplified", "cn", "中"):
        return "zh"
    if v in ("en", "en-us", "en_us", "english", "en"):
        return "en"
    return None


def _label(text: str, size: int, color: str = INK, weight: int = 400,
           family: str = FONT_UI, parent=None) -> QLabel:
    lab = QLabel(text, parent)
    lab.setStyleSheet(
        f"QLabel {{ color:{color}; font-family:'{family}'; font-size:{size}px; "
        f"font-weight:{weight}; background:transparent; }}"
    )
    return lab


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _mix_color(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(int(round(_lerp(c1.red(), c2.red(), t))),
                  int(round(_lerp(c1.green(), c2.green(), t))),
                  int(round(_lerp(c1.blue(), c2.blue(), t))),
                  int(round(_lerp(c1.alpha(), c2.alpha(), t))))


class SideCheck(QWidget):
    """圆形勾选框：选中青柠底深黑勾、未选细灰圈，协议未勾警示红圈。"""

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
        r = QRectF(1.2, 1.2, s - 2.4, s - 2.4)
        if self._alert:
            p.setPen(QPen(QColor(DANGER), 2.0))
            p.setBrush(QColor("#231819"))
            p.drawEllipse(r)
        elif self._checked:
            p.setPen(QPen(QColor(ACCENT), 1.5))
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(r)
            p.setPen(QPen(QColor(ACCENT_DARK), 2.3, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            path = QPainterPath()
            path.moveTo(s * 0.28, s * 0.52)
            path.lineTo(s * 0.44, s * 0.68)
            path.lineTo(s * 0.73, s * 0.34)
            p.drawPath(path)
        else:
            col = "#B5B3AC" if self._hover else "rgba(237,234,226,0.36)"
            p.setPen(QPen(QColor(col), 1.5))
            p.setBrush(QColor("#24262B") if self._hover else Qt.BrushStyle.NoBrush)
            p.drawEllipse(r)
        p.end()


class PillButton(QPushButton):
    """胶囊主/次按钮：主按钮暖白底深黑字（黑底上最克制醒目），次按钮深灰底细线白字。"""

    def __init__(self, text: str = "", parent=None, primary: bool = True, height: int = 48):
        super().__init__(text, parent)
        self.setFixedHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._primary = primary
        self._apply_style()

    def _apply_style(self) -> None:
        rad = max(12, min(28, self.height() // 2))
        if self._primary:
            self.setStyleSheet(
                f"QPushButton {{ border: none; border-radius: {rad}px; "
                f"background: #EDEAE2; color: {BG}; padding: 0 24px; "
                f"font-family:'{FONT_UI}'; font-size: 15px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: #FFFFFF; }}"
                f"QPushButton:pressed {{ background: #D6D3CA; padding-top: 1px; }}"
                f"QPushButton:disabled {{ background: #3A3D43; color: #7E8086; }}"
            )
        else:
            self.setStyleSheet(
                f"QPushButton {{ border: 1px solid rgba(237,234,226,0.16); border-radius: {rad}px; "
                f"background: {RAISED}; color: {INK}; padding: 0 20px; "
                f"font-family:'{FONT_UI}'; font-size: 14px; font-weight: 500; }}"
                f"QPushButton:hover {{ background: #2C2F35; border-color: rgba(237,234,226,0.28); }}"
                f"QPushButton:pressed {{ background: #1D1F23; }}"
            )


SolidButton = PillButton  # 兼容旧引用名


class WinButton(QPushButton):
    """标题栏窗口按钮：矢量绘制横线/叉号，不依赖可能缺字的符号字体。"""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind  # "min" | "close"
        self._hover = False
        self.setFixedSize(32, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton { border:none; background:transparent; padding:0; }")

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#C94535") if self.kind == "close" else QColor(237, 234, 226, 22))
            p.drawRoundedRect(QRectF(2, 2, w - 4, h - 4), 6, 6)
        if self._hover and self.kind == "close":
            pen_color = "#FFFFFF"
        else:
            pen_color = INK if self._hover else INK_SOFT
        p.setPen(QPen(QColor(pen_color), 1.5, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        cx, cy = w / 2.0, h / 2.0
        if self.kind == "min":
            p.drawLine(QPointF(cx - 4.5, cy), QPointF(cx + 4.5, cy))
        else:
            p.drawLine(QPointF(cx - 4.0, cy - 4.0), QPointF(cx + 4.0, cy + 4.0))
            p.drawLine(QPointF(cx + 4.0, cy - 4.0), QPointF(cx - 4.0, cy + 4.0))
        p.end()


class ToggleButton(QPushButton):
    """v1.2.0 底部右侧「自定义设置」文字链接按钮 + 矢量箭头（安静无厚框）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = ""
        self._expanded = False
        self._hover = False
        self.setFixedHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton { border:none; background:transparent; padding:0; }")

    def _font(self) -> QFont:
        f = QFont(FONT_UI)
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Medium)
        return f

    def set_label(self, text: str) -> None:
        self._text = text
        super().setText(text)
        fm = QFontMetricsF(self._font())
        self.setFixedWidth(max(88, math.ceil(fm.horizontalAdvance(text)) + 12 + 12 + 8))
        self.update()

    def setText(self, text: str) -> None:  # noqa: N802 - Qt 接口名
        self.set_label(text)

    def set_expanded(self, on: bool) -> None:
        self._expanded = bool(on)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        f = self._font()
        p.setFont(f)
        col = QColor(INK if (self._hover or self._expanded) else INK_SOFT)
        p.setPen(col)
        p.drawText(QRectF(0, 0, self.width() - 22, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
        ax = self.width() - 16.0
        ay = self.height() / 2.0
        p.setPen(QPen(QColor(ACCENT if (self._hover or self._expanded) else INK_SOFT),
                      1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        path = QPainterPath()
        if self._expanded:
            path.moveTo(ax, ay + 2.4)
            path.lineTo(ax + 4.0, ay - 2.0)
            path.lineTo(ax + 8.0, ay + 2.4)
        else:
            path.moveTo(ax, ay - 2.4)
            path.lineTo(ax + 4.0, ay + 2.0)
            path.lineTo(ax + 8.0, ay - 2.4)
        p.drawPath(path)
        p.end()


class Shell(QFrame):
    """深石墨黑圆角外壳：同色阶极微明度过渡 + 1px 暖白细线（无发光、无彩晕、无噪点）。"""

    def __init__(self, photo: QPixmap | None = None, parent=None):
        super().__init__(parent)
        self.photo = photo if photo is not None else QPixmap()
        self.lang = "zh"
        self.setObjectName("shell")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), 16, 16)
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor(BG))
        # 极克制的顶部同灰阶微高光（#18191C -> #131416），只提亮 2% 明度，不产生色彩感
        from PySide6.QtGui import QLinearGradient
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor("#17181B"))
        grad.setColorAt(0.32, QColor(BG))
        grad.setColorAt(1.0, QColor("#111214"))
        p.fillRect(self.rect(), grad)
        p.setClipping(False)
        p.setPen(QPen(QColor(237, 234, 226, 26), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 16, 16)
        p.end()


class PosterField(QWidget):
    """中心全身小孩徽章 + 左右镜像对称功能词矩阵 + 信号游标巡回触发。

    布局是确定性解析排布（无随机、无旋转、无迭代抖动）：
      - 左列 5 词与右列 5 词共享 5 条严格水平基线 (y = 56, 110, 164, 218, 272)；
      - 每侧「内列 3 词」与「外列 2 词」形成菱形错位，列线严格对齐，词组矩形互不重叠、不压中央圆；
      - 常驻动效只有一枚沿轨道细环流转的青柠游标（宏事件回放指针），触发对应功能词点亮；
        文字本身不摇晃、不旋转，任何时刻都清晰锐利。
    """

    R = 92.0        # 照片徽章圆半径（直径 184px，容纳完整小孩全身）
    R_ORBIT = 104.0 # 外圈细轨道环半径

    def __init__(self, photo: QPixmap, parent=None):
        super().__init__(parent)
        self.photo = photo
        self.lang = "zh"
        self._items: list[dict] = []
        self._hover_idx = -1
        self._hover_badge = False
        self._t = 0.0
        self._born = time.perf_counter()
        self._entrance_done = False
        self._time_frozen: float | None = None
        self._progress_active = False
        self._progress = 0.0
        self._badge_pix = QPixmap()
        self._last_tick = time.perf_counter()

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    # ---------------- 生命周期与动效 ----------------

    def _poster_h_get(self) -> int:
        return self.height()

    def _poster_h_set(self, v: int) -> None:
        self.setFixedHeight(int(round(v)))

    posterH = Property(int, _poster_h_get, _poster_h_set)

    def showEvent(self, e):
        self._last_tick = time.perf_counter()
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.05, max(0.0, now - self._last_tick))
        self._last_tick = now
        if self._time_frozen is None:
            self._t += dt
        if not self._entrance_done and (now - self._born) > 1.0:
            self._entrance_done = True
        t = self._effective_t()
        for i, it in enumerate(self._items):
            target = self._target_glow(i, t)
            it["glow"] += (target - it["glow"]) * min(1.0, dt * 10.0)
            if abs(it["glow"] - target) < 0.004:
                it["glow"] = target
        self.update()

    def _effective_t(self) -> float:
        return self._time_frozen if self._time_frozen is not None else self._t

    def set_time(self, seconds: float | None) -> None:
        self._time_frozen = seconds
        if seconds is not None and self._items:
            for i, it in enumerate(self._items):
                it["glow"] = self._target_glow(i, seconds)
        self.update()

    def finish_entrance(self) -> None:
        self._entrance_done = True
        self._born = time.perf_counter() - 10.0
        self.update()

    def set_progress_active(self, on: bool) -> None:
        self._progress_active = bool(on)
        self.update()

    def set_progress(self, pct: float) -> None:
        self._progress = max(0.0, min(100.0, float(pct)))
        self.update()

    # ---------------- 几何与文案 ----------------

    def badge_center(self) -> QPointF:
        return QPointF(self.width() * 0.5, self.height() * 0.47)

    def _poster_k(self) -> float:
        """小屏压缩海报高度时的等比缩放系数（正常 344px 高度时恒为 1.0）。"""
        return min(1.0, max(0.6, self.height() / 344.0))

    def set_lang(self, lang: str) -> None:
        if lang not in ("zh", "en"):
            return
        if lang == self.lang and self._items:
            return
        self.lang = lang
        self._hover_idx = -1
        self._hover_badge = False
        self._build_items()
        self.update()

    def resizeEvent(self, e):
        if self._items and (abs(self._items[0]["last_w"] - self.width()) > 0.5
                            or abs(self._items[0]["last_h"] - self.height()) > 0.5):
            self._place_items()
        self.update()
        super().resizeEvent(e)

    def _ensure_badge_pix(self) -> None:
        """把整张照片裁成居中正方形后平滑画入圆内：小孩从帽顶到拖鞋完整保留。"""
        if not self._badge_pix.isNull():
            return
        d = int(round(self.R * 4))  # 4 倍超采样，缩放后依然锐利
        canvas = QPixmap(d, d)
        canvas.fill(Qt.GlobalColor.transparent)
        src = self.photo
        if not src.isNull():
            sw, sh = src.width(), src.height()
            side = min(sw, sh)
            x0 = max(0, (sw - side) // 2)
            y0 = max(0, (sh - side) // 2)
            crop = src.copy(x0, y0, side, side)
            scaled = crop.scaled(d, d, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            p = QPainter(canvas)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            clip = QPainterPath()
            clip.addEllipse(QRectF(0, 0, d, d))
            p.setClipPath(clip)
            p.drawPixmap(QRectF(0, 0, d, d), scaled, QRectF(scaled.rect()))
            p.end()
        self._badge_pix = canvas

    def _build_items(self) -> None:
        fams = set(QFontDatabase.families())
        self._items = []
        for spec in _FEATURE_SPECS:
            zh = self.lang == "zh"
            text = spec["zh"] if zh else spec["en"]
            f_main = _make_font(spec["zh_font"] if zh else spec["en_font"], fams)
            f_meta = QFont(FONT_MONO)
            f_meta.setPixelSize(11)
            f_meta.setWeight(QFont.Weight.Normal)
            fm_m = QFontMetricsF(f_main)
            fm_f = QFontMetricsF(f_meta)
            self._items.append({
                "text": text,
                "meta": spec["meta"],
                "tip": spec["tip_zh"] if zh else spec["tip_en"],
                "side": spec["side"],
                "col": spec["col"],
                "y": float(spec["y"]),
                "pair": int(spec["pair"]),
                "font": f_main,
                "meta_font": f_meta,
                "fm_main": fm_m,
                "fm_meta": fm_f,
                "main_ink": fm_m.tightBoundingRect(text),
                "meta_ink": fm_f.tightBoundingRect(spec["meta"]),
                "adv_main": fm_m.horizontalAdvance(text),
                "adv_meta": fm_f.horizontalAdvance(spec["meta"]),
                "glow": 0.0,
                "last_w": -1.0,
                "last_h": -1.0,
            })
        self._place_items()

    def _place_items(self) -> None:
        """计算每个词的对齐列线、绘制基线、信号点坐标与组外接框（纯水平无旋转）。"""
        w, h = float(self.width()), float(self.height())
        if w < 50 or h < 50:
            return
        cx = w * 0.5
        dx_in, dx_out = 148.0, 312.0
        y_scale = h / 344.0
        for it in self._items:
            is_left = it["side"] == "l"
            dx = dx_in if it["col"] == "in" else dx_out
            if is_left:
                # 左列：组右边缘对齐 text_edge，信号点在文字右侧 16px
                text_edge = cx - dx
                dot_x = text_edge + 16.0
                group_x = text_edge - 240.0  # 碰撞外框向文字延伸方向预留充足宽度（绘制时按实测文字宽）
            else:
                text_edge = cx + dx
                dot_x = text_edge - 16.0
                group_x = text_edge
            row_y = it["y"] * y_scale

            # 以真实墨迹框精确计算整组（主词 m_h + 4px + 注脚 f_h）垂直居中于 row_y
            m_h = max(10.0, it["main_ink"].height())
            f_h = max(8.0, it["meta_ink"].height())
            main_top = row_y - (m_h + 4.0 + f_h) * 0.5
            b1 = main_top - it["main_ink"].top()
            meta_top = main_top + m_h + 4.0
            b2 = meta_top - it["meta_ink"].top()

            w_used = max(it["adv_main"], it["main_ink"].right() - min(0.0, it["main_ink"].left()),
                         it["adv_meta"], it["meta_ink"].width()) + 6.0
            gx = (text_edge - w_used) if is_left else text_edge
            group_h = (meta_top + f_h) - main_top + 4.0
            it["text_edge"] = text_edge
            it["dot_x"] = dot_x
            it["dot_y"] = main_top + m_h * 0.5
            it["b1"] = b1
            it["b2"] = b2
            it["group_w"] = w_used
            it["group_rect_base"] = QRectF(gx, main_top - 2.0, w_used, group_h)
            it["last_w"] = w
            it["last_h"] = h
            # 信号点相对圆心的方位角，决定游标巡游到哪个角度时触发它
            c = self.badge_center()
            it["angle"] = math.atan2(it["dot_y"] - c.y(), it["dot_x"] - c.x())

    # ---------------- 绘制坐标与命中测试 ----------------

    def _entrance_factor(self, i: int) -> tuple[float, float]:
        """返回第 i 个词的 (透明度, 垂直位移)。一次性对称错峰淡入，位移最多 8px。"""
        if self._entrance_done:
            return 1.0, 0.0
        elapsed = 0.0 if self._time_frozen is not None else (time.perf_counter() - self._born)
        delay = self._items[i]["pair"] * 0.045  # 5 对按对错峰（<6 组），左右同时入场
        u = max(0.0, min(1.0, (elapsed - delay) / 0.36))
        if u <= 0.0:
            return 0.0, 8.0
        # cubic-bezier(0.22, 1, 0.36, 1) 近似缓出：1-(1-u)^3
        ease = 1.0 - (1.0 - u) ** 3
        return min(1.0, u * 1.4), (1.0 - ease) * 8.0

    def item_world_rect(self, i: int, t: float | None = None) -> QRectF:
        """第 i 个功能词在时刻 t 的外接矩形（文字+参数注脚整组）。"""
        it = self._items[i]
        alpha, dy = self._entrance_factor(i)
        _ = alpha
        return it["group_rect_base"].translated(0, dy)

    def item_dot_pos(self, i: int, t: float | None = None) -> QPointF:
        it = self._items[i]
        _alpha, dy = self._entrance_factor(i)
        return QPointF(it["dot_x"], it["dot_y"] + dy)

    def _cursor_angle(self, t: float) -> float:
        # 游标周期 18 秒一圈，从正上方顺时针缓慢流转
        return -math.pi / 2.0 + (t * 2.0 * math.pi / 18.0)

    def _target_glow(self, i: int, t: float) -> float:
        if self._hover_idx == i:
            return 1.0
        if self._progress_active:
            return 0.0
        it = self._items[i]
        cur = self._cursor_angle(t)
        diff = math.atan2(math.sin(it["angle"] - cur), math.cos(it["angle"] - cur))
        # 游标接近时平滑点亮（角窗口约 ±22°）
        v = 1.0 - abs(diff) / 0.38
        return max(0.0, min(1.0, v))

    def _hit_item(self, pos: QPointF) -> int:
        for i, it in enumerate(self._items):
            if it["group_rect_base"].adjusted(-6, -6, 8, 6).contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, e):
        pos = e.position()
        idx = self._hit_item(pos)
        c = self.badge_center()
        over_badge = math.hypot(pos.x() - c.x(), pos.y() - c.y()) <= self.R * self._poster_k() + 4.0
        if idx != self._hover_idx or (over_badge and idx < 0) != self._hover_badge:
            self._hover_idx = idx
            self._hover_badge = over_badge and idx < 0
            for i, it in enumerate(self._items):
                it["glow"] = self._target_glow(i, self._effective_t())
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._hover_idx = -1
        self._hover_badge = False
        self.update()
        super().leaveEvent(e)

    # ---------------- 主绘制 ----------------

    def paintEvent(self, _):
        self._ensure_badge_pix()
        t = self._effective_t()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        self._draw_badge_and_orbit(p, t)
        self._draw_items(p, t)

        tip_text = None
        anchor = None
        if 0 <= self._hover_idx < len(self._items):
            tip_text = self._items[self._hover_idx]["tip"]
            anchor = self.item_world_rect(self._hover_idx, t)
        elif self._hover_badge:
            tip_text = TEXT[self.lang]["badge_tip"]
            c = self.badge_center()
            # 徽章悬停锚点直接用轨道环圆外接矩形，让上方专用候选自然落在轨道环正上方
            ro_ = self.R_ORBIT * self._poster_k()
            anchor = QRectF(c.x() - ro_, c.y() - ro_, ro_ * 2, ro_ * 2)
        if tip_text and anchor is not None:
            self._draw_tip_card(p, tip_text, anchor)
        p.end()

    def _draw_badge_and_orbit(self, p: QPainter, t: float) -> None:
        c = self.badge_center()
        k = self._poster_k()
        r = self.R * k
        ro = self.R_ORBIT * k
        alpha = 1.0
        rise = 0.0
        if not self._entrance_done:
            elapsed = 0.0 if self._time_frozen is not None else (time.perf_counter() - self._born)
            u = max(0.0, min(1.0, elapsed / 0.36))
            alpha = min(1.0, u * 1.4)
            ease = 1.0 - (1.0 - u) ** 3
            rise = -(1.0 - ease) * 8.0

        p.save()
        p.setOpacity(alpha)
        cy = c.y() + rise

        # 外圈细轨道环（1px hairline；进度模式下做进度轨道）
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(237, 234, 226, 24), 1.0))
        p.drawEllipse(QPointF(c.x(), cy), ro, ro)

        # 信号游标或安装进度弧
        if self._progress_active:
            span = -int(round(self._progress * 3.6 * 16))
            if span != 0:
                p.setPen(QPen(QColor(ACCENT), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(QRectF(c.x() - ro, cy - ro, ro * 2, ro * 2), 90 * 16, span)
            ang_rad = math.radians(90.0 - self._progress * 3.6)
            kx = c.x() + ro * math.cos(ang_rad)
            ky = cy - ro * math.sin(ang_rad)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(QPointF(kx, ky), 3.2 * k, 3.2 * k)
        else:
            ang = self._cursor_angle(t)
            # 游标后方的短细弧尾迹：ang 是屏幕顺时针角，Qt drawArc 正角为逆时针，
            # 故从 -degrees(ang) 画正跨度 +degrees(seg) 正好覆盖游标后方 [ang-seg, ang] 区间。
            tail_rect = QRectF(c.x() - ro, cy - ro, ro * 2, ro * 2)
            for seg_len, a_val, wpen in ((0.22, 36, 1.4), (0.11, 80, 1.6)):
                p.setPen(QPen(QColor(184, 227, 86, a_val), wpen, Qt.PenStyle.SolidLine,
                              Qt.PenCapStyle.RoundCap))
                p.drawArc(tail_rect, int(round(-math.degrees(ang) * 16)),
                          int(round(math.degrees(seg_len) * 16)))
            kx = c.x() + ro * math.cos(ang)
            ky = cy + ro * math.sin(ang)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(QPointF(kx, ky), 2.8 * k, 2.8 * k)

        # 中央全身小孩圆形徽章：深色底座圈 + 圆形完整照片 + 1.2px 细高光边
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0B0C0D"))
        p.drawEllipse(QPointF(c.x(), cy + 2.0), r + 4.0, r + 4.0)
        p.drawEllipse(QPointF(c.x(), cy), r + 3.5, r + 3.5)

        p.save()
        clip = QPainterPath()
        clip.addEllipse(QPointF(c.x(), cy), r, r)
        p.setClipPath(clip)
        p.drawPixmap(QRectF(c.x() - r, cy - r, r * 2, r * 2), self._badge_pix,
                     QRectF(self._badge_pix.rect()))
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(237, 234, 226, 40), 1.2))
        p.drawEllipse(QPointF(c.x(), cy), r, r)

        # 徽章下方品牌字标（暖白无框）与版本小注（等宽灰字）
        fb = QFont(FONT_BRAND if self.lang == "en" else FONT_UI)
        fb.setPixelSize(max(11, int(round(16 * k))))
        fb.setWeight(QFont.Weight.DemiBold)
        p.setFont(fb)
        p.setPen(QColor(INK))
        p.drawText(QRectF(c.x() - 140, cy + r + 20 * k, 280, 24),
                   Qt.AlignmentFlag.AlignCenter, TEXT[self.lang]["poster_brand"])
        fm_ = QFont(FONT_MONO)
        fm_.setPixelSize(max(9, int(round(11 * k))))
        p.setFont(fm_)
        p.setPen(QColor(INK_MUTED))
        p.drawText(QRectF(c.x() - 160, cy + r + 46 * k, 320, 18),
                   Qt.AlignmentFlag.AlignCenter, f"v{VERSION}")
        p.restore()

    def _draw_items(self, p: QPainter, t: float) -> None:
        c = self.badge_center()
        col_dim = QColor(INK)            # 未触发即暖白高对比白字（任何词都不显灰、不读成禁用态）
        col_hot = QColor("#FFFFFF")      # 信号游标触发时纯白
        col_meta_dim = QColor("#A9A7A0")
        col_meta_hot = QColor(ACCENT)
        col_dot_dim = QColor(237, 234, 226, 78)

        if self._progress_active:
            # 安装进度页：功能词退为安静的浅灰白陪衬，游标点亮停止（保留悬停白字）
            col_dim = QColor("#8F8E89")

        for i, it in enumerate(self._items):
            alpha, dy = self._entrance_factor(i)
            if alpha <= 0.01:
                continue
            glow = it["glow"] if not self._progress_active or self._hover_idx == i else 0.0
            is_left = it["side"] == "l"
            align = (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter) if is_left else (
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            text_edge = it["text_edge"]
            dot_x = it["dot_x"]
            dot_y = it["dot_y"] + dy

            # 激活信号连线：仅内列近轨道的词画短促径向刻度线到轨道环；
            # 外列离轨道环远的词不拉长斜线（避免横穿画布或擦过小孩脸侧），改为信号点外圈光晕环。
            if glow > 0.03 and not self._progress_active:
                ro = self.R_ORBIT * self._poster_k()
                vx, vy = dot_x - c.x(), dot_y - c.y()
                dist = math.hypot(vx, vy)
                ux, uy = vx / dist, vy / dist
                p.save()
                p.setOpacity(alpha)
                if dist - ro <= 72.0 and dist > ro + 10.0:
                    px = c.x() + ux * ro
                    py = c.y() + uy * ro
                    p.setPen(QPen(QColor(184, 227, 86, int(round(120 * glow))), 1.1))
                    p.drawLine(QPointF(dot_x + ux * 7.0, dot_y + uy * 7.0),
                               QPointF(px - ux * 2.0, py - uy * 2.0))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(184, 227, 86, int(round(210 * glow))))
                    p.drawEllipse(QPointF(px, py), 2.0, 2.0)
                else:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(QColor(184, 227, 86, int(round(90 * glow))), 1.0))
                    p.drawEllipse(QPointF(dot_x, dot_y), 7.0, 7.0)
                p.restore()

            p.save()
            p.setOpacity(alpha)
            # 信号小圆点：暗灰 -> 青柠平滑过渡
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_mix_color(col_dot_dim, QColor(ACCENT), glow))
            d_r = 2.8 + 0.5 * glow
            p.drawEllipse(QPointF(dot_x, dot_y), d_r, d_r)

            # 主词（水平 0°，字距 0，清晰锐利）
            p.setFont(it["font"])
            p.setPen(_mix_color(col_dim, col_hot, glow))
            rect_main = QRectF(text_edge - 360, it["b1"] - it["fm_main"].ascent() - 2,
                               360, it["fm_main"].height() + 4) if is_left else (
                QRectF(text_edge, it["b1"] - it["fm_main"].ascent() - 2,
                       360, it["fm_main"].height() + 4))
            # 直接以精确 baseline 画点，避免 QStaticText 布局误差：左列用 advance 计算右对齐起点
            adv_m = it["fm_main"].horizontalAdvance(it["text"])
            x_main = (text_edge - adv_m) if is_left else text_edge
            p.drawText(QPointF(x_main, it["b1"] + dy), it["text"])

            # 参数注脚（Consolas 等宽小读数）
            p.setFont(it["meta_font"])
            p.setPen(_mix_color(col_meta_dim, col_meta_hot, glow))
            adv_f = it["fm_meta"].horizontalAdvance(it["meta"])
            x_meta = (text_edge - adv_f) if is_left else text_edge
            p.drawText(QPointF(x_meta, it["b2"] + dy), it["meta"])
            p.restore()
            _ = rect_main

    def _tip_card_rect(self, text: str, target: QRectF) -> QRectF:
        """计算悬停说明卡位置：多候选打分，避开中央小孩轨道圆、其它功能词与画布边界。"""
        f = QFont(FONT_UI)
        f.setPixelSize(12)
        fm = QFontMetricsF(f)
        tw = fm.horizontalAdvance(text)
        bw = min(self.width() - 24.0, max(148.0, math.ceil(tw) + 32.0))
        bh = 34.0
        w, h = float(self.width()), float(self.height())
        c = self.badge_center()
        exclude_r = (self.R + 8.0) * self._poster_k()          # 绝不靠近小孩徽章 rim
        soft_r = (self.R_ORBIT + 4.0) * self._poster_k()       # 尽量不压轨道细环

        raw_candidates = [
            QRectF(c.x() - bw / 2, (c.y() - soft_r) - 8 - bh, bw, bh),  # 正上方居中（徽章悬停首选）
            QRectF(target.center().x() - bw / 2, target.top() - 6 - bh, bw, bh),
            QRectF(target.center().x() - bw / 2, target.bottom() + 6, bw, bh),
            QRectF(target.left() - 12 - bw, target.center().y() - bh / 2, bw, bh),
            QRectF(target.right() + 12, target.center().y() - bh / 2, bw, bh),
            QRectF(target.right() - bw, target.top() - 6 - bh, bw, bh),
            QRectF(target.left(), target.top() - 6 - bh, bw, bh),
            QRectF(target.right() - bw, target.bottom() + 6, bw, bh),
            QRectF(target.left(), target.bottom() + 6, bw, bh),
            QRectF(c.x() - bw / 2, (c.y() + soft_r) + 8, bw, bh),       # 正下方居中兜底
        ]
        others = [it["group_rect_base"] for it in self._items
                  if not it["group_rect_base"].intersects(target)]
        # 徽章下方品牌字标与版本号区域同样必须避让
        brand_rect = QRectF(c.x() - 90.0, c.y() + (self.R + 16.0) * self._poster_k(),
                            180.0, 56.0 * self._poster_k())
        best_r, best_score = None, float("inf")
        for cand in raw_candidates:
            r = QRectF(cand)
            r.moveLeft(max(10.0, min(w - bw - 10.0, r.left())))
            r.moveTop(max(4.0, min(h - bh - 4.0, r.top())))
            nx = min(max(c.x(), r.left()), r.right())
            ny = min(max(c.y(), r.top()), r.bottom())
            dist_c = math.hypot(nx - c.x(), ny - c.y())
            score = max(0.0, exclude_r - dist_c) * 300.0
            score += max(0.0, soft_r - dist_c) * 12.0
            if r.intersects(target.adjusted(-2, -2, 2, 2)):
                # 功能词悬停绝不压住该词文字；徽章轨道环锚点也尽量不压环
                is_word_target = any(it["group_rect_base"].intersects(target) for it in self._items)
                score += 8000.0 if is_word_target else 400.0
            for o in others:
                # 其它功能词周围留 10px 水平呼吸余量，避免卡片挤在相邻词旁边造成归属歧义
                pad_o = o.adjusted(-10, -6, 10, 6)
                if r.intersects(pad_o):
                    inter = r.intersected(pad_o)
                    score += 4000.0 + inter.width() * inter.height() * 0.2
            if r.intersects(brand_rect):
                score += 8000.0
            # 干净候选中优先离当前功能词最近或居中的候选
            score += math.hypot(r.center().x() - target.center().x(),
                                r.center().y() - target.center().y()) * 0.04
            if score < best_score:
                best_score, best_r = score, r
        return best_r

    def _draw_tip_card(self, p: QPainter, text: str, target: QRectF) -> None:
        r = self._tip_card_rect(text, target)
        # 卡片与所属词之间的短连接刻度：一眼看清提示属于哪个功能词
        p.save()
        p.setPen(QPen(QColor(184, 227, 86, 130), 1.0))
        if r.bottom() <= target.top():
            tx = min(max(target.center().x(), r.left() + 12.0), r.right() - 12.0)
            p.drawLine(QPointF(tx, r.bottom()), QPointF(tx, target.top()))
        elif r.top() >= target.bottom():
            tx = min(max(target.center().x(), r.left() + 12.0), r.right() - 12.0)
            p.drawLine(QPointF(tx, r.top()), QPointF(tx, target.bottom()))
        elif r.right() <= target.left():
            ty = min(max(target.center().y(), r.top() + 8.0), r.bottom() - 8.0)
            p.drawLine(QPointF(r.right(), ty), QPointF(target.left(), ty))
        elif r.left() >= target.right():
            ty = min(max(target.center().y(), r.top() + 8.0), r.bottom() - 8.0)
            p.drawLine(QPointF(r.left(), ty), QPointF(target.right(), ty))
        p.restore()
        f = QFont(FONT_UI)
        f.setPixelSize(12)
        fm = QFontMetricsF(f)
        p.save()
        p.setPen(QPen(QColor(237, 234, 226, 36), 1.0))
        p.setBrush(QColor("#1E2024"))
        p.drawRoundedRect(r, 8, 8)
        # 左侧青柠小信号条
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(QRectF(r.left() + 10, r.top() + 10, 3, r.height() - 20), 1.5, 1.5)
        p.setFont(f)
        p.setPen(QColor(INK))
        shown = text if fm.horizontalAdvance(text) <= r.width() - 30 else fm.elidedText(
            text, Qt.TextElideMode.ElideRight, int(r.width() - 30))
        p.drawText(QRectF(r.left() + 22, r.top(), r.width() - 30, r.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shown)
        p.restore()


class InfoDialog(QDialog):
    """石墨黑协议阅读弹窗：细线卡片 + 暖白正文 + 暖白胶囊确认按钮。"""

    def __init__(self, title: str, body: str, parent=None, ok_text: str = "OK"):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(560, 428)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        card = QFrame(self)
        card.setStyleSheet(
            f"QFrame {{ background:{CARD_BG}; border:1px solid rgba(237,234,226,0.14); border-radius:14px; }}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        head = QHBoxLayout()
        head.addWidget(_label(title, 17, INK, 600, FONT_UI))
        head.addStretch()
        close = WinButton("close")
        close.clicked.connect(self.accept)
        head.addWidget(close)
        lay.addLayout(head)
        lay.addSpacing(8)
        browser = QTextBrowser()
        browser.setPlainText(body)
        browser.setStyleSheet(
            f"QTextBrowser {{ border:none; background:transparent; color:#D6D4CE; "
            f"font-family:'{FONT_UI}'; font-size:13px; }}"
            f"QScrollBar:vertical {{ background:transparent; width:8px; }}"
            f"QScrollBar::handle:vertical {{ background:rgba(237,234,226,0.2); border-radius:4px; min-height:24px; }}"
        )
        lay.addWidget(browser, 1)
        lay.addSpacing(12)
        brow = QHBoxLayout()
        brow.addStretch()
        ok = PillButton(ok_text, card, primary=True, height=36)
        ok.setFixedWidth(112)
        ok.setStyleSheet(ok.styleSheet().replace("font-size: 15px", "font-size: 13px"))
        ok.clicked.connect(self.accept)
        brow.addWidget(ok)
        lay.addLayout(brow)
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
        while True:
            rc = self.proc.poll()
            txt = ""
            if self.log_path.exists():
                try:
                    txt = self.log_path.read_text(encoding="utf-8-sig", errors="replace")
                except OSError:
                    txt = ""
            files = txt.count("Installing the file")
            icons = txt.count("Creating the icon")
            if "Saving uninstall information" in txt or "Saving uninstall" in txt:
                stage, pct = "finish", 92
            elif icons or "Registry entry" in txt:
                stage, pct = "shortcut", min(92, 80 + icons * 3)
            elif files:
                # 平滑曲线：随已写文件数持续前进但永不提前触顶 80%，避免大批量小文件瞬间把进度顶满后干等
                stage, pct = "files", min(79, 10 + int(70.0 * (1.0 - math.exp(-files / 420.0))))
            else:
                stage, pct = "prepare", 8
            if pct != last_pct:
                last_pct = pct
                self.progress.emit(pct, stage)
            if rc is not None:
                break
            time.sleep(0.25)
        self.progress.emit(100 if rc == 0 else last_pct, "finish")
        self.finished_ok.emit(rc if not self._stopped else -2, str(self.log_path))


class SetupWindow(QWidget):
    W = 1040
    TITLE_H = 40
    POSTER_H = 344
    PAGES_H = 200
    # 收起态窗口总高 = 上下外边距 16 + 标题栏 40 + 海报舞台 344 + 内容区 200 = 600px。
    # 内容区没有任何弹性空当，展开窗口时只增加与面板等高的高度，文字与按钮位置纹丝不动。
    COLLAPSED_H = 16 + TITLE_H + POSTER_H + PAGES_H
    STEP_ORDER = ("prepare", "files", "shortcut", "finish")

    def __init__(self):
        super().__init__()
        self.lang = "zh" if self._system_zh() else "en"
        self.t = TEXT[self.lang]
        self.expanded = False
        self.panel_h = 0
        self.worker: InstallWorker | None = None
        self.log_path = Path(tempfile.gettempdir()) / "huxuh_macro_install.log"
        self._last_stage = "prepare"
        self._err_raw: str | None = None
        self._err_log_tail = ""
        self._active_step = 0
        self._all_steps_done = False

        self.setWindowTitle(self.t["title"])
        self.setFixedSize(self.W, self.COLLAPSED_H)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowSystemMenuHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._drag_pos = None

        logo = _res("logo.jpg")
        self.photo = QPixmap(str(logo)) if logo.exists() else QPixmap()
        self._build_ui()
        self.retranslate()
        # 单一高度动画驱动窗口与设置面板（在 _set_win_h 中原子同步），杜绝并行 min/max 钳制与中途留白
        self._anim_h = QPropertyAnimation(self, b"winH", self)
        self._anim_h.setDuration(240)
        self._anim_h.setEasingCurve(QEasingCurve.Type.OutCubic)

    @staticmethod
    def _system_zh() -> bool:
        try:
            return (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 4
        except Exception:
            return True

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        self.shell = Shell(self.photo, self)
        outer.addWidget(self.shell)
        fl = QVBoxLayout(self.shell)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(0)

        # ---- 顶部标题栏 40px（可拖动）----
        bar = QWidget(self.shell)
        bar.setFixedHeight(self.TITLE_H)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(20, 0, 12, 0)
        bl.setSpacing(0)

        dot = QFrame(bar)
        dot.setFixedSize(6, 6)
        dot.setStyleSheet(f"QFrame {{ background:{ACCENT}; border-radius:3px; }}")
        bl.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        bl.addSpacing(8)
        self.title_brand = _label("", 13, INK, 600, FONT_UI, bar)
        bl.addWidget(self.title_brand)
        bl.addSpacing(10)
        self.title_meta = _label("", 11, INK_MUTED, 400, FONT_MONO, bar)
        bl.addWidget(self.title_meta)
        bl.addStretch()

        seg = QFrame(bar)
        seg.setObjectName("langSeg")
        seg.setStyleSheet(
            f"QFrame#langSeg {{ background:{CARD_BG}; border:1px solid rgba(237,234,226,0.12); border-radius:8px; }}"
        )
        segl = QHBoxLayout(seg)
        segl.setContentsMargins(2, 2, 2, 2)
        segl.setSpacing(2)
        self.btn_zh = QPushButton("中", seg)
        self.btn_en = QPushButton("EN", seg)
        for b, bw in ((self.btn_zh, 32), (self.btn_en, 36)):
            b.setFixedSize(bw, 22)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            segl.addWidget(b)
        bl.addWidget(seg, 0, Qt.AlignmentFlag.AlignVCenter)
        bl.addSpacing(8)

        self.btn_min = WinButton("min", bar)
        self.btn_close = WinButton("close", bar)
        bl.addWidget(self.btn_min, 0, Qt.AlignmentFlag.AlignVCenter)
        bl.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignVCenter)
        fl.addWidget(bar)
        self.title_bar = bar

        # ---- 共享常驻海报舞台 ----
        self.poster = PosterField(self.photo, self.shell)
        self.poster.setFixedHeight(self.POSTER_H)
        self.poster.set_lang(self.lang)
        fl.addWidget(self.poster, 0)

        self.pages = QStackedWidget(self.shell)
        self.pages.setFixedHeight(self.PAGES_H)
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")
        fl.addWidget(self.pages, 0)

        # ================= 0. 欢迎页（v1.2.0 底部顺序） =================
        # 固定节奏排布（无 addStretch）：收起时固定高度精确为 200px =
        # 上10 + 标题30 + 距4 + 副标题20 + 距24 + 按钮48 + 距12 + 面板0 + 距12 + 协议24 + 下16
        welcome = QWidget()
        wl = QVBoxLayout(welcome)
        wl.setContentsMargins(64, 10, 64, 16)
        wl.setSpacing(0)

        self.headline = _label("", 20, INK, 600, FONT_UI)
        self.headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.headline.setFixedHeight(30)
        wl.addWidget(self.headline)
        wl.addSpacing(4)
        self.desc = _label("", 12, INK_SOFT, 400, FONT_UI)
        self.desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.desc.setWordWrap(False)
        self.desc.setFixedHeight(20)
        wl.addWidget(self.desc)
        wl.addSpacing(24)

        self.btn_install = PillButton(height=48)
        self.btn_install.setFixedWidth(240)
        wl.addWidget(self.btn_install, 0, Qt.AlignmentFlag.AlignHCenter)
        wl.addSpacing(12)

        # 自定义设置面板：位于安装按钮与协议行之间（v1.2.0 位置）
        self.settings = QFrame(welcome)
        self.settings.setObjectName("settingsPanel")
        self.settings.setMinimumHeight(0)
        self.settings.setMaximumHeight(0)
        self.settings.setStyleSheet(
            f"QFrame#settingsPanel {{ background:{CARD_BG}; border:1px solid {PANEL_LINE}; border-radius:14px; }}"
        )
        sl = QVBoxLayout(self.settings)
        sl.setContentsMargins(20, 16, 20, 16)
        sl.setSpacing(8)

        path_row = QHBoxLayout()
        path_row.setContentsMargins(0, 0, 0, 0)
        path_row.setSpacing(12)
        self.path_label = _label("", 12, INK_SOFT, 400)
        self.path_label.setFixedHeight(36)
        path_row.addWidget(self.path_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self.path_edit = QLineEdit(_default_dir())
        self.path_edit.setFixedHeight(36)
        self.path_edit.setStyleSheet(
            f"QLineEdit {{ border:1px solid {BORDER_STRONG}; border-radius:8px; background:#111214; "
            f"color:{INK}; padding:0 12px; font-family:'{FONT_UI}'; font-size:12px; }}"
            f"QLineEdit:focus {{ border-color:{ACCENT}; }}"
        )
        path_row.addWidget(self.path_edit, 1)
        self.btn_change = QPushButton()
        self.btn_change.setFixedSize(76, 36)
        self.btn_change.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_change.setStyleSheet(
            f"QPushButton {{ border:1px solid rgba(237,234,226,0.14); border-radius:8px; background:{RAISED}; "
            f"color:{INK}; font-family:'{FONT_UI}'; font-size:12px; font-weight:500; padding:0; }}"
            f"QPushButton:hover {{ background:#2E3137; }}"
        )
        path_row.addWidget(self.btn_change)
        sl.addLayout(path_row)

        self.space_label = _label("", 12, INK_MUTED, 400, FONT_UI)
        self.space_label.setFixedHeight(16)
        sl.addWidget(self.space_label)

        div_wrap = QWidget()
        div_wrap.setFixedHeight(4)
        div_lay = QHBoxLayout(div_wrap)
        div_lay.setContentsMargins(0, 2, 0, 0)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(237,234,226,0.08); border:none;")
        div_lay.addWidget(line)
        sl.addWidget(div_wrap)

        self.chk_autostart = SideCheck(True)
        self.chk_desktop = SideCheck(True)
        self.chk_startmenu = SideCheck(True)
        self.chk_taskbar = SideCheck(False)
        opts = ((self.chk_autostart, "opt_autostart"), (self.chk_desktop, "opt_desktop"),
                (self.chk_startmenu, "opt_startmenu"), (self.chk_taskbar, "opt_taskbar"))
        for r_idx in range(0, 4, 2):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(24)
            for chk, key in opts[r_idx:r_idx + 2]:
                w = QWidget()
                w.setFixedHeight(24)
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(10)
                h.addWidget(chk, 0, Qt.AlignmentFlag.AlignVCenter)
                lab = _label("", 12, INK, 400)
                lab.setObjectName(key)
                h.addWidget(lab)
                h.addStretch(1)
                row.addWidget(w, 1)
            sl.addLayout(row)
        self.settings.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        wl.addWidget(self.settings, 0)
        wl.addSpacing(12)

        # 协议行：左圆形勾选 + 链接，右 stretch + 自定义设置文字按钮
        agree_row = QHBoxLayout()
        agree_row.setContentsMargins(0, 0, 0, 0)
        agree_row.setSpacing(0)
        self.chk_agree = SideCheck(False)
        agree_row.addWidget(self.chk_agree, 0, Qt.AlignmentFlag.AlignVCenter)
        agree_row.addSpacing(10)
        self.lbl_agree = QLabel()
        self.lbl_agree.setOpenExternalLinks(False)
        self.lbl_agree.setWordWrap(False)
        self.lbl_agree.setFixedHeight(24)
        self.lbl_agree.linkActivated.connect(self._on_link)
        agree_row.addWidget(self.lbl_agree, 0, Qt.AlignmentFlag.AlignVCenter)
        agree_row.addStretch(1)
        self.btn_custom = ToggleButton()
        agree_row.addWidget(self.btn_custom, 0, Qt.AlignmentFlag.AlignVCenter)
        wl.addLayout(agree_row, 0)
        self.pages.addWidget(welcome)

        # ================= 1. 安装中页（200px 内固定节奏精确排布） =================
        # 8+32+4+20+16+20+12+8+8+20+16+20+16 = 200
        prog = QWidget()
        pl = QVBoxLayout(prog)
        pl.setContentsMargins(160, 8, 160, 16)
        pl.setSpacing(0)
        self.prog_headline = _label("", 22, INK, 600, FONT_UI)
        self.prog_headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.prog_headline.setFixedHeight(32)
        pl.addWidget(self.prog_headline)
        pl.addSpacing(4)
        self.prog_step = _label("", 13, INK_SOFT, 400)
        self.prog_step.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.prog_step.setFixedHeight(20)
        pl.addWidget(self.prog_step)
        pl.addSpacing(16)

        steps_row = QHBoxLayout()
        steps_row.setContentsMargins(0, 0, 0, 0)
        steps_row.setSpacing(24)
        steps_row.addStretch(1)
        self.steps: list[tuple[QLabel, QLabel, str]] = []
        for key in self.STEP_ORDER:
            sw = QWidget()
            sw.setFixedHeight(20)
            sh = QHBoxLayout(sw)
            sh.setContentsMargins(0, 0, 0, 0)
            sh.setSpacing(8)
            d = QLabel()
            d.setFixedSize(10, 10)
            tx = _label("", 12, INK_SOFT)
            tx.setFixedHeight(20)
            sh.addWidget(d, 0, Qt.AlignmentFlag.AlignVCenter)
            sh.addWidget(tx, 0, Qt.AlignmentFlag.AlignVCenter)
            steps_row.addWidget(sw, 0)
            self.steps.append((d, tx, key))
        steps_row.addStretch(1)
        steps_wrap = QWidget()
        steps_wrap.setFixedHeight(20)
        sw_lay = QHBoxLayout(steps_wrap)
        sw_lay.setContentsMargins(0, 0, 0, 0)
        sw_lay.addLayout(steps_row)
        pl.addWidget(steps_wrap)
        pl.addSpacing(12)

        self.bar = QProgressBar()
        self.bar.setFixedHeight(8)
        self.bar.setTextVisible(False)
        self.bar.setStyleSheet(
            f"QProgressBar {{ border:none; border-radius:4px; background:{RAISED}; }}"
            f"QProgressBar::chunk {{ border-radius:4px; background:{ACCENT}; }}"
        )
        pl.addWidget(self.bar)
        pl.addSpacing(8)
        self.prog_pct = _label("0%", 13, INK, 600, FONT_MONO)
        self.prog_pct.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.prog_pct.setFixedHeight(20)
        pl.addWidget(self.prog_pct)
        pl.addSpacing(16)
        self.install_hint = _label("", 12, INK_MUTED, 400)
        self.install_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.install_hint.setFixedHeight(20)
        pl.addWidget(self.install_hint)
        self.pages.addWidget(prog)

        # ================= 2. 完成页（居中胶囊按钮组；可选任务栏提示整体显隐不留空距） =================
        done = QWidget()
        dl = QVBoxLayout(done)
        dl.setContentsMargins(136, 4, 136, 12)
        dl.setSpacing(0)
        dl.addStretch(1)
        self.done_headline = _label("", 22, INK, 600, FONT_UI)
        self.done_headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.done_headline.setFixedHeight(32)
        dl.addWidget(self.done_headline)
        dl.addSpacing(4)
        self.done_sub = _label("", 13, INK_SOFT, 400)
        self.done_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.done_sub.setFixedHeight(20)
        dl.addWidget(self.done_sub)
        dl.addSpacing(8)

        done_box = QFrame()
        done_box.setObjectName("doneBox")
        done_box.setFixedHeight(44)
        done_box.setStyleSheet(
            f"QFrame#doneBox {{ background:{CARD_BG}; border:1px solid {PANEL_LINE}; border-radius:12px; }}"
        )
        dbl = QHBoxLayout(done_box)
        dbl.setContentsMargins(16, 12, 16, 12)
        dbl.setSpacing(12)
        dbox_dot = QLabel()
        dbox_dot.setFixedSize(8, 8)
        dbox_dot.setStyleSheet(f"QLabel {{ background:{ACCENT}; border-radius:4px; }}")
        dbl.addWidget(dbox_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.done_path = _label("", 12, INK, 400, FONT_MONO)
        self.done_path.setWordWrap(False)
        self.done_path.setFixedHeight(20)
        self.done_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        dbl.addWidget(self.done_path, 1)
        dl.addWidget(done_box)

        self.taskbar_note_wrap = QWidget()
        tnw_lay = QVBoxLayout(self.taskbar_note_wrap)
        tnw_lay.setContentsMargins(0, 8, 0, 0)
        tnw_lay.setSpacing(0)
        self.taskbar_note = _label("", 12, INK_SOFT, 400)
        self.taskbar_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.taskbar_note.setWordWrap(False)
        self.taskbar_note.setFixedHeight(20)
        tnw_lay.addWidget(self.taskbar_note)
        self.taskbar_note_wrap.setVisible(False)
        dl.addWidget(self.taskbar_note_wrap)

        dl.addStretch(1)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addStretch(1)
        self.btn_launch = PillButton(height=48)
        self.btn_launch.setFixedWidth(232)
        self.btn_finish = PillButton(primary=False, height=48)
        self.btn_finish.setFixedWidth(136)
        row.addWidget(self.btn_launch)
        row.addWidget(self.btn_finish)
        row.addStretch(1)
        dl.addLayout(row)
        self.pages.addWidget(done)

        # ================= 3. 失败页（可滚动日志框 + 居中胶囊按钮组） =================
        # 8+32+10+80+12+48+10 = 200
        err = QWidget()
        el = QVBoxLayout(err)
        el.setContentsMargins(136, 8, 136, 10)
        el.setSpacing(0)
        self.err_headline = _label("", 22, DANGER, 600, FONT_UI)
        self.err_headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.err_headline.setFixedHeight(32)
        el.addWidget(self.err_headline)
        el.addSpacing(10)

        err_box = QFrame()
        err_box.setObjectName("errBox")
        err_box.setStyleSheet(
            "QFrame#errBox { background:#1C1617; border:1px solid rgba(232,104,80,0.42); border-radius:12px; }"
        )
        ebl = QVBoxLayout(err_box)
        ebl.setContentsMargins(16, 10, 12, 10)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
            "QScrollBar::handle:vertical { background: rgba(237,234,226,0.2); border-radius: 4px; min-height: 20px; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
        )
        self.err_sub = _label("", 12, "#E7C9C4", 400)
        self.err_sub.setWordWrap(True)
        self.err_sub.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        scroll.setWidget(self.err_sub)
        ebl.addWidget(scroll)
        err_box.setFixedHeight(80)
        el.addWidget(err_box)
        el.addSpacing(12)
        erow = QHBoxLayout()
        erow.setContentsMargins(0, 0, 0, 0)
        erow.setSpacing(12)
        erow.addStretch(1)
        self.btn_retry = PillButton(height=48)
        self.btn_retry.setFixedWidth(156)
        self.btn_log = PillButton(primary=False, height=48)
        self.btn_log.setFixedWidth(156)
        erow.addWidget(self.btn_retry)
        erow.addWidget(self.btn_log)
        erow.addStretch(1)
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
        self.chk_agree.toggled.connect(lambda _: self._clear_agree_alert())
        self.btn_launch.clicked.connect(self._launch_app)
        self.btn_finish.clicked.connect(self.close)
        self.btn_retry.clicked.connect(self._start_install)
        self.btn_log.clicked.connect(self._open_log)
        self.bar.valueChanged.connect(self.poster.set_progress)
        self.pages.currentChanged.connect(self._on_page_changed)

        self.panel_h = self._measure_panel_h()

    # ---------------- 窗口拖动 ----------------

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            tl = self.title_bar.mapTo(self, self.title_bar.rect().topLeft())
            if QRectF(tl.x(), tl.y(), self.title_bar.width(), self.title_bar.height()).contains(e.position()):
                self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            self.move(e.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)

    # ---------------- 语言切换与文案刷新 ----------------

    def set_lang(self, lang: str) -> None:
        norm = _norm_lang(lang)
        if norm is None:
            return
        self.lang = norm
        self.t = TEXT[norm]
        self.shell.lang = norm
        self.shell.update()
        self.poster.set_lang(norm)
        self.retranslate()
        self.update()

    def _measure_panel_h(self) -> int:
        lay = self.settings.layout()
        return max(160, lay.sizeHint().height()) if lay is not None else 176

    def _measure_agree_label_width(self) -> int:
        plain = f"{self.t['agree']} {self.t['license']} · {self.t['privacy']} · {self.t['source']}"
        f = QFont(FONT_UI)
        f.setPixelSize(12)
        fm = QFontMetrics(f)
        return min(720, fm.horizontalAdvance(plain) + 16)

    def _style_agree_label(self, alert: bool = False) -> None:
        base = DANGER if alert else INK_SOFT
        link_col = DANGER if alert else ACCENT
        self.lbl_agree.setStyleSheet(
            f"QLabel {{ color:{base}; font-family:'{FONT_UI}'; font-size:12px; background:transparent; }}"
        )
        t = self.t
        self.lbl_agree.setText(
            f'{t["agree"]} '
            f'<a href="license" style="color:{link_col}; text-decoration:none;">{t["license"]}</a> · '
            f'<a href="privacy" style="color:{link_col}; text-decoration:none;">{t["privacy"]}</a> · '
            f'<a href="source" style="color:{link_col}; text-decoration:none;">{t["source"]}</a>'
        )
        self.lbl_agree.setFixedWidth(self._measure_agree_label_width())

    def retranslate(self) -> None:
        t = self.t
        self.setWindowTitle(t["title"])
        self.shell.lang = self.lang
        self.shell.update()
        self.poster.set_lang(self.lang)
        self.title_brand.setText(t["brand"])
        self.title_meta.setText(f"v{VERSION} · {t['title_suffix']}")
        self._style_lang()
        self.headline.setText(t["headline"])
        self.desc.setText(t["desc"])
        self.btn_install.setText(t["install"])
        self.btn_custom.set_label(t["custom"])
        self.btn_custom.set_expanded(self.expanded)
        self.path_label.setText(t["path_label"])
        self.btn_change.setText(t["change"])
        self._style_agree_label(False)
        for key in ("opt_autostart", "opt_desktop", "opt_startmenu", "opt_taskbar"):
            self.settings.findChild(QLabel, key).setText(t[key])
        self.prog_headline.setText(t["installing_headline"])
        self.prog_step.setText(t.get("step_" + self._last_stage, t["step_prepare"]))
        for _dot, tx, key in self.steps:
            tx.setText(t["step_s_" + key])
        self.install_hint.setText(t["install_hint"])
        self.done_headline.setText(t["done_headline"])
        self.done_sub.setText(t["done_sub"])
        self._refresh_done_path()
        self.btn_launch.setText(t["launch_now"])
        self.btn_finish.setText(t["finish"])
        self.err_headline.setText(t["failed_headline"])
        self.err_sub.setText(self._err_raw if self._err_raw is not None else (t["failed_sub"] + self._err_log_tail))
        self.btn_retry.setText(t["retry"])
        self.btn_log.setText(t["view_log"])
        self.taskbar_note.setText(t["taskbar_note"])
        self._refresh_space()
        self.panel_h = self._measure_panel_h()
        anim = getattr(self, "_anim_h", None)
        if anim is None or anim.state() == QAbstractAnimation.State.Stopped:
            self._set_win_h(self.COLLAPSED_H + (self.panel_h if self.expanded else 0))
        self._update_steps(self._active_step, self._all_steps_done)

    def _style_lang(self) -> None:
        for b, active in ((self.btn_zh, self.lang == "zh"), (self.btn_en, self.lang == "en")):
            if active:
                b.setStyleSheet(
                    f"QPushButton {{ border:none; border-radius:6px; background:#EDEAE2; "
                    f"color:{BG}; font-family:'{FONT_UI}'; font-size:11px; font-weight:600; padding:0; }}"
                )
            else:
                b.setStyleSheet(
                    f"QPushButton {{ border:none; border-radius:6px; background:transparent; "
                    f"color:{INK_SOFT}; font-family:'{FONT_UI}'; font-size:11px; font-weight:500; padding:0; }}"
                    f"QPushButton:hover {{ background: rgba(237,234,226,0.08); color:{INK}; }}"
                )

    # ---------------- 设置面板展开/收起 ----------------

    def _available_screen_h(self) -> int:
        try:
            scr = self.screen() or QGuiApplication.primaryScreen()
            if scr is not None:
                return scr.availableGeometry().height()
        except Exception:
            pass
        return 1040

    def _get_win_h(self) -> int:
        return self.height()

    def _set_win_h(self, v: int) -> None:
        """单一高度属性的原子同步器：窗口总高、内容区高、设置面板高与海报高一次性对齐。

        这样展开/收起动画的每一帧都满足：总高 = 16 + 标题栏 + 海报 + (基准内容高 + 面板当前高)，
        既不会因并行 min/max 动画互相钳制卡死，也不会在文字下方或按钮上方产生瞬时大空当。
        小屏保护：窗口总高受可用屏幕高度限制时，优先等比压缩海报舞台，让设置面板完整展示。
        """
        ideal_h = max(self.COLLAPSED_H, int(round(v)))
        max_h = max(self.COLLAPSED_H, self._available_screen_h() - 20)
        win_h = min(ideal_h, max_h)
        s_want = max(0, min(self.panel_h, ideal_h - self.COLLAPSED_H))
        base = 16 + self.TITLE_H + self.PAGES_H
        poster_room = win_h - base - s_want
        if poster_room >= 240:
            poster_h = min(self.POSTER_H, poster_room)
            s = s_want
        else:
            poster_h = max(180, poster_room)
            s = max(0, min(s_want, win_h - base - poster_h))
        actual_h = int(round(base + poster_h + s))
        self.poster.setFixedHeight(int(round(poster_h)))
        self.settings.setMaximumHeight(int(round(s)))
        self.pages.setFixedHeight(int(round(self.PAGES_H + s)))
        self.setFixedHeight(actual_h)

    winH = Property(int, _get_win_h, _set_win_h)

    def _toggle_settings(self):
        self.expanded = not self.expanded
        self.btn_custom.set_expanded(self.expanded)
        self.panel_h = self._measure_panel_h()
        target_h = self.COLLAPSED_H + (self.panel_h if self.expanded else 0)
        self._anim_h.stop()
        self._anim_h.setStartValue(self.height())
        self._anim_h.setEndValue(target_h)
        self._anim_h.start()

    def _collapse_settings_now(self) -> None:
        self._anim_h.stop()
        self.expanded = False
        self.btn_custom.set_expanded(False)
        self._set_win_h(self.COLLAPSED_H)

    def _on_page_changed(self, idx: int) -> None:
        self.poster.set_progress_active(idx == 1)
        if idx != 0 and self.expanded:
            self._collapse_settings_now()

    # ---------------- 协议、目录、安装与完成/失败流程 ----------------

    def _clear_agree_alert(self) -> None:
        self.chk_agree.set_alert(False)
        self._style_agree_label(False)

    def _refresh_done_path(self) -> None:
        path = os.path.expandvars(self.path_edit.text().strip())
        full = f'{self.t["installed_to"]}  {path}'
        fm = self.done_path.fontMetrics()
        # 单行信息卡内超长路径省略中间段显示，悬停/完整文本仍可通过提示查看全部
        avail = max(120, self.done_path.width() - 8) if self.done_path.width() > 0 else 620
        self.done_path.setText(fm.elidedText(full, Qt.TextElideMode.ElideMiddle, avail))
        self.done_path.setToolTip(full)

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
        if href in ("license", "privacy", "source"):
            InfoDialog(self.t["dlg_" + href], self.t[href + "_body"], self, self.t["dlg_ok"]).exec()

    def _on_close(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(5000)
        self.close()

    def _start_install(self):
        if not self.chk_agree.is_checked():
            self.chk_agree.set_alert(True)
            self._style_agree_label(True)
            return
        self._clear_agree_alert()
        target = os.path.expandvars(self.path_edit.text().strip())
        if not target or os.path.splitdrive(target)[1] in ("\\", "/"):
            self._show_error(self.t["invalid_dir"], raw=True)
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
        core = _res("huXuh_Macro_Setup_core.exe")
        if not core.exists():
            self._show_error(f"Core installer not found: {core}", raw=True)
            return
        self._collapse_settings_now()
        self.pages.setCurrentIndex(1)
        self.bar.setValue(0)
        self._last_stage = "prepare"
        self.prog_step.setText(self.t["step_prepare"])
        self.prog_pct.setText("0%")
        self.taskbar_note_wrap.hide()
        self._update_steps(0, False)
        self.worker = InstallWorker(core, target, tasks, self.lang, self.log_path)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.start()

    def _update_steps(self, active: int, all_done: bool) -> None:
        self._active_step = active
        self._all_steps_done = all_done
        for i, (dot, tx, _key) in enumerate(self.steps):
            if all_done or i < active:
                dot.setStyleSheet(
                    f"QLabel {{ background:{ACCENT}; border:2px solid transparent; border-radius:5px; }}")
                tx.setStyleSheet(
                    f"QLabel {{ color:{INK_SOFT}; font-family:'{FONT_UI}'; font-size:12px; "
                    f"font-weight:400; background:transparent; }}"
                )
            elif i == active:
                dot.setStyleSheet(
                    f"QLabel {{ background:{ACCENT}; border:2px solid rgba(184,227,86,0.38); border-radius:5px; }}"
                )
                tx.setStyleSheet(
                    f"QLabel {{ color:{INK}; font-family:'{FONT_UI}'; font-size:12px; "
                    f"font-weight:600; background:transparent; }}"
                )
            else:
                dot.setStyleSheet(
                    "QLabel { background:rgba(237,234,226,0.18); border:2px solid transparent; border-radius:5px; }")
                tx.setStyleSheet(
                    f"QLabel {{ color:{INK_MUTED}; font-family:'{FONT_UI}'; font-size:12px; "
                    f"font-weight:400; background:transparent; }}"
                )

    def _on_progress(self, pct: int, stage: str):
        self.bar.setValue(pct)
        self.prog_pct.setText(f"{pct}%")
        self._last_stage = stage if stage in self.STEP_ORDER else "prepare"
        self.prog_step.setText(self.t.get("step_" + self._last_stage, self.t["step_prepare"]))
        idx = self.STEP_ORDER.index(self._last_stage)
        self._update_steps(idx, pct >= 100)

    def _on_finished(self, rc: int, log: str):
        if rc == 0:
            if self.chk_taskbar.is_checked():
                self._try_pin_taskbar()
            self._refresh_done_path()
            self.pages.setCurrentIndex(2)
        else:
            self._err_raw = None
            self._err_log_tail = f"\n{log}" if rc != -2 else ""
            self._show_error(self.t["failed_sub"] + self._err_log_tail, raw=False)

    def _show_error(self, msg: str, raw: bool = False):
        if raw:
            self._err_raw = msg
        self.err_sub.setText(msg)
        self.pages.setCurrentIndex(3)

    def _try_pin_taskbar(self):
        exe = os.path.join(os.path.expandvars(self.path_edit.text().strip()), f"{APP}.exe")
        if not os.path.exists(exe):
            return
        try:
            r = ctypes.windll.shell32.ShellExecuteW(None, "taskbarpin", exe, None, None, 0)
            if r > 32:
                self.taskbar_note_wrap.hide()
                return
        except Exception:
            pass
        self.taskbar_note_wrap.show()

    def _launch_app(self):
        exe = os.path.join(os.path.expandvars(self.path_edit.text().strip()), f"{APP}.exe")
        if os.path.exists(exe):
            subprocess.Popen([exe], close_fds=True,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
        self.close()

    def _open_log(self):
        if self.log_path.exists():
            os.startfile(str(self.log_path))


def _safe_exit(code: int) -> None:
    """Windows 下安全结束截图进程，避免 PySide6 后台线程在分离阶段退出码 139。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None:
                stream.flush()
        except Exception:
            pass
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k32.TerminateProcess(k32.GetCurrentProcess(), code)
    except Exception:
        os._exit(code)


def main() -> None:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    app = QApplication(sys.argv)
    _register_fonts()
    app.setFont(QFont(FONT_UI, 10))
    w = SetupWindow()
    apply_window_icon(app, w)
    if "--lang" in sys.argv:
        i = sys.argv.index("--lang")
        if i + 1 < len(sys.argv):
            w.set_lang(sys.argv[i + 1])
    if "--expand" in sys.argv:
        w._toggle_settings()
    if "--preview-page" in sys.argv:
        i = sys.argv.index("--preview-page")
        if i + 1 < len(sys.argv):
            idx = int(sys.argv[i + 1])
            if idx != 0:
                w._collapse_settings_now()
            w.pages.setCurrentIndex(idx)
            if idx == 1:
                w._update_steps(1, False)
                w.bar.setValue(42)
                w.prog_pct.setText("42%")
                w._last_stage = "files"
                w.prog_step.setText(w.t["step_files"])
            elif idx == 3:
                w.err_sub.setText(w.t["failed_sub"] + "\nC:\\Users\\you\\AppData\\Local\\Temp\\huxuh_macro_install.log")
    if "--hover-idx" in sys.argv:
        i = sys.argv.index("--hover-idx")
        if i + 1 < len(sys.argv):
            hidx = int(sys.argv[i + 1])
            w.poster.finish_entrance()
            w.poster._hover_idx = hidx
            w.poster._items[hidx]["glow"] = 1.0
    w.show()
    if "--shot" in sys.argv:
        i = sys.argv.index("--shot")
        if i + 1 < len(sys.argv):
            def grab():
                w.poster.finish_entrance()
                w.poster.set_time(2.4)
                app.processEvents()
                pix = w.grab()
                ok = pix.save(sys.argv[i + 1])
                print("shot saved", sys.argv[i + 1], pix.width(), pix.height(), "ok=", ok, flush=True)
                _safe_exit(0 if ok else 3)
            QTimer.singleShot(450, grab)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
