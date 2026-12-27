# -*- coding: utf-8 -*-
"""聊天界面组件：消息气泡、对话流、输入区。

参照 DeepSeek Harness / WorkBuddy 的会话式布局：
- 消息区：用户消息右对齐气泡，AI 消息左侧带头像 + 模型信息 + 正文；
- 每条 AI 消息下方是操作栏（复制 / 重试 / 存为脚本 / 载入编辑）；
- 输入区：整块圆角面板，占位文案带 @ 与 / 提示，
  底部工具行放上下文、模型、屏幕截图开关与圆形发送按钮。

渲染要点（都踩过坑，改动前先看这里）：
- Qt 富文本里 `<pre>` 不换行、`<div>` 不认 background/border，
  代码块只能用 `<table>` + `<td>` 才能拿到背景色和边框；
- `QTextBrowser.sizeHint()` 不反映文档真实高度，正文控件必须
  自己按 `document().size().height()` 回写 fixedHeight，否则内容被裁；
- `QScrollArea.setWidgetResizable(True)` 会把内部 widget 强行拉成
  viewport 高度，内容超出时是「压扁」而不是「滚动」，
  所以对话流里必须用最小高度锁住内容。

所有颜色都取自 theme，所以换肤后这套组件自动跟着变。
"""

from __future__ import annotations

import html
import re

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QTextOption
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QToolButton,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from . import i18n, theme
from .core import qtguard

# ---------------------------------------------------------------------------
# Markdown → HTML（够用即可：标题、列表、粗体、行内代码）
# ---------------------------------------------------------------------------
def _as_int(value, default: int = 0) -> int:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def _fmt_tokens(value) -> str:
    """108K / 1.2M 这种紧凑写法，和 deepseek-harness 的用量条一致。"""
    n = _as_int(value)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.1f}K"
    return str(n)


def _inline(text: str) -> str:
    """行内标记：代码 → 粗体 → 斜体 → 链接。"""
    out = html.escape(text)
    out = re.sub(r"`([^`]+)`",
                 r'<code style="background:rgba(127,127,127,0.18);'
                 r'padding:1px 5px;border-radius:4px;">\1</code>', out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", out)
    out = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)",
                 r'<a href="\2">\1</a>', out)
    return out


def _code_block_html(code: str) -> str:
    """把一段代码渲染成带背景和边框的代码块。

    必须用 `<table>`：Qt 富文本只认 table 的 background-color / border，
    `<div>` 会被忽略掉背景和边框。单元格内用 `white-space:pre-wrap`
    保留原始缩进。
    """
    lines = "<br/>".join(html.escape(l) for l in str(code).split("\n"))
    return (
        "<table cellspacing='0' cellpadding='8' width='100%' "
        f"style='background-color:{theme.INSET}; margin:6px 0 10px 0;'>"
        f"<tr><td style='white-space:pre-wrap; color:{theme.TEXT2}; "
        f"border:1px solid {theme.LINE};'>"
        f'<span style="font-family:{theme.MONO}; font-size:11px;">'
        f"{lines}</span></td></tr></table>"
    )


def split_code_blocks(text: str) -> tuple[str, list[str]]:
    """把 Markdown 里的 ``` 代码块摘出来。

    返回 (去掉代码块的正文, 代码块列表)。
    """
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    body: list[str] = []
    blocks: list[str] = []
    cur: list[str] | None = None
    for line in lines:
        if line.strip().startswith("```"):
            if cur is None:
                cur = []
            else:
                blocks.append("\n".join(cur).rstrip())
                cur = None
            continue
        if cur is not None:
            cur.append(line)
        else:
            body.append(line)
    if cur is not None:                  # 没闭合的 ``` 也当代码块处理
        blocks.append("\n".join(cur).rstrip())
    return "\n".join(body), blocks


def md_to_html(text: str) -> str:
    """把模型回复的 Markdown 转成可直接放进 QTextBrowser 的 HTML。"""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    out: list[str] = []
    in_list = False
    para: list[str] = []

    def flush_para() -> None:
        if para:
            out.append(f"<p>{'<br>'.join(para)}</p>")
            para.clear()

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_para()
            close_list()
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            flush_para()
            close_list()
            level = min(len(m.group(1)) + 2, 6)
            out.append(f"<h{level}>{_inline(m.group(2))}</h{level}>")
            continue

        m = re.match(r"^[-*•]\s+(.*)$", stripped)
        if m:
            flush_para()
            if not in_list:
                out.append("<ul style='margin:4px 0 8px 18px;'>")
                in_list = True
            out.append(f"<li>{_inline(m.group(1))}</li>")
            continue

        m = re.match(r"^(\d+)[.、]\s+(.*)$", stripped)
        if m:
            flush_para()
            close_list()
            out.append(
                f"<p style='margin:2px 0 2px 4px;'>{m.group(1)}. "
                f"{_inline(m.group(2))}</p>"
            )
            continue

        close_list()
        para.append(_inline(stripped))

    flush_para()
    close_list()
    return "".join(out) or "<p></p>"


# ---------------------------------------------------------------------------
# 正文控件：高度自动跟着文档走
# ---------------------------------------------------------------------------
class AutoText(QTextBrowser):
    """富文本正文：高度按文档真实高度回写，保证内容不被裁掉。

    `QTextBrowser.sizeHint()` 跟文档内容无关（永远是 256x192），
    放在布局里会被压扁。这里每次 setHtml / resize 都重新量一次
    `document().size().height()`，再写回 fixedHeight。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setLineWrapMode(QTextBrowser.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_content(self, html_text: str) -> None:
        self.setHtml(html_text)
        self.sync_height()

    def sync_height(self) -> None:
        width = self.viewport().width()
        if width <= 0:
            # 还没布局好，等一帧再量
            qtguard.after(0, self.sync_height, self)
            return
        doc = self.document()
        doc.setTextWidth(width)
        height = int(doc.size().height()) + 4
        self.setFixedHeight(max(24, height))

    def resizeEvent(self, event) -> None:   # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self.sync_height()


# ---------------------------------------------------------------------------
# 头像
# ---------------------------------------------------------------------------
class ChatAvatar(QWidget):
    """AI 头像：优先显示用户指定的品牌图片，缺文件时回退字母徽标。"""

    _pixmap = None
    _checked = False

    @classmethod
    def _load(cls) -> None:
        if cls._checked:
            return
        cls._checked = True
        try:
            from pathlib import Path
            from . import icons
            brand = Path(__file__).resolve().parent / "assets" / "brand" / "logo.jpg"
            if brand.exists():
                px = icons.round_pixmap(str(brand), 96, 24)
                if not px.isNull():
                    cls._pixmap = px
        except Exception:
            cls._pixmap = None

    def __init__(self, size: int = 26, parent=None):
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._load()

    def paintEvent(self, _event) -> None:      # noqa: N802 - Qt 命名
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._pixmap is not None:
            p.drawPixmap(self.rect(), self._pixmap)
            return
        rect = self.rect().adjusted(1, 1, -1, -1)
        accent = theme.qc(theme.ACCENT)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 90))
        p.setPen(Qt.NoPen)
        radius = 3.0
        p.drawRoundedRect(rect, radius, radius)
        p.setPen(theme.qc(theme.ACCENT))
        f = p.font()
        f.setPixelSize(max(11, int(self._size * 0.5)))
        f.setBold(True)
        p.setFont(f)
        p.drawText(self.rect(), Qt.AlignCenter, "O")


# ---------------------------------------------------------------------------
# 单条消息
# ---------------------------------------------------------------------------
class ChatBubble(QWidget):
    """一条消息：用户右对齐气泡 / AI 带头像的正文块。"""

    copy_clicked = Signal(str)
    retry_clicked = Signal(str)
    save_clicked = Signal(str)
    edit_clicked = Signal(str)

    def __init__(self, role: str, text: str, meta: str = "",
                 parent=None, elapsed: str = "", context: list[str] | None = None,
                 steps: list[str] | None = None, usage: dict | None = None,
                 reasoning: str = ""):
        super().__init__(parent)
        self.role = role
        self.text = text
        self.meta = meta
        self.elapsed = elapsed
        self.context = list(context or [])
        self.steps = list(steps or [])
        self.usage = dict(usage or {})
        self.reasoning = str(reasoning or "")

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 6, 0, 6)
        row.setSpacing(10)

        if role == "user":
            # 用户消息：右对齐指令块，左侧 2px 信号线，不用聊天软件胶囊气泡
            row.addStretch(1)
            bubble = QLabel()
            bubble.setWordWrap(True)
            bubble.setTextFormat(Qt.RichText)
            # 富文本会吞掉换行，多行想法要显式转成 <br>
            bubble.setText(_inline(text).replace("\n", "<br>"))
            bubble.setMaximumWidth(560)
            bubble.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
            bubble.setStyleSheet(
                f"background:{theme.CARD2}; color:{theme.TEXT};"
                f"border:1px solid {theme.LINE2}; border-left:2px solid {theme.ACCENT};"
                "border-radius:8px; padding:10px 14px; font-size:13px;"
            )
            row.addWidget(bubble, 0)
            return

        # AI 消息：头像 + 正文
        avatar = ChatAvatar(26)
        row.addWidget(avatar, 0, Qt.AlignTop)

        col = QWidget()
        col.setObjectName("AIBubble")
        col.setAttribute(Qt.WA_StyledBackground, True)
        # 卡片底：这是「文字」与「壁纸」之间唯一的屏障。
        # 之前 col 全透明，唯一的底是 ChatCenter 那一层薄纱 —— 薄纱一调低
        # （或换亮壁纸），操作栏和用量条就直接浮在壁纸视频上，
        # 这就是用户反复报的「白边」。现在给气泡自己一层近乎实底的卡片，
        # 薄纱拉到最低也读得清字。
        col.setStyleSheet(
            f"QWidget#AIBubble{{background:{theme.soft(theme.CARD, 244)};"
            "border:none; border-radius:0px;}"
        )
        v = QVBoxLayout(col)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(6)

        # 参考 WorkBuddy / DeepSeek：顶部先给完成状态与用时，
        # 再是可折叠的执行详情，最后才是正文。用户扫一眼就知道
        # 这次请求到底做完了没有、花了多久、注入了哪些上下文。
        head = QLabel(i18n.t("已完成"))
        head.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; font-weight:400;"
            "background:transparent;")
        v.addWidget(head)

        # 步骤行
        for step in self.steps:
            line = QLabel(i18n.t(step))
            line.setWordWrap(True)
            line.setStyleSheet(
                f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
            v.addWidget(line)

        # 模型的思考过程（reasoning / analysis）：单独一块，和正文分开
        if self.reasoning.strip():
            v.addWidget(self._make_reasoning_details())

        if self.context:
            v.addWidget(self._make_context_details())

        # 正文 + 代码块在同一个富文本控件里：
        # 代码块用 <table> 渲染（背景/边框/缩进都在），
        # 控件高度由 AutoText 按文档真实高度回写，绝不裁内容。
        prose, code_blocks = split_code_blocks(text)
        full_parts = [md_to_html(prose)]
        for code in code_blocks:
            full_parts.append(_code_block_html(code))
        body = AutoText()
        body.setStyleSheet(
            f"QTextBrowser{{background:transparent; color:{theme.TEXT};"
            "border:none; font-size:14px;}"
        )
        long_blocks = [c for c in code_blocks if len(c.splitlines()) > 18]
        expand_btn: QPushButton | None = None
        if long_blocks:
            # 历史生成结果常带上百行事件 JSON；先把代码折成 10 行预览，
            # 让页面第一屏回到「问题 + 结论」，需要时再展开完整数据。
            preview_parts = [md_to_html(prose)]
            total_lines = 0
            for code in code_blocks:
                lines = code.splitlines()
                total_lines += len(lines)
                if len(lines) > 18:
                    more = len(lines) - 10
                    preview_parts.append(_code_block_html(
                        "\n".join(lines[:10]) +
                        (f"\n… {more} more lines" if i18n.is_en()
                         else f"\n… 还有 {more} 行")))
                else:
                    preview_parts.append(_code_block_html(code))
            body.set_content("".join(preview_parts))
            expand_btn = QPushButton(
                (f"Expand all code · {total_lines} lines" if i18n.is_en()
                 else f"展开全部代码 · {total_lines} 行"))
            expand_btn.setCursor(Qt.PointingHandCursor)
            expand_btn.setFixedHeight(28)
            expand_btn.setStyleSheet(
                f"QPushButton{{background:transparent; border:none;"
                f"color:{theme.TEXT2}; font-size:12px; text-align:left;"
                "padding:2px 6px; border-radius:8px;}"
                f"QPushButton:hover{{background:{theme.HOVER}; color:{theme.TEXT};}}"
            )
            def _expand(_c=False, b=body, full="".join(full_parts), btn=expand_btn):
                b.set_content(full)
                btn.hide()
            expand_btn.clicked.connect(_expand)
        else:
            body.set_content("".join(full_parts))
        v.addWidget(body)
        if expand_btn is not None:
            v.addWidget(expand_btn, 0, Qt.AlignLeft)

        # 操作栏
        tools = QHBoxLayout()
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(2)
        for label, tip, slot in (
            ("复制", "复制这条回复", self._on_copy),
            ("重试", "用同样的想法重新生成", self._on_retry),
            ("存为脚本", "把这次生成的动作存进脚本库", self._on_save),
            ("载入编辑", "把这条回复放进右侧脚本编辑器继续改", self._on_edit),
        ):
            b = QPushButton(i18n.t(label))
            b.setObjectName("LinkBtn")
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(24)
            b.setToolTip(i18n.t(tip))
            b.clicked.connect(slot)
            tools.addWidget(b)
        tools.addStretch(1)

        # 右侧信息行：本轮 token 用量 + 模型 · 用时。
        # 英文比中文长一倍，塞在按钮同一行会被右侧裁掉半句（截图里的
        # 「· El」）。单独占一行、右对齐，宽度不够就整行换行。
        #
        # 用量**只在这里出现一次**：气泡顶部原来还有一块带边框的用量
        # 徽章，和这行内容完全重复（截图里「用时 127.2s」甚至连着出现
        # 两次），已删掉顶部那块，只保留这一行。
        info_parts: list[str] = []
        usage_text = self._usage_line()
        if usage_text:
            info_parts.append(usage_text)
        # meta 是模型名（Flash / GPT-…），耗时已经在用量行里了，
        # 这里只补模型，避免同一个「用时 127.2s」出现两遍。
        if self.meta:
            info_parts.append(self.meta)
        v.addLayout(tools)
        if info_parts:
            info = QLabel(" · ".join(info_parts))
            info.setWordWrap(True)
            info.setMinimumWidth(0)
            info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            info.setAlignment(Qt.AlignRight | Qt.AlignTop)
            info.setStyleSheet(
                f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
            v.addWidget(info)

        row.addWidget(col, 1)

    def _usage_line(self) -> str:
        """本轮 token 用量；没有 provider 数据时按字符数估算，绝不空着。"""
        u = self.usage or {}
        prompt = _as_int(u.get("prompt_tokens"))
        completion = _as_int(u.get("completion_tokens"))
        cached = _as_int(u.get("cached_tokens"))
        total = _as_int(u.get("total_tokens")) or (prompt + completion)
        elapsed = float(u.get("elapsed") or 0)
        estimated = bool(u.get("estimated"))
        if total <= 0:
            return ""
        en = i18n.is_en()
        parts = [
            (f"⟳ This turn {_fmt_tokens(total)} tok" if en
             else f"⟳ 本轮用量 {_fmt_tokens(total)} tok")
        ]
        if prompt:
            parts.append((f"Input {_fmt_tokens(prompt)}" if en
                          else f"输入 {_fmt_tokens(prompt)}"))
        if completion:
            parts.append((f"Output {_fmt_tokens(completion)}" if en
                          else f"输出 {_fmt_tokens(completion)}"))
        if cached and prompt:
            pct = round(cached * 100 / prompt)
            parts.append(f"Cache {pct}%" if en else f"缓存 {pct}%")
        if elapsed > 0 and completion > 0:
            parts.append(f"{completion / elapsed:.1f} tok/s")
        if estimated:
            parts.append("Estimated" if en else "估算")
        if self.elapsed:
            # 历史会话里存的是「用时 127.2s」，英文模式别拼成 Elapsed 用时 …
            el = str(self.elapsed)
            if en and el.startswith("用时"):
                el = el[2:].strip()
            parts.append((f"Elapsed {el}" if en else f"用时 {el}"))
        return " · ".join(parts)

    def _make_reasoning_details(self) -> QWidget:
        """可折叠的「思考过程」：默认展开，因为用户就是来看模型怎么想的。"""
        holder = QWidget()
        holder.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        hh = QHBoxLayout(holder)
        hh.setContentsMargins(0, 0, 0, 0)
        hh.setSpacing(0)

        box = QWidget()
        box.setStyleSheet(
            f"QWidget{{background:{theme.INSET};"
            f"border:1px solid {theme.LINE}; border-radius:8px;}}")
        dv = QVBoxLayout(box)
        dv.setContentsMargins(10, 6, 10, 6)
        dv.setSpacing(4)

        toggle = QToolButton()
        toggle.setText(i18n.t("思考过程"))
        toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toggle.setArrowType(Qt.UpArrow)
        toggle.setCheckable(True)
        toggle.setChecked(True)
        toggle.setCursor(Qt.PointingHandCursor)
        toggle.setStyleSheet(
            f"QToolButton{{background:transparent; border:none; color:{theme.ACCENT};"
            "font-size:11px; padding:0;}"
            "QToolButton::indicator{width:0; height:0;}")
        dv.addWidget(toggle)

        detail = QLabel(md_to_html(self.reasoning.strip()))
        detail.setWordWrap(True)
        detail.setTextFormat(Qt.RichText)
        detail.setMaximumWidth(520)
        detail.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:12px; background:transparent;")
        dv.addWidget(detail)

        def on_toggle(on: bool) -> None:
            detail.setVisible(on)
            toggle.setArrowType(Qt.DownArrow if on else Qt.UpArrow)

        toggle.toggled.connect(on_toggle)
        hh.addWidget(box, 1)
        return holder

    def _make_context_details(self) -> QWidget:
        """可折叠的「已注入上下文」：默认收起，点开看本次请求实际带了什么。"""
        holder = QWidget()
        holder.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        hh = QHBoxLayout(holder)
        hh.setContentsMargins(0, 0, 0, 0)
        hh.setSpacing(0)

        box = QWidget()
        box.setStyleSheet(
            f"QWidget{{background:{theme.INSET};"
            f"border:1px solid {theme.LINE}; border-radius:8px;}}")
        dv = QVBoxLayout(box)
        dv.setContentsMargins(10, 6, 10, 6)
        dv.setSpacing(4)

        toggle = QToolButton()
        toggle.setText(i18n.t(f"已注入上下文 · {len(self.context)} 项"))
        toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        toggle.setArrowType(Qt.DownArrow)
        toggle.setCheckable(True)
        toggle.setChecked(False)
        toggle.setCursor(Qt.PointingHandCursor)
        toggle.setStyleSheet(
            f"QToolButton{{background:transparent; border:none; color:{theme.TEXT2};"
            "font-size:11px; padding:0;}"
            f"QToolButton::indicator{{width:0; height:0;}}"
        )
        dv.addWidget(toggle)

        detail = QLabel(i18n.t("\n".join(f"· {line}" for line in self.context)))
        detail.setWordWrap(True)
        detail.setTextFormat(Qt.RichText)
        detail.setMaximumWidth(420)
        detail.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        detail.setVisible(False)
        dv.addWidget(detail)

        def on_toggle(on: bool) -> None:
            detail.setVisible(on)
            toggle.setArrowType(Qt.UpArrow if on else Qt.DownArrow)

        toggle.toggled.connect(on_toggle)

        hh.addWidget(box, 0)
        hh.addStretch(1)
        return holder

    # -- 操作回调 ---------------------------------------------------------
    def _on_copy(self) -> None:
        self.copy_clicked.emit(self.text)

    def _on_retry(self) -> None:
        self.retry_clicked.emit(self.text)

    def _on_save(self) -> None:
        self.save_clicked.emit(self.text)

    def _on_edit(self) -> None:
        self.edit_clicked.emit(self.text)


class ChatConfirmCard(QWidget):
    """对话流内联的目标确认卡片。

    取代原来的模态弹窗：环境信息压成一行摘要，窗口用下拉选，
    确认后整块原地收起成一行「✓ 已确认」，对话不被打断。
    几何读取通过回调注入，避免聊天组件反向依赖业务模块。
    """

    confirmed = Signal(object)      # {"windows": [...], "info": {...}}
    cancelled = Signal()

    def __init__(self, info=None, windows=None, geometry_reader=None, parent=None):
        super().__init__(parent)
        self.info = dict(info or {})
        self.windows = [dict(w) for w in (windows or [])]
        self._geom = geometry_reader or (lambda hwnd: (0, 0, 0, 0))
        self.result_windows: list[dict] = []
        self.result_info = dict(self.info)

        root = QVBoxLayout(self)
        root.setContentsMargins(38, 4, 0, 4)   # 与 AI 气泡左边缘对齐
        root.setSpacing(0)

        self._body = QFrame()
        self._body.setStyleSheet(
            f"QFrame{{background:{theme.CARD2}; border:1px solid {theme.LINE};"
            f"border-radius:4px;}}")
        b = QVBoxLayout(self._body)
        b.setContentsMargins(12, 10, 12, 10)
        b.setSpacing(6)
        root.addWidget(self._body)

        head = QLabel("确认这次动作作用到哪")
        head.setStyleSheet(
            f"color:{theme.TEXT}; font-size:12px; font-weight:600;")
        b.addWidget(head)

        speed = self.info.get("mouse_speed")
        bits = [
            f"屏幕 {self.info.get('screen')}" if self.info.get("screen") else "",
            f"DPI {self.info.get('dpi')}" if self.info.get("dpi") else "",
            f"鼠标速度 {speed}" if speed is not None else "",
            f"游戏 {self.info.get('game_resolution')}"
            if self.info.get("game_resolution") else "",
        ]
        env = QLabel(" · ".join(x for x in bits if x) or "尚未检测到环境信息")
        env.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        b.addWidget(env)

        advice = self._advice_text()
        self._advice = QLabel(advice)
        self._advice.setWordWrap(True)
        self._advice.setStyleSheet(
            f"color:{theme.WARN if advice.startswith('⚠') else theme.ACCENT};"
            f"font-size:11px;")
        b.addWidget(self._advice)

        self.cb_window = QComboBox()
        self.cb_window.setStyleSheet(
            f"QComboBox{{background:{theme.INSET}; color:{theme.TEXT};"
            f"border:1px solid {theme.LINE}; border-radius:8px; padding:4px 8px;}}")
        self.cb_window.setFixedHeight(26)
        self.cb_window.addItem(i18n.t("全局 · 按屏幕物理像素（分辨率一致时选这个）"), None)
        foreground = str(self.info.get("foreground") or "").lower()
        preselect = 0
        for w in self.windows:
            title = str(w.get("title") or "")
            app = str(w.get("app") or "")
            # 前台名可能是进程名(CS2)而标题是 Counter-Strike 2，两边都match一次
            hay = f"{title} {app}".lower()
            self.cb_window.addItem(i18n.t(f"{app or '窗口'} — {title}"), dict(w))
            if foreground and foreground in hay and not preselect:
                preselect = self.cb_window.count() - 1
        self.cb_window.setCurrentIndex(preselect)
        b.addWidget(self.cb_window)

        # 画面比例/分辨率：坐标点的准不准全靠这两个值。放在确认卡片里
        # 直接问，比让用户钻进设置页填靠谱——绝大多数坐标点偏都是这里空着
        # 却没发现。只有涉及坐标点击的任务才真的需要，但留空也不影响键盘宏。
        asp_row = QHBoxLayout()
        asp_row.setSpacing(6)
        lb_asp = QLabel("游戏画面")
        lb_asp.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        lb_asp.setFixedWidth(56)
        asp_row.addWidget(lb_asp)
        self.ed_res = QLineEdit()
        self.ed_res.setPlaceholderText(i18n.t("分辨率 如 1280x960"))
        self.ed_res.setText(str(self.info.get("game_resolution") or ""))
        self.ed_res.setFixedHeight(24)
        self.ed_res.setStyleSheet(
            f"QLineEdit{{background:{theme.INSET}; color:{theme.TEXT};"
            f"border:1px solid {theme.LINE}; border-radius:8px; padding:0 8px;"
            f"font-size:11px;}}")
        asp_row.addWidget(self.ed_res, 1)
        self.cb_aspect = QComboBox()
        for label in ("比例", "4:3", "16:9", "16:10", "21:9", "5:4", "自定义"):
            self.cb_aspect.addItem(label)
        cur_asp = str(self.info.get("game_aspect") or "").strip()
        idx = self.cb_aspect.findText(cur_asp)
        self.cb_aspect.setCurrentIndex(idx if idx >= 0 else 0)
        self.cb_aspect.setFixedHeight(24)
        self.cb_aspect.setStyleSheet(
            f"QComboBox{{background:{theme.INSET}; color:{theme.TEXT};"
            f"border:1px solid {theme.LINE}; border-radius:8px; padding:0 6px;"
            f"font-size:11px;}}")
        asp_row.addWidget(self.cb_aspect)
        b.addLayout(asp_row)
        self.ed_res.textChanged.connect(self._on_aspect_changed)
        self.cb_aspect.currentTextChanged.connect(self._on_aspect_changed)
        self._aspect_hint = QLabel("")
        self._aspect_hint.setWordWrap(True)
        self._aspect_hint.setStyleSheet(
            f"color:{theme.WARN}; font-size:11px;")
        b.addWidget(self._aspect_hint)
        self._on_aspect_changed()

        self.lb_read = QLabel("")
        self.lb_read.setWordWrap(True)
        self.lb_read.setStyleSheet(f"color:{theme.TEXT3}; font-size:11px;")
        b.addWidget(self.lb_read)

        # 补充需求：确认卡片不只选目标，还能就地补一句想法，
        # 避免用户重新回输入框打一遍、又要重新走一次确认流程。
        self.ed_extra = QPlainTextEdit()
        self.ed_extra.setPlaceholderText(
            "补充需求（可选）：例如 4:3 下坐标按左上角算、只做右键单击，不改其它键")
        self.ed_extra.setFixedHeight(52)
        self.ed_extra.setStyleSheet(
            f"QPlainTextEdit{{background:{theme.INSET}; color:{theme.TEXT};"
            f"border:1px solid {theme.LINE}; border-radius:8px;"
            "font-size:11px; padding:4px 8px;}")
        b.addWidget(self.ed_extra)

        row = QHBoxLayout()
        row.setSpacing(6)
        btn_read = QPushButton("读取窗口信息")
        btn_read.setFixedHeight(24)
        btn_read.setStyleSheet(self._btn_style())
        btn_read.clicked.connect(self._read)
        row.addWidget(btn_read)
        row.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.setFixedHeight(24)
        btn_cancel.setStyleSheet(self._btn_style())
        btn_cancel.clicked.connect(self._cancel)
        row.addWidget(btn_cancel)
        btn_ok = QPushButton("确认并发送")
        btn_ok.setFixedHeight(24)
        btn_ok.setStyleSheet(self._btn_style(primary=True))
        btn_ok.clicked.connect(self._confirm)
        row.addWidget(btn_ok)
        b.addLayout(row)

        self._summary = QLabel()
        self._summary.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:11px; background:transparent;")
        self._summary.hide()
        root.addWidget(self._summary)

    @staticmethod
    def _btn_style(primary: bool = False) -> str:
        if primary:
            return (f"QPushButton{{background:{theme.ACCENT}; color:{theme.ON_ACCENT};"
                    f"border:none; border-radius:8px; padding:0 12px;}}")
        return (f"QPushButton{{background:{theme.INSET}; color:{theme.TEXT2};"
                f"border:1px solid {theme.LINE}; border-radius:8px; padding:0 10px;}}")

    @staticmethod
    def _size(text) -> tuple[int, int] | None:
        m = re.match(r"^\s*(\d+)\s*[xX×]\s*(\d+)", str(text or ""))
        return (int(m.group(1)), int(m.group(2))) if m else None

    def _on_aspect_changed(self) -> None:
        """比例没填时给醒目提醒：这是坐标点偏的第一大原因。"""
        res = self.ed_res.text().strip()
        asp = self.cb_aspect.currentText().strip()
        has_asp = bool(asp and asp not in ("比例", "自定义"))
        if not res or not has_asp:
            self._aspect_hint.setText(i18n.t(
                "⚠ 涉及点屏幕位置时，请填游戏分辨率和比例（如 1280x960 + 4:3）；"
                "不填 AI 只能猜，坐标会点偏。纯键盘操作可忽略。"))
        else:
            self._aspect_hint.setText(
                i18n.t("✓ 已记录画面参数，AI 会按这个比例换算坐标。"))

    def _advice_text(self) -> str:
        screen = self._size(self.info.get("screen"))
        game = self._size(self.info.get("game_resolution"))
        m = re.match(r"^\s*(\d+)\s*,\s*(\d+)\s+(\d+)\s*[xX×]\s*(\d+)",
                     str(self.info.get("game_window") or ""))
        diffs: list[str] = []
        if screen and game and screen != game:
            diffs.append(f"游戏内 {game[0]}x{game[1]} ≠ 屏幕 {screen[0]}x{screen[1]}")
        if screen and m and (int(m.group(3)), int(m.group(4))) != screen:
            diffs.append(f"游戏窗口 {m.group(3)}x{m.group(4)} ≠ 屏幕 {screen[0]}x{screen[1]}")
        if diffs:
            return "⚠ 分辨率不一致：" + "；".join(diffs) + "。建议选具体窗口。"
        return "✓ 分辨率一致（或未填游戏分辨率），全局即可。"

    def _read(self) -> None:
        w = self.cb_window.currentData()
        if not w:
            self.lb_read.setText(i18n.t("全局模式不用读取窗口"))
            return
        x, y, cw, ch = self._geom(int(w.get("handle") or 0))
        if cw <= 0 or ch <= 0:
            self.lb_read.setText(i18n.t("读取失败，窗口可能已经关闭"))
            return
        item = dict(w)
        item["geometry"] = f"{x},{y} {cw}x{ch}"
        self.result_windows = [item]
        self.result_info["windows"] = [item]
        self.result_info["targets"] = [{
            "app": w.get("app"), "title": w.get("title"),
            "geometry": item["geometry"],
        }]
        self.lb_read.setText(i18n.t(f"客户区 {item['geometry']}"))

    def _collapse(self, text: str) -> None:
        self._body.hide()
        self._summary.setText(text)
        self._summary.show()

    def _confirm(self) -> None:
        w = self.cb_window.currentData()
        if w and not self.result_windows:
            self._read()
        if not w:
            self.result_windows = []
            self.result_info.pop("windows", None)
            self.result_info.pop("targets", None)
        # 把卡片里填的画面参数带回给 AI：用户不必去设置页翻，
        # 在这里填了就本轮生效，同时由页面侧写进记忆供后续复用。
        res = self.ed_res.text().strip()
        asp = self.cb_aspect.currentText().strip()
        if res:
            self.result_info["game_resolution"] = res
        if asp and asp not in ("比例", "自定义"):
            self.result_info["game_aspect"] = asp
        label = ("全局" if not self.result_windows else
                 (self.result_windows[0].get("app") or "窗口"))
        extra = self.ed_extra.toPlainText().strip()
        if extra:
            self.result_info["supplement"] = extra
        self._collapse(f"✓ 已确认：{label} · 开始生成"
                       + (f" · 已补充 {len(extra)} 字" if extra else ""))
        self.confirmed.emit({
            "windows": self.result_windows, "info": self.result_info})

    def _cancel(self) -> None:
        self._collapse("已取消 · 想法还留在输入框里")
        self.cancelled.emit()


class ThinkingBubble(QWidget):
    """执行过程时间线：正文段落与带图标的步骤行交错，整体可折叠。

    DeepSeek Harness / WorkBuddy 的形态就是「已完成 8m23s ⌄ + 段落 +
    ☑ 步骤 + 段落」，所以这里不再做分离的步骤框和正文框，
    而是按发生顺序把两者穿插在同一条时间线上。
    """

    def __init__(self, parent=None, started: float = 0.0):
        super().__init__(parent)
        import time as _time
        self._t0 = float(started or _time.time())
        self._stopped = False
        self._paused = False
        self._ended: float | None = None
        self._steps: list[str] = []
        self._chunks: list[str] = []
        self._pending: list[str] = []
        self._last_flush = 0.0
        self._step = 0
        self._rate = ""
        self._phase = "正在连接模型…"
        self._para: QLabel | None = None
        self._reason_chunks: list[str] = []
        self._reason_lb: QLabel | None = None
        self._reason_pending = False
        self._reason_scheduled = False

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 6, 0, 6)
        row.setSpacing(10)
        row.addWidget(ChatAvatar(26), 0, Qt.AlignTop)

        col = QWidget()
        col.setObjectName("AIBubble")
        col.setAttribute(Qt.WA_StyledBackground, True)
        # 同 ChatBubble：执行过程也是一整块文字，必须有自己的底，
        # 否则亮壁纸上「正在生成…」这行字直接飘在画面上。
        col.setStyleSheet(
            f"QWidget#AIBubble{{background:{theme.soft(theme.CARD, 236)};"
            f"border:1px solid {theme.LINE}; border-radius:4px;"
            f"border-top-left-radius:5px;}}"
        )
        v = QVBoxLayout(col)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(3)
        self._v = v

        # 顶部状态行：正在生成 4s ⌄（点一下收起整个过程）
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self._head = QToolButton()
        self._head.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._head.setArrowType(Qt.DownArrow)
        self._head.setCheckable(True)
        self._head.setChecked(True)
        self._head.setCursor(Qt.PointingHandCursor)
        self._head.setStyleSheet(
            f"QToolButton{{background:transparent; border:none;"
            f"color:{theme.ACCENT}; font-size:12px; font-weight:600;"
            "padding:0; text-align:left;}"
            "QToolButton::indicator{width:0; height:0;}"
        )
        self._head.toggled.connect(self._on_head_toggled)
        top.addWidget(self._head, 1)
        self._rate_lb = QLabel("")
        self._rate_lb.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:11px; background:transparent;")
        top.addWidget(self._rate_lb, 0)
        self._dots = QLabel("● ● ●")
        self._dots.setStyleSheet(f"color:{theme.ACCENT}; font-size:12px;")
        top.addWidget(self._dots, 0)
        v.addLayout(top)

        self._body = QWidget()
        self._body.setStyleSheet("background:transparent;")
        self._tl = QVBoxLayout(self._body)
        self._tl.setContentsMargins(0, 2, 0, 2)
        self._tl.setSpacing(7)
        v.addWidget(self._body)

        # 模型思考过程：实时追加、可折叠。DeepSeek/WorkBuddy 那种
        # 「正在生成 + 思考过程 ⌄ + 正文」的形态，用户要的就是看得见。
        self._reason_box = QWidget()
        self._reason_box.setStyleSheet(
            f"QWidget{{background:{theme.INSET};"
            f"border:1px solid {theme.LINE}; border-radius:8px;}}")
        rb = QVBoxLayout(self._reason_box)
        rb.setContentsMargins(10, 6, 10, 6)
        rb.setSpacing(4)
        self._reason_toggle = QToolButton()
        self._reason_toggle.setText(i18n.t("思考过程 · 0 字"))
        self._reason_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._reason_toggle.setArrowType(Qt.DownArrow)
        self._reason_toggle.setCheckable(True)
        self._reason_toggle.setChecked(True)   # 生成中直接展开，用户要边生成边看
        self._reason_toggle.setCursor(Qt.PointingHandCursor)
        self._reason_toggle.setStyleSheet(
            f"QToolButton{{background:transparent; border:none;"
            f"color:{theme.ACCENT}; font-size:11px; padding:0;}}"
            "QToolButton::indicator{width:0; height:0;}")
        self._reason_toggle.toggled.connect(self._on_reason_toggle)
        rb.addWidget(self._reason_toggle)
        self._reason_lb = QLabel("")
        self._reason_lb.setWordWrap(True)
        self._reason_lb.setTextFormat(Qt.RichText)
        self._reason_lb.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:11px; background:transparent;")
        self._reason_lb.setVisible(True)   # 默认展开，思考增量实时可见
        rb.addWidget(self._reason_lb)
        self._reason_box.hide()      # 收到思考内容才出现
        v.addWidget(self._reason_box)

        row.addWidget(col, 1)

        self._head.setText(self._head_text())
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(400)

    def _on_head_toggled(self, on: bool) -> None:
        self._head.setArrowType(Qt.UpArrow if on else Qt.DownArrow)
        self._body.setVisible(on)

    def _on_reason_toggle(self, on: bool) -> None:
        self._reason_toggle.setArrowType(Qt.UpArrow if on else Qt.DownArrow)
        self._reason_lb.setVisible(on)
        if on:
            self._flush_reasoning()

    def append_reasoning(self, chunk: str) -> None:
        """思考内容实时上屏：默认收起只显示字数，点开看全文。"""
        chunk = str(chunk or "")
        if not chunk.strip():
            return
        self._reason_chunks.append(chunk)
        self._reason_pending = True
        self._reason_box.show()
        text = "".join(self._reason_chunks)
        self._reason_toggle.setText(i18n.t(f"思考过程 · {len(text)} 字"))
        # 展开时实时刷新；收起时只攒字数，点开再一次性上屏。
        # 合并 60ms 内的增量：以前每来一个分片就排一个定时器，流式输出时
        # 一秒能排几十个回调、每个都重渲染整段富文本。
        if self._reason_toggle.isChecked() and not self._reason_scheduled:
            self._reason_scheduled = True
            qtguard.after(60, self._flush_reasoning, self)

    def _flush_reasoning(self) -> None:
        self._reason_scheduled = False
        if not self._reason_pending:
            return
        self._reason_pending = False
        text = "".join(self._reason_chunks).strip()
        if text:
            # 思考正文按行分段，和最终气泡里的呈现保持一致
            self._reason_lb.setText(md_to_html(text))

    def _add_line(self, text: str, size: int = 12,
                  color: str | None = None, icon: str = "") -> QLabel:
        label = QLabel((icon + text) if icon else text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.RichText)
        label.setStyleSheet(
            f"color:{color or theme.TEXT2}; font-size:{size}px;"
            "background:transparent;")
        self._tl.addWidget(label)
        return label

    # -- 步骤：☑ 图标行 --------------------------------------------------
    def add_step(self, text: str, at: float | None = None) -> None:
        import time as _time
        text = str(text or "")
        sec = max(0.0, (at or _time.time()) - self._t0)
        self._add_line(f"+{sec:.1f}s  {text}", size=11,
                       color=theme.TEXT3, icon="☑ ")
        self._steps.append(text)
        self._phase = text
        self._para = None          # 步骤之后的正文另起一段，保持交错

    # -- 流式正文：追写到当前段落 ----------------------------------------
    def append_stream(self, text: str) -> None:
        import time as _time
        self._pending.append(str(text or ""))
        self._chunks.append(str(text or ""))
        if _time.monotonic() - self._last_flush >= 0.1:
            self._flush_stream()

    def _flush_stream(self) -> None:
        import time as _time
        if not self._pending:
            return
        self._last_flush = _time.monotonic()
        # 取累计全文：只取增量会把前面的分析抹掉
        text = "".join(self._chunks)
        self._pending = []
        if not text.strip():
            return
        # 模型输出「全部」上屏：以前遇到 ```json 就把后面的动作数组
        # 全吞掉只留一句提示，用户看到的就是几行步骤 + 大片空白。
        # 现在正文和代码块用和最终气泡相同的渲染，增量即时可辨。
        prose, blocks = split_code_blocks(text)
        parts = [md_to_html(prose)]
        parts.extend(_code_block_html(b) for b in blocks)
        if self._para is None:
            self._para = self._add_line("", size=12)
        self._para.setText("".join(parts))

    def reset_stream(self) -> None:
        self._chunks = []
        self._pending = []
        if self._para is not None:
            self._para.setParent(None)
            self._para.deleteLater()
            self._para = None

    def set_rate(self, text: str) -> None:
        self._rate = str(text or "")
        self._rate_lb.setText(self._rate)

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self._head.setText(i18n.t("已暂停 · 点 ▶ 继续") if paused else self._head_text())
        self._dots.setVisible(not paused and not self._stopped)
        if paused:
            self._flush_stream()

    def set_stopped(self, text: str = "已停止") -> None:
        import time as _time
        self._stopped = True
        self._ended = _time.time()          # 冻结用时，秒数不再往上加
        self._flush_stream()
        self._head.setText(i18n.t(
            f"■ {i18n.t(text)} · 用时 {int(max(0, self._ended - self._t0))}s"))
        self._head.setStyleSheet(
            f"QToolButton{{background:transparent; border:none;"
            f"color:{theme.WARN}; font-size:12px; font-weight:600;"
            "padding:0; text-align:left;}"
            "QToolButton::indicator{width:0; height:0;}"
        )
        self._dots.setVisible(False)

    def _head_text(self) -> str:
        import time as _time
        end = self._ended if self._ended is not None else _time.time()
        sec = int(max(0.0, end - self._t0))
        return f"正在生成 {sec}s"

    def _tick(self) -> None:
        if self._paused or self._stopped:
            return                          # 停止/暂停后不再重写状态头与跳点
        self._flush_stream()
        self._flush_reasoning()
        self._head.setText(self._head_text())
        self._step = (self._step + 1) % 3
        self._dots.setText("● " * (self._step + 1) + "○ " * (3 - self._step))

    def stop(self) -> None:
        self._flush_stream()
        self._timer.stop()


# ---------------------------------------------------------------------------
# 对话流
# ---------------------------------------------------------------------------
class ChatStream(QScrollArea):
    """消息列表：自动滚到底，空态显示引导文案。

    气泡上的操作统一在这里转发：页面只要连一次信号，
    历史会话回放出来的气泡和新生成的气泡同样可点。
    """

    copy_clicked = Signal(str)
    retry_clicked = Signal(str)
    save_clicked = Signal(str)
    edit_clicked = Signal(str)
    prompt_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet(
            f"QScrollArea{{background:transparent; border:none;}}"
            # QScrollArea 的 viewport 是独立的 QWidget，默认 palette.base
            # 是 #ffffff 且 autoFillBackground=True。只写 QScrollArea 的
            # background 不会作用到它，壁纸模式下就是整条大白边的根因。
            "QWidget#qt_scrollarea_viewport{background:transparent;}"
            f"QScrollBar:vertical{{background:transparent; width:8px; margin:0;}}"
            f"QScrollBar::handle:vertical{{background:{theme.LINE2}; border-radius:4px;}}"
            f"QScrollBar::add-line, QScrollBar::sub-line{{height:0;}}"
        )
        vp = self.viewport()
        vp.setObjectName("qt_scrollarea_viewport")
        vp.setAutoFillBackground(False)
        vp.setAttribute(Qt.WA_StyledBackground, True)
        from PySide6.QtGui import QPalette
        pal = vp.palette()
        pal.setColor(QPalette.Base, Qt.transparent)
        pal.setColor(QPalette.Window, Qt.transparent)
        vp.setPalette(pal)
        self._holder = QWidget()
        self._holder.setStyleSheet("background:transparent;")
        self._lay = QVBoxLayout(self._holder)
        self._lay.setContentsMargins(18, 12, 18, 10)
        self._lay.setSpacing(4)
        # 让 holder 的尺寸严格等于 layout 算出来的内容尺寸：
        # QScrollArea(widgetResizable=True) 会照这个尺寸给滚动范围，
        # 不再需要手工 setMinimumHeight，也就不会多出空白或压扁气泡。
        self._lay.setSizeConstraint(QLayout.SetMinAndMaxSize)
        # 空状态：上下各留一条弹性空白，欢迎语垂直居中
        self._lay.addStretch(1)
        self._empty = self._make_empty()
        self._lay.addWidget(self._empty)
        self._lay.addStretch(1)
        self.setWidgetResizable(True)
        self.setWidget(self._holder)
        self._thinking: ThinkingBubble | None = None
        self._measuring = False
        # 还原长会话时逐条 add_message 每次都锁高 + 滚底，56 条消息要 2 秒；
        # bulk 模式下先静默插入，最后统一收尾一次。
        self._bulk = False
        self._applying = False
        self._fitted = False
        # 宽度变化会连着来好几次 resize，每次立刻重排 56 条消息太贵；
        # 合并成一次，50ms 后再量。
        self._relock = QTimer(self)
        self._relock.setSingleShot(True)
        self._relock.setInterval(50)
        self._relock.timeout.connect(self._apply_min_height)
        # 滚底跟随用一个成员定时器节流：流式输出时 append_stream 每来一个
        # 分片都会调用 _scroll_bottom，以前每次都新建 5 个 singleShot，
        # 一秒能堆出上百个回调；现在只在末尾追几次，滚轮也更跟手。
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setSingleShot(True)
        self._scroll_timer.timeout.connect(self._on_scroll_timer)
        self._scroll_follow = 0
        self._lock_at = 0.0
        self._lock_armed = False
        # 定高收敛：富文本折行是异步的，撑开→收紧要跑几轮才稳定；中文比英文
        # 折行更多、轮数不定。用独立成员定时器反复量到高度连续几次不变为止，
        # 不受 _lock_height 的 80ms 节流影响（长会话尤其不能被节流掐断）。
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.timeout.connect(self._on_settle)
        self._settle_left = 0
        self._settle_same = 0
        self._settle_last = -1

    # -- 增删 -------------------------------------------------------------
    def begin_bulk(self) -> None:
        self._bulk = True

    def end_bulk(self, scroll: bool = True) -> None:
        self._bulk = False
        self._lock_height()
        if scroll:
            self._scroll_bottom()

    def add_message(self, role: str, text: str, meta: str = "",
                    elapsed: str = "", context: list[str] | None = None,
                    steps: list[str] | None = None,
                    usage: dict | None = None,
                    reasoning: str = "",
                    index: int | None = None) -> ChatBubble:
        self._clear_empty()
        bubble = ChatBubble(role, text, meta, elapsed=elapsed,
                            context=context, steps=steps,
                            usage=usage, reasoning=reasoning)
        bubble.copy_clicked.connect(self.copy_clicked)
        bubble.retry_clicked.connect(self.retry_clicked)
        bubble.save_clicked.connect(self.save_clicked)
        bubble.edit_clicked.connect(self.edit_clicked)
        if index is None:
            # 插到 stretch 之前，保持底部弹性
            self._lay.insertWidget(self._lay.count() - 1, bubble)
        else:
            self._lay.insertWidget(index, bubble)
        # 页面在隐藏状态下构建时，新加的控件默认是 hidden，布局会把它们
        # 全部堆在 (0,0)——表现为「滚动条很长、内容全空」。显式 show 一次。
        bubble.show()
        self._fitted = False        # 有新内容，重新走一遍「撑开→收缩」
        if not self._bulk:
            self._lock_height()
            self._scroll_bottom()
        return bubble

    def add_confirm_card(self, info=None, windows=None,
                         geometry_reader=None) -> ChatConfirmCard:
        """在对话流里插入目标确认卡片，返回它给页面连接信号。"""
        self._clear_empty()
        card = ChatConfirmCard(info, windows, geometry_reader)
        self._lay.insertWidget(self._lay.count() - 1, card)
        self._lock_height()
        self._scroll_bottom()
        return card

    def add_thinking(self, started: float = 0.0) -> None:
        self._clear_empty()
        self.remove_thinking()
        self._thinking = ThinkingBubble(started=started)
        self._lay.insertWidget(self._lay.count() - 1, self._thinking)
        self._lock_height()
        self._scroll_bottom()

    def add_step(self, text: str, at: float | None = None) -> None:
        """把已发生的执行步骤写进思考占位。"""
        if self._thinking is not None:
            self._thinking.add_step(text, at=at)
            self._lock_height()
            self._scroll_bottom()

    def append_reasoning(self, chunk: str) -> None:
        """思考内容实时写进生成中的可折叠块。"""
        if self._thinking is not None:
            self._thinking.append_reasoning(chunk)
            self._lock_height()
            self._scroll_bottom()

    def append_stream(self, text: str) -> None:
        """模型正在生成的文字实时上屏。"""
        if self._thinking is not None:
            self._thinking.append_stream(text)
            self._scroll_bottom()

    def reset_stream(self) -> None:
        if self._thinking is not None:
            self._thinking.reset_stream()

    def set_stream_rate(self, text: str) -> None:
        if self._thinking is not None:
            self._thinking.set_rate(text)

    def set_thinking_paused(self, paused: bool) -> None:
        if self._thinking is not None:
            self._thinking.set_paused(paused)

    def stop_thinking(self, text: str = "已停止") -> None:
        if self._thinking is not None:
            self._thinking.set_stopped(text)
            self._lock_height()

    def remove_thinking(self) -> None:
        if self._thinking is not None:
            self._thinking.stop()
            self._lay.removeWidget(self._thinking)
            self._thinking.deleteLater()
            self._thinking = None
            # 思考块被撤掉后内容高度骤减，滚动条位置会让正文跑到
            # 视口上方，用户得手动往上滑才能看到刚生成的结果。
            # 这里立刻重新量高度并回到最新消息。
            self._lock_height()
            self._scroll_bottom()

    def clear(self) -> None:
        """清空对话流。

        用 deleteLater() 时旧气泡要等事件循环才真的销毁，
        切页/换肤重建后紧接着 add_message 会看到重复消息。
        这里同步销毁，保证 clear 后立即干净。
        """
        self.remove_thinking()
        # 旧会话可能有几万像素高，先归零；否则清空后到重新量高度
        # 之间滚动条仍按旧高度算，视图会停在空白区。
        self._holder.setMinimumHeight(0)
        self._fitted = False
        while self._lay.count() > 1:
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        # 保留末尾弹性空白，再补一条前置弹性把欢迎语夹在中间
        self._lay.insertStretch(0, 1)
        self._empty = self._make_empty()
        self._lay.insertWidget(1, self._empty)
        self._lock_height()

    # -- 内部 -------------------------------------------------------------
    def _make_empty(self) -> QWidget:
        """空态：品牌照片 + 宋体主句 + 三个可以直接点的示例。"""
        from .widgets import BrandLogo
        box = QWidget()
        box.setStyleSheet("background:transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 24, 0, 24)
        v.setSpacing(10)
        v.addStretch(1)

        ico = BrandLogo(48)
        title = QLabel(i18n.t("今天帮你做些什么？"))
        title.setAlignment(Qt.AlignCenter)
        title.setWordWrap(True)
        title.setStyleSheet(
            f"color:{theme.TEXT}; font-family:{theme.DISPLAY};"
            "font-size:24px; font-weight:600; background:transparent;")
        sub = QLabel(i18n.t("写一句想法，AI 会把它变成能直接回放的宏。"))
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        sub.setStyleSheet(
            f"color:{theme.TEXT3}; font-size:13px; background:transparent;")
        v.addWidget(ico, 0, Qt.AlignHCenter)
        v.addWidget(title)
        v.addWidget(sub)
        chips = QHBoxLayout()
        chips.setContentsMargins(0, 8, 0, 0)
        chips.setSpacing(8)
        chips.addStretch(1)
        for label, prompt in (
            ("连点打卡", "在屏幕中央的按钮上每 100 毫秒点击一次，共 20 次"),
            ("游戏压枪", "按住鼠标左键，同时向下小幅移动鼠标做压枪宏"),
            ("回车确认", "等待 1 秒后按回车键"),
        ):
            b = QPushButton(i18n.t(label))
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(32)
            b.setStyleSheet(
                f"QPushButton{{background:{theme.CARD}; color:{theme.TEXT2};"
                f"border:1px solid {theme.LINE}; border-radius:4px;"
                "padding:0 14px; font-size:12px;}"
                f"QPushButton:hover{{background:{theme.INSET}; color:{theme.TEXT};"
                f"border-color:{theme.LINE2};}}"
            )
            b.clicked.connect(lambda _c=False, p=prompt: self.prompt_clicked.emit(p))
            chips.addWidget(b)
        chips.addStretch(1)
        v.addLayout(chips)
        v.addStretch(1)
        return box

    def _clear_empty(self) -> None:
        if self._empty is not None:
            self._lay.removeWidget(self._empty)
            self._empty.deleteLater()
            self._empty = None
        # 顺手摘掉空态的前置弹性空白，让消息从顶部开始排
        if self._lay.count() > 0:
            first = self._lay.itemAt(0)
            if first is not None and first.spacerItem() is not None:
                self._lay.takeAt(0)

    def _lock_height(self) -> None:
        """把内容高度锁成 holder 的最小高度。

        `setWidgetResizable(True)` 会把 holder 强行拉成 viewport 高度；
        内容比 viewport 高时，Qt 会「压扁」而不是「滚动」，
        结果就是代码块被裁、底部状态行压在消息上。
        这里显式给出最小高度，超出部分才会变成滚动条。

        正文控件是等宽排版后才知道确切高度的（宽度变了要重新折行），
        所以要多量几次，等布局稳定。
        """
        # 用一次性定时器而不是成员 QTimer：setMinimumHeight 引起的内部
        # resize 会不断重置成员定时器，导致它永远不到期。
        # 走 qtguard：页面重建后旧的 ChatStream 已销毁，
        # 残留的定时器回调不能再去访问已释放的 C++ 对象。
        # 流式输出期间 add_step / append_reasoning 会高频调用本函数：
        # 80ms 内只排一轮测量，避免几十个重复的布局重算。
        import time as _time
        now = _time.monotonic()
        if self._lock_armed and now - self._lock_at < 0.08:
            return
        self._lock_armed = True
        self._lock_at = now
        for delay in (0, 60, 180):
            qtguard.after(delay, self._apply_min_height, self)
        # 启动收敛循环：最多 20 轮，每轮 40ms，连续 3 轮高度不变就提前收工。
        # 用它兜住「最后一批气泡在三轮定时之后才加进来」的情况。
        self._settle_left = 20
        self._settle_same = 0
        self._settle_last = -1
        self._settle_timer.start(40)

    def _apply_min_height(self) -> None:
        """两段式定高：先撑开，再按真实底边收紧。

        1) holder 太矮时，气泡会被压扁，读到的几何全是 0，所以先用
           sizeHint 之和把它撑到足够高；
        2) 展开后再取「最后一个气泡的底边」收紧，去掉 tail 空白
           （sizeHint 之和通常比真实内容多出 1000+ 像素，滚到底部
           就是用户截图里那条大空带）。
        """
        if self._measuring:
            return
        self._measuring = True
        try:
            self._lay.activate()
            margins = self._lay.contentsMargins()
            counts = 0
            hint_total = margins.top() + margins.bottom()
            for i in range(self._lay.count()):
                w = self._lay.itemAt(i).widget()
                if w is None:
                    continue
                counts += 1
                hint_total += w.sizeHint().height()
            if counts <= 0:
                return
            hint_total += self._lay.spacing() * (counts - 1)

            if not getattr(self, "_fitted", False):
                if self._holder.minimumHeight() + 4 < hint_total:
                    # 还没撑开：先给足空间，下一轮再量真实底边
                    self._applying = True
                    try:
                        self._holder.setMinimumHeight(hint_total)
                        self._holder.resize(self._holder.width(), hint_total)
                    finally:
                        self._applying = False
                    # 撑开后由 _settle 收敛循环保证后面还有「收紧」轮。
                    return
                # 已撑开，进入精确收缩阶段；之后不再回退去撑开
                self._fitted = True

            bottom = 0
            for i in range(self._lay.count()):
                w = self._lay.itemAt(i).widget()
                if w is None:
                    continue
                bottom = max(bottom, w.y() + w.height())
            if bottom <= 0:
                return
            needed = bottom + margins.bottom()
            self._layout_width = self.viewport().width()
            if abs(needed - self._holder.height()) > 1:
                self._applying = True
                try:
                    # 只改 minimumHeight 不会让 QScrollArea 把 widget 缩回去，
                    # 底部依旧留着 1000+ 空白；这里直接把 holder 尺寸压到内容高。
                    self._holder.setMinimumHeight(needed)
                    self._holder.resize(self._holder.width(), needed)
                finally:
                    self._applying = False
        finally:
            self._measuring = False

    def _on_settle(self) -> None:
        """定高收敛循环：量到 holder 高度稳定，或到达轮数上限。"""
        if self._settle_left <= 0:
            return
        self._apply_min_height()
        if self._settle_left <= 0:
            return
        h = self._holder.minimumHeight()
        if h == self._settle_last:
            self._settle_same += 1
        else:
            self._settle_same = 0
        self._settle_last = h
        self._settle_left -= 1
        # 连续 3 轮高度不变 = 已收敛；否则继续量。滚底跟随在 _scroll_timer
        # 里也在跑，高度定下来后它会停到真正的底部。
        if self._settle_same < 3:
            self._settle_timer.start(40)

    def resizeEvent(self, event) -> None:   # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        if getattr(self, "_applying", False):
            return                       # 自己写高度引起的 resize，不用重算
        # 只有宽度变化才会让正文重新折行；切页时窗口高度变化不该触发
        # 整页（56 条气泡）重排，否则切回 AI 页要卡 300ms。
        width = self.viewport().width()
        if width == getattr(self, "_layout_width", -1):
            return
        self._lock_height()

    def _scroll_bottom(self) -> None:
        # 必须每次现取滚动条：holder 高度是延迟写回的，缓存旧 bar
        # 的 maximum 会把视图停在半路，用户就得自己往上滑找正文。
        try:
            bar = self.verticalScrollBar()
            bar.setValue(bar.maximum())
        except RuntimeError:
            return
        # 正文折行 / 思考块展开都要等布局算完：用一个单发定时器在
        # 40~900ms 内追几次，既保证停在底部，又不会堆出成百上千个回调。
        self._scroll_follow = 5
        self._scroll_timer.start(40)

    def _on_scroll_timer(self) -> None:
        try:
            bar = self.verticalScrollBar()
            bar.setValue(bar.maximum())
        except RuntimeError:
            return
        if self._scroll_follow > 0:
            self._scroll_follow -= 1
            # 越往后间隔越长：40 → 90 → 160 → 240 → 300ms
            self._scroll_timer.start(60 + (5 - self._scroll_follow) * 60)


# ---------------------------------------------------------------------------
# 输入区
# ---------------------------------------------------------------------------
class ChatComposer(QWidget):
    """底部输入区：占位文案带 @ / 提示，工具行含模型、屏幕开关与发送按钮。"""

    send_clicked = Signal()
    stop_clicked = Signal()
    pause_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ChatComposer")
        self._busy = False
        self._paused = False
        # 用 WA_StyledBackground + 只给自己加背景：
        # 直接 setStyleSheet 会把规则传给所有子控件，
        # 反而把下拉框、按钮的样式一起覆盖掉。
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._apply_panel_style()
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 12, 10)
        v.setSpacing(8)

        # 占位提示不能用 QPlainTextEdit 自带的 placeholderText：
        # 中文输入法组合期间文档还是空的，原生占位会和正在输入的拼音重叠，
        # 用户看到的就是「今天帮你…」被压在输入文字下面。
        # 改成独立浮层直接显隐：不挂常驻透明度位图，中文笔画不发虚，
        # 一开始输入（含 IME 预编辑）立即隐藏。
        self._editor_host = QWidget()
        self._editor_host.setStyleSheet("background:transparent;")
        host_lay = QHBoxLayout(self._editor_host)
        host_lay.setContentsMargins(0, 0, 0, 0)
        host_lay.setSpacing(0)
        self.editor = QPlainTextEdit()
        # 高度贴着内容走：1~4 行，超过就内部滚动
        self.editor.setFixedHeight(44)
        self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.editor.setStyleSheet(
            f"QPlainTextEdit{{background:transparent; color:{theme.TEXT};"
            "border:none; font-family:" + theme.FONT + "; font-size:14px; padding:0;}"
        )
        host_lay.addWidget(self.editor)

        self._hint = QLabel(
            "今天帮你做些什么？@ 添加上下文，/ 调用技能与指令",
            self._editor_host)
        # 完整文案单独存一份：宽度不够时会截断显示，
        # 若直接读 QLabel.text() 会被当成新原文，越截越短。
        # _hint_zh 是中文原文 —— i18n.t() 是单向的，切回中文时要靠它还原。
        self._hint_zh = self._hint.text()
        self._hint_full = self._hint.text()
        self._hint_shown = self._hint.text()
        # 占位浮层有自己的翻译通道（见 translate_hint）：
        # 它可能被截断显示，直接按 QLabel.text() 查词典会翻不出来。
        self._hint.setProperty("_ox_no_i18n", True)
        self._hint.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._hint.setStyleSheet(
            f"color:{theme.TEXT3}; background:transparent; font-family:"
            + theme.FONT + "; font-size:14px; padding:0 2px;")
        self._hint_visible = True
        self.editor.installEventFilter(self)
        v.addWidget(self._editor_host)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        self.btn_context = QPushButton("+")
        self.btn_context.setFixedSize(32, 32)
        self.btn_context.setCursor(Qt.PointingHandCursor)
        self.btn_context.setToolTip(i18n.t("添加上下文：选择要操作的目标窗口"))
        self.btn_context.setStyleSheet(
            f"QPushButton{{background:{theme.CARD2}; color:{theme.TEXT2};"
            f"border:1px solid {theme.LINE2}; border-radius:8px; font-size:17px;"
            "padding:0 0 3px 0;}"
            f"QPushButton:hover{{color:{theme.TEXT}; background:{theme.HOVER};"
            f"border-color:{theme.LINE2};}}"
        )
        row.addWidget(self.btn_context)

        # skill / 模型 / 模板：外部注入到这里，紧贴输入框
        self.left_slot = QWidget()
        self.left_slot.setStyleSheet("background:transparent;")
        self.left_lay = QHBoxLayout(self.left_slot)
        self.left_lay.setContentsMargins(0, 0, 0, 0)
        self.left_lay.setSpacing(6)
        row.addWidget(self.left_slot, 1)

        row.addStretch(0)

        self.btn_screen = QPushButton("屏幕")
        self.btn_screen.setCheckable(True)
        self.btn_screen.setFixedHeight(30)
        self.btn_screen.setCursor(Qt.PointingHandCursor)
        self.btn_screen.setToolTip(i18n.t("把当前屏幕截图一起发给模型"))
        self.btn_screen.setStyleSheet(
            f"QPushButton{{background:{theme.CARD2}; color:{theme.TEXT2};"
            f"border:1px solid {theme.LINE}; border-radius:8px; padding:0 12px;"
            "font-size:12px;}"
            f"QPushButton:hover{{color:{theme.TEXT}; background:{theme.HOVER};}}"
            f"QPushButton:checked{{background:{theme.ACCENT_SOFT};"
            f"color:{theme.TEXT}; border-color:{theme.ACCENT}; font-weight:600;}}"
        )
        row.addWidget(self.btn_screen)

        self.btn_send = QPushButton(i18n.t("发送"))
        self.btn_send.setFixedHeight(32)
        self.btn_send.setMinimumWidth(58)
        self.btn_send.setCursor(Qt.PointingHandCursor)
        self.btn_send.setToolTip(i18n.t("发送（Ctrl+回车）"))
        self._apply_send_style()
        # 暂停按钮只在生成中出现；发送按钮在生成中变成「停止」
        self.btn_pause = QPushButton(i18n.t("暂停"))
        self.btn_pause.setFixedHeight(30)
        self.btn_pause.setMinimumWidth(52)
        self.btn_pause.setVisible(False)
        self.btn_pause.setCursor(Qt.PointingHandCursor)
        self.btn_pause.setStyleSheet(
            f"QPushButton{{background:{theme.INSET}; color:{theme.TEXT2};"
            f"border:1px solid {theme.LINE2}; border-radius:8px; font-size:12px; padding:0 10px;}}"
            f"QPushButton:hover{{background:{theme.HOVER}; color:{theme.TEXT};}}"
        )
        self.btn_pause.clicked.connect(self._on_pause)
        row.addWidget(self.btn_pause)

        self.btn_send.clicked.connect(self._on_send_clicked)
        row.addWidget(self.btn_send)

        v.addLayout(row)

        # 用量条：参考 deepseek-harness 输入框下面那行
        # 「几轮几步 · tok/s　108K tok · 缓存命中 3%　上下文 5%」
        self.lb_usage = QLabel("")
        self.lb_usage.setObjectName("UsageBar")
        self.lb_usage.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lb_usage.setStyleSheet(
            f"color:{theme.TEXT2}; font-size:11px; background:transparent;"
            "padding:1px 2px 0 2px;")
        # 英文的 This turn / Elapsed 比中文长得多，不换行会被右边直接裁掉
        self.lb_usage.setWordWrap(True)
        self.lb_usage.setMinimumWidth(0)
        self.lb_usage.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lb_usage.setVisible(False)
        v.addWidget(self.lb_usage)

        # 输入内容变多时把输入框拉高（1~4 行），参考 DeepSeek 的手感
        self.editor.textChanged.connect(self._on_editor_changed)
        self._ime_composing = False
        self._auto_grow()
        qtguard.after(0, self._position_hint, self)

    def _position_hint(self) -> None:
        """占位浮层跟着编辑框走，输入框变高也贴着左上角。

        宽度不够时按 elidedText 截断（尾部加省略号），而不是让文字
        硬切在半个字符上 —— 窗口拉窄时英文提示会明显放不下。
        """
        if not (hasattr(self, "_hint") and hasattr(self, "editor")):
            return
        w = max(0, self.editor.width() - 4)
        self._hint.setGeometry(2, 0, w, self.editor.height())
        # 放不下就截断。
        # _hint_full 始终是「完整文案」，_hint_shown 是「当前显示的那一截」。
        # label 上的 text 若与 _hint_shown 不同，说明被外部改过（i18n 翻译），
        # 这时才把 label 上的内容当作新的完整文案 —— 否则会跟 translate_hint
        # 互相覆盖：翻译写入 _hint_full 后，这里又把旧的中文 label 文本写回去。
        cur = self._hint.text()
        if cur != getattr(self, "_hint_shown", None) and \
                cur != getattr(self, "_hint_full", None) and \
                cur != getattr(self, "_hint_zh", None):
            self._hint_full = cur
        full = getattr(self, "_hint_full", cur)
        fm = QFontMetrics(self._hint.font())
        if w > 8 and fm.horizontalAdvance(full) > w:
            shown = fm.elidedText(full, Qt.ElideRight, w)
        else:
            shown = full
        self._hint.setText(shown)
        self._hint_shown = shown
        if shown != full:
            self._hint.setToolTip(full)    # 截断了就把完整文案放进 tooltip

    def translate_hint(self) -> None:
        """按当前语言更新占位文案（翻译入口专用）。

        占位浮层显示的可能是截断文本，不能靠 QLabel.text() 反查词典，
        所以这里始终用完整文案 _hint_full 翻译，翻译完再按宽度重新排版。

        i18n.t() 是单向的（中文 → 英文），英文串翻不回中文。
        所以中文模式要**回到原始文案** _hint_zh，而不是拿英文去查词典。
        """
        zh = getattr(self, "_hint_zh", "") or getattr(self, "_hint_full", "")
        if not zh:
            return
        full = zh if not i18n.is_en() else i18n.t(zh)
        self._hint_full = full
        # 同步把 label 也换掉：_position_hint 只在 label 文本与
        # _hint_full 都对不上时才会覆盖，两者一致最稳妥。
        self._hint.setText(full)
        self._hint_shown = None       # 强制下次定位重新算截断
        self._position_hint()

    def _set_hint_visible(self, visible: bool) -> None:
        """直接显隐占位提示：输入法预编辑和文本变化都即时生效，不发虚。"""
        if self._hint_visible == bool(visible):
            return
        self._hint_visible = bool(visible)
        self._hint.setVisible(bool(visible))

    def eventFilter(self, obj, event) -> bool:
        # 中文输入法组合期间文档还是空的，textChanged 不会触发；
        # 必须监听输入事件，否则拼音会压在占位文字上。
        if obj is self.editor and event.type() == QEvent.InputMethod:
            # PySide6 的接口名是 preeditString（小写 d），写成 preEditString
            # 会永远取不到值——之前 IME 打字不淡出就是栽在这里。
            pre = str(getattr(event, "preeditString", lambda: "")() or "")
            commit = str(getattr(event, "commitString", lambda: "")() or "")
            if pre:
                self._ime_composing = True
                self._set_hint_visible(False)
            elif commit:
                self._ime_composing = False
                self._set_hint_visible(False)
            elif self._ime_composing:
                # 输入法取消了组合（如按 Esc）
                self._ime_composing = False
                if not self.editor.toPlainText():
                    self._set_hint_visible(True)
            elif self.editor.toPlainText():
                self._set_hint_visible(False)
        elif obj is self.editor and event.type() == QEvent.Resize:
            qtguard.after(0, self._position_hint, self)
        return super().eventFilter(obj, event)

    def _on_editor_changed(self) -> None:
        self._auto_grow()
        has_text = bool(self.editor.toPlainText())
        # 已有文字（含程序回填的历史输入）时直接隐去占位，绝不与正文叠字。
        if has_text or self._ime_composing:
            self._hint_visible = False
            self._hint.setVisible(False)
        else:
            self._set_hint_visible(True)

    def _auto_grow(self) -> None:
        """按行数调整输入框高度：1~4 行，超出内部滚动。"""
        width = max(120, self.editor.viewport().width())
        doc = self.editor.document()
        doc.setTextWidth(width)
        # 用文档真实高度而不是数换行符：长句自动折行时也能长高，
        # 否则输入框里会冒出半截滚动条。
        height = int(min(112, max(40, doc.size().height() + 12)))
        old = self.editor.height()
        self.editor.setFixedHeight(height)
        if old != self.editor.height():
            QTimer.singleShot(0, self._position_hint)

    def resizeEvent(self, event) -> None:    # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        qtguard.after(0, self._position_hint, self)

    def _apply_panel_style(self) -> None:
        """给输入面板本身上色（不影响子控件）。"""
        self.setStyleSheet(
            f"QWidget#ChatComposer{{background:{theme.CARD2};"
            f"border:1px solid {theme.LINE2}; border-radius:4px;}}"
        )
    def text(self) -> str:
        return self.editor.toPlainText().strip()

    # ------------------------------------------------------------------
    def set_usage(self, stats: dict | None) -> None:
        """刷新底部用量条；没有数据就整行隐藏，不占地方也不显示假 0。"""
        lb = getattr(self, "lb_usage", None)
        if lb is None:
            return
        if not isinstance(stats, dict):
            lb.setVisible(False)
            return
        total = _as_int(stats.get("total"))
        turns = _as_int(stats.get("turns"))
        if total <= 0 and turns <= 0:
            lb.setVisible(False)
            return

        steps = _as_int(stats.get("steps"))
        speed = float(stats.get("speed") or 0)
        prompt = _as_int(stats.get("prompt"))
        completion = _as_int(stats.get("completion"))
        cached = _as_int(stats.get("cached"))
        window = _as_int(stats.get("window"))
        last_prompt = _as_int(stats.get("last_prompt")) or prompt

        en = i18n.is_en()
        parts: list[str] = []
        head = []
        if turns:
            head.append(f"{turns} turns" if en else f"{turns} 轮")
        if steps:
            head.append(f"{steps} steps" if en else f"{steps} 步")
        if speed > 0:
            head.append(f"{speed:.0f} tok/s")
        if head:
            parts.append("⟳ " + " ".join(head))
        tok = f"{_fmt_tokens(total)} tok"
        if prompt > 0:
            pct = round(cached * 100 / prompt)
            tok += f" · Cache Hit {pct}%" if en else f" · 缓存命中 {pct}%"
        parts.append(tok)
        if window > 0 and last_prompt > 0:
            pct = min(100, round(last_prompt * 100 / window))
            parts.append(f"Context {pct}%" if en else f"上下文 {pct}%")

        lb.setText("    ".join(parts))
        if en:
            lb.setToolTip(
                f"Total: prompt {prompt:,} tok · output {completion:,} tok"
                f" · cached {cached:,} tok\n"
                f"Context estimated at {window:,} tok; display only, no generation limit"
            )
        else:
            lb.setToolTip(
                f"累计：提示 {prompt:,} tok · 输出 {completion:,} tok"
                f" · 缓存命中 {cached:,} tok\n"
                f"上下文按 {window:,} tok 估算；仅为显示，不限制生成长度"
            )
        lb.setVisible(True)

    def set_text(self, text: str) -> None:
        self.editor.setPlainText(text)

    def _on_send_clicked(self) -> None:
        if self._busy:
            self.stop_clicked.emit()
        else:
            self.send_clicked.emit()

    def _on_pause(self) -> None:
        paused = not getattr(self, "_paused", False)
        self._paused = paused
        # 这两个 label 是运行时改的，控件树遍历的时机对不上，直接取译文
        self.btn_pause.setText(i18n.t("继续" if paused else "暂停"))
        self.btn_pause.setToolTip(
            i18n.t("继续生成" if paused else "暂停生成"))
        self.pause_toggled.emit(paused)

    def _apply_send_style(self) -> None:
        """发送键：空闲为青柠主控面，生成中原位变成实心珊瑚停止键。"""
        busy = bool(getattr(self, "_busy", False))
        if busy:
            bg = theme.DANGER
            fg = "#1D0F0B" if QColor(bg).lightnessF() > 0.55 else "#FFFFFF"
            edge = bg
        else:
            bg, fg, edge = theme.ACCENT, theme.ON_ACCENT, theme.ACCENT_D
        hov = QColor(bg).lighter(112).name()
        self.btn_send.setStyleSheet(
            f"QPushButton{{background:{bg}; color:{fg}; border:1px solid {edge};"
            "border-radius:8px; font-size:12px; font-weight:600; padding:0 10px;}"
            f"QPushButton:hover{{background:{hov}; border-color:{hov};}}"
            f"QPushButton:disabled{{background:{theme.INSET}; color:{theme.TEXT3};"
            f"border-color:{theme.LINE};}}"
        )

    def set_busy(self, busy: bool, paused: bool = False) -> None:
        """生成中：发送键变停止键，旁边出现暂停/继续键。"""
        self._busy = bool(busy)
        self._paused = bool(paused) if busy else False
        self.btn_pause.setVisible(bool(busy))
        self.btn_pause.setText(i18n.t("继续" if self._paused else "暂停"))
        self.btn_pause.setToolTip(
            i18n.t("继续生成" if self._paused else "暂停生成"))
        self.btn_send.setEnabled(True)
        self._apply_send_style()
        self.btn_send.setText(i18n.t("停止" if busy else "发送"))
        self.btn_send.setToolTip(i18n.t(
            "停止生成" if busy else "发送（Ctrl+回车）"))

    def set_send_enabled(self, on: bool, reason: str = "") -> None:
        """空闲态的发送按钮；生成中的停止态由 set_busy 管。"""
        if getattr(self, "_busy", False):
            return
        self.btn_send.setEnabled(bool(on))
        self.btn_send.setText(i18n.t("发送"))
        self.btn_send.setToolTip(
            i18n.t("发送（Ctrl+回车）") if on
            else i18n.t(f"暂不可发送：{i18n.t(reason)}"))
