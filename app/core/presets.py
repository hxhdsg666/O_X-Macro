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
