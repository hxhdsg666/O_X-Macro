# -*- coding: utf-8 -*-
"""壁纸引擎核心：配置、壁纸库、轮播、状态、预设。

设置键名与默认值对齐 DSH 插件 dsh-wallpaper-engine 的 settings-schema，
便于对照原插件；但存储落在宿主本机 JSON（config 目录下的 wallpaper.json），
不依赖 DSH / WebGL / 创意工坊。

支持壁纸类型：
- 图片：jpg/png/webp/bmp/gif（gif 交给渲染层按动画播放）
- 视频：mp4/webm/avi/mkv（QtMultimedia 解码）
Application（应用）类不支持，与原插件一致。

所有对外函数都不抛异常：返回 (ok, 结果) 或安全默认值，界面层据此提示。
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
from pathlib import Path

try:                                  # 非 Windows 上只保留手填目录的能力
    import winreg
except ImportError:                   # pragma: no cover - 平台分支
    winreg = None                     # type: ignore[assignment]

from .. import config
from . import we_scan

# ---------------------------------------------------------------------------
# 设置键与默认值（对齐原插件 settings-schema.js；只保留本机能落地的部分）
# ---------------------------------------------------------------------------
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
VIDEO_EXT = {".mp4", ".webm", ".avi", ".mkv", ".mov"}
ALL_EXT = IMAGE_EXT | VIDEO_EXT

# 键 -> 默认值。类型由默认值决定，load 时按默认值做类型矫正。
DEFAULTS: dict = {
    # 壁纸库
    "enabled": False,
    "current": "",            # 当前壁纸的绝对路径
    "library": [],            # 壁纸绝对路径列表（本机文件，绝不上传）
    "hidden_ids": [],         # 隐藏的壁纸路径（软删除，可恢复）
    "labels": {},             # 路径 -> 显示名（保留 WE 项目标题，不用媒体文件名）
    "previews": {},           # 路径 -> 预览图路径（列表缩略图）
    # 播放
    "playbackRate": 1.0,
    "audioMuted": True,       # 默认静音，跟桌面壁纸习惯一致
    "audioVolume": 70,        # 0~100，取消静音后生效
    "startPaused": False,
    "pauseOnHidden": True,
    "pauseOnBlur": False,
    "pauseOnBattery": False,
    "fpsCap": 0,
    "loopWallpaper": True,    # 当前壁纸循环播放；关闭轮播时一直播这一张
    # 轮播
    "rotationEnabled": False,
    "rotationInterval": 30,   # 秒（原插件单位是分钟，桌面端用秒更实用）
    "rotationSeeded": False,
    "rotationGroupId": "",
    "switchTransition": "cut",     # cut / fade / slide
    "switchTransitionDir": "left", # left / right / up / down
    "switchTransitionSpeed": "normal",  # slow / normal / fast
    "pictureSlideSeconds": 0,
    # 外观
    "scrim": 0.25,            # 遮罩浓度 0~1
    "border": 0.35,           # 边框强度 0~1
    "blur": 16,               # 界面模糊（模拟）
    "wallpaperBlur": 0,       # 壁纸自身模糊 px
    "backgroundBrightness": 100,
    "backgroundContrast": 100,
    "backgroundSaturate": 100,
    "wallpaperOpacity": 100,  # 壁纸不透明度 0~100
    "chatVeil": 88,           # 对话区薄纱 0~100；近乎实底，彻底挡住亮壁纸白边
    "accent": "#4f8cff",
    # 高级
    "flip": False,            # 水平镜像
    "objectFit": "cover",     # cover / contain / stretch
    "adapterTarget": "auto",  # auto / primary / all
    "typeFilter": ["video", "web", "image", "scene"],
    "pickerLayout": "fixed",
    "edgeCompat": True,
    # 本机 Wallpaper Engine 识别（空 = 自动探测；可手填项目/工坊目录）
    "weRoot": "",
}


def file_path() -> Path:
    return config.path().with_name("wallpaper.json")


_CACHE: dict | None = None
_CACHE_MTIME: float = 0.0


def invalidate() -> None:
    """配置已落盘时调用；下次 load 重新读，其它调用走内存缓存。"""
    global _CACHE
    _CACHE = None


def load() -> dict:
    """读配置并做类型矫正：损坏文件返回默认值，绝不抛异常。

    设置页一屏会调十几次 load，每次都读磁盘 + json 解析会卡界面；
    这里按文件 mtime 缓存，内容没变就直接返回同一份快照的拷贝。
    """
    global _CACHE, _CACHE_MTIME
    out = dict(DEFAULTS)
    fp = file_path()
    try:
        mtime = fp.stat().st_mtime if fp.exists() else 0.0
        if _CACHE is not None and mtime == _CACHE_MTIME and _CACHE.get("_from_file"):
            return {k: v for k, v in _CACHE.items() if k != "_from_file"}
        _CACHE_MTIME = mtime
        raw = json.loads(fp.read_text("utf-8"))
        if not isinstance(raw, dict):
            cached = dict(out); cached["_from_file"] = True
            _CACHE = cached
            return out
    except Exception:
        cached = dict(out); cached["_from_file"] = True
        _CACHE = cached
        return out
    for k, default in DEFAULTS.items():
        if k not in raw:
            continue
        v = raw[k]
        if isinstance(default, bool):
            out[k] = bool(v)
        elif isinstance(default, int) and not isinstance(default, bool):
            try:
                out[k] = int(v)
            except (TypeError, ValueError):
                pass
        elif isinstance(default, float):
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                pass
        elif isinstance(default, str):
            out[k] = str(v or "")
        elif isinstance(default, list):
            out[k] = list(v) if isinstance(v, list) else []
        elif isinstance(default, dict):
            out[k] = dict(v) if isinstance(v, dict) else {}
    cached = dict(out)
    cached["_from_file"] = True
    _CACHE = cached
    return out


def save(data: dict) -> bool:
    """写配置。返回是否成功，失败由界面层提示。"""
    try:
        merged = load()
        for k in DEFAULTS:
            if k in (data or {}):
                merged[k] = data[k]
        file_path().write_text(
            json.dumps(merged, ensure_ascii=False, indent=2), "utf-8")
        invalidate()
        return True
    except Exception:
        return False


def update(**kwargs) -> bool:
    return save(kwargs)


def reset() -> bool:
    """恢复出厂设置：直接删文件，下次 load 取默认值。"""
    try:
        if file_path().exists():
            file_path().unlink()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 壁纸库
# ---------------------------------------------------------------------------
def kind_of(path: str | Path) -> str:
    """返回 video / image / gif / unknown。"""
    ext = Path(str(path or "")).suffix.lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext == ".gif":
        return "gif"
    if ext in IMAGE_EXT:
        return "image"
    return "unknown"


def is_supported(path: str | Path) -> bool:
    return kind_of(path) != "unknown"


def spec_of(path: str | Path) -> tuple[int, int, float]:
    """读取图片尺寸/时长供界面显示，失败返回 (0, 0, 0)。不抛异常。"""
    p = Path(str(path or ""))
    if not p.exists():
        return (0, 0, 0)
    try:
        if kind_of(p) in ("image", "gif"):
            from PySide6.QtGui import QImageReader
            r = QImageReader(str(p))
            size = r.size()
            return (max(0, size.width()), max(0, size.height()), 0.0)
        if kind_of(p) == "video":
            from PySide6.QtMultimedia import QMediaPlayer
            from PySide6.QtCore import QUrl
            player = QMediaPlayer()
            player.setSource(QUrl.fromLocalFile(str(p)))
            # 同步取 duration 在部分后端不稳定，返回 0 由渲染层补齐
            return (0, 0, 0)
    except Exception:
        pass
    return (0, 0, 0)


def scan_directory(directory: str | Path) -> tuple[bool, list[str], str]:
    """扫描目录里的壁纸（不递归到隐藏目录）。返回 (ok, 路径列表, 说明)。"""
    d = Path(str(directory or "")).expanduser()
    if not str(d):
        return (False, [], "目录为空")
    if not d.exists():
        return (False, [], f"目录不存在：{d}")
    if not d.is_dir():
        return (False, [], f"不是目录：{d}")
    found: list[str] = []
    try:
        for entry in sorted(d.iterdir(), key=lambda p: p.name.lower()):
            if entry.name.startswith("."):
                continue
            if entry.is_file() and is_supported(entry):
                found.append(str(entry.resolve()))
    except Exception as exc:
        return (False, [], f"读取失败：{exc}")
    if not found:
        return (True, [], "这个目录里没有支持的图片或视频")
    return (True, found, f"找到 {len(found)} 个壁纸")


# ---------------------------------------------------------------------------
# 本机 Wallpaper Engine 识别
# 只读扫描宿主机器上的 WE 项目 / Steam 创意工坊目录，不联网、不上传。
# 场景 / 网页类无法在本机 Qt 渲染层跑 WebGL，仍能识别并用自带预览图播放。
# ---------------------------------------------------------------------------
WE_WORKSHOP_ID = "431960"                 # Wallpaper Engine 的 Steam AppID
WE_WORKSHOP_IDS = ("431960", "461330")    # 后者兼容历史误写/旧目录


def _unique_dirs(paths) -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    for raw in paths or []:
        p = Path(str(raw or "")).expanduser()
        try:
            key = str(p.resolve(strict=False)).lower()
        except Exception:
            key = str(p).lower()
        if key in seen or not p.is_dir():
            continue
        seen.add(key)
        out.append(p)
    return out


def _registry_dirs() -> list[Path]:
    if winreg is None:                 # pragma: no cover - 平台分支
        return []
    queries = (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_CURRENT_USER,
         r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 431960",
         "InstallLocation"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 431960",
         "InstallLocation"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 431960",
         "InstallLocation"),
    )
    found: list[Path] = []
    for hive, key, name in queries:
        try:
            with winreg.OpenKey(hive, key) as h:
                value, _ = winreg.QueryValueEx(h, name)
            if value:
                found.append(Path(str(value)).expanduser())
        except Exception:
            continue
    # 安装名不一定叫 "Steam App 431960"，按 DisplayName 再兜一层
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for sub_key in (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ):
            try:
                with winreg.OpenKey(hive, sub_key) as root:
                    count = winreg.QueryInfoKey(root)[0]
                    for i in range(min(count, 500)):
                        try:
                            with winreg.OpenKey(root, winreg.EnumKey(root, i)) as item:
                                try:
                                    title, _ = winreg.QueryValueEx(item, "DisplayName")
                                except Exception:
                                    continue
                                if "wallpaper engine" not in str(title).lower():
                                    continue
                                try:
                                    loc, _ = winreg.QueryValueEx(item, "InstallLocation")
                                except Exception:
                                    continue
                                if loc:
                                    found.append(Path(str(loc)).expanduser())
                        except Exception:
                            continue
            except Exception:
                continue
    return found


def _drive_roots() -> list[Path]:
    """浅层扫各盘符常见安装位，只查两三级，不遍历整块盘。"""
    if os.name != "nt":                 # pragma: no cover - 平台分支
        return []
    out: list[Path] = []
    interesting = {"steam", "steamlibrary", "wallpaper engine",
                   "wallpaperengine", "games"}
    parents = {"program files", "program files (x86)", "games"}
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = Path(f"{letter}:/")
        if not drive.exists():
            continue
        try:
            children = list(drive.iterdir())
        except Exception:
            continue
        for child in children:
            if not child.is_dir():
                continue
            low = child.name.lower()
            if low in interesting or low == "steamapps":
                out.append(child if low != "steamapps" else child.parent)
            if low in parents:
                try:
                    for sub in child.iterdir():
                        if sub.is_dir() and ("steam" in sub.name.lower()
                                             or "wallpaper" in sub.name.lower()):
                            out.append(sub)
                except Exception:
                    continue
    return out


def _steam_roots() -> list[Path]:
    candidates = list(_registry_dirs())
    for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            candidates.append(Path(base) / "Steam")
            candidates.append(Path(base))
    for base in candidates:
        if (base / "steamapps").is_dir():
            candidates.append(base / "steamapps")
    roots: list[Path] = []
    for p in candidates:
        if p.name.lower() == "steamapps":
            root = p.parent
        elif (p / "steamapps").is_dir():
            root = p
        else:
            continue
        if root not in roots:
            roots.append(root)
    # 额外挂载的 Steam 库（libraryfolders.vdf）
    for root in list(roots):
        vdf = root / "steamapps" / "libraryfolders.vdf"
        try:
            text = vdf.read_text("utf-8", errors="ignore") if vdf.is_file() else ""
        except Exception:
            text = ""
        for raw in re.findall(r'"path"\s+"([^"]+)"', text, flags=re.I):
            p = Path(raw.replace("\\\\", "\\")).expanduser()
            if (p / "steamapps").is_dir() and p not in roots:
                roots.append(p)
    return roots


def _expand_we_base(base: Path) -> list[Path]:
    """把一个目录扩展成可能的项目父目录（传错层级也能兜住）。"""
    out: list[Path] = []
    if not base.is_dir():
        return out
    if (base / "project.json").is_file():
        out.append(base)
    steamapps = None
    if (base / "steamapps").is_dir():
        steamapps = base / "steamapps"
    elif base.name.lower() == "steamapps":
        steamapps = base
    if steamapps is not None:
        for wid in WE_WORKSHOP_IDS:
            out.append(steamapps / "workshop" / "content" / wid)
        out.append(steamapps / "common" / "Wallpaper Engine" / "projects")
    for wid in WE_WORKSHOP_IDS:
        for rel in (("workshop", "content", wid),
                    ("workshop", wid), ("content", wid)):
            p = base.joinpath(*rel)
            if p.is_dir():
                out.append(p)
    if (base / "projects").is_dir():
        out.append(base / "projects")
    normalized = base.name.lower().replace("_", " ")
    if normalized == "wallpaper engine":
        out.append(base / "projects")
    if base.name.lower() == "projects":
        out.append(base)
    if any(part.lower() in WE_WORKSHOP_IDS for part in base.parts):
        out.append(base)
    return out


def _roots_from_custom(path: str | Path) -> list[Path]:
    """手填目录可能指到 WE 安装根 / Steam 根 / 工坊根 / 项目父目录，都兜住。"""
    p = Path(path).expanduser()
    if we_scan.is_wallpaper_engine_root(p):
        return [r for r in we_scan.scan_roots(p, []) if r.is_dir()]
    roots: list[Path] = []
    for rel in (
        "steamapps/workshop/content/" + we_scan.WE_APPID,
        "workshop/content/" + we_scan.WE_APPID,
        "workshop/" + we_scan.WE_APPID,
        "projects", "projects/defaultprojects", "projects/myprojects",
    ):
        q = p.joinpath(*rel.split("/"))
        if q.is_dir():
            roots.append(q)
    roots.extend(we_scan.scan_roots(None, [p]))
    roots.append(p)
    return we_scan.unique(r for r in roots if r.is_dir())


def we_roots() -> list[Path]:
    """扫描根，直接走原插件 scanRootsP 的 Python 直译，不再另算一套。"""
    roots: list[Path] = []
    custom = str(load().get("weRoot") or "").strip()
    if custom:
        # 手填目录是显式覆盖：不要再掺自动探测结果，否则机器上装了 WE 时
        # 用户想扫某个库却被真实库淹没。
        return _roots_from_custom(custom)
    install = we_scan.locate_wallpaper_engine()
    roots.extend(we_scan.scan_roots(install, we_scan.owning_libraries()))
    return we_scan.unique(r for r in roots if r.is_dir())


def _project_dirs(root: Path) -> list[Path]:
    if (root / "project.json").is_file():
        return [root]
    found: list[Path] = []
    try:
        for d in root.iterdir():
            if not d.is_dir():
                continue
            if (d / "project.json").is_file():
                found.append(d)
                continue
            # WE 自建项目常按 defaultprojects / myprojects 再分一层
            try:
                found.extend(
                    sub for sub in d.iterdir()
                    if sub.is_dir() and (sub / "project.json").is_file())
            except Exception:
                continue
    except Exception:
        return []
    return _unique_dirs(found)


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text("utf-8", errors="ignore"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _find_media(folder: Path, skip_preview: bool = True) -> Path | None:
    try:
        entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except Exception:
        return None
    for p in entries:
        if p.is_file() and is_supported(p):
            if skip_preview and p.name.lower().startswith("preview"):
                continue
            return p
    return None


def _resolve_we_media(folder: Path, project: dict) -> tuple[Path | None, Path | None]:
    """返回 (可播放媒体, 预览图)。场景/网页没有可播放体时用预览图兜底。"""
    preview: Path | None = None
    declared = str(project.get("preview") or "").strip()
    if declared:
        p = folder / declared
        if p.is_file() and is_supported(p):
            preview = p
    if preview is None:
        for name in ("preview.mp4", "preview.webm", "preview.gif", "preview.jpg",
                     "preview.jpeg", "preview.png", "preview.webp"):
            p = folder / name
            if p.is_file() and is_supported(p):
                preview = p
                break

    media: Path | None = None
    rel = str(project.get("file") or "").strip()
    if rel:
        candidate = folder / rel
        if candidate.is_file() and is_supported(candidate):
            media = candidate
        elif candidate.is_file() and candidate.suffix.lower() == ".json":
            nested = _read_json(candidate)
            nested_rel = str(nested.get("file") or "").strip()
            if nested_rel:
                for base in (candidate.parent, folder):
                    p = base / nested_rel
                    if p.is_file() and is_supported(p):
                        media = p
                        break
            if media is None:
                media = _find_media(candidate.parent) or _find_media(folder)
    if media is None:
        media = _find_media(folder)
    return (media, preview)


def _we_display(row: dict) -> dict:
    """把 we_scan 的清单条目转成设置页需要的展示结构。"""
    folder = Path(row["dirAbs"])
    kind = str(row.get("type") or "unknown")
    media = Path(row["fileAbs"]) if row.get("fileAbs") else None
    preview = Path(row["previewAbs"]) if row.get("previewAbs") else None
    if preview is None and kind == "image" and media is not None:
        preview = media
    if kind in ("scene", "web"):
        # scene.pkg / html 本机没有 WebGL 运行时，只能拿 WE 自带预览图播。
        usable = preview is not None
        reason = ("用自带预览图播放（本机不渲染 WebGL/网页）" if usable
                  else "没有可用画面")
    elif kind == "image" and len(row.get("slides") or []) > 1:
        usable = media is not None
        reason = f"幻灯片 {len(row['slides'])} 张"
    else:
        usable = media is not None
        reason = "可直接播放" if usable else "没有可用画面"
    playable_media = None if kind in ("scene", "web") else media
    return {
        "id": f"we:{folder}",
        "name": str(row.get("title") or folder.name),   # 用 WE 的 title，不用媒体文件名
        "type": kind,
        "path": str(folder),
        "media": str(playable_media) if playable_media else "",
        "preview": str(preview) if preview else "",
        "usable": usable,
        "reason": reason,
        "source": "workshop" if WE_WORKSHOP_ID in [p.lower() for p in folder.parts]
        else "project",
        "slides": [str(folder / s) for s in (row.get("slides") or [])],
    }


def _single_project_rows(folder: Path) -> list[dict]:
    proj = we_scan.read_project(folder)
    if not proj:
        return []
    declared = proj["file"] if we_scan.is_contained(
        folder, folder / proj["file"]) else None
    rel = (we_scan.resolve_scene_main_file(folder, declared)
           if proj["type"] == "scene" else declared)
    if not rel:
        return []
    preview = None
    if proj.get("preview"):
        candidate = (folder / proj["preview"]).resolve()
        if we_scan.is_contained(folder, candidate):
            preview = candidate
    proj.update({
        "dirAbs": folder,
        "fileAbs": (folder / rel).resolve(),
        "previewAbs": preview,
        "root": str(folder.parent),
    })
    return [proj]


def scan_wallpaper_engine(root: str | Path | None = None) -> tuple[bool, list[dict], str]:
    """扫描本机 WE 项目，核心逻辑来自 we_scan.py 的原插件直译。

    root=None 自动探测；传目录时支持项目目录 / 工坊目录 / WE 安装根 / Steam 根。
    返回 (ok, items, 说明)。
    """
    if root:
        p = Path(str(root)).expanduser()
        if not p.exists():
            return (False, [], f"目录不存在：{p}")
        if (p / "project.json").is_file():
            rows = _single_project_rows(p)
        elif we_scan.is_wallpaper_engine_root(p):
            rows = we_scan.enumerate_wallpapers(p, [])
        else:
            rows = we_scan.enumerate_from_roots(_roots_from_custom(p))
    else:
        roots = we_roots()               # 手填目录在这里生效（显式覆盖）
        if not roots:
            return (False, [], "没找到本机 Wallpaper Engine 目录，点「指定目录」手动选")
        rows = we_scan.enumerate_from_roots(roots)
    if not rows:
        return (True, [], "这些目录里没有找到有效的壁纸项目")
    items = [_we_display(row) for row in rows[:500]]
    playable = sum(1 for it in items if it["usable"])
    msg = f"找到 {len(items)} 个本机壁纸，{playable} 个可直接用于当前播放器"
    return (True, items, msg)


def add_paths(paths, labels=None, previews=None) -> tuple[int, list[str]]:
    """加入壁纸库：去重、过滤不支持/不存在的文件。

    labels/previews 是可选的 {媒体路径: 值} 映射：WE 项目加入时保留原项目的
    title 与预览图，列表就不会只显示一个 Edited.mp4。
    """
    cur = load()
    library = list(cur.get("library") or [])
    seen = set(library)
    label_map = {str(k): str(v) for k, v in (labels or {}).items()}
    preview_map = {str(k): str(v) for k, v in (previews or {}).items()}
    labels_out = dict(cur.get("labels") or {})
    previews_out = dict(cur.get("previews") or {})
    added = 0
    errors: list[str] = []
    for raw in paths or []:
        p = Path(str(raw or "")).expanduser()
        if not p.exists() or not p.is_file():
            errors.append(f"文件不存在：{p.name or raw}")
            continue
        if not is_supported(p):
            errors.append(f"格式不支持：{p.name}")
            continue
        resolved = str(p.resolve())
        key = str(raw)
        if resolved in label_map:
            labels_out[resolved] = label_map[resolved]
        elif key in label_map:
            labels_out[resolved] = label_map[key]
        if resolved in preview_map:
            previews_out[resolved] = preview_map[resolved]
        elif key in preview_map:
            previews_out[resolved] = preview_map[key]
        if resolved in seen:
            continue
        library.append(resolved)
        seen.add(resolved)
        added += 1
    cur["library"] = library
    cur["labels"] = labels_out
    cur["previews"] = previews_out
    save(cur)
    return (added, errors)


def remove_path(path: str, hard: bool = False) -> bool:
    """移除壁纸。hard=False 只从库里摘掉（隐藏，可恢复），不动原文件。"""
    cur = load()
    library = [p for p in (cur.get("library") or []) if p != path]
    cur["library"] = library
    hidden = list(cur.get("hidden_ids") or [])
    if hard:
        hidden = [p for p in hidden if p != path]
        try:                       # 硬删除仅限用户明确要求，且只删这一个文件
            p = Path(path)
            if p.exists() and p.is_file():
                p.unlink()
        except Exception:
            pass
    else:
        if path not in hidden:
            hidden.append(path)
    cur["hidden_ids"] = hidden
    for key in ("labels", "previews"):
        mapping = dict(cur.get(key) or {})
        mapping.pop(path, None)
        cur[key] = mapping
    if cur.get("current") == path:
        # 回退到「可见且文件仍在」的壁纸，绝不能指到已隐藏或已删除的路径：
        # 否则播放层会继续加载一张列表里已经看不到的视频，甚至反复重试卡住界面。
        hidden_set = set(hidden)
        fallback = next(
            (p for p in library if p not in hidden_set and Path(p).is_file()), ""
        )
        cur["current"] = fallback
        if not fallback:
            cur["enabled"] = False
    return save(cur)


def restore_hidden(path: str) -> bool:
    cur = load()
    hidden = [p for p in (cur.get("hidden_ids") or []) if p != path]
    cur["hidden_ids"] = hidden
    if Path(path).exists() and path not in (cur.get("library") or []):
        cur["library"] = list(cur.get("library") or []) + [path]
    return save(cur)


def visible_library(cfg: dict | None = None) -> list[str]:
    c = cfg or load()
    hidden = set(c.get("hidden_ids") or [])
    return [p for p in (c.get("library") or []) if p not in hidden]


# ---------------------------------------------------------------------------
# 轮播
# ---------------------------------------------------------------------------
def next_wallpaper(cfg: dict | None = None, current: str | None = None,
                   step: int = 1) -> str:
    """按当前配置算下一张壁纸。空库返回空串，不抛异常。"""
    c = cfg or load()
    items = visible_library(c)
    if not items:
        return ""
    items = [p for p in items if Path(p).exists()]
    if not items:
        return ""
    cur = current if current is not None else str(c.get("current") or "")
    if c.get("rotationSeeded") or not cur or cur not in items:
        # 播种一次后固定用同一个种子，保证顺序稳定可复现
        seeded = random.Random(20261205)
        order = list(items)
        seeded.shuffle(order)
        items = order
    if cur not in items:
        return items[0]
    i = items.index(cur)
    return items[(i + step) % len(items)]


def pick_random(cfg: dict | None = None) -> str:
    c = cfg or load()
    items = [p for p in visible_library(c) if Path(p).exists()]
    return random.choice(items) if items else ""


# ---------------------------------------------------------------------------
# 预设：整套配置导入导出（对齐原插件"外观预设整套导入导出"）
# ---------------------------------------------------------------------------
def export_preset(dest: str | Path) -> tuple[bool, str]:
    try:
        data = load()
        payload = {
            "format": "o-x-wallpaper-preset",
            "version": 1,
            "settings": {k: data.get(k) for k in DEFAULTS},
        }
        Path(dest).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
        return (True, "预设已导出")
    except Exception as exc:
        return (False, f"导出失败：{exc}")


def import_preset(src: str | Path) -> tuple[bool, str]:
    try:
        raw = json.loads(Path(src).read_text("utf-8"))
        if not isinstance(raw, dict) or raw.get("format") != "o-x-wallpaper-preset":
            return (False, "不是有效的壁纸预设文件")
        settings = raw.get("settings")
        if not isinstance(settings, dict):
            return (False, "预设缺少设置内容")
        save(settings)
        return (True, "预设已导入")
    except FileNotFoundError:
        return (False, "文件不存在")
    except json.JSONDecodeError:
        return (False, "预设文件是损坏的 JSON")
    except Exception as exc:
        return (False, f"导入失败：{exc}")


def backup_current() -> str:
    """导入前的本地备份路径，失败返回空串。"""
    try:
        src = file_path()
        if not src.exists():
            return ""
        dst = src.with_name("wallpaper.before-import.json")
        shutil.copy2(src, dst)
        return str(dst)
    except Exception:
        return ""
