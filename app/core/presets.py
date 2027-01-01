# -*- coding: utf-8 -*-
"""坐标预设：保存用户在屏幕上取的点，供连点器固定坐标模式使用。"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

from .. import config


@dataclass
class CoordPreset:
    pid: str
    name: str
    x: int
    y: int

    def as_dict(self) -> dict:
        return {"id": self.pid, "name": self.name, "x": self.x, "y": self.y}


class PresetStore:
    """读写 %APPDATA%/huXuh_Macro/coords.json，损坏时安静地重建。"""

    def __init__(self):
        self.items: list[CoordPreset] = []
        self.load()

    @staticmethod
    def _path():
        return config.path().with_name("coords.json")

    def load(self) -> None:
        self.items = []
        try:
            raw = json.loads(self._path().read_text("utf-8"))
        except Exception:
            # 文件损坏/不是 JSON：按类文档「损坏时安静地重建」，立即写回空列表
            try:
                if self._path().exists():
                    self.save()
            except Exception:
                pass
            return
        if not isinstance(raw, list):
            return
        for entry in raw:
            try:
                self.items.append(
                    CoordPreset(
                        pid=str(entry.get("id") or uuid.uuid4().hex[:8]),
                        name=str(entry.get("name") or "未命名"),
                        x=int(entry["x"]),
                        y=int(entry["y"]),
                    )
                )
            except Exception:
                continue

    def save(self) -> None:
        try:
            data = [p.as_dict() for p in self.items]
            self._path().write_text(
                json.dumps(data, ensure_ascii=False, indent=2), "utf-8"
            )
        except Exception:
            pass

    def add(self, name: str, x: int, y: int) -> CoordPreset:
        preset = CoordPreset(uuid.uuid4().hex[:8], name.strip() or "未命名", int(x), int(y))
        self.items.append(preset)
        self.save()
        return preset

    def remove(self, pid: str) -> None:
        self.items = [p for p in self.items if p.pid != pid]
        self.save()

    def get(self, pid: str) -> CoordPreset | None:
        for p in self.items:
            if p.pid == pid:
                return p
        return None

    def default_name(self) -> str:
        return f"坐标 {len(self.items) + 1}"


@dataclass
class PointScheme:
    """一套完整的多点位方案：点位 + 顺序方式 + 循环次数 + 断点续点。"""

    sid: str
    name: str
    points: list[tuple[int, int]]
    multi_mode: str = "sequence"
    multi_cycles: int = 0
    multi_resume: bool = False

    def as_dict(self) -> dict:
        return {
            "id": self.sid,
            "name": self.name,
            "points": [[int(x), int(y)] for x, y in self.points],
            "multi_mode": self.multi_mode,
            "multi_cycles": int(self.multi_cycles),
            "multi_resume": bool(self.multi_resume),
        }


class SchemeStore:
    """读写 %APPDATA%/huXuh_Macro/schemes.json，损坏时安静地重建。"""

    def __init__(self):
        self.items: list[PointScheme] = []
        self.load()

    @staticmethod
    def _path():
        return config.path().with_name("schemes.json")

    def load(self) -> None:
        self.items = []
        try:
            raw = json.loads(self._path().read_text("utf-8"))
        except Exception:
            # 文件损坏/不是 JSON：立即写回空列表，下次保存自然覆盖坏数据
            try:
                if self._path().exists():
                    self.save()
            except Exception:
                pass
            return
        if not isinstance(raw, list):
            return
        for entry in raw:
            try:
                pts: list[tuple[int, int]] = []
                for p in entry.get("points") or []:
                    if isinstance(p, (list, tuple)) and len(p) >= 2:
                        pts.append((int(p[0]), int(p[1])))
                    elif isinstance(p, dict) and "x" in p and "y" in p:
                        pts.append((int(p["x"]), int(p["y"])))
                if not pts:
                    continue
                mode = str(entry.get("multi_mode") or "sequence")
                self.items.append(
                    PointScheme(
                        sid=str(entry.get("id") or uuid.uuid4().hex[:8]),
                        name=str(entry.get("name") or "未命名"),
                        points=pts,
                        multi_mode="parallel" if mode == "parallel" else "sequence",
                        multi_cycles=max(0, int(entry.get("multi_cycles") or 0)),
                        multi_resume=bool(entry.get("multi_resume", False)),
                    )
                )
            except Exception:
                continue

    def save(self) -> None:
        try:
            data = [s.as_dict() for s in self.items]
            self._path().write_text(
                json.dumps(data, ensure_ascii=False, indent=2), "utf-8"
            )
        except Exception:
            pass

    def add(self, name: str, points, multi_mode: str = "sequence",
            multi_cycles: int = 0, multi_resume: bool = False) -> PointScheme:
        scheme = PointScheme(
            uuid.uuid4().hex[:8],
            name.strip() or "未命名",
            [(int(x), int(y)) for x, y in points],
            "parallel" if multi_mode == "parallel" else "sequence",
            max(0, int(multi_cycles or 0)),
            bool(multi_resume),
        )
        self.items.append(scheme)
        self.save()
        return scheme

    def update(self, sid: str, points, multi_mode: str,
               multi_cycles: int, multi_resume: bool) -> PointScheme | None:
        scheme = self.get(sid)
        if scheme is None:
            return None
        scheme.points = [(int(x), int(y)) for x, y in points]
        scheme.multi_mode = "parallel" if multi_mode == "parallel" else "sequence"
        scheme.multi_cycles = max(0, int(multi_cycles or 0))
        scheme.multi_resume = bool(multi_resume)
        self.save()
        return scheme

    def remove(self, sid: str) -> None:
        self.items = [s for s in self.items if s.sid != sid]
        self.save()

    def get(self, sid: str) -> PointScheme | None:
        for s in self.items:
            if s.sid == sid:
                return s
        return None
