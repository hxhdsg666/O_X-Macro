# -*- coding: utf-8 -*-
"""AI 宏页面：自然语言 → 宏脚本，并支持二次编辑与记忆复用。

布局参考 Cherry Studio / Open WebUI 一类的 agent 客户端：
顶部是环境检测（可修正并写入记忆），左栏是配置档案 / 想法 / 记忆，
右栏是会话来源 / 预览 / 可编辑脚本 / 保存。网络请求都在后台线程执行。
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QPlainTextEdit,
    QPushButton, QSizePolicy, QSpinBox, QSplitter, QTextBrowser,
    QVBoxLayout, QWidget,
)

from .. import i18n, theme
from ..core import ai, appinfo, hotkeys, macros, providers, qtguard
from ._common import ResponsivePage, ruled

# 生成任务放到模块级：切页 / 换肤重建页面时不会误杀正在跑的请求。
# 用户回到 AI 页时通过 _attach_thread 重新接上信号。
_ACTIVE_GENERATION: dict = {
    "thread": None, "kind": None,
    "steps": [],        # 已发生的步骤，切页重建后重放
    "chunks": [],       # 已收到的流式文本，切页重建后重放
    "started": 0.0,     # 生成开始时间（用时计时）
}

# 预设想法模板：点一下就填进输入框，用户改几个字就能用。
# 参考 AutoHotkey / Playwright 的常见自动化场景，覆盖办公、游戏、窗口操作。
IDEA_TEMPLATES = [
    ("连点打卡", "在屏幕中央的按钮上每 100 毫秒点击一次，共 20 次"),
    ("双击文件", "双击桌面上的第一个图标，然后等待 1 秒按回车确认"),
    ("自动填表", "点击第一个输入框输入 hello，按 Tab 切到第二个输入框输入 world，最后按回车提交"),
    ("游戏连招", "按下数字键 1，间隔 300 毫秒按下数字键 2，再间隔 500 毫秒按下空格"),
    ("右键菜单", "在屏幕中心点击一次鼠标右键，等待半秒后按向下方向键两次再按回车"),
    ("压枪转向", "在 640,360 按住鼠标右键瞄准，每 80 毫秒把鼠标向下移动 12 像素，共 8 次后松开右键"),
    ("滚轮浏览", "在屏幕中心向下滚动 5 格，等待 400 毫秒再向上滚动 2 格"),
    ("组合键保存", "按 Ctrl+S，等待 500 毫秒后按 Enter 确认保存对话框"),
    ("跨窗口复制", "切到标题含 Chrome 的窗口按 Ctrl+C，再切到标题含 记事本 的窗口按 Ctrl+V"),
    ("长按拖拽", "在 300,300 按下鼠标左键，350 毫秒内移动到 800,500 后松开"),
    ("长按走位", "按住 W 向前走 1500 毫秒，期间按住鼠标右键开镜，到点后先松右键再松 W"),
    ("重复输入", "点击输入框后逐字符输入 abc123，最后按 Tab 跳到下一格"),
    ("4:3 游戏点击", "游戏内 1280x960、4:3 画面显示在 1920x1080 屏幕中央，点击游戏内坐标 640,480 的位置"),
]


def _seq_click(x: int = 640, y: int = 360, button: str = "left",
               t: int = 0) -> list[dict]:
    return [
        {"t": t, "k": "m", "x": x, "y": y},
        {"t": t + 40, "k": "c", "x": x, "y": y, "b": button, "p": 1},
        {"t": t + 80, "k": "c", "x": x, "y": y, "b": button, "p": 0},
    ]


def _seq_key(key: str, t: int = 0) -> list[dict]:
    return [
        {"t": t, "k": "k", "key": key, "p": 1},
        {"t": t + 60, "k": "k", "key": key, "p": 0},
    ]


def _seq_chars(chars: str, t: int = 0) -> list[dict]:
    out: list[dict] = []
    for char in chars:
        out.extend(_seq_key(char.lower(), t))
        t += 90
    return out


# 右侧脚本编辑器的「插入动作」零件。每个 builder 返回相对时间轴上的事件，
# 插入时统一平移到当前脚本末尾，保证 t 单调不减。
ACTION_SNIPPETS: list[tuple[str, object]] = [
    ("左键单击", lambda: _seq_click(640, 360, "left")),
    ("右键单击", lambda: _seq_click(640, 360, "right")),
    ("双击", lambda: _seq_click(640, 360) + [
        {"t": 170, "k": "c", "x": 640, "y": 360, "b": "left", "p": 1},
        {"t": 210, "k": "c", "x": 640, "y": 360, "b": "left", "p": 0},
    ]),
    ("长按左键", lambda: [
        {"t": 0, "k": "m", "x": 640, "y": 360},
        {"t": 40, "k": "c", "x": 640, "y": 360, "b": "left", "p": 1},
        {"t": 340, "k": "c", "x": 640, "y": 360, "b": "left", "p": 0},
    ]),
    # 长按不只有鼠标：走位、静步、开镜都是"按住一段时间"，
    # 给两个现成片段，用户不用自己算 p=1 和 p=0 之间隔多久。
    ("长按右键开镜", lambda: [
        {"t": 0, "k": "m", "x": 640, "y": 360},
        {"t": 40, "k": "c", "x": 640, "y": 360, "b": "right", "p": 1},
        {"t": 840, "k": "c", "x": 640, "y": 360, "b": "right", "p": 0},
    ]),
    ("长按 W 一秒", lambda: [
        {"t": 0, "k": "k", "key": "w", "p": 1},
        {"t": 1000, "k": "k", "key": "w", "p": 0},
    ]),
    ("连点五次", lambda: [
        ev
        for i in range(5)
        for ev in _seq_click(640, 360, "left", i * 120)
    ]),
    ("滚轮下 3 格", lambda: [
        {"t": 0, "k": "s", "x": 640, "y": 360, "dx": 0, "dy": -3}
    ]),
    ("按 Enter", lambda: _seq_key("enter")),
    ("组合键 Ctrl+S", lambda: [
        {"t": 0, "k": "k", "key": "ctrl", "p": 1},
        {"t": 20, "k": "k", "key": "s", "p": 1},
        {"t": 80, "k": "k", "key": "s", "p": 0},
        {"t": 100, "k": "k", "key": "ctrl", "p": 0},
    ]),
    ("切到 Chrome", lambda: [
        {"t": 0, "k": "w", "title": "Chrome", "app": ""}
    ]),
    ("输入 abc123", lambda: _seq_chars("abc123")),
    ("瞄准压枪片段", lambda: [
        # 游戏里必须用相对移动 r：绝对定位 m 在 Raw Input 游戏里转不动视角。
        {"t": 0, "k": "c", "x": 640, "y": 300, "b": "right", "p": 1},
        *[{"t": 120 + i * 80, "k": "r", "dx": 0, "dy": 12}
          for i in range(5)],
        {"t": 600, "k": "c", "x": 640, "y": 300, "b": "right", "p": 0},
    ]),
]

ENV_FIELDS = [
    ("os", "操作系统", True),
    ("os_version", "系统版本", True),
    ("screen", "屏幕分辨率", False),
    ("screen_virtual", "虚拟桌面", False),
    ("dpi", "DPI", False),
    ("mouse_speed", "鼠标速度", False),
    # 游戏内灵敏度：压枪换算要用它（1 度 = 1/(0.022×灵敏度) 个计数）
    ("game_sens", "游戏内灵敏度", True),
    ("foreground", "当前窗口", False),
    # 游戏画面：窗口区域自动检测，游戏内分辨率与比例由用户填写
    ("game_window", "游戏窗口区域", False),
    ("game_resolution", "游戏分辨率", True),
    ("game_aspect", "画面比例", True),
]


def mask_key(key: str) -> str:
    """API Key 默认只露出头尾：sk-xxxxxxxx*********xxxxxxxx。

    保留足够的前缀让人认出是哪家的 key，保留尾部方便核对是哪一把；
    中间一律星号，长度固定 9 颗，不泄露完整内容。
    """
    s = str(key or "")
    if not s:
        return ""
    if len(s) <= 8:
        return s[:2] + "****" + s[-2:]
    head_len = 14 if len(s) > 24 else max(5, len(s) // 3)
    tail_len = 6 if len(s) > 24 else max(2, len(s) // 5)
    if head_len + tail_len >= len(s):
        return s[0] + "****" + s[-1]
    return s[:head_len] + "*********" + s[-tail_len:]


class ApiKeyEdit(QLineEdit):
    """输入框里显示掩码，但 text() 永远返回真实 key。

    聚焦时切成全文方便编辑，失焦立刻盖回去。这样既能看见 key 的样子，
    又不会把完整密钥摆在截图/录屏里；既有代码调用 text()/setText()
    全部照常工作，不必改任何存取逻辑。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._real = ""
        super().textChanged.connect(self._on_display_changed)

    def _on_display_changed(self, text: str) -> None:
        # 只有聚焦时用户才是在真编辑；掩码写入时信号被 block，不会到这里
        if self.hasFocus():
            self._real = text

    def setKey(self, key: str) -> None:
        self._real = str(key or "")
        blocked = self.blockSignals(True)
        super().setText(mask_key(self._real))
        self.blockSignals(blocked)

    def setText(self, text: str) -> None:  # noqa: A003 - 兼容既有调用
        self.setKey(text)

    def text(self) -> str:  # noqa: A003 - 既有代码都从这里取真实值
        return self._real

    def focusInEvent(self, event) -> None:
        blocked = self.blockSignals(True)
        super().setText(self._real)
        self.blockSignals(blocked)
        super().focusInEvent(event)
        qtguard.after(0, self.selectAll, self)

    def focusOutEvent(self, event) -> None:
        if self.hasFocus():
            self._real = super().text()
        self.setKey(self._real)
        super().focusOutEvent(event)


def _field_style() -> str:
    """输入框在深色主题下必须用主题色，否则是系统默认的白底。"""
    return (
        f"QLineEdit{{background:{theme.INSET}; color:{theme.TEXT};"
        f"border:1px solid {theme.LINE}; border-radius:8px; padding:0 10px;}}"
        f"QLineEdit:focus{{border-color:{theme.ACCENT};}}"
        f"QLineEdit::placeholder{{color:{theme.TEXT3};}}"
    )


def _combo_style() -> str:
    """下拉框样式。

    Qt QSS 的 border 画三角技巧无效（实测只显示灰色方块），
    原生箭头在深色主题下又是黑色看不见。用一张中性灰 PNG，
    深浅主题都清晰可辨。
    """
    arrow = Path(__file__).resolve().parent.parent / "assets" / "icons" / "combo_arrow.png"
    arrow_url = arrow.as_posix() if arrow.exists() else ""
    arrow_rule = (
        f"QComboBox::down-arrow{{image:url({arrow_url}); width:16px; height:16px;}}"
        if arrow_url else ""
    )
    return (
        f"QComboBox{{background:{theme.INSET}; color:{theme.TEXT};"
        f"border:1px solid {theme.LINE}; border-radius:8px; padding:0 8px;}}"
        f"QComboBox:focus{{border-color:{theme.ACCENT};}}"
        f"QComboBox::drop-down{{border:none; width:20px;}}"
        + arrow_rule +
        f"QComboBox QAbstractItemView{{background:{theme.CARD}; color:{theme.TEXT};"
        f"selection-background-color:{theme.ACCENT_SOFT};}}"
    )


def _dialog_style() -> str:
    """QDialog 默认是系统白底；深色主题下不加这个，白字会直接看不见。"""
    return (
        f"QDialog{{background:{theme.BG};}}"
        f"QLabel{{color:{theme.TEXT};}}"
        f"QCheckBox{{color:{theme.TEXT2}; font-size:12px;}}"
        f"QSpinBox{{background:{theme.INSET}; color:{theme.TEXT};"
        f"border:1px solid {theme.LINE}; border-radius:8px; padding:0 8px;}}"
    )


def _code_style(read_only: bool = False) -> str:
    color = theme.TEXT2 if read_only else theme.TEXT
    return (
        f"QPlainTextEdit{{background:{theme.INSET}; color:{color};"
        f"border:1px solid {theme.LINE}; border-radius:10px;"
        "font-family:Consolas,Monaco,monospace; font-size:11px; padding:8px;}"
    )


def _compact_combo(combo: QComboBox, min_width: int = 0) -> None:
    """下拉框默认按最长条目撑宽，窄窗口里会把整张卡片顶出去。

    min_width 给需要保底宽度的下拉框用（比如 skill 选择器，
    否则会被压成 0 宽、只剩旁边的按钮）。
    """
    combo.setSizeAdjustPolicy(QComboBox.AdjustToContentsOnFirstShow)
    combo.setMinimumWidth(min_width)
    combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    combo.setMaxVisibleItems(18)


def _mkbtn(text: str, variant: str = "ghost", height: int = 30,
           width: int = 0) -> QPushButton:
    """固定高度的紧凑按钮；width 是最小宽度而非最大宽度。

    以前用 setFixedWidth(width) 把最大宽度锁死，英文展开后（例如 Delete /
    Fetch Models / Expand Fix）文字直接被切掉一半。改为最小宽度后，
    中文保持紧凑原宽，英文按内容自然撑开。
    """
    b = QPushButton(text)
    b.setProperty("variant", variant)
    b.setProperty("compact", True)
    b.setCursor(Qt.PointingHandCursor)
    b.setFixedHeight(height)
    if width:
        b.setMinimumWidth(width)
    return b


def _fmt_tokens(value) -> str:
    """108K / 1.2M 这种紧凑写法，和 deepseek-harness 的用量条一致。"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return "0"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.1f}K"
    return str(n)


def _estimate_tokens(chars: int) -> int:
    """按字符数粗估 token：中文大约 1 字 1 token，英文大约 4 字符 1 token。"""
    if chars <= 0:
        return 0
    # 混排文本：先按「中文占三分之一」估，剩下的按 4 字符 1 token
    cjk = chars / 3.0
    rest = chars - cjk
    return int(cjk + rest / 4.0) + 1


def _estimate_usage(text: str, idea: str = "", skill_len: int = 0) -> dict:
    """provider 没回 usage 时给一个估算值，标 estimated=True。

    绝不返回空：用户要在这条对话里看到「这轮花了多少」，空着比估算更糟。
    """
    out_chars = len(str(text or ""))
    in_chars = len(str(idea or "")) + int(skill_len or 0)
    completion = _estimate_tokens(out_chars)
    prompt = _estimate_tokens(in_chars)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cached_tokens": 0,
        "total_tokens": prompt + completion,
        "elapsed": 0.0,
        "estimated": True,
    }


def _block_signals(widgets, fn) -> None:
    states = [w.blockSignals(True) for w in widgets]
    try:
        fn()
    finally:
        for w, state in zip(widgets, states):
            w.blockSignals(state)


def _ask_text(parent, title: str, label: str, default: str = "",
              placeholder: str = "") -> tuple[str, bool]:
    """主题化文本输入框：替代 QInputDialog，深浅主题都不会露系统原生色。"""
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setStyleSheet(_dialog_style())
    dlg.setFixedWidth(430)
    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(20, 18, 20, 16)
    lay.setSpacing(10)
    lab = QLabel(label)
    lay.addWidget(lab)
    ed = QLineEdit()
    ed.setStyleSheet(_field_style())
    ed.setFixedHeight(32)
    ed.setText(default)
    ed.setPlaceholderText(placeholder)
    lay.addWidget(ed)
    row = QHBoxLayout()
    row.addStretch(1)
    cancel = _mkbtn("取消", height=32)
    cancel.clicked.connect(dlg.reject)
    ok = _mkbtn("确定", "primary", 32, 78)
    ok.clicked.connect(dlg.accept)
    row.addWidget(cancel)
    row.addWidget(ok)
    lay.addLayout(row)
    ed.returnPressed.connect(dlg.accept)
    if dlg.exec() != QDialog.Accepted:
        return "", False
    return ed.text().strip(), True


def _ask_confirm(parent, title: str, message: str, ok_text: str = "确定",
                 danger: bool = False, show_cancel: bool = True) -> bool:
    """主题化确认框；不再用 QMessageBox 那套跟随系统配色的原生弹窗。"""
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setStyleSheet(_dialog_style())
    dlg.setFixedWidth(430)
    lay = QVBoxLayout(dlg)
    lay.setContentsMargins(20, 18, 20, 16)
    lay.setSpacing(10)
    msg = QLabel(message)
    msg.setWordWrap(True)
    msg.setMinimumHeight(36)
    lay.addWidget(msg)
    row = QHBoxLayout()
    row.addStretch(1)
    if show_cancel:
        cancel = _mkbtn("取消", height=32)
        cancel.clicked.connect(dlg.reject)
        row.addWidget(cancel)
    ok = _mkbtn(ok_text, "danger" if danger else "primary", 32, 84)
    ok.clicked.connect(dlg.accept)
    row.addWidget(ok)
    lay.addLayout(row)
    return dlg.exec() == QDialog.Accepted


class GenerationGate:
    """可暂停 / 可取消的请求闸门，作为 cancel 对象传给 providers。

    借鉴 deepseek-harness 的 live cancellation + turn/stop 语义，用两个
    Event 做轻量版：暂停在「请求发起前」和「重试退避」两个边界生效；
    已经发出去的 HTTP 请求无法中途挂起，会在当前尝试结束后才停。
    """

    def __init__(self) -> None:
        self._cancel = threading.Event()
        self._pause = threading.Event()
        self._resume = threading.Event()

    # providers 只依赖 cancel.is_set() / cancel.wait() / cancel.set()
    def is_set(self) -> bool:
        while self._pause.is_set() and not self._cancel.is_set():
            self._resume.wait(0.05)
        return self._cancel.is_set()

    def wait(self, delay: float) -> bool:
        deadline = time.time() + max(0.0, float(delay))
        while True:
            if self._cancel.is_set():
                return True
            if self._pause.is_set():
                self._resume.wait(0.05)
                continue
            remain = deadline - time.time()
            if remain <= 0:
                return False
            if self._cancel.wait(min(0.05, remain)):
                return True

    def set(self) -> None:
        self._cancel.set()
        self._resume.set()

    def pause(self) -> None:
        if not self._cancel.is_set():
            self._pause.set()
            self._resume.clear()

    def resume(self) -> None:
        self._pause.clear()
        self._resume.set()

    @property
    def paused(self) -> bool:
        return self._pause.is_set() and not self._cancel.is_set()

    @property
    def cancelled(self) -> bool:
        """非阻塞查询；UI 线程绝不能调用会等待的 is_set()。"""
        return self._cancel.is_set()


class OutputConflictDialog(QDialog):
    """宏输出键撞车时的提醒。

    取消 = 保持现有热键不变，用户回去改脚本；
    确认 = 把冲突的全局热键恢复成上一次快照。
    """

    def __init__(self, parent=None, conflicts=None, dangerous=None):
        super().__init__(parent)
        self.setWindowTitle(i18n.t("键位冲突提醒"))
        self.setMinimumWidth(540)
        self.setStyleSheet(f"QDialog{{background:{theme.BG};color:{theme.TEXT};}}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        head = QLabel("这段宏会输出与热键相同的按键")
        head.setStyleSheet(
            f"color:{theme.DANGER};font-size:15px;font-weight:600;")
        lay.addWidget(head)

        body: list[str] = []
        if conflicts:
            body.append("以下键位既是全局热键，又被宏输出；回放时会两条链路一起触发：")
            for label, key in conflicts:
                body.append(f"  · {label}（{key}）")
        if dangerous:
            body.append("另外，宏里出现了游戏里常作系统功能的键："
                        + "、".join(dangerous)
                        + "（例如 CS2 里 Alt 会触发 noclip）")
        body.append("建议改脚本里的按键，或恢复上一个热键后再保存。")
        lb = QLabel("\n".join(body))
        lb.setWordWrap(True)
        lb.setStyleSheet(f"color:{theme.TEXT2};font-size:12px;")
        lay.addWidget(lb)

        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel = _mkbtn("取消（保持键位）", height=32)
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        ok = _mkbtn("确认并恢复上一个键位", "primary", 32)
        ok.clicked.connect(self.accept)
        foot.addWidget(ok)
        lay.addLayout(foot)


class _GenerateThread(QObject):
    """模型调用放到 daemon 线程里，界面不假死；携带配置档案与会话上下文。

    用 QObject + threading 而不是 QThread：关窗时未完成的请求不会因为
    QThread 在运行中被销毁而让整个进程 abort，信号仍会排队回到主线程。
    """

    done = Signal(str, object, object, str)   # 原文, 环境信息, 配置, 用时
    failed = Signal(str)
    progress = Signal(str, str)               # 事件类型, 展示文字
    delta = Signal(str)                       # 流式增量文本（"__RESET__"=清屏重来）
    usage = Signal(object)                    # token 用量（各协议已归一化）
    reasoning = Signal(str)                   # 模型的思考内容（增量）
    paused = Signal()
    resumed = Signal()
    cancelled = Signal()
    finished = Signal()

    def __init__(self, idea: str, with_screen: bool, skill_id: str,
                 cfg: dict, history: list[dict], mem: dict,
                 allowed_kinds=None, parent=None):
        super().__init__(parent)
        self._idea = idea
        self._with_screen = with_screen
        self._skill_id = skill_id
        self._allowed_kinds = allowed_kinds
        self._cfg = dict(cfg)
        self._history = list(history or [])
        self._mem = dict(mem or {})
        self._gate = GenerationGate()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self.run, name="ai-generate", daemon=True)
        self._thread.start()

    def isRunning(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, ms: int) -> bool:
        if self._thread is None:
            return True
        self._thread.join(max(0, ms) / 1000.0)
        return not self._thread.is_alive()

    def cancel(self) -> None:
        if self._gate.cancelled:
            return
        self._gate.set()
        self.cancelled.emit()

    def pause(self) -> None:
        if self._gate.cancelled:
            return
        self._gate.pause()
        self.paused.emit()

    def resume(self) -> None:
        if self._gate.cancelled:
            return
        self._gate.resume()
        self.resumed.emit()

    def is_paused(self) -> bool:
        return self._gate.paused

    def run(self) -> None:
        started = time.time()
        try:
            self.progress.emit("step/start", "正在读取本机环境与上下文")
            auto = ai.env_info()
            info = ai.memory_env(auto)
            if self._gate.is_set():
                return
            shot = ai.grab_screen() if self._with_screen else None
            info["shot"] = str(shot) if shot else ""
            facts = len([f for f in (self._mem.get("facts") or [])
                         if str(f.get("text") or "").strip()])
            # 逐段拼再翻译会被中文顿号切开，英文里留下「、游戏」这种半截。
            # 直接按语言整句拼，分隔符也跟着换。
            en = i18n.is_en()
            sep = ", " if en else "、"
            screen = info.get("screen") or ("Unknown" if en else "未知")
            pieces = [f"Screen {screen}" if en else f"屏幕 {screen}"]
            if info.get("game_resolution"):
                pieces.append((f"Game {info['game_resolution']}" if en
                               else f"游戏 {info['game_resolution']}"))
            if facts:
                pieces.append(f"{facts} memories" if en else f"记忆 {facts} 条")
            if shot:
                pieces.append("Screenshot" if en else "屏幕截图")
            head = "Context injected · " if en else "已注入上下文 · "
            self.progress.emit("step/start", head + sep.join(pieces))

            first_delta = [False]

            def on_delta(chunk: str):
                # 网关不支持流式时 providers 会发 __RESET__ 再回退非流式：
                # 清掉已上屏的半截文本，避免和后面的完整文本拼在一起。
                if chunk == "__RESET__":
                    self.delta.emit(chunk)
                    return
                if not first_delta[0]:
                    first_delta[0] = True
                    self.progress.emit(
                        "step/stream", "模型已开始输出，正在实时生成分析与动作")
                self.delta.emit(chunk)

            def on_attempt(attempt: int, total: int, delay: float, code: str):
                self.progress.emit(
                    "request/attempt",
                    f"已重试模型请求 ({attempt}/{total}) · {delay:.0f}s")

            req_started = time.perf_counter()

            def on_usage(info: dict):
                try:
                    item = dict(info or {})
                    item["elapsed"] = max(0.001, time.perf_counter() - req_started)
                    self.usage.emit(item)
                except Exception:            # noqa: BLE001
                    pass

            def on_reasoning(chunk: str):
                # 模型的思考内容单独走一路，不混进正文
                try:
                    if chunk:
                        self.reasoning.emit(chunk)
                except Exception:            # noqa: BLE001
                    pass

            text = ai.call_model(
                self._idea, info, self._with_screen, shot,
                timeout_sec=None,      # 用配置里的超时，不写死 60 秒
                cancel=self._gate,
                skill_prompt=ai.get_skill(self._skill_id)["prompt"],
                cfg=self._cfg, history=self._history, mem=self._mem,
                on_attempt=on_attempt, allowed_kinds=self._allowed_kinds,
                on_usage=on_usage, on_delta=on_delta, on_reasoning=on_reasoning,
            )
            if self._gate.is_set():
                return
            self.progress.emit("step", "模型已响应，正在整理动作")
            spent = time.time() - started
            self.done.emit(text, info, self._cfg, f"{spent:.1f}s")
        except Exception as exc:            # noqa: BLE001
            if not self._gate.is_set():
                self.failed.emit(str(exc))
        finally:
            self.finished.emit()


class _ProbeThread(QObject):
    """拉取模型列表 / 测连接延迟；直接使用界面上未保存的配置。"""

    ok = Signal(object, str)            # 结果（模型列表或None）, 提示文字
    failed = Signal(str)
    finished = Signal()

    def __init__(self, mode: str, cfg: dict, parent=None):
        super().__init__(parent)
        self._mode = mode                 # "models" | "test"
        self._cfg = dict(cfg)
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self.run, name="ai-probe", daemon=True)
        self._thread.start()

    def isRunning(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, ms: int) -> bool:
        if self._thread is None:
            return True
        self._thread.join(max(0, ms) / 1000.0)
        return not self._thread.is_alive()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            cur = ai.runtime(None, self._cfg)
            args = (ai.base_url(cur), ai.protocol(cur), ai.api_key(cur))
            common = {
                "extra_headers": ai.extra_headers(cur),
                "no_proxy": ai.no_proxy(cur),
                "cancel": self._cancel,
            }
            if self._mode == "models":
                items = providers.fetch_models(
                    *args, timeout=min(ai.timeout(cur), 20.0), **common)
                if not self._cancel.is_set():
                    self.ok.emit(items, f"找到 {len(items)} 个可用模型，可直接选择")
            else:
                reachable, ms, msg = providers.probe_latency(
                    *args, timeout=min(ai.timeout(cur), 12.0), **common)
                if not self._cancel.is_set():
                    if reachable:
                        self.ok.emit(None, msg)
                    else:
                        self.failed.emit(msg)
        except Exception as exc:            # noqa: BLE001
            if not self._cancel.is_set():
                self.failed.emit(providers.friendly_error(exc))
        finally:
            self.finished.emit()


class AIPage(QWidget):
    """AI 宏生成面板：配置档案 + 环境记忆 + 会话式二次编辑。"""

    saved_macro = Signal(str)           # 保存后的 mid，主窗据此跳脚本库
    status_message = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._closed = False
        self._thread: _GenerateThread | None = None
        self._probe: _ProbeThread | None = None
        self._cfg_msg = ""
        self._cfg_kind = "hint"
        self._events: list[dict] = []
        self._preview_path: Path | None = None
        self._preview_src: QPixmap | None = None
        self._info: dict = {}
        self._script_dirty = False
        self._source_mid = ""
        self._session: dict | None = None
        # 长会话分帧补齐历史：首屏 8 条，其余每 6ms 插一批
        self._history_gen = 0
        self._history_queue: list[dict] = []
        self._history_token = object()
        self._windows: list[dict] = []      # 用户显式选中的目标窗口（AI 自己看不到）
        # token 统计：界面底部那一行"几轮几步 · tok/s · 缓存命中 · 上下文"
        self._usage: dict = {
            "turns": 0, "steps": 0, "prompt": 0, "completion": 0,
            "cached": 0, "total": 0, "speed": 0.0, "last_prompt": 0,
        }
        self._usage_turn: dict = {}
        self._ctx_window = 128_000
        self._env_note_timer = QTimer(self)
        self._env_note_timer.setSingleShot(True)
        self._env_note_timer.timeout.connect(self._restore_env_tip)

        self._cfg = ai.runtime()
        self._profile_id = str(self._cfg.get("id") or ai.active_profile_id())
        self._with_screen = bool(self._cfg.get("with_screen", True))

        # ---- 三块重配置全部收进独立窗口，主页面保持聊天式干净布局 ----
        self.cfg_dlg = QDialog(self)
        self.cfg_dlg.setWindowTitle(i18n.t("接口配置 · 自定义模型"))
        self.cfg_dlg.setStyleSheet(_dialog_style())
        self.cfg_dlg.resize(600, 640)
        dlg_lay = QVBoxLayout(self.cfg_dlg)
        dlg_lay.setContentsMargins(12, 12, 12, 12)
        dlg_lay.addWidget(self._config_card())

        self.env_dlg = QDialog(self)
        self.env_dlg.setWindowTitle(i18n.t("电脑环境检测"))
        self.env_dlg.setStyleSheet(_dialog_style())
        self.env_dlg.resize(720, 124)
        env_lay = QVBoxLayout(self.env_dlg)
        env_lay.setContentsMargins(12, 12, 12, 12)
        env_lay.addWidget(self._build_env_card())
        env_lay.addStretch(1)   # 多余高度给尾部，卡片按内容高度落位

        self.result_dlg = QDialog(self)
        self.result_dlg.setWindowTitle(i18n.t("生成结果 · 脚本编辑"))
        self.result_dlg.setStyleSheet(_dialog_style())
        self.result_dlg.resize(620, 760)
        res_lay = QVBoxLayout(self.result_dlg)
        res_lay.setContentsMargins(10, 10, 10, 10)
        res_lay.addWidget(self._build_result())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 2, 28, 12)
        outer.setSpacing(0)

        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        # 分隔条只留空隙不画把手：默认样式会在缝里画一列小点，像多余的滚动条
        split.setHandleWidth(10)
        split.setStyleSheet("QSplitter::handle{background:transparent;}")
        self.session_pane = self._build_session_sidebar()
        split.addWidget(self.session_pane)
        split.addWidget(self._build_chat_center())
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([216, 900])
        outer.addWidget(split, 1)
        self._split = split

        for combo in (self.cb_profile, self.cb_provider, self.cb_source,
                      self.cb_model):
            _compact_combo(combo)
            # 长模型名保留开头，右侧省略；不要只露出结尾那几个字符
            combo.view().setTextElideMode(Qt.ElideRight)
        # skill 与模板下拉在聊天区工具条上，必须保底宽度，
        # 否则会被压成 0 宽、只剩旁边的「Skill」按钮
        _compact_combo(self.cb_skill, 108)
        _compact_combo(self.cb_tpl, 74)
        self.cb_skill.view().setTextElideMode(Qt.ElideRight)
        self.cb_tpl.view().setTextElideMode(Qt.ElideRight)
        # 聊天框的模型下拉要撑开，不能跟配置卡里的下拉一样压缩
        self.cb_quick_model.view().setTextElideMode(Qt.ElideRight)
        self.cb_model.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.lb_endpoint.setMinimumWidth(0)
        self.lb_endpoint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        self._reload_profiles(keep=self._profile_id)
        self._reload_sources()
        self._load_cfg_ui()      # 启动时把已保存的档案真正填进界面
        self._refresh_env(save=True)
        # 会话回放要把几十条消息变成气泡，同步跑会让切页定格一秒多。
        # 延后一帧：页面先出现，消息紧接着补上。
        qtguard.after(0, self._restore_session, self)
        self._attach_active_generation()  # 换肤重建后接上仍在跑的生成
        self._sync_ui()
        self._narrow_pane = None
        self._compact_controls = None
        self._apply_ai_compact()

    # ------------------------------------------------------------------
    # 聊天式主界面：顶栏 + 左侧会话列表 + 中间对话 / 输入框
    # ------------------------------------------------------------------
    def _open_config(self) -> None:
        self.cfg_dlg.show()
        self.cfg_dlg.raise_()
        self.cfg_dlg.activateWindow()

    def _open_env(self) -> None:
        self._refresh_env(save=False)
        self.env_dlg.show()
        self.env_dlg.raise_()
        self.env_dlg.activateWindow()

    def _open_result(self) -> None:
        self.result_dlg.show()
        self.result_dlg.raise_()
        self.result_dlg.activateWindow()

    def _build_session_sidebar(self) -> QWidget:
        """左侧会话列：安静的目录，选中是纸色底而不是彩色高亮。"""
        w = QWidget()
        w.setObjectName("SessionPane")
        w.setAttribute(Qt.WA_StyledBackground, True)
        w.setStyleSheet("QWidget#SessionPane{background:transparent; border:none;}")
        w.setMinimumWidth(196)
        w.setMaximumWidth(232)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 6, 4)
        v.setSpacing(10)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(8)
        brand = QLabel(i18n.t("会话"))
        brand.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY};"
            "font-size:22px; font-weight:600; background:transparent;"
        )
        self.lb_session_count = QLabel("")
        self.lb_session_count.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        head.addWidget(brand)
        head.addStretch(1)
        head.addWidget(self.lb_session_count)
        v.addLayout(head)

        # 新建会话：带细边框的次级按键，不抢主对话区主控键的视觉重量。
        self.btn_new_session = QPushButton("＋  " + i18n.t("新建会话"))
        self.btn_new_session.setCursor(Qt.PointingHandCursor)
        self.btn_new_session.setFixedHeight(34)
        self.btn_new_session.setToolTip(i18n.t("新建独立会话（不删旧会话与脚本）"))
        self.btn_new_session.setStyleSheet(
            f"QPushButton{{background:{theme.CARD2}; color:{theme.TEXT};"
            f"border:1px solid {theme.LINE2}; border-radius:8px;"
            "font-size:12px; font-weight:600; text-align:left; padding-left:12px;}"
            f"QPushButton:hover{{border-color:{theme.ACCENT}; color:{theme.TEXT};}}"
        )
        self.btn_new_session.clicked.connect(self._new_session)
        v.addWidget(self.btn_new_session)

        cap = QLabel(i18n.t("最近记录"))
        cap.setObjectName("Caption")
        cap.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; padding-left:4px;"
            "background:transparent;")
        v.addWidget(cap)

        # 既有逻辑仍从 cb_source 取当前选中项；列表只是它的一层可视化
        self.cb_source = QComboBox()
        self.cb_source.setVisible(False)
        v.addWidget(self.cb_source)

        self.lst_sessions = QListWidget()
        self.lst_sessions.setStyleSheet(
            f"QListWidget{{background:transparent; color:{theme.TEXT2};"
            "border:none; font-size:12px; outline:none;}"
            f"QListWidget::item{{height:32px; border-radius:8px; padding-left:10px;"
            "margin:1px 0;}"
            f"QListWidget::item:hover{{background:{theme.HOVER}; color:{theme.TEXT};}}"
            f"QListWidget::item:selected{{background:{theme.ACCENT_SOFT}; color:{theme.TEXT};"
            "font-weight:600;}"
        )
        self.lst_sessions.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lst_sessions.setTextElideMode(Qt.ElideRight)
        self._session_loading = False
        self.lst_sessions.currentItemChanged.connect(self._on_session_item)
        v.addWidget(self.lst_sessions, 1)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addStretch(1)
        self.btn_del_session = _mkbtn("删除", "ghost", 30)
        self.btn_del_session.setToolTip(i18n.t("只删除 AI 会话，不动脚本库"))
        self.btn_del_session.clicked.connect(self._delete_source)
        row.addWidget(self.btn_del_session)
        v.addLayout(row)
        return w

    def _on_session_item(self, current, _previous) -> None:
        if current is None or getattr(self, "_session_loading", False):
            return
        data = str(current.data(Qt.UserRole) or "")
        if data:
            self._load_source_by_data(data)

    def _set_chat_title(self, title: str) -> None:
        """会话名过长时省略，不把右上角按钮挤出窗口。"""
        from PySide6.QtGui import QFontMetrics

        text = str(title or "").strip() or i18n.t("新会话")
        self.lb_chat_title.ensurePolished()
        fm = QFontMetrics(self.lb_chat_title.font())
        self.lb_chat_title.setText(fm.elidedText(text, Qt.ElideRight, 420))
        self.lb_chat_title.setToolTip(text)

    def _build_chat_center(self) -> QWidget:
        """中间会话区：顶部标题栏 + 对话流 + 状态行 + 输入区。"""
        from ..chatview import ChatComposer, ChatStream

        w = QWidget()
        w.setObjectName("ChatCenter")
        w.setAttribute(Qt.WA_StyledBackground, True)
        # 对话是一张独立的纸面：会话说清楚，和左侧目录分开
        w.setStyleSheet(
            f"QWidget#ChatCenter{{background:{theme.CARD};"
            f"border:1px solid {theme.LINE}; border-radius:{theme.R_CARD}px;}}"
        )
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ---- 顶部标题栏：会话名在左，右侧放视图类操作 ----
        head = QWidget()
        head.setObjectName("ChatHead")
        head.setAttribute(Qt.WA_StyledBackground, True)
        head.setFixedHeight(46)
        head.setStyleSheet(
            f"QWidget#ChatHead{{background:{theme.CARD}; border-bottom:1px solid {theme.LINE};}}"
        )
        hh = QHBoxLayout(head)
        hh.setContentsMargins(22, 10, 12, 8)
        hh.setSpacing(6)
        self.btn_sessions_menu = _mkbtn("会话 ▾", "ghost", 30)
        self.btn_sessions_menu.setToolTip(i18n.t("切换历史会话或脚本"))
        self.btn_sessions_menu.clicked.connect(self._show_sessions_menu)
        self.btn_sessions_menu.hide()
        hh.addWidget(self.btn_sessions_menu)
        self.lb_chat_title = QLabel("新会话")
        self.lb_chat_title.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY};"
            "font-size:15px; font-weight:600; background:transparent;"
        )
        self.lb_chat_title.setMinimumWidth(120)
        self.lb_chat_title.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        hh.addWidget(self.lb_chat_title, 1)
        from .. import icons
        self._head_icon_buttons: list[QPushButton] = []
        for icon_name, tip, slot in (
            ("search", "搜索会话与脚本", self._focus_search),
            ("clipboard", "打开生成结果", self._open_result),
            ("gear", "接口配置", self._open_config),
        ):
            b = QPushButton()
            b.setIcon(icons.make_icon(icon_name, theme.TEXT2, 16))
            b.setIconSize(QSize(16, 16))
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedSize(32, 32)
            b.setToolTip(i18n.t(tip))
            b.setStyleSheet(
                f"QPushButton{{background:transparent; border:none; border-radius:8px;"
                "padding:0;}"
                f"QPushButton:hover{{background:{theme.HOVER};}}"
            )
            b.clicked.connect(slot)
            hh.addWidget(b)
            self._head_icon_buttons.append(b)
        # 带文字的入口：环境 / 记忆；新建会话只在窄屏（左侧目录收起）时出现
        for text, tip, slot in (
            ("环境检测", "查看并修正本机环境信息", self._open_env),
            ("记忆", "查看与编辑记忆中的偏好", self._open_memory),
        ):
            b = _mkbtn(text, height=30)
            b.setToolTip(i18n.t(tip))
            b.clicked.connect(slot)
            hh.addWidget(b)
        self.btn_new_header = _mkbtn("＋ 新建", "primary", 30)
        self.btn_new_header.setToolTip(i18n.t("新建独立会话（不删旧会话与脚本）"))
        self.btn_new_header.clicked.connect(self._new_session)
        self.btn_new_header.hide()
        hh.addWidget(self.btn_new_header)
        v.addWidget(head)

        # ---- 对话流 ----
        self.chat_stream = ChatStream()
        self.chat_stream.copy_clicked.connect(self._on_copy_bubble)
        self.chat_stream.retry_clicked.connect(self._on_retry_bubble)
        self.chat_stream.save_clicked.connect(self._save_bubble_as_script)
        self.chat_stream.edit_clicked.connect(self._load_bubble_for_edit)
        self.chat_stream.prompt_clicked.connect(self._use_prompt)
        v.addWidget(self.chat_stream, 1)

        # ---- 状态行：出错、就绪等信息都落在这里 ----
        self.lb_status = QLabel("")
        self.lb_status.setWordWrap(True)
        self.lb_status.setFixedHeight(0)
        self.lb_status.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; padding:0 22px;")
        self.lb_status.hide()
        v.addWidget(self.lb_status)

        # ---- 输入区：skill / 模型工具条 + 主输入框 ----
        self.composer = ChatComposer()
        self._build_chat_input(self.composer)
        outer = QVBoxLayout()
        outer.setContentsMargins(18, 4, 18, 16)
        outer.addWidget(self.composer)
        v.addLayout(outer)

        # 旧控件名保留映射，既有逻辑（generate / _sync_ui）不用大改
        self.ed_idea = self.composer.editor
        self.btn_gen = self.composer.btn_send
        self.btn_screen = self.composer.btn_screen
        self.btn_windows = self.composer.btn_context
        self.ed_idea.textChanged.connect(self._sync_ui)
        # 绑在页面级而不是输入框：焦点落到下拉框/按钮上时 Ctrl+回车
        # 也应该能发送，否则用户会觉得"有时候按了没反应"。
        self._send_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._send_shortcut.setContext(Qt.WindowShortcut)
        self._send_shortcut.activated.connect(self._on_send_shortcut)
        self.btn_windows.clicked.connect(self._pick_windows)
        self.btn_screen.toggled.connect(self._on_screen_button)
        # 生成中同一个圆键变成「停止」，旁边多一个暂停/继续键
        self.composer.send_clicked.connect(self.generate)
        self.composer.stop_clicked.connect(self.stop_generation)
        self.composer.pause_toggled.connect(self.toggle_generation_pause)
        self.composer.btn_screen.setChecked(bool(self._with_screen))
        return w

    def _use_prompt(self, text: str) -> None:
        """空态示例：点一下填进输入框，用户改改就能发。"""
        self.editor.setPlainText(i18n.t(text) if i18n.is_en() else text)
        self.editor.setFocus()

    def _focus_search(self) -> None:
        """把焦点交给左侧会话列表，方便直接用键盘找历史会话。"""
        if not self.session_pane.isVisible():
            self._show_sessions_menu()
            return
        lst = getattr(self, "lst_sessions", None)
        if lst is not None:
            lst.setFocus()
            self.lb_status.setText(i18n.t(
                "在左侧列表选择历史会话；点「＋」新建会话"))
            self.lb_status.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")

    def _show_sessions_menu(self) -> None:
        """窄屏收起目录时，用同一份数据弹一个会话菜单。"""
        menu = QMenu(self.btn_sessions_menu)
        menu.setStyleSheet(
            f"QMenu{{background:{theme.CARD}; color:{theme.TEXT};"
            f"border:1px solid {theme.LINE2}; border-radius:10px; padding:6px;}}"
            f"QMenu::item{{padding:7px 20px; border-radius:7px;}}"
            f"QMenu::item:selected{{background:{theme.INSET}; color:{theme.TEXT};}}"
        )
        cur = str(self.cb_source.currentData() or "")
        for i in range(self.cb_source.count()):
            data = str(self.cb_source.itemData(i) or "")
            if data == "new":
                continue
            act = menu.addAction(str(self.cb_source.itemText(i)))
            act.setCheckable(True)
            act.setChecked(data == cur)
            act.triggered.connect(
                lambda _c=False, d=data: self._load_source_by_data(d))
        if menu.actions():
            menu.exec(self.btn_sessions_menu.mapToGlobal(
                QPoint(0, self.btn_sessions_menu.height() + 4)))
        else:
            self._set_status("还没有历史会话", "hint")

    def _apply_ai_compact(self) -> None:
        """会话目录和输入工具行随宽度收放：窄屏先保住对话和主操作。"""
        width = self.width()
        narrow_pane = width < 900
        compact_controls = width < 1120
        if (narrow_pane, compact_controls) == (getattr(self, "_narrow_pane", None),
                                              getattr(self, "_compact_controls", None)):
            return
        self._narrow_pane = narrow_pane
        self._compact_controls = compact_controls
        pane = getattr(self, "session_pane", None)
        if pane is not None:
            pane.setVisible(not narrow_pane)
        menu_btn = getattr(self, "btn_sessions_menu", None)
        if menu_btn is not None:
            menu_btn.setVisible(narrow_pane)
        new_btn = getattr(self, "btn_new_header", None)
        if new_btn is not None:
            new_btn.setVisible(narrow_pane)
        for name in ("btn_skill", "cb_tpl", "btn_output"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setVisible(not compact_controls)

    def _build_chat_input(self, composer) -> QWidget:
        """把 skill 选择、模型选择、预设模板塞进输入框下方的工具行。

        真正的输入框在 ChatComposer 里；这里放的是"这一轮用什么来生成"的开关，
        参考 DeepSeek / WorkBuddy 的做法，紧贴输入框放在同一块面板内。
        """
        self.cb_skill = QComboBox()
        self.cb_skill.setStyleSheet(_combo_style())
        self.cb_skill.setFixedSize(168, 30)
        self.cb_skill.setToolTip(
            "当前使用的 Skill：宏生成会输出可回放的事件数组；自由模式按普通对话回答")
        self._reload_skills()
        composer.left_lay.addWidget(self.cb_skill)

        # skill 管理入口：原来是 26px 的「⋯」按钮，QSS 给 compact 按钮留了
        # 左右各 10px 内边距，26px 里只剩 6px 放字形，三点被裁成一个点，
        # 用户根本看不出这里能点（还会以为界面渲染坏了）。
        # 改成有明确语义的「管理」两字，宽度按文字 + 内边距给足。
        self.btn_skill = _mkbtn("管理", width=64, height=30)
        self.btn_skill.setToolTip(i18n.t("Skill 管理：查看提示词 / 编辑 / 另存为副本"))
        # ghost 变体在深色底上只有 TEXT2 一档灰，和旁边的下拉框对比太弱，
        # 加一层内嵌底色 + 细边框，明确"这里是个能点的按钮"。
        self.btn_skill.setStyleSheet(
            f"QPushButton{{background:{theme.INSET}; color:{theme.TEXT};"
            f"border:1px solid {theme.LINE}; border-radius:6px;"
            "padding:0 8px; font-size:12px;}"
            f"QPushButton:hover{{background:{theme.HOVER};"
            f"border-color:{theme.ACCENT}; color:{theme.TEXT};}}"
        )
        self.btn_skill.clicked.connect(self._manage_skills)
        composer.left_lay.addWidget(self.btn_skill)

        self.cb_quick_model = QComboBox()
        self.cb_quick_model.setStyleSheet(_combo_style())
        self.cb_quick_model.setFixedSize(174, 30)
        # 固定宽度：之前用 Expanding 会把整个工具行拉满，
        # 模型名后面拖出一大段空白，看起来像没排好版。
        # 168 是"够看出是哪个模型"和"别挤掉右边控件"的折中。
        self.cb_quick_model.setToolTip(
            "快捷模型；选「⚙ 配置自定义模型」打开独立配置窗口")
        self.cb_quick_model.currentTextChanged.connect(self._on_quick_model)
        composer.left_lay.addWidget(self.cb_quick_model)

        self.cb_tpl = QComboBox()
        self.cb_tpl.setStyleSheet(_combo_style())
        self.cb_tpl.setFixedHeight(30)
        self.cb_tpl.setFixedWidth(92)
        self.cb_tpl.addItem(i18n.t("预设"), "")
        for name, text in IDEA_TEMPLATES:
            # 下拉项也是界面文案：英文模式下全中文会显得没做完
            self.cb_tpl.addItem(i18n.t(name), text)
        self.cb_tpl.currentIndexChanged.connect(self._on_template)
        composer.left_lay.addWidget(self.cb_tpl)

        # 本次允许的输出类型：多选菜单。默认全选＝不限制，保持老行为；
        # 用户一旦取消某一类，提示词和事件校验两处同时收紧。
        # 宽度不写死：带菜单的 QPushButton 还要给下拉箭头留位置，
        # 写死 92px 时「输出：全部」的最后一个字会被裁掉。
        self.btn_output = _mkbtn("输出：全部", height=30)
        self.btn_output.setToolTip(
            "本次生成允许哪些输出类型，可多选。没勾的类型即使 AI 写了也不会执行")
        out_menu = QMenu(self.btn_output)
        out_menu.setStyleSheet(
            f"QMenu{{background:{theme.CARD};color:{theme.TEXT};"
            f"border:1px solid {theme.LINE};}}"
            f"QMenu::item{{padding:6px 20px;}}"
            f"QMenu::item:selected{{background:{theme.ACCENT};color:{theme.ON_ACCENT};}}"
        )
        self._output_actions: dict[str, object] = {}
        for kind, label in (("k", "键盘按键"), ("c", "鼠标点击"),
                            ("m", "鼠标移动"), ("s", "滚轮")):
            act = out_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(True)
            act.triggered.connect(self._on_output_kind_changed)
            self._output_actions[kind] = act
        self.btn_output.setMenu(out_menu)
        # 带菜单的按钮默认那个小箭头在深色主题下几乎看不见，
        # 换成和下拉框同一张箭头图，位置也统一到右侧居中
        _arrow = (Path(__file__).resolve().parent.parent
                  / "assets" / "icons" / "combo_arrow.png")
        if _arrow.exists():
            self.btn_output.setStyleSheet(
                "QPushButton::menu-indicator{image:url(%s);"
                "subcontrol-origin:padding; subcontrol-position:center right;"
                "right:6px; width:12px; height:12px;}" % _arrow.as_posix()
            )
        self._fit_output_button()
        composer.left_lay.addWidget(self.btn_output)
        return composer

    def _fit_output_button(self) -> None:
        """按当前文字 + 菜单箭头算宽度，避免「输出：全部」被裁成「输出：全」。"""
        btn = getattr(self, "btn_output", None)
        if btn is None:
            return
        btn.setFixedWidth(max(110, btn.sizeHint().width() + 4))

    # -- 本次输出类型 ----------------------------------------------------
    def allowed_output_kinds(self) -> list[str] | None:
        """None 表示全选（不限制）；否则返回允许的事件类型集合。

        w（切窗）只是导航、不是键鼠输出，用户选了窗口时始终放行。
        """
        actions = getattr(self, "_output_actions", None)
        if not actions:
            return None
        picked = [k for k, a in actions.items() if a.isChecked()]
        if len(picked) == len(actions):
            return None
        return picked + ["w"]

    def _on_output_kind_changed(self) -> None:
        actions = getattr(self, "_output_actions", {})
        if actions and not any(a.isChecked() for a in actions.values()):
            # 全不选等于什么都干不了，自动恢复全选并解释清楚
            for act in actions.values():
                act.setChecked(True)
            self._status_message("至少要保留一种输出类型，已恢复全选", "warn")
        kinds = self.allowed_output_kinds()
        short = {"k": "键", "c": "鼠", "m": "移", "s": "轮"}
        if kinds is None:
            label = "输出：全部"
        else:
            picked = "".join(short[k] for k in ("k", "c", "m", "s") if k in kinds)
            label = "输出：" + (picked or "无")
        self.btn_output.setText(label)
        self._fit_output_button()

    def _on_screen_button(self, on: bool) -> None:
        """聊天框的屏幕按钮与配置窗口里的开关保持同一份状态。"""
        if hasattr(self, "sw_screen") and bool(self.sw_screen.isChecked()) != bool(on):
            self.sw_screen.setChecked(bool(on))

    # ------------------------------------------------------------------
    # 顶部：电脑环境检测（结果同步到记忆，允许修正）
    # ------------------------------------------------------------------
    def _build_env_card(self):
        from ..widgets import Card

        tools = QWidget()
        th = QHBoxLayout(tools)
        th.setContentsMargins(0, 0, 0, 0)
        th.setSpacing(6)
        self.btn_env_toggle = _mkbtn(i18n.t("展开修正"), width=72, height=26)
        self.btn_env_toggle.setCheckable(True)
        self.btn_env_toggle.toggled.connect(self._toggle_env_detail)
        th.addWidget(self.btn_env_toggle)
        self.btn_memory = _mkbtn(i18n.t("记忆与偏好"), "ghost", 26, 88)
        self.btn_memory.clicked.connect(self._open_memory)
        th.addWidget(self.btn_memory)

        card = Card("电脑环境检测", "自动同步到 AI 记忆",
                    extra=tools, margins=(20, 12, 20, 12), spacing=8)
        self.env_card = card
        b = card.body()

        # 收起时只显示一行摘要，页面不用为 7 个输入框长期让出 100px
        self.lb_env_summary = QLabel("正在检测…")
        self.lb_env_summary.setWordWrap(True)
        self.lb_env_summary.setMinimumWidth(0)
        self.lb_env_summary.setSizePolicy(
            QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.lb_env_summary.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px;")
        b.addWidget(self.lb_env_summary)

        self.env_detail = QWidget()
        dv = QVBoxLayout(self.env_detail)
        dv.setContentsMargins(0, 4, 0, 0)
        dv.setSpacing(8)
        b.addWidget(self.env_detail)

        grid = QWidget()
        g = QGridLayout(grid)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        self.ed_env: dict[str, QLineEdit] = {}
        # 统一 2 列「标签在上、输入框在下」：英文 In-game Sensitivity / Screen
        # Resolution 等标签长达 150~210px，横排既会裁标签又把输入框挤没。
        cols = 2
        for i, (key, title, _readonly) in enumerate(ENV_FIELDS):
            col = i % cols
            row = i // cols
            cell = QWidget()
            cv = QVBoxLayout(cell)
            cv.setContentsMargins(0, 0, 0, 0)
            cv.setSpacing(4)
            lab = QLabel(title)
            lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px;")
            cv.addWidget(lab)
            ed = QLineEdit()
            ed.setStyleSheet(_field_style())
            ed.setFixedHeight(28)
            ed.setPlaceholderText(i18n.t("未检测到，可手动填写"))
            self.ed_env[key] = ed
            cv.addWidget(ed)
            g.addWidget(cell, row, col)
        for c in range(cols):
            g.setColumnStretch(c, 1)
        dv.addWidget(grid)

        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.btn_detect = _mkbtn("重新检测")
        self.btn_detect.clicked.connect(lambda: self._refresh_env(save=True))
        h.addWidget(self.btn_detect)

        self.btn_env_pick = _mkbtn("选择窗口")
        self.btn_env_pick.clicked.connect(self._pick_env_window)
        h.addWidget(self.btn_env_pick)

        self.btn_env_save = _mkbtn("保存修正到记忆", "primary")
        self.btn_env_save.clicked.connect(self._save_env_corrections)
        h.addWidget(self.btn_env_save)

        self.btn_env_reset = _mkbtn("撤销修正")
        self.btn_env_reset.clicked.connect(self._reset_env_corrections)
        h.addWidget(self.btn_env_reset)
        h.addStretch(1)
        dv.addWidget(row)

        self.lb_env_tip = QLabel()
        self.lb_env_tip.setWordWrap(True)
        self.lb_env_tip.setMinimumWidth(0)
        self.lb_env_tip.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        dv.addWidget(self.lb_env_tip)

        self.env_detail.setVisible(False)
        return card

    def _toggle_env_detail(self, on: bool) -> None:
        self.env_detail.setVisible(bool(on))
        self.btn_env_toggle.setText(i18n.t("收起修正" if on else "展开修正"))
        self.btn_env_toggle.setToolTip(i18n.t(
            "收起电脑环境字段" if on else "查看并修正检测不准确的环境信息"))
        dlg = getattr(self, "env_dlg", None)
        if dlg is not None:
            if on:
                dlg.resize(720, 560)
            else:
                dlg.resize(720, 124)

    def _env_summary_text(self) -> str:
        info = self._info or {}
        os_name = " ".join(x for x in (str(info.get("os") or ""),
                                       str(info.get("os_version") or "")) if x)
        bits = [
            os_name or i18n.t("系统未知"),
            str(info.get("screen") or i18n.t("分辨率未知")),
            f"DPI {info.get('dpi')}" if info.get("dpi") else i18n.t("DPI 未知"),
            i18n.t(f"鼠标速度 {info.get('mouse_speed')}")
            if info.get("mouse_speed") is not None else i18n.t("鼠标速度未知"),
            str(info.get("foreground") or i18n.t("当前窗口未知")),
        ]
        game = str(info.get("game_resolution") or "")
        if game:
            aspect = str(info.get("game_aspect") or "")
            bits.append(i18n.t(f"游戏 {game}") + (f" {aspect}" if aspect else ""))
        return " · ".join(bits)

    def _restore_env_tip(self) -> None:
        if hasattr(self, "lb_env_summary"):
            self.lb_env_summary.setText(self._env_summary_text())
            self.lb_env_summary.setStyleSheet(
                f"color:{theme.TEXT2}; font-size:12px;")
        if not hasattr(self, "lb_env_tip"):
            return
        mem = ai.memory()
        facts = len([f for f in mem.get("facts") or []
                     if str(f.get("text") or "").strip()])
        corr = len(mem.get("env_overrides") or {})
        en = i18n.is_en()
        bits = [i18n.t(f"重要数据 {facts} 条") if facts
                else i18n.t("还没有保存重要数据")]
        if mem.get("basics"):
            bits.insert(0, i18n.t("已保存基础信息"))
        if corr:
            bits.append(i18n.t(f"已修正 {corr} 项"))
        sep = "; " if en else "；"
        tail = (" Detected and corrected values are reused on every run." if en
                else "。检测值与修正值都会在生成时自动复用。")
        self.lb_env_tip.setText(sep.join(bits) + tail)
        self.lb_env_tip.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")

    def _refresh_env(self, save: bool = False) -> None:
        auto = ai.env_info()
        if save:
            ai.sync_env_memory(auto)
        self._info = ai.memory_env(auto)
        editors = [self.ed_env[key] for key, _t, _ro in ENV_FIELDS
                   if key in self.ed_env]
        if editors:
            _block_signals(editors, lambda: [
                self.ed_env[key].setText(str(self._info.get(key, "") or ""))
                for key, _title, _ro in ENV_FIELDS
            ])
        self._restore_env_tip()

    def _save_env_corrections(self) -> None:
        auto = ai.env_info()
        # 与“上次检测的快照”比较，而不是重新采集的当前窗口：
        # 否则前台窗口一变，就会被当成用户修正记进记忆。
        snapshot = ai.memory().get("env_auto") or auto
        overrides = {}
        for key, _title, _readonly in ENV_FIELDS:
            value = self.ed_env[key].text().strip()
            detected = str(snapshot.get(key) or "").strip()
            if value and value != detected:
                overrides[key] = value
        ai.set_env_overrides(overrides)
        self._info = ai.memory_env(auto)
        self._refresh_env(save=False)
        self._status_message(f"环境修正已写入记忆（{len(overrides)} 项）", "ok")

    def _pick_env_window(self) -> None:
        """选一个窗口做环境检测：写入「当前窗口」和客户区矩形，并同步到记忆。"""
        from ..core.appinfo import window_geometry
        from ..core.winput import foreground_window
        from ..dialogs import WindowPicker

        fg = foreground_window()
        dlg = WindowPicker(self.env_dlg, hotkey_foreground=fg,
                           title="选择检测窗口")
        if dlg.exec() != WindowPicker.Accepted or dlg.result_info is None:
            return
        info = dlg.result_info
        overrides = dict(ai.memory().get("env_overrides") or {})
        name = info.process or info.title
        if name:
            overrides["foreground"] = name
        gx, gy, gw, gh = window_geometry(info.hwnd)
        if gw > 0 and gh > 0:
            overrides["game_window"] = f"{gx},{gy} {gw}x{gh}"
        ai.set_env_overrides(overrides)
        self._refresh_env(save=False)
        self._status_message(
            i18n.t(f"已检测窗口 {name} · 客户区 {gw}x{gh}"
                   if gw > 0 and gh > 0 else f"已检测窗口 {name}"), "ok")

    def _reset_env_corrections(self) -> None:
        ai.set_env_overrides({})
        self._refresh_env(save=False)
        self._status_message("已撤销全部环境修正，恢复检测值", "ok")

    def _status_message(self, text: str, kind: str = "hint") -> None:
        colors = {
            "ok": theme.ACCENT, "error": theme.DANGER,
            "warn": theme.WARN, "hint": theme.TEXT3,
        }
        color = colors.get(kind, theme.TEXT3)
        if hasattr(self, "lb_env_tip"):
            self.lb_env_tip.setText(text)
            self.lb_env_tip.setStyleSheet(f"color:{color}; font-size:11px;")
        if hasattr(self, "lb_env_summary"):
            self.lb_env_summary.setText(text)
            self.lb_env_summary.setStyleSheet(
                f"color:{color}; font-size:12px;")
            if self._env_note_timer is not None:
                self._env_note_timer.start(4000)

    # ------------------------------------------------------------------
    # AI 记忆：基础信息 / 重要数据，放在对话框里，主界面不再被撑高
    # ------------------------------------------------------------------
    def _open_memory(self) -> None:
        mem = ai.memory()
        dlg = QDialog(self)
        # 这个窗口每次打开都新建，构造时的语言就是当前语言，
        # 所有文案必须当场走 i18n.t —— 它不在主窗控件树里，
        # 切页那套 _translate_tree 兜不到它。
        dlg.setWindowTitle(i18n.t("AI 记忆与偏好"))
        dlg.setStyleSheet(_dialog_style())
        dlg.resize(560, 540)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(9)

        tip = QLabel(i18n.t("这些内容会在每次生成时自动带给模型，不需要重复描述。"))
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        lay.addWidget(tip)

        lay.addWidget(QLabel(i18n.t("基础信息 / 偏好（称呼、常用软件、固定要求）")))
        ed_basics = QPlainTextEdit()
        ed_basics.setStyleSheet(_code_style())
        ed_basics.setFixedHeight(90)
        ed_basics.setPlainText(str(mem.get("basics") or ""))
        lay.addWidget(ed_basics)

        lay.addWidget(QLabel(i18n.t("重要数据（每行一条，例如：常用分辨率 = 1920x1080）")))
        ed_facts = QPlainTextEdit()
        ed_facts.setStyleSheet(_code_style())
        ed_facts.setPlainText("\n".join(
            str(f.get("text") or "") for f in mem.get("facts") or []
            if str(f.get("text") or "").strip()
        ))
        ed_facts.setMinimumHeight(120)
        lay.addWidget(ed_facts, 1)

        count = QLabel()
        count.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        lay.addWidget(count)

        def refresh_count():
            n = len([s for s in ed_facts.toPlainText().splitlines() if s.strip()])
            count.setText(i18n.t(f"当前 {n} 条重要数据 · 会话与脚本库都不受影响"))

        ed_facts.textChanged.connect(refresh_count)
        refresh_count()

        btns = QHBoxLayout()
        btn_clear = _mkbtn(i18n.t("清空记忆"), "danger")
        btn_clear.clicked.connect(lambda: self._clear_memory(ed_basics, ed_facts))
        btns.addWidget(btn_clear)
        btns.addStretch(1)
        btn_cancel = _mkbtn(i18n.t("取消"))
        btn_cancel.clicked.connect(dlg.reject)
        btns.addWidget(btn_cancel)
        btn_save = _mkbtn(i18n.t("保存记忆"), "primary")
        btns.addWidget(btn_save)
        lay.addLayout(btns)

        def do_save():
            lines = [s.strip() for s in ed_facts.toPlainText().splitlines() if s.strip()]
            facts = [{"text": line, "source": "手动填写"} for line in lines]
            ai.update_memory(
                basics=ed_basics.toPlainText().strip(), facts=facts,
            )
            self._restore_env_tip()
            self._status_message(f"AI 记忆已保存（{len(facts)} 条重要数据）", "ok")
            dlg.accept()

        btn_save.clicked.connect(do_save)
        dlg.exec()

    def _clear_memory(self, ed_basics: QPlainTextEdit,
                      ed_facts: QPlainTextEdit) -> None:
        if not _ask_confirm(self, i18n.t("清空 AI 记忆"),
                            i18n.t("确定清空基础信息与重要数据吗？环境修正会一并撤销。"),
                            i18n.t("清空"), danger=True):
            return
        ai.save_memory({"basics": "", "facts": [], "env_auto": {}, "env_overrides": {}})
        ed_basics.clear()
        ed_facts.clear()
        self._refresh_env(save=True)
        self._status_message("AI 记忆已清空", "ok")

    # ------------------------------------------------------------------
    # 左栏：配置档案 + 想法输入 + 记忆
    # ------------------------------------------------------------------
    def _field(self, name: str, control: QWidget) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        lab = QLabel(name)
        lab.setFixedWidth(104)   # 中英文标签统一列宽：API Key / Provider 都能完整放下
        lab.setStyleSheet(f"color:{theme.TEXT2}; font-size:12px;")
        h.addWidget(lab)
        h.addWidget(control, 1)
        return w

    def _config_card(self):
        from ..widgets import Card, Switch

        card = Card("接口配置", "保存在本机 · 可多套切换",
                    margins=(20, 12, 20, 12), spacing=8)
        self.cfg_card = card
        b = card.body()
        b.setSpacing(0)

        # ---- 配置档案：新建 / 切换都不删旧档案 ----
        prof_row = QWidget()
        ph = QHBoxLayout(prof_row)
        ph.setContentsMargins(0, 0, 0, 0)
        ph.setSpacing(6)
        self.cb_profile = QComboBox()
        self.cb_profile.setStyleSheet(_combo_style())
        self.cb_profile.setFixedHeight(30)
        self.cb_profile.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.cb_profile.currentIndexChanged.connect(self._on_profile_changed)
        ph.addWidget(self.cb_profile, 1)
        self.btn_new_cfg = _mkbtn("新建", width=56)
        self.btn_new_cfg.clicked.connect(self._new_profile)
        ph.addWidget(self.btn_new_cfg)
        self.btn_del_cfg = _mkbtn("删除", width=56)
        self.btn_del_cfg.clicked.connect(self._del_profile)
        ph.addWidget(self.btn_del_cfg)
        b.addWidget(ruled(self._field("配置档案", prof_row)))

        # ---- 服务商预设（分组，分组头不可选）----
        self.cb_provider = QComboBox()
        self.cb_provider.setStyleSheet(_combo_style())
        self.cb_provider.setFixedHeight(30)
        for group, items in providers.provider_groups():
            self.cb_provider.addItem(f"── {group} ──", "")
            it = self.cb_provider.model().item(self.cb_provider.count() - 1)
            if it is not None:
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
            for p in items:
                self.cb_provider.addItem(p["name"], p["id"])
        self.cb_provider.currentIndexChanged.connect(self._on_provider)
        b.addWidget(ruled(self._field("服务商", self.cb_provider)))

        # ---- API Key：按服务商分别保存；默认只露头尾，聚焦才显示全文 ----
        self.ed_key = ApiKeyEdit()
        self.ed_key.setStyleSheet(_field_style())
        self.ed_key.setPlaceholderText(i18n.t("sk-...  （按服务商分别保存在本机）"))
        self.ed_key.setFixedHeight(30)
        self.ed_key.setToolTip(i18n.t("默认显示掩码；点进输入框即可查看并修改完整 Key"))
        self.ed_key.textChanged.connect(self._on_key_changed)
        b.addWidget(ruled(self._field("API Key", self.ed_key)))

        # ---- 根地址 ----
        self.ed_base = QLineEdit()
        self.ed_base.setStyleSheet(_field_style())
        self.ed_base.setPlaceholderText("https://...")
        self.ed_base.setFixedHeight(30)
        self.ed_base.textChanged.connect(self._on_endpoint_changed)
        b.addWidget(ruled(self._field("接口地址", self.ed_base)))

        # ---- 模型：可编辑下拉，拉取后直接选即可用，不必先保存 ----
        model_row = QWidget()
        mh = QHBoxLayout(model_row)
        mh.setContentsMargins(0, 0, 0, 0)
        mh.setSpacing(6)
        self.cb_model = QComboBox()
        self.cb_model.setStyleSheet(_combo_style())
        self.cb_model.setEditable(True)
        self.cb_model.setInsertPolicy(QComboBox.NoInsert)
        self.cb_model.setFixedHeight(30)
        self.cb_model.setMinimumWidth(110)
        self.cb_model.setMinimumContentsLength(10)
        self.cb_model.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_model.view().setMinimumWidth(260)
        self.cb_model.lineEdit().setStyleSheet(_field_style())
        self.cb_model.lineEdit().setPlaceholderText(
            i18n.t("点「获取模型」或直接输入模型名"))
        self.cb_model.currentTextChanged.connect(self._on_model_changed)
        mh.addWidget(self.cb_model, 1)
        self.btn_model_list = _mkbtn(i18n.t("列表"), width=42)
        self.btn_model_list.setToolTip(i18n.t("展开已缓存的模型列表"))
        self.btn_model_list.clicked.connect(self._show_models)
        mh.addWidget(self.btn_model_list)
        self.btn_models = _mkbtn(i18n.t("获取模型"), width=74)
        self.btn_models.clicked.connect(self.fetch_models)
        mh.addWidget(self.btn_models)
        b.addWidget(ruled(self._field("模型", model_row)))

        # URL 用自动换行展示，窄窗口下也不会被裁成半截
        self.lb_endpoint = QLabel("")
        self.lb_endpoint.setWordWrap(True)
        self.lb_endpoint.setMinimumWidth(0)
        self.lb_endpoint.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lb_endpoint.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        b.addWidget(self.lb_endpoint)
        b.addSpacing(8)

        # 屏幕开关：紧凑版，避免占掉一整行 50px
        sw_row = QWidget()
        sh = QHBoxLayout(sw_row)
        sh.setContentsMargins(0, 4, 0, 4)
        sh.setSpacing(10)
        sw_box = QVBoxLayout()
        sw_box.setContentsMargins(0, 0, 0, 0)
        sw_box.setSpacing(1)
        sw_title = QLabel("带上当前屏幕")
        sw_title.setStyleSheet(f"color:{theme.TEXT}; font-size:12px;")
        sw_desc = QLabel("把此刻画面发给模型判断按钮位置")
        sw_desc.setStyleSheet(f"color:{theme.TEXT3}; font-size:10px;")
        sw_box.addWidget(sw_title)
        sw_box.addWidget(sw_desc)
        sh.addLayout(sw_box, 1)
        self.sw_screen = Switch(self._with_screen)
        sh.addWidget(self.sw_screen)
        b.addWidget(sw_row)
        self.sw_screen.toggled.connect(self._on_screen_toggle)

        b.addSpacing(8)

        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        for text, attr, variant, slot in (
            ("测试延迟", "btn_test", "ghost", self.test_connection),
            ("高级设置", "btn_advanced", "ghost", self._open_advanced),
            ("保存配置", "btn_save_cfg", "primary", lambda: self._save_config(show=True)),
        ):
            btn = _mkbtn(i18n.t(text), variant)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.clicked.connect(slot)
            setattr(self, attr, btn)
            h.addWidget(btn, 1)
        b.addWidget(row)

        # 连接 / 保存的完整提示，不再按字符截断
        self.lb_conn = QLabel("")
        self.lb_conn.setWordWrap(True)
        self.lb_conn.setMinimumWidth(0)
        self.lb_conn.setMinimumHeight(18)
        self.lb_conn.setStyleSheet(f"color:{theme.TEXT3}; font-size:12px;")
        b.addWidget(self.lb_conn)
        return card

    # ------------------------------------------------------------------
    # 右栏：会话 / 预览 / 可编辑脚本 / 保存
    # ------------------------------------------------------------------
    def _build_result(self) -> QWidget:
        from ..widgets import Block, Card

        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)

        card = Card("生成结果", "确认后保存到脚本库",
                    margins=(20, 12, 20, 14), spacing=8)
        b = card.body()
        b.setSpacing(8)

        self.preview_block = Block("效果预览")
        pv = self.preview_block.body()
        self.lb_preview = QLabel("生成后可预览落点与顺序")
        self.lb_preview.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        self.lb_preview.setMinimumHeight(120)
        # 预览图不能参与最小宽度计算，否则载入大图后整页被顶宽
        self.lb_preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lb_preview.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:12px; background:{theme.INSET};"
            f"border:1px dashed {theme.LINE}; border-radius:10px;"
        )
        pv.addWidget(self.lb_preview)
        b.addWidget(self.preview_block)

        self.btn_apply = _mkbtn("应用编辑", height=28)
        self.btn_apply.clicked.connect(self._apply_edit)
        self.script_block = Block("脚本内容（可直接修改）", extra=self.btn_apply)
        sv = self.script_block.body()
        self.ed_script = QPlainTextEdit()
        self.ed_script.setMinimumHeight(132)
        self.ed_script.setMaximumHeight(320)
        self.ed_script.setStyleSheet(_code_style())
        self.ed_script.textChanged.connect(self._on_script_edited)
        sv.addWidget(self.ed_script, 1)
        b.addWidget(self.script_block, 1)

        # ---- 宏工具箱：校验 / 变速 / 插入动作，都是即时可用的小功能 ----
        self.tool_block = Block("宏工具箱 · 校验 / 变速 / 插入动作")
        tb = self.tool_block.body()
        self.lb_inspect = QLabel("等待生成脚本…")
        self.lb_inspect.setWordWrap(True)
        self.lb_inspect.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        tb.addWidget(self.lb_inspect)

        tool_row = QHBoxLayout()
        tool_row.setContentsMargins(0, 0, 0, 0)
        tool_row.setSpacing(6)
        self.btn_check = _mkbtn("校验", height=26)
        self.btn_check.clicked.connect(lambda: self._apply_edit())
        tool_row.addWidget(self.btn_check)
        for text, factor in (("0.5×", 0.5), ("1×", 1.0), ("2×", 2.0)):
            b_scale = _mkbtn(text, height=26)
            b_scale.clicked.connect(
                lambda _checked=False, f=factor: self._scale_script(f))
            tool_row.addWidget(b_scale)

        self.cb_action = QComboBox()
        self.cb_action.setStyleSheet(_combo_style())
        self.cb_action.setFixedHeight(26)
        self.cb_action.addItem(i18n.t("插入动作…"), "")
        for label, _builder in ACTION_SNIPPETS:
            self.cb_action.addItem(label, label)
        tool_row.addWidget(self.cb_action, 1)
        self.btn_insert = _mkbtn("插入", height=26)
        self.btn_insert.clicked.connect(self._insert_action_snippet)
        tool_row.addWidget(self.btn_insert)
        tb.addLayout(tool_row)
        b.addWidget(self.tool_block, 0)

        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.ed_name = QLineEdit()
        self.ed_name.setStyleSheet(_field_style())
        self.ed_name.setPlaceholderText(i18n.t("给这个宏起个名字"))
        self.ed_name.setFixedHeight(34)
        h.addWidget(self.ed_name, 2)
        self.btn_save = _mkbtn("保存到脚本库", "primary", 34)
        self.btn_save.clicked.connect(self.save)
        h.addWidget(self.btn_save, 1)
        b.addWidget(row)

        self.btn_update = _mkbtn("更新原脚本（另存默认不覆盖原脚本）", height=28)
        self.btn_update.clicked.connect(self.update_original)
        self.btn_update.setVisible(False)
        b.addWidget(self.btn_update)
        v.addWidget(card, 1)
        return box

    # ------------------------------------------------------------------
    # 配置档案交互
    # ------------------------------------------------------------------
    def _reload_profiles(self, keep: str = "") -> None:
        """整表重建，绝不在旧条目后面追加（重复项会让档案越切越多）。"""
        if not hasattr(self, "cb_profile"):
            return
        items = ai.profiles()
        if not items:
            return

        def fill():
            self.cb_profile.clear()
            for p in items:
                pid = str(p["id"])
                prov = providers.get_provider(str(p.get("provider") or ""))
                self.cb_profile.addItem(str(p["name"]), pid)
                i = self.cb_profile.count() - 1
                self.cb_profile.setItemData(
                    i,
                    f"{p['name']} · {prov['name']} · {p.get('model') or '未选模型'}",
                    Qt.ToolTipRole,
                )

        _block_signals([self.cb_profile], fill)
        wanted = str(keep or ai.active_profile_id())
        idx = self.cb_profile.findData(wanted)
        if idx < 0:
            idx = 0
        _block_signals([self.cb_profile],
                       lambda: self.cb_profile.setCurrentIndex(idx))
        self._profile_id = str(self.cb_profile.currentData() or items[0]["id"])

    def _load_cfg_ui(self) -> None:
        """把当前档案的已保存值填进界面；启动、切换、新建后都必须走这里。"""
        pid = str(self.cb_profile.currentData() or self._profile_id)
        if pid:
            self._profile_id = pid
            self._cfg = ai.get_profile(pid)
        p = dict(self._cfg)
        pid = str(p.get("provider") or ai.DEFAULT_PROVIDER)
        widgets = [self.cb_provider, self.ed_key, self.ed_base, self.cb_model,
                   self.sw_screen]

        def fill():
            idx = self.cb_provider.findData(pid)
            if idx >= 0:
                self.cb_provider.setCurrentIndex(idx)
            keys = p.get("keys") if isinstance(p.get("keys"), dict) else {}
            self.ed_key.setText(str(keys.get(pid, p.get("api_key", "")) or ""))
            self.ed_base.setText(str(p.get("base_url", "") or ""))
            self.ed_base.setPlaceholderText(
                providers.get_provider(pid)["base"] or "https://..."
            )
            cache = p.get("model_cache") if isinstance(p.get("model_cache"), dict) else {}
            models = [str(x) for x in cache.get(pid, []) if str(x).strip()] \
                if isinstance(cache.get(pid), list) else []
            self.cb_model.clear()
            self.cb_model.addItems(models)
            chosen = ""
            by_model = p.get("model_by_provider")
            if isinstance(by_model, dict):
                chosen = str(by_model.get(pid) or "")
            chosen = chosen or str(p.get("model") or "") or \
                str(providers.get_provider(pid)["model"] or "")
            self.cb_model.setCurrentText(chosen)
            self.cb_model.lineEdit().setPlaceholderText(
                "点「获取模型」或直接输入模型名"
            )
            self.cb_model.setToolTip(i18n.t(
                f"已缓存 {len(models)} 个模型，点右侧箭头选择" if models
                else "可以直接输入模型名，不必先保存配置"
            ))
            self.sw_screen.setChecked(bool(p.get("with_screen", True)))
            self.cb_provider.setToolTip(i18n.t(providers.get_provider(pid)["note"]))

        _block_signals(widgets, fill)
        self._profile_id = str(p.get("id") or self._profile_id)
        self._with_screen = bool(self.sw_screen.isChecked())
        self._on_endpoint_changed()
        self._sync_quick_models()
        self._sync_ui()

    def _on_profile_changed(self, _idx: int) -> None:
        if not hasattr(self, "ed_base") or not hasattr(self, "cb_profile"):
            return
        new_id = str(self.cb_profile.currentData() or "")
        if not new_id or new_id == self._profile_id:
            return
        # 切走前把当前未保存的改动存到原档案，避免丢内容，也绝不删旧档案
        if self._profile_id:
            ai.save_profile(self._collect_cfg(), activate=False)
        ai.set_active_profile(new_id)
        self._cfg = ai.get_profile(new_id)
        self._load_cfg_ui()
        self._set_cfg_msg(f"已切换到「{self._cfg['name']}」", "ok")

    def _new_profile(self) -> None:
        from datetime import datetime

        name, ok = _ask_text(
            self, "新建配置档案", "新配置名称：",
            default=f"配置 {datetime.now().strftime('%H:%M')}",
            placeholder="例如：工作用的 DeepSeek",
        )
        if not ok or not name:
            return
        # 先把当前编辑存回原档案，再建一个空白但独立的新档案
        if self._profile_id:
            ai.save_profile(self._collect_cfg(), activate=False)
        fresh = ai.get_profile(None)
        fresh.update({
            "id": "", "name": name.strip(), "provider": "custom_openai",
            "api_key": "", "keys": {}, "base_url": "", "model": "",
            "model_cache": {}, "model_by_provider": {},
        })
        saved = ai.save_profile(fresh, activate=True)
        self._cfg = ai.get_profile(saved["id"])
        self._reload_profiles(keep=saved["id"])
        self._load_cfg_ui()
        self._set_cfg_msg(f"已新建独立配置「{saved['name']}」", "ok")

    def _del_profile(self) -> None:
        if len(ai.profiles()) <= 1:
            _ask_confirm(self, "删除配置", "至少要保留一个配置档案。",
                         "知道了", show_cancel=False)
            return
        pid = str(self.cb_profile.currentData() or "")
        name = str(self.cb_profile.currentText() or "")
        if not _ask_confirm(self, "删除配置",
                            f"确定删除「{name}」吗？其它配置不受影响。",
                            "删除", danger=True):
            return
        ai.delete_profile(pid)
        self._cfg = ai.get_profile(ai.active_profile_id())
        self._reload_profiles(keep=self._cfg["id"])
        self._load_cfg_ui()
        self._set_cfg_msg(f"已删除「{name}」，其它配置已保留", "ok")

    def _collect_cfg(self) -> dict:
        """收集界面上的当前值；未点保存也能直接用于生成/拉取模型。

        注意 key 的存取必须用同一个 provider id：
        之前写的是「存到 old_pid、取 pid」，切换过服务商就取不到 key，
        表现为发送按钮一直是灰的、请求带着空 API Key。
        """
        cfg = dict(self._cfg)
        if not hasattr(self, "cb_provider"):
            return cfg
        pid = str(self.cb_provider.currentData() or ai.DEFAULT_PROVIDER)
        keys = dict(cfg.get("keys") if isinstance(cfg.get("keys"), dict) else {})
        typed_key = self.ed_key.text().strip()
        if typed_key:
            keys[pid] = typed_key
        # 输入框里没内容时，沿用该服务商已保存的 key
        current_key = keys.get(pid) or str(cfg.get("api_key") or "")
        chosen = self.cb_model.currentText().strip()
        by_model = dict(cfg.get("model_by_provider")
                        if isinstance(cfg.get("model_by_provider"), dict) else {})
        if chosen:
            by_model[pid] = chosen
        cfg.update({
            "provider": pid,
            "api_key": current_key,
            "keys": keys,
            "base_url": self.ed_base.text().strip(),
            "model": chosen or str(cfg.get("model") or ""),
            "model_by_provider": by_model,
            "with_screen": bool(self.sw_screen.isChecked()),
        })
        return cfg

    def _save_config(self, show: bool = False) -> None:
        self._cfg = ai.save_profile(self._collect_cfg(), activate=True)
        self._profile_id = str(self._cfg.get("id") or self._profile_id)
        self._reload_profiles(keep=self._profile_id)
        self._on_endpoint_changed()
        if show:
            self._set_cfg_msg(f"「{self._cfg['name']}」已保存到本机", "ok")
        self._sync_ui()

    def _set_cfg_msg(self, text: str, kind: str = "hint") -> None:
        self._cfg_msg = text
        self._cfg_kind = kind
        if not hasattr(self, "lb_conn"):
            return
        color = {"error": theme.DANGER, "ok": theme.ACCENT,
                 "warn": theme.WARN}.get(kind, theme.TEXT3)
        # 整句显示 + 自动换行，不再按 34 个字符截断
        self.lb_conn.setText(text)
        self.lb_conn.setStyleSheet(f"color:{color}; font-size:12px;")

    def _on_provider(self, _idx: int) -> None:
        if not hasattr(self, "ed_base"):
            return
        cfg = self._collect_cfg()      # 先把旧服务商的输入收进对应档案字段
        pid = str(self.cb_provider.currentData() or "")
        if not pid:
            return
        cfg["provider"] = pid
        keys = dict(cfg.get("keys") or {})
        self.ed_key.setText(str(keys.get(pid, "") or ""))
        self.ed_base.setText("")
        self.ed_base.setPlaceholderText(
            providers.get_provider(pid)["base"] or "https://..."
        )
        cache = cfg.get("model_cache") if isinstance(cfg.get("model_cache"), dict) else {}
        models = [str(x) for x in cache.get(pid, []) if str(x).strip()] \
            if isinstance(cache.get(pid), list) else []
        _block_signals([self.cb_model], lambda: (
            (self.cb_model.clear(), self.cb_model.addItems(models)) if models else None,
            self.cb_model.setCurrentText(str(
                (cfg.get("model_by_provider") or {}).get(pid)
                or providers.get_provider(pid)["model"] or ""
            )),
        ))
        self._cfg = cfg
        self.cb_provider.setToolTip(providers.get_provider(pid)["note"])
        self._cfg_msg = ""
        self._on_endpoint_changed()
        self._sync_ui()

    def _on_key_changed(self, _text: str) -> None:
        self._cfg = self._collect_cfg()
        self._cfg_msg = ""
        self._sync_ui()

    def _on_model_changed(self, _text: str) -> None:
        if not hasattr(self, "ed_base"):
            return
        self._cfg = self._collect_cfg()
        self._on_endpoint_changed()
        self._sync_ui()

    def _on_endpoint_changed(self, *_args) -> None:
        if not hasattr(self, "lb_endpoint"):
            return
        cfg = self._collect_cfg() if hasattr(self, "cb_provider") else self._cfg
        pid = str(cfg.get("provider") or ai.DEFAULT_PROVIDER)
        proto = providers.protocol_of(pid)
        raw = cfg.get("base_url") or providers.get_provider(pid)["base"]
        base = providers.normalize_base(raw, proto, bool(cfg.get("auto_version", True)))
        url = providers.endpoint_preview(base, proto, str(cfg.get("model") or ""))
        self.lb_endpoint.setText(i18n.t("请求地址：") + url)
        self.lb_endpoint.setToolTip(url)
        if hasattr(self, "btn_gen"):
            self._sync_ui()      # 地址一填好，「获取模型」立刻可用

    def _on_screen_toggle(self, _state=None) -> None:
        self._with_screen = bool(self.sw_screen.isChecked())
        self._cfg = self._collect_cfg()
        ai.set_cfg(with_screen=self._with_screen)

    def _set_status(self, text: str, kind: str) -> None:
        colors = {
            "ok": theme.ACCENT, "error": theme.DANGER,
            "warn": theme.WARN, "hint": theme.TEXT3,
        }
        text = i18n.t(str(text or ""))
        self.lb_status.setText(text)
        self.lb_status.setStyleSheet(
            f"color:{colors.get(kind, theme.TEXT2)}; font-size:11px;"
            "padding:0 16px;"
        )
        # 空状态就整行收掉，不留空白占位；有字时按内容给 1~2 行，
        # 英文比中文长一倍，写死 18px 会把第二行直接裁掉。
        if text:
            self.lb_status.setMaximumHeight(40)
            self.lb_status.setMinimumHeight(18)
            self.lb_status.show()
        else:
            self.lb_status.setMinimumHeight(0)
            self.lb_status.setMaximumHeight(0)
            self.lb_status.hide()

    def _start_probe(self, mode: str) -> None:
        if self._probe is not None and self._probe.isRunning():
            return
        cfg = self._collect_cfg()      # 未保存的新地址/模型也能直接探测
        self._cfg = cfg
        self._cfg_msg = ""
        t = _ProbeThread(mode, cfg)
        t.ok.connect(self._on_probe_ok)
        t.failed.connect(self._on_probe_failed)
        t.finished.connect(self._on_probe_finished)
        self._probe = t
        self._set_cfg_msg(
            "正在获取模型…" if mode == "models" else "正在测试连接延迟…", "hint")
        self._sync_ui()
        t.start()

    def _show_models(self) -> None:
        """列表为空时先去拉取，已有缓存则直接展开，避免点了没反应。"""
        if self.cb_model.count() == 0:
            self.fetch_models()
            return
        self.cb_model.showPopup()

    def fetch_models(self) -> None:
        self._start_probe("models")

    def test_connection(self) -> None:
        self._start_probe("test")

    def _on_probe_ok(self, result, msg: str) -> None:
        if self.sender() is not self._probe:
            return
        self._probe = None
        items = result if isinstance(result, list) else []
        cfg = self._collect_cfg()
        pid = str(cfg.get("provider") or ai.DEFAULT_PROVIDER)
        if items:
            keep = self.cb_model.currentText().strip()
            _block_signals([self.cb_model], lambda: (
                self.cb_model.clear(),
                self.cb_model.addItems([str(x) for x in items]),
                self.cb_model.setCurrentText(
                    keep if keep in [str(x) for x in items] else str(items[0])
                ),
            ))
            cache = dict(cfg.get("model_cache")
                         if isinstance(cfg.get("model_cache"), dict) else {})
            cache[pid] = [str(x) for x in items]
            cfg["model_cache"] = cache
            self._cfg = self._collect_cfg()
            self._cfg["model_cache"] = cfg["model_cache"]
            self.cb_model.setToolTip(
                f"已缓存 {len(items)} 个模型，点右侧箭头选择")
            # 用户手滑填了无效模型名（如 "1="）时明确提示，而不是等到
            # 发送才收到网关的 model_not_found 503。
            chosen = self.cb_model.currentText().strip()
            if chosen and not providers.model_is_valid(chosen, [str(x) for x in items]):
                msg += f"；当前「{chosen}」不在列表里，请重新选一个"
                self._set_cfg_msg(msg, "warn")
                kind = "warn"
            else:
                kind = "ok"
        else:
            kind = "warn" if ("鉴权失败" in msg or "服务返回" in msg) else "ok"
        self._sync_quick_models()
        self._set_cfg_msg(msg, kind)
        self._sync_ui()

    def _on_probe_failed(self, err: str) -> None:
        if self.sender() is not self._probe:
            return
        self._probe = None
        self._set_cfg_msg(err[:180], "error")
        self._sync_ui()

    def _on_probe_finished(self) -> None:
        probe = self.sender()
        if probe is not self._probe or not probe._cancel.is_set():
            return
        self._probe = None
        self._sync_ui()

    def _open_advanced(self) -> None:
        """超时 / 自定义请求头 / 代理 / 版本段，收在对话框里不占主布局。"""
        cfg = self._collect_cfg()
        dlg = QDialog(self)
        dlg.setWindowTitle(i18n.t("高级接口设置"))
        dlg.setStyleSheet(_dialog_style())
        dlg.resize(480, 380)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        tip = QLabel("用于特殊网关：Azure、自建代理、需要额外请求头的接口。")
        tip.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        lay.addWidget(tip)

        sp = QSpinBox()
        sp.setRange(3, 300)
        try:
            sp.setValue(int(cfg.get("timeout", 60)))
        except (TypeError, ValueError):
            sp.setValue(60)
        sp.setFixedHeight(30)
        row = QHBoxLayout()
        row.addWidget(QLabel("超时（秒）"))
        row.addStretch(1)
        row.addWidget(sp)
        lay.addLayout(row)

        cb_av = QCheckBox("接口地址自动补 /v1（已有版本段时不用管）")
        cb_av.setChecked(bool(cfg.get("auto_version", True)))
        lay.addWidget(cb_av)
        cb_np = QCheckBox("不使用系统代理（localhost 和部分国内接口建议勾选）")
        cb_np.setChecked(bool(cfg.get("no_proxy", False)))
        lay.addWidget(cb_np)

        lay.addWidget(QLabel("自定义请求头（JSON，会覆盖同名默认头）"))
        ed = QPlainTextEdit()
        ed.setStyleSheet(_code_style())
        ed.setPlainText(json.dumps(cfg.get("headers", {}), ensure_ascii=False, indent=2))
        lay.addWidget(ed, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setProperty("variant", "ghost")
        cancel.clicked.connect(dlg.reject)
        btns.addWidget(cancel)
        ok = QPushButton("保存")
        ok.setProperty("variant", "primary")
        ok.clicked.connect(dlg.accept)
        btns.addWidget(ok)
        lay.addLayout(btns)

        if dlg.exec() != QDialog.Accepted:
            return
        text = ed.toPlainText().strip()
        try:
            headers = json.loads(text) if text else {}
            if not isinstance(headers, dict):
                raise ValueError("必须是 JSON 对象")
        except Exception as exc:            # noqa: BLE001
            self._set_cfg_msg(f"请求头不是合法 JSON：{exc}", "error")
            return
        self._cfg.update({
            "timeout": sp.value(), "auto_version": cb_av.isChecked(),
            "no_proxy": cb_np.isChecked(), "headers": headers,
        })
        self._save_config()
        self._set_cfg_msg("高级设置已保存", "ok")
        self._on_endpoint_changed()

    # ------------------------------------------------------------------
    # Skill 管理
    # ------------------------------------------------------------------
    def _reload_skills(self, keep: str = "") -> None:
        """重建 skill 下拉。默认落在「宏生成」——它带完整事件格式规范。"""
        if not hasattr(self, "cb_skill"):
            return
        if not keep:
            keep = str(self.cb_skill.currentData()) if self.cb_skill.count() else ""
        items = ai.skills()
        # 之前选中的 skill 已经不存在（或从未选过）→ 回落到宏生成
        if keep and not any(s["id"] == keep for s in items):
            keep = ""

        def fill():
            self.cb_skill.clear()
            for s in items:
                # 下拉里不重复显示"内置 · "，名字长了会把下拉挤窄；
                # 来源信息放到 tooltip 里
                self.cb_skill.addItem(s["name"], s["id"])
            idx = self.cb_skill.findData(keep) if keep else -1
            if idx < 0:
                idx = self.cb_skill.findData(ai.BUILTIN_DEFAULT["id"])
            self.cb_skill.setCurrentIndex(max(0, idx))
            cur = self.cb_skill.currentData()
            meta = next((s for s in items if s["id"] == cur), None)
            if meta is not None:
                tip = meta.get("description") or ""
                if meta.get("builtin"):
                    tip = ("内置 · " + tip) if tip else "内置 Skill"
                else:
                    tip = ("自定义 · " + tip) if tip else "自定义 Skill"
                self.cb_skill.setToolTip(tip)

        _block_signals([self.cb_skill], fill)

    def _on_template(self, idx: int) -> None:
        text = self.cb_tpl.itemData(idx)
        if text:
            self.ed_idea.setPlainText(str(text))
            self._sync_ui()

    def _manage_skills(self) -> None:
        # 用户可能直接编辑过 skills/*.md，打开管理窗口时重新读盘
        ai.reload_builtin_skills()
        dlg = QDialog(self)
        dlg.setWindowTitle(i18n.t("管理 AI 宏生成 Skill"))
        dlg.setStyleSheet(_dialog_style())
        dlg.resize(560, 420)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(9)

        cb = QComboBox()
        cb.setStyleSheet(_combo_style())
        cb.setFixedHeight(30)
        _compact_combo(cb)
        for s in ai.skills():
            cb.addItem(("内置 · " if s.get("builtin") else "") + s["name"], s["id"])
        if self.cb_skill.count():
            i = cb.findData(self.cb_skill.currentData())
            if i >= 0:
                cb.setCurrentIndex(i)
        row = QHBoxLayout()
        row.addWidget(cb, 1)
        btn_new = QPushButton("新建")
        btn_new.setProperty("variant", "ghost")
        btn_new.clicked.connect(lambda: self._new_skill(cb))
        row.addWidget(btn_new)
        btn_del = QPushButton("删除")
        btn_del.setProperty("variant", "danger")
        btn_del.clicked.connect(lambda: self._del_skill(cb))
        row.addWidget(btn_del)
        lay.addLayout(row)

        ed_name = QLineEdit()
        ed_name.setStyleSheet(_field_style())
        ed_name.setPlaceholderText(i18n.t("Skill 名称"))
        ed_name.setFixedHeight(30)
        lay.addWidget(ed_name)
        ed_prompt = QPlainTextEdit()
        ed_prompt.setStyleSheet(_code_style())
        lay.addWidget(ed_prompt, 1)

        def load_current():
            s = ai.get_skill(str(cb.currentData() or ""))
            _block_signals([ed_name, ed_prompt], lambda: (
                ed_name.setText(s["name"]),
                ed_prompt.setPlainText(s["prompt"]),
            ))
            ed_name.setReadOnly(bool(s.get("builtin")))
            ed_prompt.setReadOnly(bool(s.get("builtin")))
            btn_del.setEnabled(not s.get("builtin"))

        cb.currentIndexChanged.connect(load_current)
        load_current()

        btns = QHBoxLayout()
        btns.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.setProperty("variant", "ghost")
        btn_close.clicked.connect(dlg.reject)
        btns.addWidget(btn_close)
        btn_ok = QPushButton("保存 Skill")
        btn_ok.setProperty("variant", "primary")

        def do_save():
            if ed_name.isReadOnly():
                return
            name = ed_name.text().strip()
            prompt = ed_prompt.toPlainText().strip()
            if not name or not prompt:
                return
            sid = ai.save_skill(name, prompt, str(cb.currentData() or ""))["id"]
            self._reload_skills(sid)
            cb.clear()
            for s in ai.skills():
                cb.addItem(("内置 · " if s.get("builtin") else "") + s["name"], s["id"])
            i = cb.findData(sid)
            if i >= 0:
                cb.setCurrentIndex(i)
            load_current()

        btn_ok.clicked.connect(do_save)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)
        dlg.exec()

    def _new_skill(self, cb: QComboBox) -> None:
        name, ok = _ask_text(self, "新建 Skill", "Skill 名称：",
                             placeholder="例如：只生成点击序列")
        if ok and name:
            s = ai.save_skill(name, ai.SYSTEM_PROMPT)
            self._reload_skills(s["id"])
            cb.clear()
            for item in ai.skills():
                cb.addItem(("内置 · " if item.get("builtin") else "") + item["name"],
                           item["id"])
            i = cb.findData(s["id"])
            if i >= 0:
                cb.setCurrentIndex(i)

    def _del_skill(self, cb: QComboBox) -> None:
        sid = str(cb.currentData() or "")
        if not sid or ai.get_skill(sid).get("builtin"):
            return
        if not _ask_confirm(self, "删除 Skill", "确定删除这个 Skill 吗？",
                            "删除", danger=True):
            return
        ai.delete_skill(sid)
        self._reload_skills(ai.BUILTIN_DEFAULT["id"])
        cb.clear()
        for item in ai.skills():
            cb.addItem(("内置 · " if item.get("builtin") else "") + item["name"],
                       item["id"])
        cb.setCurrentIndex(0)

    # ------------------------------------------------------------------
    # 窗口选择 / 快捷模型 / 聊天视图
    # ------------------------------------------------------------------
    def _pick_windows(self) -> None:
        """让用户显式勾选目标窗口（可多选、有顺序）。AI 不能自己查看窗口。"""
        from ._common import WindowMultiPicker

        dlg = WindowMultiPicker(self, selected=self._windows)
        if dlg.exec() != QDialog.Accepted:
            return
        self._windows = list(dlg.selected)
        names = " → ".join(
            f"{w.get('app') or '窗口'}" for w in self._windows
        ) or "全局操作"
        self.lb_windows.setText(
            f"已选 {len(self._windows)} 个窗口（按顺序）：{names}"
            if self._windows else
            "未选窗口 · 全局操作（AI 无法自动查看窗口，跨应用请显式选择）"
        )
        self._cfg = self._collect_cfg()
        self._status_message(
            f"已选 {len(self._windows)} 个窗口，生成时会按这个顺序组织动作", "ok")

    def _on_quick_model(self, text: str) -> None:
        """聊天框底部的模型选择 → 同步到配置模型下拉，不触发其它副作用。"""
        if not hasattr(self, "cb_model") or not text:
            return
        target = str(text).strip()
        # 占位项文案随语言变，判断必须拿当前语言下的同一串，
        # 不能写死中文，否则英文界面里点「No model selected…」会被当成模型名。
        no_model = i18n.t("未选模型 · 点「接口配置 → 获取模型」")
        if target.startswith("──") or target == no_model or target.startswith("未选模型"):
            return
        if target.startswith("⚙") or target == "__custom__":
            # 打开独立配置窗口，不再把配置字段塞回主页
            self._open_config()
            self.cb_model.setFocus()
            self._set_cfg_msg(i18n.t(
                "已打开独立配置窗口：在「模型」里输入自定义名，或点「获取模型」"), "hint")
            self._sync_quick_models()
            return
        if self.cb_model.currentText().strip() == target:
            return
        widgets = [self.cb_model, self.cb_quick_model]
        _block_signals(widgets, lambda: (
            self.cb_model.setCurrentText(target),
        ))
        self._cfg = self._collect_cfg()
        self._on_endpoint_changed()

    def _sync_quick_models(self) -> None:
        """把已缓存/当前模型同步到聊天框的模型下拉。"""
        if not hasattr(self, "cb_quick_model"):
            return
        cfg = self._collect_cfg()
        pid = str(cfg.get("provider") or ai.DEFAULT_PROVIDER)
        cache = cfg.get("model_cache") if isinstance(cfg.get("model_cache"), dict) else {}
        models = [str(x) for x in cache.get(pid, []) if str(x).strip()] \
            if isinstance(cache.get(pid), list) else []
        current = str(cfg.get("model") or self.cb_model.currentText() or "").strip()
        for m in (current,):
            if m and m not in models:
                models.insert(0, m)
        def fill():
            self.cb_quick_model.clear()
            if not models:
                self.cb_quick_model.addItem(
                    i18n.t("未选模型 · 点「接口配置 → 获取模型」"), "")
                self.cb_quick_model.addItem(i18n.t("⚙ 配置自定义模型"), "__custom__")
                return
            # 按前缀粗略分组（DeepSeek / GLM / Kimi / GPT / 其它），像 agent 客户端
            groups: dict[str, list[str]] = {}
            for m in models:
                low = m.lower()
                if "deepseek" in low:
                    key = "DeepSeek"
                elif "glm" in low or "zhipu" in low or "z.ai" in low:
                    key = "GLM / 智谱"
                elif "kimi" in low or "moonshot" in low:
                    key = "Kimi"
                elif "gpt" in low or "o1" in low or "o3" in low:
                    key = "OpenAI"
                elif "claude" in low:
                    key = "Claude"
                elif "gemini" in low:
                    key = "Gemini"
                else:
                    key = "其它模型"
                groups.setdefault(key, []).append(m)
            for key in ("DeepSeek", "OpenAI", "Claude", "Gemini",
                        "GLM / 智谱", "Kimi", "其它模型"):
                if key not in groups:
                    continue
                # 分组头设为不可选，视觉上像参考图的分组
                self.cb_quick_model.addItem(f"── {i18n.t(key)} ──", "")
                item = self.cb_quick_model.model().item(self.cb_quick_model.count() - 1)
                if item is not None:
                    from PySide6.QtCore import Qt as _Qt
                    item.setFlags(item.flags() & ~_Qt.ItemIsEnabled)
                self.cb_quick_model.addItems(groups[key])
            self.cb_quick_model.addItem(i18n.t("⚙ 配置自定义模型"), "__custom__")
            if current:
                idx = self.cb_quick_model.findText(current)
                if idx >= 0:
                    self.cb_quick_model.setCurrentIndex(idx)

        _block_signals([self.cb_quick_model], fill)
        self.cb_quick_model.setToolTip(i18n.t(
            f"当前接口 {providers.get_provider(pid)['name']} · "
            f"共 {len(models)} 个模型，可在「接口配置 → 获取模型」刷新"
        ))

    def _refresh_chat_view(self) -> None:
        """按会话日志回放对话；日志是唯一真源，切页/重启都能还原。

        长会话（几十条消息）一次性构造气泡要两秒多，切到 AI 页明显卡住。
        这里先渲染最近 12 条，剩下的每 6ms 补一批插到顶部；用户看到的是
        「历史慢慢补上来」，而不是整页空白两秒。
        """
        stream = getattr(self, "chat_stream", None)
        if stream is None:
            return
        sess = self._session or {}
        stream.clear()
        self._history_gen = getattr(self, "_history_gen", 0) + 1
        self._history_token = object()      # 换会话就作废旧的分批任务
        self._history_queue: list[dict] = []

        context = self._request_context(sess.get("env"))
        model_label = self._session_model_label()
        items: list[dict] = []
        pending: list[str] = []
        for entry in ai.session_log(sess):
            kind = str(entry.get("kind") or "")
            content = str(entry.get("content") or "").strip()
            if not content:
                continue
            if kind in ("step/start", "step", "request/attempt"):
                pending.append(content)
                continue
            if kind == "draft/script":
                continue
            meta = entry.get("meta") if isinstance(entry.get("meta"), dict) else {}
            if kind == "user/message":
                items.append({"role": "user", "text": content})
                pending = []
            elif kind == "assistant/message":
                items.append({
                    "role": "assistant", "text": content,
                    "meta": str(meta.get("model") or model_label),
                    "elapsed": str(meta.get("elapsed") or ""),
                    "context": context,
                    "steps": pending[-8:],
                    "usage": (meta.get("usage")
                              if isinstance(meta.get("usage"), dict) else None),
                    "reasoning": str(meta.get("reasoning") or ""),
                })
                pending = []
            elif kind in ("turn/cancelled", "assistant/error"):
                items.append({"role": "assistant", "text": f"**{content}**",
                              "meta": "提示", "steps": pending[-8:]})
                pending = []

        # 先渲染最近 8 条，再把更早的插到顶部；两步都用 bulk 模式
        # （不逐条锁高度、不逐条滚底），56 条消息从 2 秒降到 1 秒左右。
        # 之前试过用 QTimer 分批补历史，定时器在这条路径上不触发，
        # 结果只显示 8 条、下面一大片空白，改成一次性补齐更稳。
        recent, older = items[-8:], items[:-8]
        stream.begin_bulk()
        for item in recent:
            self._add_history_item(stream, item)
        stream.end_bulk()
        if older:
            stream.begin_bulk()
            for i, item in enumerate(older):
                self._add_history_item(stream, item, i)
            stream.end_bulk()

        title = str(sess.get("name") or "").strip() or i18n.t("新会话")
        self._set_chat_title(title)
        self._rebuild_usage_from_log(sess)

    @staticmethod
    def _add_history_item(stream, item: dict, index: int | None = None) -> None:
        stream.add_message(
            str(item.get("role") or "assistant"),
            str(item.get("text") or ""),
            str(item.get("meta") or ""),
            elapsed=str(item.get("elapsed") or ""),
            context=item.get("context"),
            steps=item.get("steps"),
            usage=item.get("usage"),
            reasoning=str(item.get("reasoning") or ""),
            index=index,
        )

    # ------------------------------------------------------------------
    # 会话与脚本库载入
    # ------------------------------------------------------------------
    def _reload_sources(self, keep: str = "") -> None:
        if not hasattr(self, "cb_source"):
            return
        wanted = str(keep or ("s:" + self._session["id"] if self._session else "new"))
        sessions = ai.sessions()
        scripts = macros.list_macros()
        # 这几个标签是运行时拼的（会话名/脚本名是用户数据，前缀是界面文案），
        # 控件树遍历发生在异步填充之前，翻不到 —— 这里直接取译文。
        def short(name: str) -> str:
            n = str(name or "").strip()
            for pre in ("AI · ", "AI·", "AI - "):
                if n.startswith(pre):
                    n = n[len(pre):].strip()
            return n or i18n.t("未命名")

        items = [(i18n.t("新建独立会话"), "new")]
        items += [(i18n.t("对话") + " · " + short(str(s.get("name") or "")),
                   "s:" + str(s["id"])) for s in sessions]
        items += [(i18n.t("脚本") + " · " + short(m.name), "m:" + m.mid) for m in scripts]

        _block_signals([self.cb_source], lambda: (
            self.cb_source.clear(),
            [self.cb_source.addItem(label, data) for label, data in items],
        ))
        idx = self.cb_source.findData(wanted)
        if idx >= 0:
            self.cb_source.setCurrentIndex(idx)

        # 左侧列表与隐藏下拉共用同一份数据，点击列表项就走原有载入逻辑
        lst = getattr(self, "lst_sessions", None)
        if lst is None:
            return
        self._session_loading = True
        try:
            def fill_list():
                lst.clear()
                current_row = -1
                for label, data in items:
                    if data == "new":
                        continue           # 新建按钮已经在列表上方，不再重复一项
                    it = QListWidgetItem(label)
                    it.setData(Qt.UserRole, data)
                    it.setToolTip(label)
                    lst.addItem(it)
                    if data == wanted:
                        current_row = lst.count() - 1
                if current_row >= 0:
                    lst.setCurrentRow(current_row)
            fill_list()
        finally:
            self._session_loading = False
        if hasattr(self, "lb_session_count"):
            self.lb_session_count.setText(f"{len(sessions) + len(scripts)} {i18n.t('条')}")

    def _restore_session(self) -> None:
        """重建页面/切回来时载入最近会话的对话与产物。"""
        if self._session is not None:
            self._refresh_chat_view()
            return
        sess = ai.sessions()
        if not sess:
            self._refresh_chat_view()
            return
        latest = sess[0]
        # 只在「编辑来源」仍是新建时自动恢复，用户手动切到别的就不覆盖
        data = str(self.cb_source.currentData() or "new") \
            if hasattr(self, "cb_source") else "new"
        if data != "new":
            self._refresh_chat_view()
            return
        sid = "s:" + str(latest.get("id") or "")
        self._load_source_by_data(sid, quiet=True)

    def _load_source_by_data(self, data: str, quiet: bool = False) -> None:
        """按下拉 data 载入会话/脚本；_load_source 与自动恢复共用。"""
        idx = self.cb_source.findData(data)
        if idx < 0:
            return
        _block_signals([self.cb_source], lambda: self.cb_source.setCurrentIndex(idx))
        self._load_source()
        if quiet:
            restored = self._session if isinstance(self._session, dict) else {}
            self._set_status(
                f"已恢复上次会话：{str(restored.get('name') or '未命名')}", "hint")

    def _delete_source(self) -> None:
        """删除 AI 会话；脚本库里的脚本不动。"""
        data = str(self.cb_source.currentData() or "new")
        if not data.startswith("s:"):
            self._set_status("脚本库里的脚本请在「脚本库」页删除；这里只管理 AI 会话", "warn")
            return
        sid = data[2:]
        sess = ai.get_session(sid)
        name = str((sess or {}).get("name") or "这个会话")
        if not _ask_confirm(
                self, "删除会话", f"确定删除 AI 会话「{name}」吗？\n脚本库脚本不会被删除。",
                "删除", danger=True):
            return
        ai.delete_session(sid)
        if self._session and str(self._session.get("id")) == sid:
            self._session = None
            self._events = []
            self._script_dirty = False
            _block_signals([self.ed_script], lambda: self.ed_script.clear())
            self._sync_inspect()
            self.ed_name.clear()
            self._preview_src = None
            self.lb_preview.setPixmap(QPixmap())
            self.lb_preview.setText(i18n.t("生成后可预览落点与顺序"))
            self.btn_update.setVisible(False)
        self._reload_sources(keep="new")
        self._refresh_chat_view()
        self._set_status(f"已删除会话「{name}」", "ok")
        self._sync_ui()

    def _new_session(self) -> None:
        self._thread_cancel()
        self._session = None
        self._source_mid = ""
        self._events = []
        self._reset_usage()
        self._script_dirty = False
        self.ed_script.clear()
        self._sync_inspect()
        self.ed_idea.clear()
        self.ed_name.clear()
        self._preview_src = None
        self.lb_preview.setPixmap(QPixmap())
        self.lb_preview.setText(i18n.t("生成后可预览落点与顺序"))
        self.btn_update.setVisible(False)
        self._reload_sources(keep="new")
        self._refresh_chat_view()
        self._set_status("已创建独立会话，原有会话和脚本都保留", "ok")
        self._sync_ui()

    def _find_session_for_macro(self, mid: str) -> dict | None:
        for s in ai.sessions():
            if str(s.get("source_mid") or "") == mid:
                return s
            meta = s.get("env") or {}
            if str(meta.get("source_mid") or "") == mid:
                return s
        return None

    def _load_source(self) -> None:
        data = str(self.cb_source.currentData() or "new")
        if data == "new":
            self._new_session()
            return
        if data.startswith("s:"):
            sess = ai.get_session(data[2:])
            if sess is None:
                self._set_status("这个会话已经不存在了", "warn")
                return
            self._session = dict(sess)
            self._source_mid = str(sess.get("source_mid") or "")
        else:
            mid = data[2:]
            macro = macros.get_macro(mid)
            if macro is None:
                self._set_status("这个脚本已经不存在了", "warn")
                return
            self._source_mid = mid
            sess = None
            linked = str((macro.meta or {}).get("ai_session") or "")
            if linked:
                sess = ai.get_session(linked)
            if sess is None:
                sess = self._find_session_for_macro(mid)
            if sess is None:
                raw = json.dumps(macro.events, ensure_ascii=False, indent=2)
                sess = ai.save_session({
                    "name": macro.name + " · 编辑",
                    "idea": f"继续编辑脚本：{macro.name}",
                    "script_text": raw,
                    "events": macro.events,
                    "messages": [
                        {"role": "user", "content": f"继续编辑脚本：{macro.name}"},
                        {"role": "assistant", "content": raw},
                    ],
                    "source_mid": mid,
                    "env": self._info,
                })
            self._session = dict(sess)

        sess = self._session or {}
        self.ed_idea.setPlainText(str(sess.get("idea") or "继续完善这个脚本"))
        text = str(sess.get("script_text") or "")
        if not text:
            text = json.dumps(sess.get("events") or [], ensure_ascii=False, indent=2)
        _block_signals([self.ed_script], lambda: self.ed_script.setPlainText(text))
        self._events = list(sess.get("events") or [])
        self.ed_name.setText(str(sess.get("name") or ""))
        if isinstance(sess.get("env"), dict) and sess["env"]:
            self._info = ai.memory_env(sess["env"])
        self._script_dirty = False
        self._render_preview(self._events)
        self._sync_inspect()
        self.btn_update.setVisible(bool(self._source_mid))
        self._reload_sources(keep=data)
        env = sess.get("env") if isinstance(sess, dict) else {}
        wins = env.get("windows") if isinstance(env, dict) else None
        if isinstance(wins, list) and wins:
            self._windows = [dict(w) for w in wins if isinstance(w, dict)]
            self.lb_windows.setText(
                f"已恢复 {len(self._windows)} 个窗口（来自该会话）")
        self._refresh_chat_view()
        self._set_status(
            "已载入脚本库内容，可直接改脚本或在上方继续追问；原脚本不会被覆盖",
            "ok",
        )
        self._sync_ui()

    def _on_script_edited(self) -> None:
        if self._script_dirty:
            return
        self._script_dirty = True
        self._sync_inspect()
        self._set_status("脚本已修改，点「应用编辑」校验并刷新预览", "warn")
        self._sync_ui()

    def _apply_edit(self, silent: bool = False) -> bool:
        text = self.ed_script.toPlainText().strip()
        if not text:
            if not silent:
                self._set_status("脚本内容是空的", "warn")
            return False
        try:
            # 手动编辑不套 AI 的输出类型限制，也不重采样：用户写多少就是多少
            events = ai.validate_events(text, self._info, smooth=False)
        except Exception as exc:            # noqa: BLE001
            if not silent:
                self._set_status(f"脚本校验失败：{exc}", "error")
            return False
        normalized = json.dumps(events, ensure_ascii=False, indent=2)
        _block_signals([self.ed_script], lambda: self.ed_script.setPlainText(normalized))
        self._events = events
        self._script_dirty = False
        self._render_preview(events)
        self._sync_inspect()
        if self._session:
            self._session = ai.append_session_message(
                str(self._session["id"]), "assistant", normalized
            ) or self._session
            self._session = ai.save_session({
                **self._session, "script_text": normalized,
                "events": events, "source_mid": self._source_mid,
            })
            self._reload_sources(keep="s:" + str(self._session["id"]))
        if not silent:
            self._set_status(
                f"已应用 {len(events)} 条动作 · 约 {ai.duration_of(events)} 毫秒", "ok"
            )
        self._sync_ui()
        return True

    # -- 宏工具箱 ---------------------------------------------------------
    def _sync_inspect(self) -> None:
        """把事件数、总时长和明显风险写进脚本编辑器下方。"""
        if not hasattr(self, "lb_inspect"):
            return
        text = self.ed_script.toPlainText().strip()
        if not text:
            self.lb_inspect.setText(i18n.t("等待生成脚本…"))
            self.lb_inspect.setStyleSheet(
                f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
            return
        try:
            # 这里是用户手写脚本的自检，不应用类型限制、不重采样
            events = ai.validate_events(text, self._info, smooth=False)
        except Exception as exc:                 # noqa: BLE001
            self.lb_inspect.setText(i18n.t(f"脚本未通过校验：{exc}"))
            self.lb_inspect.setStyleSheet(
                f"color:{theme.DANGER}; font-size:11px; background:transparent;")
            return
        report = ai.inspect_events(events, self._info)
        kinds = report["counts"]
        summary = (
            f"{report['count']} 条动作 · {report['duration']}ms · "
            f"点击 {kinds.get('c', 0)} / 按键 {kinds.get('k', 0)} / "
            f"移动 {kinds.get('m', 0)} / 滚轮 {kinds.get('s', 0)} / "
            f"切窗 {kinds.get('w', 0)}"
        )
        warnings = report["warnings"]
        if warnings:
            summary += "\n注意：" + "；".join(warnings)
        self.lb_inspect.setText(i18n.t(summary))
        self.lb_inspect.setStyleSheet(
            f"color:{theme.WARN if warnings else theme.ACCENT};"
            "font-size:11px; background:transparent;"
        )

    def _scale_script(self, factor: float) -> None:
        """半速 / 原速 / 倍速：整体改 t，结构不变。"""
        text = self.ed_script.toPlainText().strip()
        if not text:
            self._set_status("还没有可变速的脚本", "warn")
            return
        try:
            events = ai.scale_events(
                ai.validate_events(text, self._info, smooth=False), factor)
        except Exception as exc:                 # noqa: BLE001
            self._set_status(f"变速失败：{exc}", "error")
            return
        normalized = json.dumps(events, ensure_ascii=False, indent=2)
        _block_signals([self.ed_script], lambda: self.ed_script.setPlainText(normalized))
        self._events = events
        self._script_dirty = False
        self._render_preview(events)
        self._sync_inspect()
        label = {0.5: "半速", 1.0: "原速", 2.0: "倍速"}.get(factor, f"{factor}×")
        self._set_status(f"已按 {label} 调整动作节奏 · {len(events)} 条", "ok")
        self._sync_ui()

    def _insert_action_snippet(self) -> None:
        """把常用动作零件追加到当前脚本，时间自动接在末尾。"""
        label = str(self.cb_action.currentData() or "").strip()
        if not label:
            self._set_status("先选一个要插入的动作", "warn")
            return
        builder = next((fn for name, fn in ACTION_SNIPPETS if name == label), None)
        if builder is None:
            return
        raw = self.ed_script.toPlainText().strip()
        events: list[dict] = []
        if raw:
            try:
                events = ai.validate_events(raw, self._info, smooth=False)
            except Exception as exc:             # noqa: BLE001
                self._set_status(f"当前脚本还没校验通过：{exc}", "error")
                return
        snippet = list(builder())
        offset = max((int(ev.get("t", 0)) for ev in events), default=-80) + 80
        for ev in snippet:
            ev["t"] = int(ev.get("t", 0)) + offset
        events.extend(snippet)
        normalized = json.dumps(events, ensure_ascii=False, indent=2)
        _block_signals([self.ed_script], lambda: self.ed_script.setPlainText(normalized))
        self._events = events
        self._script_dirty = False
        self._render_preview(events)
        self._sync_inspect()
        self._set_status(f"已插入「{label}」· 当前 {len(events)} 条动作", "ok")
        self._sync_ui()

    # -- 聊天气泡操作 -----------------------------------------------------
    def _on_copy_bubble(self, text: str) -> None:
        QApplication.clipboard().setText(str(text or ""))
        self._set_status("已复制这条回复", "ok")

    def _last_user_idea(self, assistant_text: str = "") -> str:
        """重试时找回这条回复对应的原始想法，而不是把 JSON 当需求再发一次。"""
        found = False
        last = ""
        for entry in ai.session_log(self._session):
            kind = str(entry.get("kind") or "")
            content = str(entry.get("content") or "").strip()
            if kind == "assistant/message" and assistant_text and content == assistant_text.strip():
                found = True
                break
            if kind == "user/message":
                last = content
        if last and (found or not assistant_text):
            return last
        return str(getattr(self, "_last_idea", "") or
                   (self._session or {}).get("idea") or "").strip()

    def _on_retry_bubble(self, text: str) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._set_status("正在生成中，先停止再重试", "warn")
            return
        idea = self._last_user_idea(str(text or ""))
        if not idea:
            idea = str(text or "").strip()
        self.ed_idea.setPlainText(idea)
        self.generate()

    def _load_bubble_for_edit(self, text: str) -> None:
        """把任意一条回复（含历史会话）放进脚本编辑器，改完再保存。"""
        try:
            events = ai.validate_events(str(text or ""), self._info)
        except Exception as exc:                 # noqa: BLE001
            self._set_status(f"这条回复里没有可编辑的事件数组：{exc}", "error")
            return
        normalized = json.dumps(events, ensure_ascii=False, indent=2)
        _block_signals([self.ed_script], lambda: self.ed_script.setPlainText(normalized))
        self._events = events
        self._script_dirty = False
        if not self.ed_name.text().strip():
            self.ed_name.setText(self._suggest_name())
        self._render_preview(events)
        self._sync_inspect()
        self._open_result()
        self._set_status(f"已载入 {len(events)} 条动作，可直接编辑", "ok")

    def _check_output_conflicts(self, events: list[dict]) -> bool:
        """保存前拦下「宏输出键 = 全局热键」。False 表示用户点取消。"""
        conflicts = hotkeys.output_conflicts(events)
        dangerous = hotkeys.dangerous_output(events)
        if not conflicts and not dangerous:
            return True
        dlg = OutputConflictDialog(self.window() or self, conflicts, dangerous)
        if dlg.exec() != QDialog.Accepted:
            self._set_status("已取消保存：键位保持原样，改完脚本再存", "warn")
            return False
        restored = [label for label, _key in conflicts
                    if hotkeys.restore_previous(label)]
        if restored:
            self._set_status("已恢复上一个键位：" + "、".join(restored), "ok")
        else:
            self._set_status(
                "没有更早的键位快照，请到宏页手动改热键；危险键请从脚本里移除",
                "warn")
        return True

    def _save_bubble_as_script(self, text: str) -> None:
        """聊天气泡上的「存为脚本」：直接从回复里抽 JSON 存档。"""
        try:
            events = ai.validate_events(str(text or ""), self._info)
        except Exception as exc:                 # noqa: BLE001
            self._set_status(f"这条回复无法存为脚本：{exc}", "error")
            return
        default = self._suggest_name()
        name, ok = _ask_text(
            self.window() or self, "存为脚本", "给这条宏起个名字", default,
            "留空则用默认名称")
        if not ok:
            return
        name = name or default
        if not self._check_output_conflicts(events):
            return
        app = str(self._info.get("foreground") or "")
        macro = macros.save_macro(
            name=name, app=app, events=events,
            duration=ai.duration_of(events), target={"kind": "global"},
        )
        meta: dict = {"source": "ai-chat"}
        if self._session:
            meta["ai_session"] = str(self._session["id"])
            self._session = ai.append_session_log(
                str(self._session["id"]), "script/saved", name,
                meta={"mid": macro.mid}) or self._session
        macros.attach_meta(macro.mid, meta)
        normalized = json.dumps(events, ensure_ascii=False, indent=2)
        _block_signals([self.ed_script], lambda: self.ed_script.setPlainText(normalized))
        self._events = events
        self._script_dirty = False
        self._source_mid = macro.mid
        self.ed_name.setText(name)
        self.btn_update.setVisible(True)
        self._render_preview(events)
        self._sync_inspect()
        self._set_status(f"已存为脚本「{name}」· {len(events)} 条动作", "ok")
        self.status_message.emit("AI 宏已保存", True)
        self.saved_macro.emit(macro.mid)
        self._sync_ui()

    def _fit_preview(self) -> None:
        if self._preview_src is None or self._preview_src.isNull():
            return
        width = max(220, self.lb_preview.width() - 4)
        self.lb_preview.setPixmap(
            self._preview_src.scaled(width, 240, Qt.KeepAspectRatio,
                                     Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_preview_src"):
            self._fit_preview()
        if hasattr(self, "_split"):
            self._fit_output_button()
            self._apply_ai_compact()

    def _render_preview(self, events: list[dict]) -> None:
        self._preview_src = None
        self.lb_preview.setPixmap(QPixmap())
        if events:
            self.lb_preview.setText(i18n.t("下面是根据动作绘制的落点轨迹"))
        else:
            self.lb_preview.setText(i18n.t("生成后可预览落点与顺序"))
        if not events:
            return
        path = ai.render_preview(
            events, Path(ai.config.path()).with_name("ai_preview.png")
        )
        self._preview_path = path
        if path is not None and path.exists():
            pm = QPixmap(str(path))
            if not pm.isNull():
                self._preview_src = pm
                self._fit_preview()
                self.lb_preview.setText("")

    # ------------------------------------------------------------------
    # 生成 / 保存
    # ------------------------------------------------------------------
    def _thread_cancel(self) -> None:
        t = self._thread
        if t is not None:
            if t.isRunning():
                t.cancel()
            if _ACTIVE_GENERATION.get("thread") is t:
                _ACTIVE_GENERATION["thread"] = None
            self._thread = None
        probe = self._probe
        if probe is not None:
            if probe.isRunning():
                probe.cancel()
            self._probe = None

    def generate(self) -> None:
        idea = self.ed_idea.toPlainText().strip()
        if self._thread is not None and self._thread.isRunning():
            return
        if not idea:
            self._set_status("先写下你想让电脑做什么", "warn")
            return
        # 上一张确认卡还没点：别重复发，也别叠第二张卡
        if getattr(self, "_pending_generation", None) is not None:
            self._set_status("先在对话里确认或取消上面的目标卡片", "warn")
            return
        # 脚本有未校验的改动不能静默挡住发送：把草稿留进会话，
        # 本次生成照常进行，用户回来还能接着改。
        draft_note = ""
        if self._script_dirty and not self._apply_edit(silent=True):
            draft_note = "上一段脚本草稿校验未通过，已保留在会话中\n\n"
            draft = self.ed_script.toPlainText()
            self._set_status(
                "脚本草稿校验未通过，已保留草稿并继续生成新回复", "warn")
        else:
            draft = ""
        cfg = self._collect_cfg()
        if not ai.is_ready(cfg):
            self._set_status("请先选择服务商并填写 API Key（本地服务可留空）", "warn")
            return
        if not ai.model(cfg):
            self._set_status("请先获取或填写模型名", "warn")
            return

        auto = ai.env_info()
        ai.sync_env_memory(auto)
        # 用户可能在回答 AI 的追问时顺手写了比例（"4:3，1280x960"），
        # 这类值解析出来直接记住，下一轮生成就不会因为缺比例又卡住。
        mentioned = ai.parse_aspect(idea)
        if mentioned:
            ai.remember_env(**mentioned)
        info = ai.memory_env(auto)
        pending = {
            "idea": idea, "draft": draft, "draft_note": draft_note,
            "cfg": cfg, "info": info,
            # 生成期间用户可能改动勾选，先冻结，提示词与校验用同一份
            "allowed_kinds": self.allowed_output_kinds(),
        }

        # offscreen 是自动化测试环境，没人能点卡片；直接走原流程
        stream = getattr(self, "chat_stream", None)
        if QGuiApplication.platformName() == "offscreen" or stream is None:
            self._continue_generation(pending, {"windows": [], "info": info})
            return

        # 确认卡片直接长在对话流里，不弹模态框、不打断心流
        self._pending_generation = pending
        card = stream.add_confirm_card(
            info, [dict(w) for w in appinfo.visible_windows()],
            appinfo.window_geometry)
        card.confirmed.connect(self._on_target_confirmed)
        card.cancelled.connect(self._on_target_cancelled)
        self._set_status("在对话里确认目标窗口，确认后开始生成", "hint")

    def _on_target_confirmed(self, result: dict) -> None:
        pending = getattr(self, "_pending_generation", None)
        self._pending_generation = None
        if pending is None:
            return
        result = dict(result or {})
        # 确认卡片里补写的想法并入本轮需求：用户气泡、会话记录、发给模型
        # 用的是同一份，补一句就能改这一轮，不必回输入框重发。
        extra = str((result.get("info") or {}).get("supplement") or "").strip()
        if extra:
            pending["idea"] = (str(pending.get("idea") or "").rstrip()
                               + "\n\n补充：" + extra)
            mentioned = ai.parse_aspect(extra)
            if mentioned:
                ai.remember_env(**mentioned)
        self._continue_generation(pending, result)

    def _on_target_cancelled(self) -> None:
        self._pending_generation = None
        self._set_status("已取消：想法还留在输入框里", "hint")

    def _continue_generation(self, pending: dict, result: dict) -> None:
        idea = pending["idea"]
        draft = pending["draft"]
        draft_note = pending["draft_note"]
        cfg = pending["cfg"]
        self._last_idea = idea
        self._last_allowed_kinds = pending.get("allowed_kinds")
        self._cfg = cfg
        self._info = dict(pending["info"])
        self._windows = list(result.get("windows") or [])
        self._info.update(result.get("info") or {})
        # 确认卡片里填的比例/分辨率立刻写进记忆：这次生成就能用，
        # 下次也不用再问。纯键盘任务这些字段为空，不会污染记忆。
        ai.remember_env(
            game_resolution=self._info.get("game_resolution") or "",
            game_aspect=self._info.get("game_aspect") or "",
        )
        if hasattr(self, "lb_windows"):
            names = " → ".join(
                f"{w.get('app') or '窗口'}" for w in self._windows)
            self.lb_windows.setText(
                f"已选 {len(self._windows)} 个窗口（按顺序）：{names}"
                if self._windows else "未选窗口 · 全局操作")
        # AI 自己看不到窗口，只能按用户显式勾选的窗口组织动作
        if self._windows:
            self._info["windows"] = [dict(w) for w in self._windows]
        if self._session:
            self._session = ai.append_session_message(
                str(self._session["id"]), "user", idea
            ) or self._session
            self._session = ai.save_session({
                **self._session, "idea": idea, "env": self._info,
                "profile_id": str(cfg.get("id") or ""),
                "skill_id": str(self.cb_skill.currentData() or ""),
            })
        else:
            self._session = ai.save_session({
                "name": self._suggest_name(), "idea": idea,
                "source_mid": self._source_mid, "events": self._events,
                "script_text": self.ed_script.toPlainText(),
                "messages": [{"role": "user", "content": idea}],
                "profile_id": str(cfg.get("id") or ""),
                "skill_id": str(self.cb_skill.currentData() or ""),
                "env": self._info,
            })
            self._reload_sources(keep="s:" + str(self._session["id"]))
            # 新会话要清掉上一个会话残留的气泡，否则看起来像消息串台
            stream = getattr(self, "chat_stream", None)
            if stream is not None:
                stream.clear()
            # 不再在这里整流重绘：下面会手动加一条用户气泡，
            # 整流会让同一条消息出现两遍（表现为消息只是临时显示）。

        if draft:
            self._session = ai.append_session_log(
                str(self._session["id"]), "draft/script", draft) or self._session
        self._session = ai.append_session_log(
            str(self._session["id"]), "turn/start", idea) or self._session

        history = list(self._session.get("messages") or [])[:-1] \
            if self._session else []
        self._events = []
        _block_signals([self.ed_script], lambda: self.ed_script.clear())
        self._sync_inspect()
        self._script_dirty = False
        self._preview_src = None
        self.lb_preview.setPixmap(QPixmap())
        self.lb_preview.setText(i18n.t("生成中…"))

        # 立即回显：用户消息进对话流 + 思考占位，
        # 免得点了发送界面毫无反应，像是"发不出去"
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.add_message("user", draft_note + idea)
            stream.add_thinking(started=time.time())
            stream.add_step(i18n.t("已保存这条消息，开始生成"))
        # 发送即清空：内容已经进对话流，失败时也能从气泡里复制重试。
        # 用 _block_signals 避免清空触发 textChanged 干扰 _sync_ui 的忙碌态。
        _block_signals([self.ed_idea], lambda: self.ed_idea.clear())
        self._set_status("正在生成，请稍候…", "hint")
        self._ctx_window = ai.context_window(cfg)
        self._refresh_usage_bar()
        self._sync_ui()

        t = _GenerateThread(
            idea, bool(self.sw_screen.isChecked()),
            str(self.cb_skill.currentData() or ""), cfg, history,
            ai.memory(), allowed_kinds=self._last_allowed_kinds,
        )
        t.done.connect(self._on_generated)
        t.failed.connect(self._on_failed)
        t.progress.connect(self._on_progress)
        t.delta.connect(self._on_delta)
        t.paused.connect(self._on_generation_paused)
        t.resumed.connect(self._on_generation_resumed)
        t.cancelled.connect(self._on_generation_cancelled)
        t.finished.connect(self._on_generation_finished)
        t.usage.connect(self._on_usage)
        t.reasoning.connect(self._on_reasoning)
        self._thread = t
        # 模块级持有：切页/换肤重建页面也不会取消正在跑的请求
        _ACTIVE_GENERATION["thread"] = t
        _ACTIVE_GENERATION["kind"] = "generate"
        _ACTIVE_GENERATION["steps"] = ["已保存这条消息，开始生成"]
        _ACTIVE_GENERATION["chunks"] = []
        _ACTIVE_GENERATION["started"] = time.time()
        # 线程还没开始跑，_sync_ui 之前看不到 busy；先切成停止态
        self.composer.set_busy(True)
        t.start()

    # -- 生成过程：暂停 / 继续 / 停止 -------------------------------------
    def _on_send_shortcut(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            self.stop_generation()
        else:
            self.generate()

    def _on_delta(self, chunk: str) -> None:
        """流式增量写进执行过程卡；__RESET__ 表示网关回退，清掉半截文本。"""
        if not self._is_current_generation():
            return
        if chunk == "__RESET__":
            _ACTIVE_GENERATION["chunks"] = []
            stream = getattr(self, "chat_stream", None)
            if stream is not None:
                stream.reset_stream()
            return
        _ACTIVE_GENERATION.setdefault("chunks", []).append(str(chunk))
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.append_stream(chunk)

    def _skill_prompt_len(self) -> int:
        """当前 skill 的提示词字数，用来估算输入 token。"""
        try:
            skill = ai.get_skill(str(self.cb_skill.currentData() or ""))
            return len(str((skill or {}).get("prompt") or ""))
        except Exception:                     # noqa: BLE001
            return 0

    def _on_reasoning(self, chunk: str) -> None:
        """模型的思考内容：实时上屏到可折叠块，同时攒着给最终气泡。"""
        if not self._is_current_generation():
            return
        if not str(chunk or "").strip():
            return
        buf = _ACTIVE_GENERATION.setdefault("reasoning", [])
        buf.append(str(chunk))
        stream = getattr(self, "chat_stream", None)
        if stream is None:
            return
        # 提示行只打一次，后续增量全部进折叠块，不再刷屏
        if len(buf) == 1:
            stream.add_step(i18n.t("模型正在思考…（展开可实时查看）"))
        stream.append_reasoning(chunk)

    def _on_progress(self, kind: str, text: str) -> None:
        """步骤事件先落盘再上屏，重启/切页后仍能看到执行过程。"""
        if not self._is_current_generation():
            return
        text = i18n.t(str(text))
        _ACTIVE_GENERATION.setdefault("steps", []).append(str(text))
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.add_step(text)
        if self._session is not None:
            self._session = ai.append_session_log(
                str(self._session["id"]), str(kind or "step"), text
            ) or self._session
        if str(kind) == "step":
            self._usage["steps"] = int(self._usage.get("steps") or 0) + 1
            self._refresh_usage_bar()

    # -- token 用量 ------------------------------------------------------
    def _reset_usage(self, window: int | None = None) -> None:
        self._usage = {
            "turns": 0, "steps": 0, "prompt": 0, "completion": 0,
            "cached": 0, "total": 0, "speed": 0.0, "last_prompt": 0,
        }
        self._usage_turn = {}
        if window:
            self._ctx_window = int(window)
        self._refresh_usage_bar()

    def _on_usage(self, info) -> None:
        """一次请求的用量：累计到会话，并刷新输入框下方那行统计。"""
        if not self._is_current_generation():
            return
        if not isinstance(info, dict):
            return
        try:
            prompt = int(info.get("prompt_tokens") or 0)
            completion = int(info.get("completion_tokens") or 0)
            cached = int(info.get("cached_tokens") or 0)
            total = int(info.get("total_tokens") or (prompt + completion))
            elapsed = float(info.get("elapsed") or 0)
        except (TypeError, ValueError):
            return
        if prompt <= 0 and completion <= 0:
            return
        self._usage_turn = {
            "prompt_tokens": prompt, "completion_tokens": completion,
            "cached_tokens": cached, "total_tokens": total,
            "elapsed": round(elapsed, 2),
        }
        self._usage["prompt"] = int(self._usage.get("prompt") or 0) + prompt
        self._usage["completion"] = int(self._usage.get("completion") or 0) + completion
        self._usage["cached"] = int(self._usage.get("cached") or 0) + cached
        self._usage["total"] = int(self._usage.get("total") or 0) + total
        self._usage["last_prompt"] = prompt
        self._usage["turns"] = int(self._usage.get("turns") or 0) + 1
        if elapsed > 0 and completion > 0:
            self._usage["speed"] = completion / elapsed
            stream = getattr(self, "chat_stream", None)
            if stream is not None:
                rate = (f"{completion / elapsed:.1f} tok/s · "
                        f"{_fmt_tokens(total)} tok")
                if cached:
                    rate += f" · 缓存 {_fmt_tokens(cached)}"
                stream.set_stream_rate(rate)
        self._refresh_usage_bar()

    def _refresh_usage_bar(self) -> None:
        composer = getattr(self, "composer", None)
        if composer is None or not hasattr(composer, "set_usage"):
            return
        stats = dict(self._usage or {})
        stats["window"] = int(getattr(self, "_ctx_window", 0) or 0)
        composer.set_usage(stats)

    def _rebuild_usage_from_log(self, sess: dict | None) -> None:
        """切回旧会话时，把历史用量重新累加出来——用量不能因为换页就消失。"""
        usage = {
            "turns": 0, "steps": 0, "prompt": 0, "completion": 0,
            "cached": 0, "total": 0, "speed": 0.0, "last_prompt": 0,
        }
        for entry in ai.session_log(sess):
            kind = str(entry.get("kind") or "")
            if kind == "step":
                usage["steps"] += 1
                continue
            if kind != "assistant/message":
                continue
            meta = entry.get("meta") if isinstance(entry.get("meta"), dict) else {}
            used = meta.get("usage") if isinstance(meta.get("usage"), dict) else {}
            usage["turns"] += 1
            try:
                p = int(used.get("prompt_tokens") or 0)
                c = int(used.get("completion_tokens") or 0)
                usage["prompt"] += p
                usage["completion"] += c
                usage["cached"] += int(used.get("cached_tokens") or 0)
                usage["total"] += int(used.get("total_tokens") or (p + c))
                if p:
                    usage["last_prompt"] = p
                elapsed = float(used.get("elapsed") or 0)
                if elapsed > 0 and c > 0:
                    usage["speed"] = c / elapsed
            except (TypeError, ValueError):
                continue
        self._usage = usage
        self._refresh_usage_bar()

    def toggle_generation_pause(self, paused: bool) -> None:
        t = self._thread
        if t is None or not t.isRunning():
            return
        if paused:
            t.pause()
        else:
            t.resume()

    def _on_generation_paused(self) -> None:
        if not self._is_current_generation():
            return
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.set_thinking_paused(True)
        self._set_status("已暂停生成，点「继续」恢复或点■停止", "hint")
        self.composer.set_busy(True, True)

    def _on_generation_resumed(self) -> None:
        if not self._is_current_generation():
            return
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.set_thinking_paused(False)
        self._set_status("已继续生成…", "hint")
        self.composer.set_busy(True, False)

    def stop_generation(self) -> None:
        t = self._thread
        if t is None or not t.isRunning():
            return
        t.cancel()
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.stop_thinking("已停止生成")
        self._set_status("已停止生成，这条消息仍保留在会话里", "hint")

    def _on_generation_cancelled(self) -> None:
        if not self._is_current_generation():
            return
        if self._session is not None:
            self._session = ai.append_session_log(
                str(self._session["id"]), "turn/cancelled", "已取消"
            ) or self._session

    def _on_generation_finished(self) -> None:
        # done/failed 已先一步落盘；这里只负责解锁 UI。
        if not self._is_current_generation():
            return
        t = self._thread
        self._thread = None
        if _ACTIVE_GENERATION.get("thread") is t:
            _ACTIVE_GENERATION["thread"] = None
        self.composer.set_busy(False)
        self._sync_ui()

    def _on_failed(self, err: str) -> None:
        if not self._is_current_generation():
            return
        self._fail_generation(err)

    def _fail_generation(self, err: str) -> None:
        t = self._thread
        self._thread = None
        if _ACTIVE_GENERATION.get("thread") is t:
            _ACTIVE_GENERATION["thread"] = None
        message = f"**生成失败**\n\n{err}"
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.remove_thinking()
            stream.add_message("assistant", message, "失败")
        # 失败也要落盘，否则切回来只剩用户消息，看着像「发了又没了」
        if self._session is not None:
            self._session = ai.append_session_log(
                str(self._session["id"]), "assistant/message", message,
                message_role="assistant") or self._session
            self._session = ai.append_session_log(
                str(self._session["id"]), "turn/end", "failed") or self._session
        self._set_status(f"生成失败：{err}", "error")
        self.lb_preview.setText(i18n.t("生成失败，可修改想法后重试"))
        self._sync_ui()

    def _session_model_label(self) -> str:
        """消息下方的信息行：模型名 + 用时。"""
        cfg = self._cfg or {}
        name = str(ai.model(cfg) or "").strip()
        return name or "AI 宏助手"

    def _request_context(self, info: dict | None = None) -> list[str]:
        """本次请求实际注入的上下文，给 AI 气泡的可折叠详情展示。"""
        cfg = self._cfg or {}
        info = info if isinstance(info, dict) else (self._info or {})
        lines: list[str] = []
        model = str(ai.model(cfg) or "").strip()
        if model:
            lines.append(i18n.t(f"模型 · {model}"))
        skill = ai.get_skill(str(self.cb_skill.currentData() or ""))
        if skill and skill.get("name"):
            lines.append(i18n.t(f"技能 · {skill['name']}"))
        shot = str(info.get("shot") or "")
        shot_txt = i18n.t("已附上") if shot and Path(shot).exists() else i18n.t("未附上")
        lines.append(i18n.t(f"屏幕画面 · {shot_txt}"))
        res = str(info.get("game_resolution") or "").strip()
        if res:
            aspect = str(info.get("game_aspect") or "").strip()
            lines.append(i18n.t(f"游戏分辨率 · {res}{(' ' + aspect) if aspect else ''}"))
        win = str(info.get("foreground") or "").strip()
        if win:
            lines.append(i18n.t(f"当前窗口 · {win}"))
        mem = ai.memory()
        facts = len([f for f in (mem.get("facts") or [])
                     if str(f.get("text") or "").strip()])
        if facts:
            lines.append(i18n.t(f"记忆 · {facts} 条重要数据"))
        return lines

    def _show_clarification(self, text: str, elapsed: str, stream) -> None:
        """AI 缺画面参数时的追问：当正常回复显示，不报错、不写脚本编辑器。"""
        turn_usage = dict(self._usage_turn or {})
        if not turn_usage:
            turn_usage = _estimate_usage(text, self._last_idea,
                                         self._skill_prompt_len())
        reasoning = "".join(_ACTIVE_GENERATION.get("reasoning") or [])
        if self._session:
            self._session = ai.append_session_log(
                str(self._session["id"]), "assistant/message", text,
                meta={"elapsed": elapsed, "model": self._session_model_label(),
                      "usage": turn_usage, "reasoning": reasoning,
                      "clarification": True},
                message_role="assistant") or self._session
        if stream is not None:
            used = int(turn_usage.get("total_tokens") or
                       (int(turn_usage.get("prompt_tokens") or 0)
                        + int(turn_usage.get("completion_tokens") or 0)))
            shown = elapsed
            if used:
                shown = f"{elapsed} · {_fmt_tokens(used)} tok".strip(" ·")
            stream.add_message("assistant", text, self._session_model_label(),
                               elapsed=shown,
                               context=self._request_context(self._info),
                               usage=turn_usage, reasoning=reasoning)
        self.lb_preview.setText(
            i18n.t("补充画面参数后，AI 会按正确比例重新生成坐标"))
        self._set_status("AI 需要先确认画面比例 · 直接回复分辨率和比例即可", "warn")
        self._sync_ui()

    def _on_generated(self, text: str, info: dict, cfg: dict,
                      elapsed: str = "") -> None:
        if not self._is_current_generation():
            return
        t = self._thread
        self._thread = None
        if _ACTIVE_GENERATION.get("thread") is t:
            _ACTIVE_GENERATION["thread"] = None
        self._info = dict(info or {})
        stream = getattr(self, "chat_stream", None)
        if stream is not None:
            stream.remove_thinking()

        # AI 因为缺画面比例而先追问：这是合格交付，不是生成失败。
        # 显示成普通助手气泡、写进会话，状态栏提示用户补参数，绝不弹报错。
        if ai.is_clarification(text):
            self._show_clarification(text, elapsed, stream)
            return

        try:
            events = ai.validate_events(
                text, self._info, getattr(self, "_last_allowed_kinds", None))
        except Exception as exc:            # noqa: BLE001
            self._fail_generation(str(exc))
            return
        self._events = events
        normalized = json.dumps(events, ensure_ascii=False, indent=2)
        _block_signals([self.ed_script], lambda: self.ed_script.setPlainText(normalized))
        self._script_dirty = False
        shot = self._info.get("shot") or ""
        self._contract_notes = ai.contract_audit(text, events)
        if self._contract_notes:
            self.lb_preview.setText(
                i18n.t("还原度自检：") + "；".join(self._contract_notes))
        else:
            self.lb_preview.setText(i18n.t(
                "已读取当前画面 · 下面是根据生成动作绘制的落点轨迹"
                if shot and Path(shot).exists() else "下面是根据生成动作绘制的落点轨迹"
            ))
        self._render_preview(events)
        self._sync_inspect()
        if not self.ed_name.text().strip():
            self.ed_name.setText(self._suggest_name())

        turn_usage = dict(self._usage_turn or {})
        # 有些网关不返回 usage 字段：那就按「请求字数 + 输出字数」估一个，
        # 宁可标「估算」也别让这一轮用量整条空着——用户要看到的就是这行。
        if not turn_usage:
            turn_usage = _estimate_usage(text, self._last_idea,
                                         self._skill_prompt_len())
        reasoning = "".join(_ACTIVE_GENERATION.get("reasoning") or [])
        if self._session:
            self._session = ai.append_session_log(
                str(self._session["id"]), "assistant/message", text,
                meta={"elapsed": elapsed, "model": self._session_model_label(),
                      "usage": turn_usage, "reasoning": reasoning},
                message_role="assistant") or self._session
            self._session = ai.save_session({
                **self._session,
                "script_text": normalized, "events": events,
                "env": self._info,
                "profile_id": str(cfg.get("id") or ""),
                "name": self.ed_name.text().strip() or self._session.get("name"),
            })
            self._session = ai.append_session_log(
                str(self._session["id"]), "turn/end", "ok") or self._session
            self._reload_sources(keep="s:" + str(self._session["id"]))
        ai.remember_fact(f"最近生成：{self.ed_name.text().strip()}", "AI 宏")
        # 把本次 turn 的步骤一起渲染，和参考图一样能看到「已重试…/已注入…」
        steps = []
        for entry in ai.session_log(self._session):
            if entry.get("kind") in ("step/start", "step", "request/attempt"):
                steps.append(str(entry.get("content") or ""))
        # 直接追加气泡，不要整流重绘（会把刚显示的思考占位冲掉）
        if stream is not None:
            used = int(turn_usage.get("total_tokens") or
                       (int(turn_usage.get("prompt_tokens") or 0)
                        + int(turn_usage.get("completion_tokens") or 0)))
            shown_elapsed = elapsed
            if used:
                shown_elapsed = f"{elapsed} · {_fmt_tokens(used)} tok".strip(" ·")
            stream.add_message("assistant", text, self._session_model_label(),
                                elapsed=shown_elapsed,
                                context=self._request_context(self._info),
                                steps=steps[-8:],
                                usage=turn_usage,
                                reasoning=reasoning)
        self._set_chat_title(
            str(self._session.get("name") or "").strip() or self.ed_name.text().strip()
            or i18n.t("新会话"))
        self._set_status(
            f"已生成 {len(events)} 条动作 · 约 {ai.duration_of(events)} 毫秒，"
            "可继续修改脚本或直接保存",
            "ok",
        )
        self.status_message.emit("AI 宏已生成", True)
        self._sync_ui()

    def _suggest_name(self) -> str:
        # 发送后输入框立即清空，不能再用输入框推导会话名；
        # 用本次真正发出去的想法（或从会话里回读）。
        idea = str(getattr(self, "_last_idea", "") or "").strip()
        if not idea:
            idea = str((self._session or {}).get("idea") or "").strip()
        if not idea:
            idea = self.ed_idea.toPlainText().strip()
        name = idea.replace("\n", " ")[:12] or "AI 宏"
        return f"AI·{name}"

    def save(self) -> None:
        if self._script_dirty and not self._apply_edit(silent=True):
            return
        if not self._events:
            self._set_status("还没有可保存的宏", "warn")
            return
        name = self.ed_name.text().strip() or self._suggest_name()
        if not self._check_output_conflicts(self._events):
            return
        app = str(self._info.get("foreground") or "")
        macro = macros.save_macro(
            name=name, app=app, events=self._events,
            duration=ai.duration_of(self._events),
            target={"kind": "global"},
        )
        if self._session:
            sid = str(self._session["id"])
            macros.attach_meta(macro.mid, {"ai_session": sid})
            self._session = ai.save_session({
                **self._session, "source_mid": macro.mid, "name": name,
                "events": self._events,
                "script_text": json.dumps(self._events, ensure_ascii=False, indent=2),
            })
            self._reload_sources(keep="s:" + sid)
        self._source_mid = macro.mid
        self.btn_update.setVisible(True)
        self._set_status(f"已另存为新脚本：{name}（原脚本未改动）", "ok")
        self.status_message.emit("AI 宏已保存", True)
        self.saved_macro.emit(macro.mid)

    def update_original(self) -> None:
        """显式更新当前载入的脚本；默认保存按钮永远另存，不覆盖。"""
        if not self._source_mid:
            self._set_status("当前没有可更新的原脚本", "warn")
            return
        if self._script_dirty and not self._apply_edit(silent=True):
            return
        name = self.ed_name.text().strip()
        ok = macros.update_content(
            self._source_mid, events=self._events,
            duration=ai.duration_of(self._events), name=name or None,
        )
        if not ok:
            self._set_status("更新失败：原脚本文件不可写", "error")
            return
        if self._session:
            self._session = ai.save_session({
                **self._session, "name": name or self._session.get("name"),
                "events": self._events,
                "script_text": json.dumps(self._events, ensure_ascii=False, indent=2),
            })
            self._reload_sources(keep="s:" + str(self._session["id"]))
        ai.remember_fact(f"已更新脚本：{name}", "AI 宏")
        self._set_status(f"已更新原脚本：{name}", "ok")

    # ------------------------------------------------------------------
    # 状态同步
    # ------------------------------------------------------------------
    def _sync_ui(self) -> None:
        if not hasattr(self, "btn_gen"):
            return
        cfg = self._collect_cfg()
        busy = self._thread is not None and self._thread.isRunning()
        probing = self._probe is not None and self._probe.isRunning()
        pid = ai.provider_id(cfg)
        prov = providers.get_provider(pid)

        if not self._cfg_msg and hasattr(self, "lb_conn"):
            if not (cfg.get("base_url") or prov["base"]):
                label, color = i18n.t("请先填写接口地址"), theme.WARN
            elif not ai.is_ready(cfg):
                label, color = i18n.t("尚未填写 API Key（本地服务可留空）"), theme.WARN
            else:
                name = str(self._cfg.get("name") or "当前配置")
                label = i18n.t(
                    f"就绪 · {i18n.t(name)} · {i18n.t(str(prov['name']).strip())}"
                    f" · {ai.model(cfg) or '未选模型'}")
                color = theme.TEXT3
            self.lb_conn.setText(label)
            self.lb_conn.setStyleSheet(f"color:{color}; font-size:12px;")

        has_base = bool(cfg.get("base_url") or prov["base"])
        # 生成中：圆键变停止键 + 暂停/继续键；空闲：圆键是发送键
        if busy:
            self.composer.set_busy(True, bool(self._thread.is_paused()))
        else:
            self.composer.set_busy(False)
            reason = ""
            if not self.ed_idea.toPlainText().strip():
                reason = "先写下想做的事"
            elif not ai.is_ready(cfg):
                reason = "未填写 API Key（本地服务可留空）"
            self.composer.set_send_enabled(not reason, reason)
        self.btn_save.setEnabled(not busy and bool(self._events))
        self.btn_apply.setEnabled(not busy and self._script_dirty and
                                  bool(self.ed_script.toPlainText().strip()))
        self.btn_update.setEnabled(not busy and bool(self._source_mid) and
                                   bool(self._events))
        self.btn_models.setEnabled(not probing and not busy and has_base)
        self.btn_model_list.setEnabled(
            not probing and not busy and (has_base or self.cb_model.count() > 0))
        self.btn_test.setEnabled(not probing and not busy and has_base)
        # 这两个按钮的文案会被本函数反复重设（"获取中…" ↔ "获取模型"）。
        # 直接写中文字面量会把构造时已经翻好的英文打回去 —— 英文界面里
        # 「获取模型 / 测试延迟」一直是中文，源头就在这里。
        self.btn_models.setText(i18n.t(
            "获取模型中…" if probing and self._probe is not None and
            self._probe._mode == "models" else "获取模型"
        ))
        self.btn_test.setText(i18n.t(
            "测速中…" if probing and self._probe is not None and
            self._probe._mode == "test" else "测试延迟"
        ))
        self.ed_idea.setReadOnly(busy)
        self.ed_script.setReadOnly(busy)

    def _attach_active_generation(self) -> None:
        """换肤重建后重新接上仍在跑的生成任务，避免切回来一片空白。"""
        t = _ACTIVE_GENERATION.get("thread")
        if t is None or not t.isRunning():
            _ACTIVE_GENERATION["thread"] = None
            return
        try:
            # UniqueConnection：多次重建页面时同一槽不会重复连，
            # 否则一次生成会触发多次 _on_generated，消息落盘两遍。
            t.done.connect(self._on_generated, Qt.UniqueConnection)
            t.failed.connect(self._on_failed, Qt.UniqueConnection)
            t.progress.connect(self._on_progress, Qt.UniqueConnection)
            t.delta.connect(self._on_delta, Qt.UniqueConnection)
            t.paused.connect(self._on_generation_paused, Qt.UniqueConnection)
            t.resumed.connect(self._on_generation_resumed, Qt.UniqueConnection)
            t.cancelled.connect(self._on_generation_cancelled, Qt.UniqueConnection)
            t.finished.connect(self._on_generation_finished, Qt.UniqueConnection)
            t.usage.connect(self._on_usage, Qt.UniqueConnection)
            t.reasoning.connect(self._on_reasoning, Qt.UniqueConnection)
        except (RuntimeError, TypeError):
            pass
        self._thread = t
        # 换肤/切页重建后，把已经发生的步骤和流式正文重放进过程卡，
        # 让「AI 正在干什么」继续可见，而不是只留一句静态提示。
        stream = getattr(self, "chat_stream", None)
        started = float(_ACTIVE_GENERATION.get("started") or time.time())
        if stream is not None:
            stream.add_thinking(started=started)
            for step in list(_ACTIVE_GENERATION.get("steps") or []):
                stream.add_step(step)
            text = "".join(_ACTIVE_GENERATION.get("chunks") or [])
            if text:
                stream.append_stream(text)
        self._set_status(
            f"正在生成 · 已运行 {int(max(0, time.time() - started))}s"
            " · 执行过程已恢复到对话流", "hint")
        self._sync_ui()

    def _is_current_generation(self) -> bool:
        t = self.sender()
        return t is not None and t is self._thread and \
            t is _ACTIVE_GENERATION.get("thread")

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        # 只停探测请求；生成任务交给模块级持有，切页/换肤不中断。
        probe = getattr(self, "_probe", None)
        if probe is not None and probe.isRunning():
            probe.cancel()
        self._probe = None
        self._thread = None
        for attr in ("cfg_dlg", "env_dlg", "result_dlg"):
            dlg = getattr(self, attr, None)
            if dlg is not None and dlg.isVisible():
                dlg.close()
