# -*- coding: utf-8 -*-
"""宏录制与回放。

录制：全局监听鼠标/键盘，把动作压成一条带时间戳的事件流（t 为毫秒）。
回放：按时间戳重放，支持倍速、循环、循环间隙、去掉开头的空白等待。

事件的键都取一个字母，是为了让存盘 JSON 尽量小：
    {"t": 120, "k": "m", "x": 10, "y": 20}                 移动
    {"t": 200, "k": "c", "x": 10, "y": 20, "b": "left", "p": 1}  点击/松开
    {"t": 300, "k": "s", "x": 10, "y": 20, "dx": 0, "dy": -1}    滚轮
    {"t": 400, "k": "k", "key": "a", "p": 1}                键盘
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal
from pynput.keyboard import Controller as KeyboardController
from pynput.keyboard import Key, KeyCode
from pynput.keyboard import Listener as KeyboardListener
from pynput.mouse import Button
from pynput.mouse import Controller as MouseController
from pynput.mouse import Listener as MouseListener

from .keys import KeyBind, from_keyboard_key, from_mouse_button
from . import winput

MAX_EVENTS = 60000


def _relative_move(dx: int, dy: int) -> bool:
    """可被测试替换的真相对移动注入点（全局模式 r 事件专用）。"""
    return winput.relative_move(dx, dy)


def _absolute_move(x: int, y: int) -> bool:
    """可被测试替换的绝对定位注入点（回放前给相对轨迹重锚用）。"""
    return winput.absolute_move(x, y)


@dataclass
class RecordOptions:
    keyboard: bool = True
    mouse_clicks: bool = True
    mouse_moves: bool = False
    move_sample_ms: int = 20


def key_to_str(key) -> str:
    if isinstance(key, KeyCode):
        if key.char:
            return key.char
        if key.vk is not None:
            return f"vk{key.vk}"
        return ""
    return getattr(key, "name", "")


def str_to_key(text: str):
    if not text:
        return None
    if text.startswith("vk"):
        try:
            return KeyCode(vk=int(text[2:]))
        except ValueError:
            return None
    if len(text) == 1:
        return KeyCode.from_char(text)
    return getattr(Key, text, None)


# ---------------------------------------------------------------------------
# 回放预处理：范围过滤 / 长按压短 / 轨迹重锚
# ---------------------------------------------------------------------------
# 录制范围与回放范围是两回事：录的时候可能开了鼠标点击（要抓开火），
# 回放时却只想看鼠标移动（压枪轨迹）。所以过滤放在回放侧，不改已保存的脚本。
PLAY_SCOPE_ALL = ("keyboard", "clicks", "moves")


def _scope_of(ev: dict) -> str:
    """一条事件属于回放范围里的哪一类。w 是切窗导航，永远放行。"""
    k = str(ev.get("k", "")).lower()
    if k == "k":
        return "keyboard"
    if k in ("c", "s"):
        return "clicks"
    if k in ("m", "r"):
        return "moves"
    return "nav"                       # w 等导航事件不参与过滤


def filter_events(events: list[dict], kinds: set[str] | None = None,
                  tap_ms: int = 0) -> list[dict]:
    """按回放范围过滤 + 把长按压成短按。

    kinds=None 表示全放行（保持原行为）。tap_ms<=0 表示不改按压时长。
    过滤后要保持 t 单调：直接保留原 t，跳过的不留空档——等待由剩余事件的
    t 差值表达，这样节奏不会被"被过滤掉的那一下"拖慢。
    """
    out: list[dict] = []
    for ev in events:
        if kinds is not None:
            scope = _scope_of(ev)
            if scope != "nav" and scope not in kinds:
                continue
        out.append(dict(ev))

    if tap_ms > 0:
        out = _tapify(out, tap_ms)
    return out


def _tapify(events: list[dict], tap_ms: int) -> list[dict]:
    """把"按住很久"的按下/松开对压成短按。

    典型场景：录制时右键按住开镜，回放想腰射——右键在脚本里是
    p=1 ... 500ms ... p=0，开镜会跟着回放出来。把这类长按压成 tap_ms
    的短按，回放就变成"点一下右键"，不再触发开镜。

    只对**成对且间隔超过 tap_ms** 的按压缩；本来就短的点击原样保留。
    key/点击用 (k, b/key) 配对，松开时刻提前，后续事件的 t 不变。
    """
    if not events:
        return []
    # 记录每个 (类型, 标识) 最近一次按下的序号
    pending: dict[tuple, int] = {}
    releases: dict[int, int] = {}       # 按下序号 -> 新的松开时间
    for i, ev in enumerate(events):
        k = str(ev.get("k", "")).lower()
        # 注意：p=0 也是按压事件（松开），不能用 not ev.get("p") 跳过，
        # 否则永远配不上对、长按压短完全不生效。
        if k not in ("c", "k") or "p" not in ev:
            continue
        ident = (k, str(ev.get("b") if k == "c" else ev.get("key", "")).lower())
        if int(ev.get("p", 0)):          # 按下：记住这一对
            pending[ident] = i
        elif ident in pending:           # 松开：算间隔
            start = pending.pop(ident)
            start_t = int(events[start].get("t", 0))
            end_t = int(ev.get("t", start_t))
            # 只压"明显是长按"的：超过阈值的 2 倍才动手。
            # 否则 100ms 的正常点击在阈值 60ms 下会被误压成 60ms，
            # 反而破坏了原本正确的短按节奏。
            if end_t - start_t > max(2 * tap_ms, tap_ms + 40):
                releases[i] = start_t + tap_ms
    if not releases:
        return events
    result = []
    for i, ev in enumerate(events):
        item = dict(ev)
        if i in releases:
            item["t"] = releases[i]
        result.append(item)
    # 提前松开后可能打乱顺序（松开跑到中间事件前面），按 t 稳定重排
    result.sort(key=lambda e: int(e.get("t", 0)))
    return result


def to_relative_follow(events: list[dict]) -> list[dict]:
    """把绝对坐标移动转成相对位移，供「全程跟随指针」模式使用。

    录制时 m 事件记的是屏幕绝对坐标。全程跟随模式下，回放不能把指针
    SetCursorPos 回原坐标——那样用户中途动过鼠标就会被硬拉回原路径。
    改成算相邻落点的 delta，用真相对移动从当前指针位置累加：

      m(500,400) → r(0,0)        起点由开局归位决定，这里不额外移动
      m(510,405) → r(10,5)
      m(515,405) → r(5,0)

    点击/滚轮保留原事件但打 follow 标记，回放时不再回绝对坐标，
    而是在当前指针位置直接操作。事件条数不变，断点序号仍然对齐。
    """
    out: list[dict] = []
    prev: tuple[int, int] | None = None
    for ev in events:
        kind = str(ev.get("k", "")).lower()
        if kind == "m":
            try:
                x, y = int(ev.get("x", 0)), int(ev.get("y", 0))
            except (TypeError, ValueError):
                x, y = 0, 0
            if prev is None:
                out.append({"t": ev.get("t", 0), "k": "r", "dx": 0, "dy": 0})
            else:
                out.append({"t": ev.get("t", 0), "k": "r",
                            "dx": x - prev[0], "dy": y - prev[1]})
            prev = (x, y)
            continue
        item = dict(ev)
        if kind in ("c", "s"):
            item["follow"] = 1
        out.append(item)
    return out


def split_combo(key: str) -> list[str]:
    """把 "ctrl+shift+s" 拆成 ["ctrl", "shift", "s"]；单键原样返回。

    组合键以前没实现：str_to_key("ctrl+c") 拿到的是 None，整条事件被静默
    丢掉，用户看到的就是"宏跑了但什么也没发生"。这里统一拆开，
    按下按书写顺序（修饰键在前），松开按逆序（主键先松）。
    """
    text = str(key or "").strip().lower()
    if not text:
        return []
    if text == "+":
        return ["+"]
    literal_plus = text.endswith("++")
    if literal_plus:
        text = text[:-2]
    parts = [p for p in text.split("+") if p]
    if literal_plus:
        parts.append("+")
    return parts


class Recorder(QObject):
    started = Signal()
    progress = Signal(int, int)          # 事件数, 已录制毫秒
    batch = Signal(list)                 # 新增事件（每 ~100ms 一批）
    stopped = Signal(list, int)          # 事件流, 总时长毫秒
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._events: list[dict] = []
        self._lock = threading.Lock()
        self._kl: KeyboardListener | None = None
        self._ml: MouseListener | None = None
        self._options = RecordOptions()
        self._t0 = 0.0
        self._last_move = 0.0
        self._last_emit = 0.0
        self._recording = False
        self._pending: list[dict] = []
        # 录制时用来排除"自己人"的事件：点在本程序窗口上、按到录制键本身
        self._exclude_rects: list[tuple[int, int, int, int]] = []
        self._exclude_keys: set[str] = set()
        # 可选：返回当前目标窗口客户区左上角屏幕坐标 (cx, cy)。
        # 录制鼠标事件时额外写入客户区相对坐标 rx/ry，回放时窗口挪了位置也能点准。
        self.client_origin_getter = None

    # ------------------------------------------------------------------
    def is_recording(self) -> bool:
        return self._recording

    def set_exclusions(self, rects: list[tuple[int, int, int, int]],
                       keys: set[str] | None = None) -> None:
        """rects 是屏幕坐标的 (x, y, w, h)，落在里面的点击/移动会被丢掉。"""
        self._exclude_rects = list(rects)
        self._exclude_keys = set(keys or ())

    def _blocked_position(self, x: int, y: int) -> bool:
        for rx, ry, rw, rh in self._exclude_rects:
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return True
        return False

    def start(self, options: RecordOptions) -> None:
        if self._recording:
            return
        self._options = options
        self._events = []
        self._pending = []
        self._t0 = time.perf_counter()
        self._last_move = 0.0
        self._last_emit = 0.0
        self._recording = True

        self._kl = KeyboardListener(on_press=self._on_key_press,
                                    on_release=self._on_key_release)
        self._ml = MouseListener(on_move=self._on_move, on_click=self._on_click,
                                 on_scroll=self._on_scroll)
        for listener in (self._kl, self._ml):
            listener.daemon = True
            listener.start()
        self.started.emit()

    def stop(self) -> None:
        if not self._recording:
            return
        self._recording = False
        for listener in (self._kl, self._ml):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        self._kl = self._ml = None

        with self._lock:
            events = list(self._events)
            pending = list(self._pending)
        if pending:
            self.batch.emit(pending)
            self._pending = []
        duration = events[-1]["t"] if events else 0
        self.stopped.emit(events, duration)

    def clear(self) -> None:
        """丢弃已抓到的内容，从当前时刻重新计时（录制中「清空」用）。"""
        with self._lock:
            self._events = []
        self._pending = []
        self._t0 = time.perf_counter()
        self._last_move = 0.0
        self._last_emit = 0.0
        self.progress.emit(0, 0)

    # ------------------------------------------------------------------
    def _now(self) -> int:
        return int((time.perf_counter() - self._t0) * 1000)

    def _push(self, event: dict) -> None:
        with self._lock:
            if len(self._events) >= MAX_EVENTS:
                return
            self._events.append(event)
            count = len(self._events)
        self._pending.append(event)
        now = time.perf_counter()
        if now - self._last_emit > 0.1:
            self._last_emit = now
            self.progress.emit(count, event["t"])
            if self._pending:
                self.batch.emit(self._pending)
                self._pending = []

    def _is_key_excluded(self, text: str) -> bool:
        # 全局急停键（默认 Esc，可在设置改绑）绝不录进宏，否则回放时会自己触发急停。
        from . import estop
        low = (text or "").lower()
        return (not low or low in self._exclude_keys
                or low in estop.excluded_key_values())

    def _with_relative(self, ev: dict) -> dict:
        getter = self.client_origin_getter
        if getter is not None and "x" in ev and "y" in ev:
            try:
                origin = getter()
                if origin:
                    ev["rx"] = int(ev["x"]) - int(origin[0])
                    ev["ry"] = int(ev["y"]) - int(origin[1])
            except Exception:               # noqa: BLE001
                pass
        return ev

    def _on_key_press(self, key) -> None:
        if not self._options.keyboard:
            return
        text = key_to_str(key)
        if not self._is_key_excluded(text):
            self._push({"t": self._now(), "k": "k", "key": text, "p": 1})

    def _on_key_release(self, key) -> None:
        if not self._options.keyboard:
            return
        text = key_to_str(key)
        if not self._is_key_excluded(text):
            self._push({"t": self._now(), "k": "k", "key": text, "p": 0})

    def _on_click(self, x, y, button, pressed) -> None:
        if not self._options.mouse_clicks:
            return
        # 急停若绑在鼠标键上，这一下急停本身也不录进宏
        from . import estop
        bname = str(getattr(button, "name", "left") or "left").lower()
        if bname in estop.excluded_mouse_values():
            return
        if self._blocked_position(int(x), int(y)):
            return
        self._push(self._with_relative({
            "t": self._now(), "k": "c", "x": int(x), "y": int(y),
            "b": getattr(button, "name", "left"), "p": 1 if pressed else 0,
        }))

    def _on_scroll(self, x, y, dx, dy) -> None:
        if not self._options.mouse_clicks:
            return
        if self._blocked_position(int(x), int(y)):
            return
        self._push(self._with_relative({
            "t": self._now(), "k": "s", "x": int(x), "y": int(y),
            "dx": int(dx), "dy": int(dy),
        }))

    def _on_move(self, x, y) -> None:
        if not self._options.mouse_moves:
            return
        if self._blocked_position(int(x), int(y)):
            return
        now = time.perf_counter()
        if (now - self._last_move) * 1000 < self._options.move_sample_ms:
            return
        self._last_move = now
        self._push(self._with_relative(
            {"t": self._now(), "k": "m", "x": int(x), "y": int(y)}))


class Player(QObject):
    started = Signal()
    progress = Signal(int, int, int)     # 当前序号, 总数, 轮次
    stopped = Signal()
    failed = Signal(str)

    def __init__(self, mouse=None, keyboard=None, parent=None):
        super().__init__(parent)
        self._mouse = mouse or MouseController()
        self._kb = keyboard or KeyboardController()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        # 断点：(轮次, 下一个事件序号)，都从 0 开始。pause 留、stop 清。
        self._checkpoint: tuple[int, int] | None = None
        self._last: tuple | None = None          # 上次播放的完整参数，续接时原样复用
        self._completed = False                 # 上一次回放是自然播完，还是被中途停掉
        self._gen = 0                           # 播放代次：旧线程的 stopped 不能影响新回放
        # 长按支持：记住当前还按着的键与鼠标键，停止/暂停/换脚本时统一松开。
        # 没有这层兜底，按住右键 3 秒的宏在中途被停掉，右键会一直按着。
        self._held_keys: set[str] = set()
        self._held_buttons: dict[str, tuple[int, int]] = {}
        self._press_marks: dict[str, tuple[int, int]] = {}
        self._pausing = False

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def completed(self) -> bool:
        """上一次回放是否自然播完（用于区分「跑完」和「中途停止」）。"""
        return self._completed

    def has_checkpoint(self) -> bool:
        return self._checkpoint is not None

    def checkpoint(self) -> tuple[int, int] | None:
        return self._checkpoint

    def play(self, events: list[dict], speed: float = 1.0, loops: int = 1,
             gap_ms: int = 0, trim_lead: bool = True, target=None,
             resume: bool = False, kinds: set[str] | None = None,
             tap_ms: int = 0, anchor: bool = True,
             follow: bool = False) -> None:
        """target 为 None 走全局真实输入；传 WindowTarget 则后台投递消息。

        resume=True 且有断点时，从上次松手的那一条事件接着回放。
        kinds 是回放范围（keyboard/clicks/moves），None 表示全放行。
        tap_ms>0 时把长按压成短按。
        anchor=True 时先把指针归位到脚本第一个带坐标的点，保证起点可复现。
        follow=True 时把绝对移动转成相对位移：中途用户动过鼠标，后续轨迹
        就从新位置继续，不被硬拉回录制坐标。目标窗口模式没有 Raw Input，
        相对事件仍尽力投递，是否响应取决于目标程序。
        """
        if not events:
            return
        is_resume = bool(resume and self._checkpoint is not None
                         and self._last is not None)
        # 归位起点必须在过滤之前从原始事件里取：默认录制不开「鼠标移动」，
        # 宏里往往只有 c/s 这类带坐标的事件；AI 脚本则常是纯 r 相对事件。
        # 旧版只找 m、又用过滤后的表，结果开关开了也几乎从不归位。
        anchor_xy = None
        if anchor and target is None and not is_resume:
            anchor_xy = next(
                ((int(e["x"]), int(e["y"])) for e in events
                 if str(e.get("k", "")).lower() in ("m", "c", "s")
                 and "x" in e and "y" in e),
                None,
            )
        # 回放范围/短按/跟随转换只在首次开跑时套用；续接沿用 _last 的
        # 原始参数与已经转换好的事件表，不能在续接的瞬间重做一遍导致断点错位。
        if not is_resume:
            events = filter_events(events, kinds, tap_ms)
            if not events:
                return
            if follow and target is None:
                events = to_relative_follow(events)
            self._last_events = list(events)     # 供暂停续接原样复用
        else:
            events = list(getattr(self, "_last_events", events))
        # 换一条播放 = 新代次。旧线程之后发出的 stopped 会被 finally 丢掉，
        # 否则它会把刚起来的新回放状态清掉（脚本库连点两条时必现）。
        self._gen += 1
        gen = self._gen
        args = (max(0.1, speed), max(1, loops), max(0, gap_ms), trim_lead, target)
        if resume and self._checkpoint is not None and self._last is not None:
            args = self._last                     # 速度/循环/目标都沿用，别中途变卦
            start_loop, start_index = self._checkpoint
        else:
            start_loop, start_index = 0, 0
            self._checkpoint = None
        prev_target = self._last[4] if self._last else None
        # 轨迹重锚：把指针放回录制时的第一个落点（m/c/s 都可以），
        # 这样相对轨迹才从原位置起步。只在实际开跑的那一刻归位：
        # 后台窗口模式不动系统指针，暂停续接也不该把用户当前位置抢走。
        if anchor_xy is not None and target is None and start_index == 0:
            try:
                _absolute_move(*anchor_xy)
            except Exception:                 # noqa: BLE001
                pass
        self._last = args
        # 换一条播放 = 新代次。旧线程之后发出的 stopped 会被 finally 丢掉，
        # 否则它会把刚起来的新回放状态清掉（脚本库连点两条时必现）。
        if self.is_running():
            # 换一条播放：先把上一条的线程收掉，否则新线程起不来
            self._stop.set()
            if self._thread is not None:
                self._thread.join(timeout=0.4)
            # 旧线程的 finally 因为代次不匹配不会释放按键，这里补一次：
            # 上一条如果停在长按中间，不清掉就会把按住状态带进新脚本。
            self._release_all(prev_target)
        self._pausing = False
        self._press_marks.clear()
        # 必须在旧线程收掉之后再复位，否则旧线程的 finally 会把新一次播放标成「已播完」
        self._completed = False
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            args=(list(events), *args, self._stop, start_loop, start_index, gen),
            daemon=True,
        )
        self._thread.start()
        self.started.emit()

    def stop(self) -> None:
        """彻底停止：清掉断点、立即松开所有按住的键鼠，再按从头开始。"""
        self._checkpoint = None
        self._pausing = False
        self._stop.set()
        # 急停必须立即生效：不依赖播放线程下一轮 finally，这里直接先松一遍。
        # _release_all 会 pop/discard 清空记录，播放线程 finally 再调是空操作。
        try:
            prev_target = self._last[4] if self._last else None
            self._release_all(prev_target)
        except Exception:                   # noqa: BLE001
            pass

    def pause(self) -> None:
        """松手暂停：保留断点，再按接着回放。

        暂停会把还按着的键松开（不能把用户的键盘卡在按住状态），
        并把断点回退到最近一次「按下」——续接时重新按下，长按的剩余时长
        由后续事件照常走完。
        """
        self._pausing = True
        self._stop.set()

    def mark_start(self) -> None:
        """还没起线程就松手：把断点记为开头，再按从头放。"""
        self._checkpoint = (0, 0)

    # ------------------------------------------------------------------
    def _run(self, events, speed, loops, gap_ms, trim, target, stop,
             start_loop: int = 0, start_index: int = 0, gen: int = 0) -> None:
        finished = False
        try:
            offset = events[0]["t"] if trim else 0
            total = len(events)
            # 断点正好停在末尾（最后一拍之后的循环间隙里松手）：直接进下一轮，
            # 不能 clamp 回最后一条事件，否则会把最后一个动作重复播一遍。
            if start_index >= total:
                start_loop += 1
                start_index = 0
                if start_loop >= loops:
                    finished = True
                    return
            start_index = max(0, min(start_index, total - 1))
            for loop in range(start_loop, loops):
                if stop.is_set():
                    break
                base = time.perf_counter()
                # 续接：把 base 往回拨，让第一条事件的时间已经"到点"，
                # 否则会把它前面已经播过的时间重新等一遍。
                first_index = start_index if loop == start_loop else 0
                if first_index:
                    base -= (events[first_index]["t"] - offset) / 1000.0 / speed
                for index in range(first_index, total):
                    ev = events[index]
                    # 已被新一次播放顶掉：立刻收工，别再把旧进度写进断点
                    if stop.is_set() or gen != self._gen:
                        return
                    # t 是毫秒，换算成秒再除以速度（注意别和 target 窗口参数撞名）
                    due = (ev["t"] - offset) / 1000.0 / speed
                    now = time.perf_counter() - base
                    if due > now:
                        if stop.wait(due - now):
                            return
                    self._apply(ev, target)
                    self._mark_held(ev, loop, index)
                    self._checkpoint = (loop, index + 1)  # 下一条要播的
                    if index % 8 == 0:
                        self.progress.emit(index + 1, total, loop + 1)
                if loop + 1 < loops and gap_ms:
                    if stop.wait(gap_ms / 1000.0):
                        return
            finished = True
        except Exception as exc:                 # noqa: BLE001
            if gen == self._gen:
                self.failed.emit(str(exc))
        finally:
            # 旧代次（已被新一次播放顶掉）的收尾不许写状态、不许发 stopped，
            # 否则它会把刚起来的新回放状态清掉。
            if gen == self._gen:
                # 长按兜底：播完、停止、暂停、换脚本都不能把键留在按住状态。
                # 顺序上必须先松鼠标再松键盘（修饰键后松更接近真人操作）。
                self._release_all(target)
                if self._pausing and self._press_marks:
                    # 暂停：断点回退到最早那次"按下"，续接时重新按住，
                    # 否则长按的后半段会被跳过（用户看到的是"接着跑但没按住"）。
                    self._checkpoint = min(
                        self._press_marks.values(), key=lambda x: (x[0], x[1]))
                self._press_marks.clear()
                if finished:                     # 全部播完，不留断点
                    self._checkpoint = None
                    self._completed = True
                self.stopped.emit()

    def _mark_held(self, ev: dict, loop: int, index: int) -> None:
        """记下每个键最后一次按下的事件序号，供暂停续接时回退。"""
        kind = ev.get("k")
        if kind == "k":
            names = split_combo(ev.get("key", ""))
        elif kind == "c":
            names = [str(ev.get("b", "left")).lower()]
        else:
            return
        if ev.get("p"):
            for name in names:
                self._press_marks[name] = (loop, index)
        else:
            for name in names:
                self._press_marks.pop(name, None)

    def _release_all(self, target=None) -> None:
        """松开所有还按着的键与鼠标键（长按类脚本的收尾保险）。

        典型场景：脚本按住右键 3 秒，用户在 1.5 秒时按了停止/暂停，
        _run 直接 return —— pynput 不会自己松手，游戏里就是一直开镜，
        桌面就是右键菜单卡住。这里把残留状态逐个松开。
        """
        for name in list(self._held_buttons):
            pos = self._held_buttons.get(name, (0, 0))
            try:
                if target is not None:
                    target.click(int(pos[0]), int(pos[1]), name, False)
                else:
                    self._mouse.release(getattr(Button, name, Button.left))
            except Exception:                # noqa: BLE001
                pass
            self._held_buttons.pop(name, None)
        for name in list(self._held_keys):
            try:
                if target is not None:
                    target.key(name, False)
                else:
                    key = str_to_key(name)
                    if key is not None:
                        self._kb.release(key)
            except Exception:                # noqa: BLE001
                pass
            self._held_keys.discard(name)

    def _apply(self, ev: dict, target=None) -> None:
        kind = ev.get("k")
        if kind == "k":
            self._apply_key(str(ev.get("key", "")), bool(ev.get("p")), target)
            return
        if target is not None:
            if kind == "m":
                target.move(ev["x"], ev["y"])
            elif kind == "r":
                target.move_by(ev.get("dx", 0), ev.get("dy", 0))
            elif kind == "c":
                name = str(ev.get("b", "left")).lower()
                target.click(ev["x"], ev["y"], name, bool(ev.get("p")))
                self._track_button(name, bool(ev.get("p")), ev)
            elif kind == "s":
                target.scroll(ev["x"], ev["y"], ev.get("dx", 0), ev.get("dy", 0))
            return
        if kind == "m":
            self._mouse.position = (ev["x"], ev["y"])
        elif kind == "r":
            # 真相对移动：SendInput(MOUSEEVENTF_MOVE) 投递 Raw Input delta。
            # 绝不能再用 self._mouse.move(dx,dy) —— pynput 在 Windows 上是
            # SetCursorPos 绝对定位，dx/dy 只有几十计数时会把指针甩到屏幕
            # 左上角，游戏视角纹丝不动（压枪完全失效的真凶）。
            try:
                _relative_move(ev.get("dx", 0), ev.get("dy", 0))
            except Exception:                # noqa: BLE001
                pass
        elif kind == "c":
            button = getattr(Button, ev.get("b", "left"), Button.left)
            name = str(ev.get("b", "left")).lower()
            # 全程跟随模式：不在录制坐标上按，直接用当前指针位置，
            # 否则用户中途动一下鼠标就会被这一个点击硬拉回原路径。
            if ev.get("follow") and ev.get("p"):
                self._mouse.press(button)
            elif ev.get("follow"):
                self._mouse.release(button)
            elif ev.get("p"):
                self._mouse.position = (ev["x"], ev["y"])
                self._mouse.press(button)
            else:
                self._mouse.release(button)
            self._track_button(name, bool(ev.get("p")), ev)
        elif kind == "s":
            # 滚轮同理：跟随模式只滚，不改指针位置
            if not ev.get("follow"):
                self._mouse.position = (ev["x"], ev["y"])
            self._mouse.scroll(ev.get("dx", 0), ev.get("dy", 0))
        elif kind == "w":
            # 用户显式选过的窗口，回放到这里切到前台（AI 自己不会看窗口）
            try:
                from .appinfo import activate_window
                activate_window(str(ev.get("title") or ev.get("app") or ""))
                # 切窗后给焦点切换与动画留稳定时间，可被停止键立即打断
                self._stop.wait(0.15)
            except Exception:
                pass

    def _apply_key(self, name: str, down: bool, target=None) -> None:
        """按一条 k 事件；组合键（ctrl+shift+s）按顺序逐键按下、逆序松开。

        以前直接 str_to_key("ctrl+c") → None → 整条事件被静默丢掉，
        用户以为"组合键无效"。现在拆开逐键发，并在内部留 8ms，
        避免同一微秒内修饰键和主键同时到达被程序忽略。
        """
        keys = split_combo(name)
        if not keys:
            return
        order = keys if down else list(reversed(keys))
        for i, part in enumerate(order):
            if i:
                time.sleep(0.008)
            try:
                if target is not None:
                    target.key(part, down)
                else:
                    key = str_to_key(part)
                    if key is None:
                        continue
                    if down:
                        self._kb.press(key)
                    else:
                        self._kb.release(key)
            except Exception:                # noqa: BLE001
                continue
            if down:
                self._held_keys.add(part)
            else:
                self._held_keys.discard(part)

    def _track_button(self, name: str, down: bool, ev: dict) -> None:
        """记录鼠标键的按下位置，停下来时能原位松开（窗口投递模式要用坐标）。"""
        if down:
            try:
                self._held_buttons[name] = (int(ev.get("x", 0)), int(ev.get("y", 0)))
            except (TypeError, ValueError):
                self._held_buttons[name] = (0, 0)
        else:
            self._held_buttons.pop(name, None)


class BindWatcher(QObject):
    """一次监听多组键位，命中谁就发出谁的 key。

    按下和松开都发（released 给「按住才生效」用）。
    同一个键按住时系统会连发 keydown，这里用 _held 去重，
    否则「按一下切换」会被自动重复打成来回开关。
    """

    matched = Signal(str)
    released = Signal(str)

    def __init__(self, binds: dict[str, KeyBind] | None = None, parent=None):
        super().__init__(parent)
        self._binds = binds or {}
        self._enabled = True
        self._held: set[str] = set()
        self._kl: KeyboardListener | None = None
        self._ml: MouseListener | None = None

    def set_binds(self, binds: dict[str, KeyBind]) -> None:
        self._binds = dict(binds)
        self._held.clear()      # 键位换了，旧的按下状态不再可信

    def set_enabled(self, on: bool) -> None:
        # 多开工作区实例不占用全局热键，避免多个宏页同时被 F8/F9/Esc 触发
        self._enabled = bool(on) and not getattr(self, "_standalone", False)
        if on:
            # 禁用期间可能错过松开事件，重新启用时清掉，
            # 免得某个键永远卡在「还按着」的状态里
            self._held.clear()

    def start(self) -> None:
        self.stop()
        self._kl = KeyboardListener(on_press=self._on_key,
                                    on_release=self._on_key_up)
        self._ml = MouseListener(on_click=self._on_click)
        for listener in (self._kl, self._ml):
            listener.daemon = True
            listener.start()

    def stop(self) -> None:
        for listener in (self._kl, self._ml):
            if listener is not None:
                try:
                    listener.stop()
                except Exception:
                    pass
        self._kl = self._ml = None
        self._held.clear()

    # ------------------------------------------------------------------
    def _name_of(self, hit: KeyBind) -> str | None:
        for name, bind in self._binds.items():
            if bind.kind == hit.kind and bind.value == hit.value:
                return name
        return None

    def _on_key(self, key) -> None:
        if not self._enabled:
            return
        hit = from_keyboard_key(key)
        if hit is None:
            return
        name = self._name_of(hit)
        if name is None:
            return
        token = f"{hit.kind}:{hit.value}"
        if token in self._held:          # 自动重复，忽略
            return
        self._held.add(token)
        self.matched.emit(name)

    def _on_key_up(self, key) -> None:
        if not self._enabled:
            return
        hit = from_keyboard_key(key)
        if hit is None:
            return
        name = self._name_of(hit)
        if name is None:
            return
        self._held.discard(f"{hit.kind}:{hit.value}")
        self.released.emit(name)

    def _on_click(self, x, y, button, pressed) -> None:
        if not self._enabled:
            return
        hit = from_mouse_button(button)
        name = self._name_of(hit)
        if name is None:
            return
        token = f"{hit.kind}:{hit.value}"
        if pressed:
            if token in self._held:
                return
            self._held.add(token)
            self.matched.emit(name)
        else:
            self._held.discard(token)
            self.released.emit(name)
