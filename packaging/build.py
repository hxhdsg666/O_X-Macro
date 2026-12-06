# -*- coding: utf-8 -*-
"""跨平台打包脚本：PyInstaller(onedir) → 平台产物。

用法：
    python packaging/build.py                 # 自动检测当前平台
    python packaging/build.py --target win    # 明确指定 Windows
    python packaging/build.py --no-installer  # 只出 onedir，不做 setup.exe

Windows 上若已安装 Inno Setup 6/7，会自动接着生成 setup.exe。
macOS / Linux 产出可直接运行的目录（打包成 .app / AppImage 由 CI 后续处理）。
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "output"
BUILD = Path(__file__).resolve().parent / "_build"

APP_NAME = "O_X Macro"
MAIN = ROOT / "main.py"


def run(cmd: list[str], **kw) -> None:
    print("\n$ " + " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=ROOT, check=True, **kw)


def find_inno() -> Path | None:
    """按常见安装路径找 Inno Setup 编译器。"""
    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 7\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 7\ISCC.exe"),
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def build_onedir(target: str) -> Path:
    """用 PyInstaller 打 onedir 目录，返回产物目录。"""
    if OUT.exists():
        shutil.rmtree(OUT)
    if BUILD.exists():
        shutil.rmtree(BUILD)
    OUT.mkdir(parents=True)
    BUILD.mkdir(parents=True)

    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir", "--windowed", "--contents-directory", ".",
        "--name", APP_NAME,
        "--distpath", str(OUT),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        "--add-data", f"{ROOT / 'app/assets/fonts'}{os.pathsep}app/assets/fonts",
        "--add-data", f"{ROOT / 'app/assets/icons'}{os.pathsep}app/assets/icons",
        "--add-data", f"{ROOT / 'app/assets/brand'}{os.pathsep}app/assets/brand",
        "--add-data", f"{ROOT / 'app/skills'}{os.pathsep}app/skills",
        "--collect-all", "pynput",
        str(MAIN),
    ]
    run(cmd)
    dist = OUT / APP_NAME
    if not dist.exists():
        raise RuntimeError(f"PyInstaller 产物不存在: {dist}")
    return dist


def build_installer(dist: Path) -> Path | None:
    """Windows 上调用 Inno Setup 生成 setup.exe。"""
    if platform.system() != "Windows":
        print("Non-Windows: skipping setup.exe (built separately in CI)", flush=True)
        return None
    iscc = find_inno()
    if iscc is None:
        print("Inno Setup not found: skipping setup.exe (use --no-installer to skip explicitly)", flush=True)
        return None
    iss = Path(__file__).resolve().parent / "O_X_Macro.iss"
    run([iscc, str(iss), f"/DAppBuildDir={dist}", f"/DAppOutputDir={OUT}"])
    exe = OUT / "O_X_Macro_Setup.exe"
    return exe if exe.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["auto", "win", "mac", "linux"], default="auto")
    ap.add_argument("--no-installer", action="store_true")
    args = ap.parse_args()

    target = args.target
    if target == "auto":
        sysname = platform.system()
        target = {"Windows": "win", "Darwin": "mac", "Linux": "linux"}.get(sysname, "win")

    print(f"Build target: {target}", flush=True)
    dist = build_onedir(target)
    print(f"onedir output: {dist}", flush=True)

    if not args.no_installer and target == "win":
        exe = build_installer(dist)
        if exe:
            print(f"Installer: {exe}", flush=True)


if __name__ == "__main__":
    main()
