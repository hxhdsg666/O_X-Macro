#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""huXuh's Macro 手机版 · Android APK 构建脚本（不依赖 Gradle / Android Studio）。

依赖：JDK 17（javac / keytool / java）+ Android SDK（platforms;android-34、build-tools;34.0.0）。
默认在仓库的 design/redesign/android_tools/ 下查找；也可用环境变量覆盖：
    HUXUH_JAVA_HOME   JDK 根目录
    HUXUH_ANDROID_SDK Android SDK 根目录

说明：aapt2 在 Windows 下不支持非 ASCII 路径，所以先在系统临时目录（纯 ASCII 路径）里
复制源码/资源并构建，最后把 APK 拷回 mobile/android/output/。

用法：
    python mobile/android/build_apk.py
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..'))
WEB = os.path.abspath(os.path.join(ROOT, '..'))
OUT = os.path.join(ROOT, 'output')
TOOLS = os.path.join(REPO, 'design', 'redesign', 'android_tools')
STAGE = os.path.join(tempfile.gettempdir(), 'huxuh_macro_android_build')
BUILD = os.path.join(STAGE, 'build')
VERSION = '1.3.2'
VERSION_CODE = '5'
# 固定签名密钥放在仓库内持久目录（绝不能放临时 STAGE，否则每次构建换签名 → 覆盖安装失败 → 卸载重装丢无障碍授权）
KEYSTORE_DIR = os.path.join(ROOT, 'keystore')
KEYSTORE_FILE = os.path.join(KEYSTORE_DIR, 'huxuh_mobile.keystore')


def find_jdk() -> str:
    javac_name = 'javac.exe' if os.name == 'nt' else 'javac'
    for env in (os.environ.get('HUXUH_JAVA_HOME'), os.environ.get('JAVA_HOME')):
        if env and os.path.isfile(os.path.join(env, 'bin', javac_name)):
            return env
    which_javac = shutil.which('javac')
    if which_javac and os.path.isfile(which_javac):
        return os.path.dirname(os.path.dirname(os.path.abspath(which_javac)))
    base = os.path.join(TOOLS, 'jdk')
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            cand = os.path.join(base, name)
            if os.path.isfile(os.path.join(cand, 'bin', javac_name)):
                return cand
    raise SystemExit('找不到 JDK：请设置 HUXUH_JAVA_HOME / JAVA_HOME 或把 JDK 解压到 design/redesign/android_tools/jdk/')


def find_sdk() -> str:
    for env in (os.environ.get('HUXUH_ANDROID_SDK'), os.environ.get('ANDROID_HOME'), os.environ.get('ANDROID_SDK_ROOT')):
        if env and os.path.isdir(env):
            return env
    cand = os.path.join(TOOLS, 'sdk')
    if os.path.isdir(cand):
        return cand
    raise SystemExit('找不到 Android SDK：请设置 HUXUH_ANDROID_SDK / ANDROID_HOME 或安装到 design/redesign/android_tools/sdk/')


def exe(d: str, name: str) -> str:
    p = os.path.join(d, name + ('.exe' if os.name == 'nt' else ''))
    if not os.path.isfile(p):
        p = os.path.join(d, name + ('.bat' if os.name == 'nt' else ''))
    return p


def run(cmd, cwd=None):
    shown = [os.path.basename(c) if os.path.isabs(c) else c for c in cmd[:6]]
    print('  $ ' + ' '.join(shown))
    r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stdout[-4000:])
        raise SystemExit('command failed (exit %d): %s' % (r.returncode, ' '.join(cmd)))
    if r.stdout.strip():
        for ln in [x for x in r.stdout.strip().splitlines() if x.strip()][-3:]:
            print('    ' + ln[:220])
    return r.stdout


def stage_sources():
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE, exist_ok=True)
    shutil.copy2(os.path.join(ROOT, 'AndroidManifest.xml'), os.path.join(STAGE, 'AndroidManifest.xml'))
    # manifest 里硬编码的版本号以这里为准：staging 时替换成 VERSION/VERSION_CODE，
    # 否则 aapt2 --version-code/--version-name 不生效（manifest 属性优先）。
    manifest_path = os.path.join(STAGE, 'AndroidManifest.xml')
    with open(manifest_path, 'r', encoding='utf-8') as mf:
        manifest = mf.read()
    import re as _re
    manifest = _re.sub(r'android:versionCode="[^"]*"', 'android:versionCode="%s"' % VERSION_CODE, manifest)
    manifest = _re.sub(r'android:versionName="[^"]*"', 'android:versionName="%s"' % VERSION, manifest)
    with open(manifest_path, 'w', encoding='utf-8') as mf:
        mf.write(manifest)
    shutil.copytree(os.path.join(ROOT, 'res'), os.path.join(STAGE, 'res'))
    shutil.copytree(os.path.join(ROOT, 'java'), os.path.join(STAGE, 'java'))
    www = os.path.join(STAGE, 'assets', 'www')
    os.makedirs(www, exist_ok=True)
    for name in ('index.html', 'manifest.webmanifest'):
        shutil.copy2(os.path.join(WEB, name), os.path.join(www, name))
    for name in ('css', 'js', 'icons', 'assets', 'skills'):
        src_dir = os.path.join(WEB, name)
        if os.path.isdir(src_dir):
            shutil.copytree(src_dir, os.path.join(www, name))
    print('  网页资源已复制到 assets/www (%d 个文件)' % sum(len(fs) for _, _, fs in os.walk(www)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep-stage', action='store_true', help='构建后保留临时目录（排查用）')
    args = ap.parse_args()
    jdk = find_jdk()
    sdk = find_sdk()
    jbin = os.path.join(jdk, 'bin')
    java = exe(jbin, 'java')
    javac = exe(jbin, 'javac')
    keytool = exe(jbin, 'keytool')
    bt_root = os.path.join(sdk, 'build-tools')
    bt_ver = '34.0.0' if os.path.isdir(os.path.join(bt_root, '34.0.0')) else (sorted(os.listdir(bt_root))[-1] if os.path.isdir(bt_root) else '')
    bt = os.path.join(bt_root, bt_ver)
    plat_root = os.path.join(sdk, 'platforms')
    plat = os.path.join(plat_root, 'android-34') if os.path.isdir(os.path.join(plat_root, 'android-34')) else os.path.join(plat_root, sorted(os.listdir(plat_root))[-1])
    android_jar = os.path.join(plat, 'android.jar')
    aapt2 = exe(bt, 'aapt2')
    zipalign = exe(bt, 'zipalign')
    d8_jar = os.path.join(bt, 'lib', 'd8.jar')
    apksigner_jar = os.path.join(bt, 'lib', 'apksigner.jar')
    for p in (android_jar, aapt2, zipalign, d8_jar, apksigner_jar):
        if not os.path.isfile(p):
            raise SystemExit('缺少构建工具: ' + p)
    print('JDK :', jdk)
    print('SDK :', sdk, '| build-tools', bt_ver)
    print('stage:', STAGE)
    os.makedirs(OUT, exist_ok=True)

    print('[1/7] 准备构建目录与网页资源')
    stage_sources()
    os.makedirs(BUILD, exist_ok=True)

    print('[2/7] aapt2 compile + link')
    res_zip = os.path.join(BUILD, 'res.zip')
    run([aapt2, 'compile', '--dir', os.path.join(STAGE, 'res'), '-o', res_zip], cwd=STAGE)
    unsigned = os.path.join(BUILD, 'unsigned.apk')
    gen = os.path.join(BUILD, 'gen')
    run([aapt2, 'link', '-o', unsigned, '-I', android_jar,
         '--manifest', os.path.join(STAGE, 'AndroidManifest.xml'), '-R', res_zip,
         '--java', gen, '--min-sdk-version', '26', '--target-sdk-version', '34',
         '--version-code', VERSION_CODE, '--version-name', VERSION, '--auto-add-overlay',
         '-A', os.path.join(STAGE, 'assets')], cwd=STAGE)

    print('[3/7] javac 编译 Java 源码')
    classes = os.path.join(BUILD, 'classes')
    os.makedirs(classes, exist_ok=True)
    srcs = glob.glob(os.path.join(STAGE, 'java', '**', '*.java'), recursive=True)
    srcs += glob.glob(os.path.join(gen, '**', '*.java'), recursive=True)
    run([javac, '-encoding', 'UTF-8', '-source', '8', '-target', '8', '-Xlint:-options',
         '-classpath', android_jar, '-d', classes] + srcs, cwd=STAGE)

    print('[4/7] d8 生成 classes.dex')
    dex_dir = os.path.join(BUILD, 'dex')
    os.makedirs(dex_dir, exist_ok=True)
    class_files = glob.glob(os.path.join(classes, '**', '*.class'), recursive=True)
    run([java, '-cp', d8_jar, 'com.android.tools.r8.D8', '--release', '--min-api', '26',
         '--lib', android_jar, '--output', dex_dir] + class_files, cwd=STAGE)
    dex = os.path.join(dex_dir, 'classes.dex')
    if not os.path.isfile(dex):
        raise SystemExit('d8 没有生成 classes.dex')

    print('[5/7] 打包 classes.dex')
    unaligned = os.path.join(BUILD, 'unaligned.apk')
    shutil.copy2(unsigned, unaligned)
    with zipfile.ZipFile(unaligned, 'a', zipfile.ZIP_DEFLATED) as z:
        z.write(dex, 'classes.dex')
    aligned = os.path.join(BUILD, 'aligned.apk')
    run([zipalign, '-f', '4', unaligned, aligned], cwd=STAGE)

    print('[6/7] 签名（固定密钥，保证覆盖安装保留无障碍授权）')
    os.makedirs(KEYSTORE_DIR, exist_ok=True)
    if not os.path.isfile(KEYSTORE_FILE):
        run([keytool, '-genkeypair', '-keystore', KEYSTORE_FILE, '-alias', 'androiddebugkey',
             '-storepass', 'android', '-keypass', 'android', '-keyalg', 'RSA', '-keysize', '2048',
             '-validity', '36500', '-dname', 'CN=huXuh Mobile,O=huXuh,C=CN'], cwd=STAGE)
    # 复制到纯 ASCII 临时路径签名，密钥原件永不删除
    keystore = os.path.join(BUILD, 'sign.keystore')
    shutil.copy2(KEYSTORE_FILE, keystore)
    print('  使用固定密钥:', KEYSTORE_FILE)
    out_apk = os.path.join(OUT, 'huXuh_Macro_Mobile_%s.apk' % VERSION)
    if os.path.isfile(out_apk):
        os.remove(out_apk)
    run([java, '-jar', apksigner_jar, 'sign', '--ks', keystore, '--ks-key-alias', 'androiddebugkey',
         '--ks-pass', 'pass:android', '--key-pass', 'pass:android', '--out', out_apk, aligned], cwd=STAGE)

    print('[7/7] 校验 APK')
    run([java, '-jar', apksigner_jar, 'verify', '--verbose', out_apk], cwd=STAGE)
    badging = run([aapt2, 'dump', 'badging', out_apk], cwd=STAGE)
    size_mb = os.path.getsize(out_apk) / 1024 / 1024
    print('---')
    for ln in badging.splitlines():
        if ln.startswith(('package:', 'application-label:', 'launchable-activity:', 'uses-permission:', 'sdkVersion:', 'targetSdkVersion:')):
            print('  ' + ln)
    idsig = out_apk + '.idsig'
    if os.path.isfile(idsig):
        os.remove(idsig)
    print('APK: %s (%.2f MB)' % (out_apk, size_mb))
    if not args.keep_stage:
        shutil.rmtree(STAGE, ignore_errors=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
