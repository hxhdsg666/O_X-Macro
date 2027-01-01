# -*- coding: utf-8 -*-
"""连点引擎与全局触发监听。

引擎跑在独立线程里，用 perf_counter 计算剩余等待时间，避免 sleep 累积漂移；
停止用一个 Event 控制，可以做到"立刻停"，不会卡在等待里。

注意：本模块只调用系统公开的输入接口，不做驱动级模拟、不做注入。
"""

from __future__ import annotations

import ctypes
import math
import os
import random
import threading
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal
from pynput.keyboard import Controller as KeyboardController
from pynput.keyboard import Key
from pynput.keyboard import Listener as KeyboardListener
from pynput.mouse import Controller as MouseController
from pynput.mouse import Listener as MouseListener

from .keys import DEFAULT_OUTPUT, KeyBind, from_keyboard_key


@dataclass
class ClickConfig:
    """一次连点任务的全部参数。"""

    interval_ms: float = 50.0
    output: KeyBind = DEFAULT_OUTPUT
    hold_ms: int = 0
    repeat: int = 0                 # 0 = 无限（单点/跟随鼠标/固定坐标模式的点击总次数）
    delay_ms: int = 0
    jitter: int = 0                 # 百分比
    rhythm: str = "steady"          # steady | ramp | wave
    fixed_pos: tuple[int, int] | None = None
    points: tuple[tuple[int, int], ...] = ()   # 多点位坐标（物理屏幕像素）；为空时沿用单点/跟随鼠标
    multi_mode: str = "sequence"            # sequence = 先后顺序轮流点 | parallel = 同时点
    multi_cycles: int = 0                   # 多点位专用循环轮数：0 = 无限；顺序 1 轮 = 1→…→N 各点一次，同时 1 轮 = 同拍全点一次
    multi_resume: bool = False               # 顺序模式下接着上次位置点
    start_point_idx: int = 0                 # multi_resume 时本次起始点位下标


def _norm_points(raw) -> tuple:
    out = []
    for p in raw or ():
        try:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                out.append((int(p[0]), int(p[1])))
            elif isinstance(p, dict) and "x" in p and "y" in p:
                out.append((int(p["x"]), int(p["y"])))
        except Exception:
            continue
    return tuple(out)


def click_plan(cfg, cursor: int = 0, pts=None):
    """纯函数：算下一拍要点哪些位置。
    返回 (targets, next_cursor, clicks_this_tick)。
    - 无 points：按原单点 fixed_pos（None 表示跟随鼠标）点一次；
    - multi_mode=sequence：每次只点 cursor 指向的那一个点，游标后移并循环；
    - multi_mode=parallel：本拍同时点全部点位，次数按实际点击点位数计。
    """
    if pts is None:
        pts = _norm_points(getattr(cfg, "points", ()))
    if not pts:
        fp = getattr(cfg, "fixed_pos", None)
        return [tuple(fp) if fp is not None else None], 0, 1
    if getattr(cfg, "multi_mode", "sequence") == "parallel":
        return list(pts), 0, len(pts)
    idx = int(cursor or 0) % len(pts)
    return [pts[idx]], (idx + 1) % len(pts), 1


class ClickerEngine(QObject):
    started = Signal()
    stopped = Signal()
    tick = Signal(int, float)       # 已点击次数, 已运行秒数
    failed = Signal(str)

    def __init__(self, mouse=None, keyboard=None, parent=None):
        super().__init__(parent)
        self._mouse = mouse or MouseController()
        self._kb = keyboard or KeyboardController()
        self._native_mouse = mouse is None
        self.last_point_idx = 0
        self.last_hits = []
        self.hit_seq = 0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    # ------------------------------------------------------------------
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, cfg: ClickConfig) -> None:
        if self.is_running():
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(cfg, self._stop), daemon=True
        )
        self._thread.start()
        self.started.emit()

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------
    @staticmethod
    def _tune_timer() -> None:
        """把系统定时器精度提到 1ms，否则 wait 会被 15.6ms 的粒度拖长。"""
        if os.name == "nt":
            try:
                ctypes.windll.winmm.timeBeginPeriod(1)
            except Exception:
                pass

    @staticmethod
    def _restore_timer() -> None:
        if os.name == "nt":
            try:
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass

    @staticmethod
    def _wait(stop: threading.Event, seconds: float) -> bool:
        """等待指定时间；末尾 2ms 自旋补偿，返回 True 表示期间被要求停止。"""
        if seconds <= 0:
            return stop.is_set()
        deadline = time.perf_counter() + seconds
        coarse = seconds - 0.002
        if coarse > 0 and stop.wait(coarse):
            return True
        while time.perf_counter() < deadline:
            if stop.is_set():
                return True
        return False

    def _run(self, cfg: ClickConfig, stop: threading.Event) -> None:
        self._tune_timer()
        try:
            if cfg.delay_ms and stop.wait(cfg.delay_ms / 1000.0):
                return
            pts = _norm_points(getattr(cfg, "points", ()))
            start_cur = 0
            if pts and cfg.multi_mode != "parallel":
                raw_cur = int(getattr(cfg, "start_point_idx", 0) or 0) if getattr(cfg, "multi_resume", False) else 0
                start_cur = raw_cur % len(pts)
            self.last_point_idx = start_cur
            self.last_hits = []
            t0 = time.perf_counter()
            n = 0
            cycles_done = 0
            round_steps = 0
            is_parallel = bool(pts) and cfg.multi_mode == "parallel"
            n_pts = len(pts)
            last_emit = -1.0
            cursor = start_cur
            while not stop.is_set():
                if cfg.repeat and n >= cfg.repeat:
                    break
                if pts and cfg.multi_cycles and cycles_done >= cfg.multi_cycles:
                    break

                started_at = time.perf_counter()
                if pts:
                    targets, cursor, cnt = click_plan(cfg, cursor, pts)
                    self._fire_targets(cfg, stop, targets)
                    self.last_point_idx = cursor
                    n += cnt
                    if is_parallel:
                        cycles_done += 1
                    else:
                        round_steps += 1
                        if round_steps >= n_pts:
                            round_steps = 0
                            cycles_done += 1
                else:
                    self._fire(cfg, stop)
                    self.last_hits = [cfg.fixed_pos] if cfg.fixed_pos is not None else []
                    n += 1
                elapsed = time.perf_counter() - t0

                done_cap = bool((cfg.repeat and n >= cfg.repeat)
                                or (pts and cfg.multi_cycles and cycles_done >= cfg.multi_cycles))
                if elapsed - last_emit >= 0.08 or done_cap:
                    last_emit = elapsed
                    self.tick.emit(n, elapsed)
                if done_cap:
                    break

                iv = self._interval(cfg, elapsed) - (time.perf_counter() - started_at)
                if stop.wait(max(0.001, iv)):
                    break
        except Exception as exc:                     # noqa: BLE001
            self.failed.emit(str(exc))
        finally:
            self._restore_timer()
            self.stopped.emit()

    def _fire(self, cfg: ClickConfig, stop: threading.Event) -> None:
        self._fire_pos(cfg, stop, cfg.fixed_pos)

    def _fire_targets(self, cfg: ClickConfig, stop: threading.Event, targets: list) -> None:
        self.last_hits = [tuple(t) for t in targets if t is not None]
        self.hit_seq += max(1, len(targets))
        if len(targets) <= 1:
            self._fire_pos(cfg, stop, targets[0] if targets else None)
            return
        # 同时点（鼠标）：同一拍内逐点极速瞬移 + 落位 + 按压，保证每一点真正收到点击
        if cfg.output.is_mouse and self._native_mouse and self._fire_parallel_mouse(cfg, stop, targets):
            return
        for t in targets:
            if stop.is_set():
                break
            self._fire_pos(cfg, stop, t)

    def _fire_parallel_mouse(self, cfg: ClickConfig, stop: threading.Event, targets: list) -> bool:
        """同时点的可靠投递：每个点 瞬移到坐标 → 1ms 落位 → 按压(至少 5ms) → 松开。

        单个硬件光标无法真正同时停在 N 个像素上。旧实现把 N 组移动+瞬按塞进一次
        SendInput（或 0ms 按住连续瞬移），目标窗口的消息循环还没醒来光标已跳到末尾，
        按 lParam 派发的点会被挤在一起，按 GetCursorPos 读实时坐标的程序更会全部点到
        最后一点。这里给每点约 1ms 落位 + >=5ms 按压（用户设更长 hold_ms 则尊重用户值），
        单拍 N 个点总计约 6N 毫秒（5 个点约 30ms），两种读取方式都能准确命中。
        所有等待均走 stop.wait，急停立即打断并保证松开按键。
        """
        btn = cfg.output.to_mouse()
        if btn is None:
            return False
        hold = max(5.0, float(cfg.hold_ms or 0)) / 1000.0
        try:
            for t in targets:
                if stop.is_set():
                    break
                pos = (int(t[0]), int(t[1]))
                self._mouse.position = pos
                if stop.wait(0.001):
                    break
                self._mouse.press(btn)
                try:
                    if stop.wait(hold):
                        break
                finally:
                    self._mouse.release(btn)
            return True
        except Exception:
            return False

    def _fire_pos(self, cfg: ClickConfig, stop: threading.Event, pos) -> None:
        if pos is not None:
            try:
                self._mouse.position = tuple(pos)
            except Exception:
                pass

        hold = max(0, cfg.hold_ms) / 1000.0
        if cfg.output.is_mouse:
            btn = cfg.output.to_mouse()
            self._mouse.press(btn)
            try:
                if hold and not stop.is_set():
                    stop.wait(hold)
            finally:
                # 急停中断也必须松开按键，避免鼠标左键卡死在按下态
                self._mouse.release(btn)
        else:
            key = cfg.output.to_key()
            if key is None:
                return
            self._kb.press(key)
            try:
                if hold and not stop.is_set():
                    stop.wait(hold)
            finally:
                self._kb.release(key)

    @staticmethod
    def _interval(cfg: ClickConfig, elapsed: float) -> float:
        """当前这一次应该等多久（秒）。"""
        base = max(0.0001, cfg.interval_ms / 1000.0)
        if cfg.rhythm == "ramp":
            # 8 秒内从 1.7 倍间隔逐渐收紧到 0.9 倍，越点越快
            base *= 1.7 - 0.8 * min(1.0, elapsed / 8.0)
        elif cfg.rhythm == "wave":
            # 2.4 秒一个周期的呼吸式快慢
            base *= 1.0 + 0.35 * math.sin(elapsed * math.tau / 2.4)
        if cfg.jitter > 0:
            j = cfg.jitter / 100.0
            base *= random.uniform(1.0 - j, 1.0 + j)
        return max(0.0001, base)


class TriggerWatcher(QObject):
    """全局监听触发键与急停键。

    pynput 的监听器是"旁听"式的，不会拦截系统输入，
    所以监听期间不影响用户在其他程序里的操作。
    """

    trigger_pressed = Signal()
    trigger_released = Signal()
    estop = Signal()

    def __init__(self, bind: KeyBind = None, parent=None):
        super().__init__(parent)
        self._bind = bind
        self._enabled = True
        self._trigger_enabled = True
        self._down = False          # 去重：按住时的自动重复只算一次按下
        self._kl: KeyboardListener | None = None
        self._ml: MouseListener | None = None

    def set_bind(self, bind: KeyBind) -> None:
        self._bind = bind
        self._down = False

    def set_enabled(self, on: bool) -> None:
        # 多开工作区实例不占用全局热键，避免多个连点器同时被 F6/Esc 触发
        self._enabled = bool(on) and not getattr(self, "_standalone", False)
        if on:
            self._down = False      # 禁用期间可能错过松开，重新启用时清状态

    def set_trigger_enabled(self, on: bool) -> None:
        """触发键与输出键相同时，运行期间需要临时屏蔽触发，避免自己触发自己。"""
        self._trigger_enabled = on

    def start(self) -> None:
        self.stop()
        self._kl = KeyboardListener(on_press=self._on_press, on_release=self._on_release)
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

    # ------------------------------------------------------------------
    def _match_key(self, key) -> bool:
        b = self._bind
        if not b or b.kind != "key":
            return False
        kb = from_keyboard_key(key)
        return kb is not None and kb.value == b.value

    def _on_press(self, key) -> None:
        if not self._enabled:
            return
        if self._match_key(key):
            if not self._down:
                self._down = True
                if self._trigger_enabled:
                    self.trigger_pressed.emit()
            return
        # 急停键（默认 Esc，可在设置改绑）一律当急停；改绑后 Esc 也保留连点兜底急停
        from . import estop
        if key == Key.esc or estop.matches_key(key):
            self.estop.emit()

    def _on_release(self, key) -> None:
        if not self._enabled:
            return
        if self._match_key(key):
            self._down = False
            if self._trigger_enabled:
                self.trigger_released.emit()

    def _on_click(self, x, y, button, pressed) -> None:
        if not self._enabled:
            return
        b = self._bind
        if not b or b.kind != "mouse":
            return
        if getattr(button, "name", "") != b.value:
            return
        if pressed:
            if self._down:
                return
            self._down = True
            if self._trigger_enabled:
                self.trigger_pressed.emit()
        else:
            self._down = False
            if self._trigger_enabled:
                self.trigger_released.emit()
