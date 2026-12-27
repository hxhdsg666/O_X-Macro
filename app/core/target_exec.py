# -*- coding: utf-8 -*-
"""目标窗口回放的统一准备与坐标映射。

为什么需要这个模块：
以前「宏页点回放」「宏页按热键」「单宏热键」「脚本库点回放」「断点续接」
各走各的代码：
  - 宏页全局模式会先激活目标再最小化自己，最小化自己又把焦点让给别人；
  - 脚本库全局模式只最小化自己、从不激活目标窗口；
  - 断点续接在面板还在前台时就直接发真实键鼠，全打在自己软件界面上；
  - 目标窗口挪动位置后，仍按录制时的老屏幕绝对坐标点击，落点全偏。

这里把所有入口收敛到同一条异步管线（不阻塞 GUI）：
  1. 解析目标窗口；绑定窗口找不到时默认中止并报错，绝不静默全局乱点。
  2. 先收起本软件面板 → 再把目标窗口切到前台 → 反复确认前台句柄真的到位。
  3. 按「客户区相对坐标」重映射 m/c/s 事件的屏幕落点，窗口挪动后照样点准。
"""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from PySide6.QtCore import QObject, QTimer

from . import winput
from .appinfo import activate_hwnd, foreground_handle

SW_RESTORE = 9


def _user32():
    u = ctypes.windll.user32
    u.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.IsWindow.argtypes = [wintypes.HWND]
    u.IsIconic.argtypes = [wintypes.HWND]
    u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    return u


def is_own_window(hwnd: int) -> bool:
    """hwnd 是否属于本进程（用来防止把焦点还给自己的窗口）。"""
    if not hwnd or os.name != "nt":
        return False
    try:
        u = _user32()
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(int(hwnd)), ctypes.byref(pid))
        return int(pid.value) == os.getpid()
    except Exception:                       # noqa: BLE001
        return False


def client_origin(hwnd: int) -> tuple[int, int] | None:
    """指定窗口客户区左上角当前的屏幕物理坐标 (x, y)；失败返回 None。"""
    if not hwnd or os.name != "nt":
        return None
    try:
        u = _user32()
        handle = wintypes.HWND(int(hwnd))
        if not u.IsWindow(handle):
            return None
        if u.IsIconic(handle):
            u.ShowWindow(handle, SW_RESTORE)
        rect = wintypes.RECT()
        if not u.GetClientRect(handle, ctypes.byref(rect)):
            return None
        pt = wintypes.POINT(0, 0)
        if not u.ClientToScreen(handle, ctypes.byref(pt)):
            return None
        return int(pt.x), int(pt.y)
    except Exception:                       # noqa: BLE001
        return None


def restore_if_minimized(hwnd: int) -> None:
    """目标窗口最小化时先还原，否则激活与坐标读取都会落空。"""
    if not hwnd or os.name != "nt":
        return
    try:
        u = _user32()
        handle = wintypes.HWND(int(hwnd))
        if u.IsWindow(handle) and u.IsIconic(handle):
            u.ShowWindow(handle, SW_RESTORE)
    except Exception:                       # noqa: BLE001
        pass


def window_label(spec: dict | None) -> str:
    if not isinstance(spec, dict):
        return ""
    return str(spec.get("process") or spec.get("title") or "目标窗口")


def resolve_play_spec(macro_target: dict | None, *,
                      prefer_macro_target: bool = False) -> dict | None:
    """决定本次回放的目标窗口 spec（None 表示全局模式），宏页与脚本库共用。

    规则：
      1. prefer_macro_target=True（单宏专属热键）：严格按宏自己的绑定走
         （窗口宏 → 该窗口；全局宏 → None，回放时回到按键瞬间的前台软件），
         不被界面目标行里选的别的软件劫持。
      2. 界面「目标窗口」行被用户明确选过（持久化在 config.macro_target）：
         选了具体窗口 → 用这个窗口；明确选了「应用全局」→ None。
      3. 用户没动过目标行：用宏录制时保存的目标窗口；宏也是全局则 None。
    另外只在参考系一致时继承宏的 cx/cy（供无 rx/ry 的老事件平移）。
    """
    from .. import config
    macro_spec = dict(macro_target) if isinstance(macro_target, dict) else {}
    macro_win = macro_spec if macro_spec.get("kind") == "window" else None
    if prefer_macro_target:
        return dict(macro_win) if macro_win is not None else None

    chosen = False
    ui_target = None
    try:
        saved = config.get("macro_target", None)
        if isinstance(saved, dict) and saved.get("chosen"):
            chosen = True
            raw = saved.get("target")
            if isinstance(raw, dict) and raw.get("hwnd"):
                ui_target = raw
    except Exception:                       # noqa: BLE001
        chosen = False

    result: dict | None = None
    if chosen:
        if ui_target is not None:
            result = {"kind": "window", "hwnd": int(ui_target.get("hwnd") or 0),
                      "title": str(ui_target.get("title") or ""),
                      "process": str(ui_target.get("process") or "")}
    elif macro_win is not None:
        result = dict(macro_win)

    if result is not None and macro_win is not None \
            and macro_win.get("cx") is not None and macro_win.get("cy") is not None:
        same_hwnd = bool(result.get("hwnd")) and (
            int(result["hwnd"]) == int(macro_win.get("hwnd") or 0))
        mp_proc = str(macro_win.get("process") or "").lower()
        rp_proc = str(result.get("process") or "").lower()
        if same_hwnd or (mp_proc and mp_proc == rp_proc):
            result["cx"], result["cy"] = macro_win["cx"], macro_win["cy"]
    return result


def map_events_for_window(events: list[dict], hwnd: int,
                          spec: dict | None) -> list[dict]:
    """把录制事件的鼠标坐标映射到目标窗口当前所在的位置。

    优先级：
      1. 事件自带 rx/ry（v1.2.1 起录制时写入的客户区相对坐标）：
         直接用「当前客户区原点 + rx/ry」，最精确，多显示器/缩放都不怕。
      2. 老事件没有 rx/ry，但 spec 记录了录制时客户区原点 cx/cy：
         整体平移 (当前原点 - 录制原点)，窗口挪了多远就跟多远。
      3. 都没有（更老的宏）：保持原屏幕绝对坐标，行为与以前一致。
    返回新列表，绝不修改原 macro.events（避免多次回放叠加偏移）。
    """
    origin = client_origin(hwnd)
    spec = spec if isinstance(spec, dict) else {}
    out: list[dict] = []
    for ev in events or []:
        item = dict(ev)
        kind = str(item.get("k", "")).lower()
        if kind in ("m", "c", "s") and "x" in item and "y" in item:
            try:
                sx, sy = int(item["x"]), int(item["y"])
            except (TypeError, ValueError):
                out.append(item)
                continue
            if origin is not None and "rx" in item and "ry" in item:
                try:
                    item["x"] = int(origin[0]) + int(item["rx"])
                    item["y"] = int(origin[1]) + int(item["ry"])
                except (TypeError, ValueError):
                    pass
            elif origin is not None and spec.get("cx") is not None \
                    and spec.get("cy") is not None:
                try:
                    dx = int(origin[0]) - int(spec["cx"])
                    dy = int(origin[1]) - int(spec["cy"])
                    item["x"], item["y"] = sx + dx, sy + dy
                except (TypeError, ValueError):
                    pass
        out.append(item)
    return out


class PlayPreparer(QObject):
    """非阻塞的回放前准备器：收起本面板 → 激活目标窗口 → 确认前台 → 回调开跑。

    用代号 _gen 保证：准备期间用户按停止/急停/切脚本时，旧的定时器回调
    永远不会把回放再拉起来。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._gen = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._step)
        self._job: dict | None = None

    def is_busy(self) -> bool:
        return self._job is not None

    def cancel(self) -> None:
        self._gen += 1
        self._timer.stop()
        self._job = None

    def start(self, spec: dict | None, events: list[dict], *,
              on_ready, on_failed,
              hide_cb=None, origin_hwnd: int = 0,
              background: bool = False,
              allow_fallback: bool = False,
              auto_focus: bool = True) -> None:
        """开始准备。

        on_ready(info) 收到：
            mode      "foreground"（真实输入）或 "background"（PostMessage 后台投递）
            target    传给 Player.play(target=...) 的对象（前台模式为 None）
            hwnd      目标前台窗口句柄（无指定窗口时可能为 0）
            events    已完成客户区坐标映射、可直接回放的事件列表
            fell_back 是否因 allow_fallback 从窗口模式降级成了全局模式
        """
        self.cancel()
        self._gen += 1
        self._job = {
            "gen": self._gen,
            "spec": dict(spec) if isinstance(spec, dict) and spec.get("kind") == "window" else None,
            "events": list(events or []),
            "on_ready": on_ready,
            "on_failed": on_failed,
            "hide_cb": hide_cb,
            "origin_hwnd": int(origin_hwnd or 0),
            "background": bool(background),
            "allow_fallback": bool(allow_fallback),
            "auto_focus": bool(auto_focus),
            "phase": "init",
            "tries": 0,
            "wt": None,
            "fell_back": False,
            "origin_hwnd_target": 0,
        }
        # 异步启动，避免在按钮/热键信号栈里直接重入收起窗口
        QTimer.singleShot(0, self._step)

    # ------------------------------------------------------------------
    def _finish_fail(self, message: str) -> None:
        job, self._job = self._job, None
        self._timer.stop()
        if job is not None:
            cb = job.get("on_failed")
            if cb is not None:
                cb(message)

    def _finish_ready(self) -> None:
        job, self._job = self._job, None
        self._timer.stop()
        if job is None:
            return
        info = {
            "mode": "background" if (job["wt"] is not None and job["background"]) else "foreground",
            "target": job["wt"] if job["background"] else None,
            "hwnd": job["wt"].hwnd if job["wt"] is not None else job["origin_hwnd_target"],
            "events": job["events"],
            "fell_back": job["fell_back"],
        }
        if job["wt"] is not None:
            # 无论前台真实输入还是后台投递，都先把坐标换算到目标窗口当前位置
            info["events"] = map_events_for_window(
                job["events"], job["wt"].hwnd, job["spec"])
        cb = job.get("on_ready")
        if cb is not None:
            cb(info)

    def _step(self) -> None:
        job = self._job
        if job is None or job["gen"] != self._gen:
            return
        spec = job["spec"]
        phase = job["phase"]

        if phase == "init":
            if spec is None:
                # 无指定目标窗口（全局宏）：先收起本面板，让焦点离开本软件
                self._call_hide(job)
                job["phase"] = "global_wait"
                self._timer.start(110)
                return
            # 有目标窗口：先解析，找不到绝不能静默全局乱点
            wt = winput.resolve_target(spec)
            if wt is None or not wt.alive():
                if job["allow_fallback"]:
                    job["fell_back"] = True
                    job["spec"] = None
                    self._call_hide(job)
                    job["phase"] = "global_wait"
                    self._timer.start(110)
                    return
                self._finish_fail(
                    f"找不到目标窗口「{window_label(spec)}」，已取消回放，"
                    "避免误操作当前前台软件。请打开目标窗口或重新选择目标。")
                return
            job["wt"] = wt
            if job["background"]:
                # 显式选择后台投递：不隐藏本窗口、不抢鼠标焦点，直接投递
                if wt.is_minimized():
                    restore_if_minimized(wt.hwnd)
                self._finish_ready()
                return
            if not job["auto_focus"]:
                # 主要用于测试或无 GUI 环境：不做窗口切换直接回调
                self._finish_ready()
                return
            restore_if_minimized(wt.hwnd)
            # 顺序关键：先隐藏自己的面板，再激活目标窗口！
            # 若先激活目标再最小化自己，最小化自己时 Windows 会重新分配焦点，把目标焦点抢走。
            self._call_hide(job)
            job["phase"] = "focus_settle"
            self._timer.start(130)
            return

        if phase == "focus_settle":
            job["phase"] = "focus"
            job["tries"] = 0
            self._step()
            return

        if phase == "focus":
            hwnd = job["wt"].hwnd
            if not winput.window_alive(hwnd):
                if job["allow_fallback"]:
                    job["fell_back"] = True
                    job["wt"] = None
                    job["spec"] = None
                    job["phase"] = "global_wait"
                    self._timer.start(110)
                    return
                self._finish_fail(
                    f"目标窗口「{window_label(job['spec'])}」已关闭，回放已停止。")
                return
            restore_if_minimized(hwnd)
            activate_hwnd(hwnd)
            job["tries"] += 1
            # 给窗口切换留一点生效时间；最后统一在 _verify_focus 里判定
            self._timer.start(55 if job["tries"] < 7 else 90)
            job["phase"] = "verify_focus"
            return

        if phase == "verify_focus":
            hwnd = job["wt"].hwnd
            if foreground_handle() == hwnd:
                # 前台已确认是目标窗口，再稍等 50ms 让输入焦点控件就绪
                job["phase"] = "focus_ready"
                self._timer.start(50)
                return
            if job["tries"] < 8:
                job["phase"] = "focus"
                self._timer.start(50)
                return
            self._finish_fail(
                f"目标窗口「{window_label(job['spec'])}」未能切到前台，已取消回放。"
                "若对方以管理员身份运行，请右键「以管理员身份运行」本软件后重试。")
            return

        if phase == "focus_ready":
            if foreground_handle() != job["wt"].hwnd:
                # 最后一刻焦点被别的窗口抢走（如弹窗），重试而不是盲打
                job["phase"] = "focus"
                if job["tries"] >= 10:
                    self._finish_fail("回放前焦点被其它弹窗抢占，已取消本次回放。")
                    return
                self._timer.start(40)
                return
            self._finish_ready()
            return

        if phase == "global_wait":
            # 全局宏：若热键是在外部软件里按下的，把焦点还给那个外部软件
            target_h = job["origin_hwnd"]
            if target_h and not is_own_window(target_h) and winput.window_alive(target_h):
                activate_hwnd(target_h)
                job["origin_hwnd_target"] = target_h
                job["phase"] = "global_verify"
                self._timer.start(90)
            else:
                self._finish_ready()
            return

        if phase == "global_verify":
            target_h = job["origin_hwnd"]
            fg = foreground_handle()
            if fg == target_h or (fg and not is_own_window(fg)):
                self._finish_ready()
                return
            if job["tries"] < 4:
                job["tries"] += 1
                activate_hwnd(target_h)
                self._timer.start(80)
                return
            self._finish_ready()

    @staticmethod
    def _call_hide(job: dict) -> None:
        cb = job.get("hide_cb")
        if cb is not None:
            try:
                cb()
            except Exception:                   # noqa: BLE001
                pass
