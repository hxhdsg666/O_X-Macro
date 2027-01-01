# -*- coding: utf-8 -*-
"""本机 Wallpaper Engine 探测 / 清单扫描（Python 直译 port）。

对应原插件：
- lib/steam-discovery.js  → steam_probe_dirs / libraries_from_vdf /
  locate_wallpaper_engine / is_wallpaper_engine_root / owning_libraries
- lib/wallpaper-scan.js   → scan_roots / hidden_entry_names / read_project /
  resolve_scene_main_file / enumerate_wallpapers / list_images

保留原实现的判定口径：
- 工坊 AppID = 431960；
- libraryfolders.vdf 只认包含该 AppID 的库；
- 安装根靠 distribution/version.json 等标记文件判定；
- 扫描根 = <安装根>/projects/{defaultprojects,myprojects} + 各库的 workshop/content/431960；
- visibility.json 里 false 的项目视为「已从库中移除」；
- project.json 的 file/preview 必须留在项目目录内；
- 应用类壁纸整类丢弃；场景声明 scene.json 但实际只有 scene.pkg 时按兜底顺序解析。

只做只读扫描，不联网、不写 WE 的任何文件。所有函数吞异常返回安全值。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

try:
    import winreg
except ImportError:                   # pragma: no cover - 平台分支
    winreg = None                     # type: ignore[assignment]

WE_APPID = "431960"                   # Wallpaper Engine Steam AppID

IMAGE_EXT_RE = re.compile(r"\.(jpe?g|png|webp|gif|bmp|avif)$", re.I)
KINDS = ("scene", "video", "web", "image")
ENTRY_EXT = {
    "scene": {"pkg", "json"},
    "web": {"html", "htm", "js"},
    "video": {"mp4", "webm", "mkv", "mov", "avi", "m4v"},
    "image": {"jpg", "jpeg", "png", "webp", "gif", "bmp", "avif"},
}
SLIDE_SWITCH_MS = {1: 60000, 2: 300000, 3: 600000,
                   4: 1800000, 5: 3600000}
SLIDE_MAX = 2000
SLIDE_MAX_DEPTH = 3
WE_INSTALL_MARKERS = (
    "wallpaper32.exe", "wallpaper64.exe",
    "distribution/wallpaper32.exe", "distribution/wallpaper64.exe",
    "distribution/version.json",
)
PREVIEW_FALLBACK = ("preview.jpg", "preview.jpeg", "preview.png",
                    "preview.gif", "preview.webp")


def unique(paths) -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    for raw in paths or []:
        p = Path(str(raw)).expanduser()
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def ext_of(path: str | Path) -> str:
    return Path(str(path or "")).suffix.lower().lstrip(".")


def infer_type(file: str | Path) -> str:
    """对应 wallpaper-scan.js 的 inferType。"""
    name = str(file or "").lower()
    if re.search(r"\.(mp4|webm|mkv|avi|mov|m4v)$", name):
        return "video"
    if re.search(r"\.(html?|js)$", name):
        return "web"
    if IMAGE_EXT_RE.search(name):
        return "image"
    return "scene"


def is_contained(root: Path, target: Path) -> bool:
    """原插件的 isContainedLexical：拦住 ../ 越界的 file/preview。"""
    try:
        r = Path(os.path.abspath(str(root)))
        t = Path(os.path.abspath(str(target)))
        return os.path.commonpath((str(r), str(t))).lower() == str(r).lower()
    except (ValueError, OSError):
        return False


def natural_key(name: str):
    """1.jpg < 2.jpg < 10.jpg，与原插件 localeCompare(numeric) 同口径。"""
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", str(name))]


def steam_probe_dirs() -> list[Path]:
    """探测顺序对齐原插件：env → 注册表 → 常见目录 → 盘符浅扫兜底。"""
    out: list[Path] = []
    # DSH_WE_STEAM_ROOT 等价物：显式覆盖优先级最高
    for raw in re.split(r"[,;]", os.environ.get("DSH_WE_STEAM_ROOT", "")):
        if raw.strip():
            out.append(Path(raw.strip()))

    if winreg is not None:             # HKCU\Software\Valve\Steam\SteamPath
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Valve\Steam") as key:
                value, _ = winreg.QueryValueEx(key, "SteamPath")
            if value:
                out.append(Path(str(value)))
        except Exception:
            pass

    for base in ("C:/Program Files (x86)/Steam", "C:/Program Files/Steam",
                 "D:/Steam", "D:/SteamLibrary", "E:/SteamLibrary"):
        out.append(Path(base))

    # 原插件在 Windows 上只靠注册表 + 固定目录；这里多一层浅扫，
    # 否则像 E:\steam 这种非默认盘安装会整个漏掉。
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = Path(f"{letter}:/")
        if not drive.exists():
            continue
        try:
            for child in drive.iterdir():
                if not child.is_dir():
                    continue
                low = child.name.lower()
                if low in {"steam", "steamlibrary"}:
                    out.append(child)
                if low in {"program files", "program files (x86)", "games"}:
                    for sub in child.iterdir():
                        if sub.is_dir() and "steam" in sub.name.lower():
                            out.append(sub)
        except Exception:
            continue

    env_custom = os.environ.get("HUXUH_WE_STEAM_ROOT", "")
    if env_custom.strip():
        out.insert(0, Path(env_custom.strip()))
    return unique(p for p in out if p.is_dir())


def libraries_from_vdf(vdf: Path) -> list[Path]:
    """Valve KeyValues：只收显含 WE AppID 的库（原插件同口径）。"""
    try:
        text = vdf.read_text("utf-8", errors="ignore")
    except Exception:
        return []
    libs: list[Path] = []
    current: str | None = None
    for line in text.splitlines():
        m = re.match(r'^\s*"path"\s+"([^"]+)"\s*$', line)
        if m:
            current = m.group(1).replace("\\\\", "\\")
            continue
        if current and WE_APPID in line:
            p = Path(current).expanduser()
            if p not in libs:
                libs.append(p)
    return libs


def is_wallpaper_engine_root(folder: Path) -> bool:
    """新版 WE 把可执行文件放进 distribution/，标记文件才是稳定判据。"""
    return any((folder / marker).exists() for marker in WE_INSTALL_MARKERS)


def locate_wallpaper_engine() -> Path | None:
    """找 WE 安装根（放 projects/ 和 config.json 的那层）。"""
    probes = steam_probe_dirs()
    libs: list[Path] = []
    for root in probes:
        libs.extend(libraries_from_vdf(root / "steamapps" / "libraryfolders.vdf"))
    candidates = [root / "steamapps" / "common" / "wallpaper_engine"
                  for root in list(probes) + libs]
    candidates.append(Path("C:/Program Files (x86)/Wallpaper Engine"))
    for folder in unique(candidates):
        if is_wallpaper_engine_root(folder):
            return folder
    return None


def owning_libraries() -> list[Path]:
    """只认真的有 workshop/content/431960 的库。"""
    libs: list[Path] = []
    for probe in steam_probe_dirs():
        libs.extend(libraries_from_vdf(
            probe / "steamapps" / "libraryfolders.vdf"))
        ws = probe / "steamapps" / "workshop" / "content" / WE_APPID
        if ws.is_dir():
            libs.append(probe)
    return unique(libs)


def scan_roots(install_dir: Path | None = None,
               libraries=None) -> list[Path]:
    """对应 scanRootsP：签名与枚举必须共用这一套根推导。"""
    roots: list[Path] = []
    if install_dir:
        for sub in ("defaultprojects", "myprojects"):
            p = Path(install_dir) / "projects" / sub
            if p.is_dir():
                roots.append(p)
    for lib in libraries or []:
        ws = Path(lib) / "steamapps" / "workshop" / "content" / WE_APPID
        if ws.is_dir():
            roots.append(ws)
    return unique(roots)


def hidden_entry_names(root: Path) -> set[str]:
    """WE「移出库」只改 visibility.json，项目目录还留在盘上。"""
    try:
        data = json.loads((Path(root) / "visibility.json").read_text(
            "utf-8", errors="ignore"))
    except Exception:
        return set()

    out: set[str] = set()

    def walk(node) -> None:
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if value is False:
                out.add(str(key))
                out.add(str(key).replace("\\", "/"))
                out.add(str(key).replace("\\", "/").rstrip("/").split("/")[-1])
            elif isinstance(value, dict):
                walk(value)

    walk(data)
    return out


def list_images(folder: Path) -> list[str]:
    """递归找图片，条数/深度都封顶，按自然序返回相对路径。"""
    out: list[str] = []

    def walk(current: Path, prefix: str, depth: int) -> None:
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name)
        except Exception:
            return
        for entry in entries:
            if len(out) >= SLIDE_MAX:
                return
            name = entry.name
            if name.startswith("."):
                continue
            rel = f"{prefix}/{name}" if prefix else name
            if entry.is_dir():
                if depth < SLIDE_MAX_DEPTH:
                    walk(entry, rel, depth + 1)
            elif IMAGE_EXT_RE.search(name):
                out.append(rel)

    walk(Path(folder), "", 0)
    out.sort(key=natural_key)
    return out


def read_picture_project(folder: Path, obj: dict) -> dict | None:
    """单图 / 幻灯片项目：真身在 preset，wallpapermode 1 单图 2 幻灯片。"""
    preset = obj.get("preset")
    if not isinstance(preset, dict):
        return None
    try:
        mode = int(preset.get("wallpapermode"))
    except (TypeError, ValueError):
        mode = 0
    custom = str(preset.get("customdirectory") or "").strip()
    single = str(preset.get("image") or "").strip()
    slides: list[str] = []

    if custom and mode in (1, 2):
        prefix = custom.replace("\\", "/").rstrip("/")
        custom_abs = Path(folder) / custom
        if not is_contained(folder, custom_abs):
            return None
        for name in list_images(custom_abs):
            slides.append(f"{prefix}/{name}" if prefix else name)
    elif single and IMAGE_EXT_RE.search(single):
        single_abs = Path(folder) / single
        if (single_abs.is_file() and is_contained(folder, single_abs)
                and is_contained(folder, single_abs.resolve())):
            slides.append(single)
    if not slides:
        return None

    raw_interval = preset.get("imageswitchtimes")
    try:
        interval = int(raw_interval)
    except (TypeError, ValueError):
        interval = 0
    return {
        "file": slides[0],
        "slides": slides,
        "slideIntervalMs": SLIDE_SWITCH_MS.get(interval),
    }


def read_project(folder: Path) -> dict | None:
    """project.json → 清单条目，口径与 wallpaper-scan.js 一致。"""
    pj = Path(folder) / "project.json"
    try:
        obj = json.loads(pj.read_text("utf-8", errors="ignore"))
        if not isinstance(obj, dict):
            return None
        declared = str(obj.get("type") or "").strip().lower()
        file = str(obj.get("file") or "").strip()
        slides: list[str] = []
        slide_interval = None

        if file:
            if declared == "application":
                return None                    # 应用类整类丢弃
            kind = declared if declared in KINDS else infer_type(file)
            if declared in KINDS and ext_of(file) not in ENTRY_EXT[kind]:
                return None                    # 声明类型与实际扩展名不符
            if kind == "image":
                slides = [file]
        else:
            picture = read_picture_project(folder, obj)
            if not picture:
                return None
            if ext_of(picture["file"]) not in ENTRY_EXT["image"]:
                return None
            file = picture["file"]
            slides = picture["slides"]
            slide_interval = picture["slideIntervalMs"]
            kind = "image"

        name = Path(folder).name
        preview = str(obj.get("preview") or "").strip()
        if not preview and kind == "image":
            preview = file
        if not preview:
            for fallback in PREVIEW_FALLBACK:
                if (Path(folder) / fallback).is_file():
                    preview = fallback
                    break

        general = obj.get("general") or {}
        props = general.get("properties") if isinstance(general, dict) else {}
        scheme = props.get("schemecolor") if isinstance(props, dict) else {}
        return {
            "id": name,
            "title": str(obj.get("title") or name),
            "type": kind,
            "file": file,
            "preview": preview or None,
            "slides": slides,
            "slideIntervalMs": slide_interval,
            "contentrating": obj.get("contentrating"),
            "schemeColor": scheme.get("value") if isinstance(scheme, dict) else None,
        }
    except Exception:
        return None


def resolve_scene_main_file(folder: Path, declared: str | None) -> str | None:
    """场景项目常声明 scene.json 却只带 scene.pkg，按原插件顺序兜底。"""
    for candidate in (declared, "scene.pkg", "scene.json"):
        if candidate and (Path(folder) / candidate).is_file():
            return candidate
    try:
        pkgs = [p.name for p in Path(folder).iterdir()
                if p.is_file() and p.suffix.lower() == ".pkg"]
    except Exception:
        return None
    return pkgs[0] if len(pkgs) == 1 else None


def enumerate_from_roots(roots) -> list[dict]:
    """从给定扫描根枚举，签名/枚举共用同一套根推导的落地点。"""
    found: dict[str, dict] = {}
    for root in roots or []:
        hidden = hidden_entry_names(root)
        try:
            entries = sorted(root.iterdir(), key=lambda p: p.name)
        except Exception:
            continue
        for entry in entries:
            if not entry.is_dir() or entry.name in hidden:
                continue
            proj = read_project(entry)
            if not proj or proj["id"] in found:
                continue

            declared = proj["file"] if is_contained(
                entry, entry / proj["file"]) else None
            if proj["type"] == "scene":
                rel = resolve_scene_main_file(entry, declared)
            else:
                rel = declared
            if not rel:
                continue
            file_abs = (entry / rel).resolve()
            if not is_contained(entry, file_abs):
                continue

            slides = [s for s in proj["slides"]
                      if is_contained(entry, entry / s)]
            preview_abs = None
            if proj["preview"]:
                candidate = (entry / proj["preview"]).resolve()
                if is_contained(entry, candidate):
                    preview_abs = candidate

            proj.update({
                "dirAbs": entry,
                "fileAbs": file_abs,
                "previewAbs": preview_abs,
                "slides": slides,
                "root": str(root),
            })
            found[proj["id"]] = proj
    return sorted(found.values(), key=lambda p: natural_key(p["title"]))


def enumerate_wallpapers(install_dir: Path | None = None,
                         libraries=None) -> list[dict]:
    """对应 enumerateWallpapersAsync。"""
    return enumerate_from_roots(scan_roots(install_dir, libraries))
