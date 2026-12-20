# -*- coding: utf-8 -*-
"""AI 宏生成：配置、环境信息、屏幕截图、模型调用与事件校验。

设计原则：
- 只用标准库做 HTTP（urllib），不引入新依赖，打包无需改参数；
- 所有模型返回都必须过 validate_events()，绝不让脏数据进脚本库；
- 网络请求放在调用方线程里（本模块不创建线程），页面用 QThread 包裹。
"""

from __future__ import annotations

import base64
import ctypes
import json
import os
import platform
import re
from pathlib import Path

from .. import config
from . import patterns, providers

# ---------------------------------------------------------------------------
# 配置：多配置档案 / 服务商 / API Key / 自定义接口 / 模型
#
# 参考 Cherry Studio / LibreChat / Open WebUI 的做法：
# - 接口配置是“档案”，可新建、切换、保存，彼此独立；
# - 对话是“会话”，保留 user/assistant 上下文供二次编辑继续追问；
# - 环境信息与用户偏好放进“记忆”，后续生成自动复用，不重复问用户。
# ---------------------------------------------------------------------------
CFG_KEY = "ai"

DEFAULT_PROVIDER = "openai"
DEFAULT_BASE = providers.get_provider(DEFAULT_PROVIDER)["base"]
DEFAULT_MODEL = providers.get_provider(DEFAULT_PROVIDER)["model"]

DEFAULT_PROFILE_ID = "default"
PROFILE_FIELDS = (
    "provider", "api_key", "keys", "base_url", "model", "model_cache",
    "model_by_provider", "timeout", "auto_version", "no_proxy", "headers",
    "with_screen",
)
_PROFILE_DEFAULTS: dict = {
    "provider": DEFAULT_PROVIDER,
    "api_key": "",
    "keys": {},
    "base_url": "",
    "model": "",
    "model_cache": {},
    "model_by_provider": {},
    "timeout": 60,
    "auto_version": True,
    "no_proxy": False,
    "headers": {},
    "with_screen": True,
}

# ---------------------------------------------------------------------------
# 内置 skill：从 app/skills/*.md 读取
#
# 提示词写在文件里而不是硬编码在代码里：用户能直接打开看、直接改，
# 也能把同一份 skill 复制到自己的 skills 目录做变体。
# 打包时这些 .md 会随 app/skills 一起进包（见 README 打包说明）。
# ---------------------------------------------------------------------------
SKILL_DIR = Path(__file__).resolve().parent.parent / "skills"
_BUILTIN_SKILLS_CACHE: list[dict] | None = None
_BUILTIN_SKILLS_LANG: str = ""

# 兜底提示词：skills 目录没被打进包里时也能用（内容与 macro.md 保持一致）
_FALLBACK_SYSTEM_PROMPT = """你是本机桌面自动化助手，把自然语言需求编译成可逐条回放的宏事件数组。
这套方法不限于游戏：桌面 RPA、办公批处理、网页流程、文件整理、游戏操作都适用。

两条铁律（高于其它所有规则）：
1. 需求逐词复刻：把用户话里每个关键词拆成"要求→落地→事件"对照，逐项核对，
   发数/枪型/灵敏度/起点等一个都不许改，没说的默认值要明写。
2. 移动是独立输出：只要涉及视角/镜头/转身/瞄准/压枪/跟枪，脚本里必须有移动事件，
   第一人称游戏必须用 r（相对移动），不能用 m；点击 c 只管开火，不能替代移动。
   只给点击不给 r 的压枪脚本判为完全失败。

工作方式：先写 `## 分析`，再写 `## 脚本`（单个 json 代码块，里面只有数组）。
分析第一段先给「需求验收表」：用户原文关键词逐字照抄 / 可判定的验收条件（能数能量能比，
带数字，禁写形容词）/ 对应事件；再给反向失败条件清单；用户没说的默认值单独写明来源。
写完脚本回验收表逐行打 ✅/❌，有 ❌ 就改到全过再交。
分析深度按任务复杂度自适应：单一动作 3~6 行；多步流程 8~20 行；
精密/长流程/不可逆/多窗口任务**不设行数上限**，该用小节和表格就用。
分析七个维度：环境、目标、拆解、参数来源、换算、时序预算、风险兜底。每个结论要带数字。
参数缺失用记忆值并写明，信息矛盾按最后/最具体说法为准，做不到的明写"需人工确认"。

事件格式：每个元素含 t（毫秒，从 0 起，单调不减）与 k（类型）。
- k="m" 绝对移动：x, y（桌面 UI 用）
- k="r" 相对移动：dx, dy（单位鼠标计数；游戏视角/压枪只用这个）
- k="c" 点击：x, y, b（left/right/middle/x1/x2）, p（1按下 0松开）
- k="s" 滚轮：x, y, dx, dy（正数向上）
- k="k" 按键：key（如 "a" / "enter" / "ctrl+c"）, p
- k="w" 切换窗口：title, app

点击与按键都要成对：先 p=1 再 p=0，中间留 40~80ms。等待用相邻事件的 t 差值表达。
大位移必须拆成 8~12ms 一小步，一条事件塞几十个计数就是瞬移。
坐标为屏幕物理像素整数。若环境给出游戏窗口区域或游戏内分辨率：
全屏独占时游戏内坐标直接当屏幕坐标；窗口化时屏幕坐标 =
游戏窗口左上角 + 游戏内坐标 × (游戏窗口宽高 ÷ 游戏内分辨率宽高)；
4:3 有黑边时只取游戏画面内的区域。

画面比例闸门（坐标类任务最高优先级）：只要任务要点屏幕具体位置（m/c/s 的 x/y），
而环境里的「游戏内分辨率」或「游戏画面比例」写着未填写/未检测，禁止自己编一个比例
硬生成坐标——那样一定点偏。此时只输出 `## 需要你确认`，一次问清分辨率（如 1280x960）
和比例（4:3/16:9/16:10/21:9，或是否全屏拉伸无黑边），不要给 JSON 数组；用户回答后
下一轮再生成。纯键盘、纯 r 相对移动（压枪转视角）的任务不需要坐标，不适用本条。
用户明确说不用管比例时，按 16:9 全屏估算并在分析里写明假设。

不要生成 alt / win / esc 这类危险键，除非用户明确要求。
只输出本轮要求的两段内容，数组外不要出现第二个数组。
"""




def _read_skill_md(path: Path) -> dict:
    """解析一个 SKILL.md：取 front-matter 的 name/description + 正文当提示词。"""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    name = path.stem
    desc = ""
    desc_en = ""
    body = raw
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) >= 3:
            head = parts[1]
            body = parts[2]
            for line in head.splitlines():
                if ":" not in line:
                    continue
                key, _, val = line.partition(":")
                key = key.strip().lower()
                val = val.strip().strip("'\"")
                if key == "name" and val:
                    name = val
                elif key == "description" and val:
                    desc = val
                elif key == "description_en" and val:
                    desc_en = val
    return {"name": name, "description": desc, "description_en": desc_en,
            "prompt": body.strip()}


def builtin_skills() -> list[dict]:
    """扫描 app/skills 目录，返回内置 skill。

    宏生成排在最前（它是默认项），其余按文件名顺序。
    每次请求都会调用这里，所以做进程内缓存：文件读一次就够，
    避免用户编辑 skill 时读到半截内容导致空 prompt。
    """
    global _BUILTIN_SKILLS_CACHE, _BUILTIN_SKILLS_LANG
    from .. import i18n
    if (_BUILTIN_SKILLS_CACHE is not None
            and _BUILTIN_SKILLS_LANG == i18n.language()):
        return [dict(s) for s in _BUILTIN_SKILLS_CACHE]
    out: list[dict] = []
    if SKILL_DIR.is_dir():
        paths = sorted(SKILL_DIR.glob("*.md"))
        # 宏生成必须排第一：它是默认选中的 skill
        paths.sort(key=lambda p: (0 if p.stem == "macro" else 1, p.name))
        for path in paths:
            item = _read_skill_md(path)
            if not item.get("name"):
                continue
            desc = item.get("description", "")
            if i18n.is_en() and item.get("description_en"):
                desc = item["description_en"]
            out.append({
                "id": f"builtin.{path.stem}",
                "name": item["name"],
                "description": desc,
                "prompt": item.get("prompt", ""),
                "builtin": True,
                "file": str(path),
            })
    # 目录没打进包 / 读失败时，用兜底文案顶上，保证绝不裸奔
    if not any(s["id"] == "builtin.macro" for s in out):
        out.insert(0, {
            "id": "builtin.macro", "name": "宏生成",
            "description": ("Translate natural language into macro event JSON"
                            if i18n.is_en() else "把自然语言翻译成宏事件 JSON 数组"),
            "prompt": _FALLBACK_SYSTEM_PROMPT, "builtin": True, "file": "",
        })
    _BUILTIN_SKILLS_CACHE = [dict(s) for s in out]
    _BUILTIN_SKILLS_LANG = i18n.language()
    return [dict(s) for s in out]


def reload_builtin_skills() -> list[dict]:
    """用户直接改了 skills/*.md 后调用，让缓存失效重新读盘。"""
    global _BUILTIN_SKILLS_CACHE
    _BUILTIN_SKILLS_CACHE = None
    return builtin_skills()


def system_prompt() -> str:
    """内置宏生成提示词；优先取 skills/macro.md，取不到才用兜底文案。"""
    for item in builtin_skills():
        if item["id"] == "builtin.macro":
            return item["prompt"]
    return _FALLBACK_SYSTEM_PROMPT


def skill_file(skill_id: str) -> str:
    """内置 skill 对应的 md 文件路径；自定义 skill 返回空串。"""
    for item in builtin_skills():
        if item["id"] == skill_id:
            return item.get("file", "")
    return ""


# 兼容旧代码里直接引用的常量名
SYSTEM_PROMPT = system_prompt()


def load_cfg() -> dict:
    cfg = config.get(CFG_KEY, {})
    return cfg if isinstance(cfg, dict) else {}


def save_cfg(cfg: dict) -> None:
    config.put(CFG_KEY, _ensure_profiles(cfg))


def _ensure_profiles(cfg: dict) -> dict:
    """老版本只有一份全局配置，首次写入时迁移成默认档案，旧数据不丢。"""
    cfg = dict(cfg or {})
    raw = cfg.get("profiles")
    if not isinstance(raw, list) or not raw:
        legacy = {key: cfg.get(key) for key in PROFILE_FIELDS if key in cfg}
        legacy.update({"id": DEFAULT_PROFILE_ID, "name": "默认配置"})
        cfg["profiles"] = [legacy]
        cfg.setdefault("active_profile", DEFAULT_PROFILE_ID)
    else:
        cleaned = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            one = {"id": str(item.get("id") or DEFAULT_PROFILE_ID),
                   "name": str(item.get("name") or "未命名配置")}
            for key in PROFILE_FIELDS:
                one[key] = item.get(key, _PROFILE_DEFAULTS[key])
            cleaned.append(one)
        cfg["profiles"] = cleaned or [{
            "id": DEFAULT_PROFILE_ID, "name": "默认配置",
            **dict(_PROFILE_DEFAULTS),
        }]
    pid = str(cfg.get("active_profile") or DEFAULT_PROFILE_ID)
    if pid not in {str(p.get("id")) for p in cfg["profiles"]}:
        cfg["active_profile"] = str(cfg["profiles"][0].get("id"))
    return cfg


def _normalize_profile(data: dict | None) -> dict:
    src = data if isinstance(data, dict) else {}
    out = {"id": str(src.get("id") or "").strip(),
           "name": str(src.get("name") or "未命名配置").strip() or "未命名配置"}
    for key in PROFILE_FIELDS:
        value = src.get(key, _PROFILE_DEFAULTS[key])
        if key == "keys" and not isinstance(value, dict):
            value = {}
        if key in ("model_cache", "model_by_provider", "headers") and \
                not isinstance(value, dict):
            value = {}
        out[key] = value
    return out


def profiles() -> list[dict]:
    cfg = _ensure_profiles(load_cfg())
    return [_normalize_profile(p) for p in cfg["profiles"]]


def active_profile_id() -> str:
    cfg = _ensure_profiles(load_cfg())
    return str(cfg.get("active_profile") or DEFAULT_PROFILE_ID)


def get_profile(pid: str | None = None, cfg: dict | None = None) -> dict:
    cfg = _ensure_profiles(cfg if cfg is not None else load_cfg())
    want = str(pid or cfg.get("active_profile") or DEFAULT_PROFILE_ID)
    for item in cfg["profiles"]:
        if str(item.get("id")) == want:
            return _normalize_profile(item)
    first = _normalize_profile(cfg["profiles"][0])
    first["id"] = want
    return first


def _sync_legacy(cfg: dict, profile: dict) -> None:
    """同步旧版顶层字段，兼容外部脚本直接读 config['ai']。"""
    for key in PROFILE_FIELDS:
        cfg[key] = profile.get(key, _PROFILE_DEFAULTS[key])


def save_profile(data: dict, activate: bool = True) -> dict:
    """新建或更新单个档案；其余档案原样保留，绝不是覆盖整份配置。"""
    import uuid

    cfg = _ensure_profiles(load_cfg())
    item = _normalize_profile(data)
    if not item["id"]:
        item["id"] = f"p-{uuid.uuid4().hex[:8]}"
    found = False
    for i, old in enumerate(cfg["profiles"]):
        if str(old.get("id")) == item["id"]:
            cfg["profiles"][i] = item
            found = True
            break
    if not found:
        cfg["profiles"].append(item)
    if activate:
        cfg["active_profile"] = item["id"]
        _sync_legacy(cfg, item)
    save_cfg(cfg)
    return dict(item)


def set_active_profile(pid: str) -> bool:
    cfg = _ensure_profiles(load_cfg())
    if str(pid) not in {str(p.get("id")) for p in cfg["profiles"]}:
        return False
    cfg["active_profile"] = str(pid)
    _sync_legacy(cfg, get_profile(str(pid), cfg))
    save_cfg(cfg)
    return True


def delete_profile(pid: str) -> bool:
    cfg = _ensure_profiles(load_cfg())
    if len(cfg["profiles"]) <= 1:
        return False
    kept = [p for p in cfg["profiles"] if str(p.get("id")) != str(pid)]
    if len(kept) == len(cfg["profiles"]):
        return False
    cfg["profiles"] = kept
    if str(cfg.get("active_profile")) == str(pid):
        cfg["active_profile"] = str(kept[0].get("id"))
        _sync_legacy(cfg, get_profile(str(cfg["active_profile"]), cfg))
    save_cfg(cfg)
    return True


def runtime(overrides: dict | None = None, cfg: dict | None = None) -> dict:
    """当前生效的接口参数。

    cfg 有两种形态：
    - 整份配置（含 profiles）→ 取当前激活档案；
    - 已合并好的单个档案（界面 `_collect_cfg()` 的结果）→ 必须原样使用，
      否则界面上没保存的地址 / Key / 模型会被旧档案覆盖（表现为“不保存就拉不到模型”）。
    """
    if isinstance(cfg, dict) and "profiles" not in cfg and (
            cfg.get("id") or "provider" in cfg):
        base = _normalize_profile(cfg)
    else:
        base = get_profile(None, cfg)
    if isinstance(overrides, dict):
        base.update({k: v for k, v in overrides.items() if v is not None})
    return base


def provider_id(cfg: dict | None = None) -> str:
    """当前服务商 id；老配置没有这个字段，按 OpenAI 兼容处理。"""
    value = str(runtime(None, cfg).get("provider") or DEFAULT_PROVIDER).strip()
    return value or DEFAULT_PROVIDER


def protocol(cfg: dict | None = None) -> str:
    return providers.protocol_of(provider_id(cfg))


def api_key(cfg: dict | None = None) -> str:
    return str(runtime(None, cfg).get("api_key", "")).strip()


def auto_version(cfg: dict | None = None) -> bool:
    """是否自动补 /v1。某些网关根地址里已有版本段，可关掉。"""
    return bool(runtime(None, cfg).get("auto_version", True))


def base_url(cfg: dict | None = None) -> str:
    """返回规范化后的根地址（不含 /chat/completions 等固定路径）。"""
    cur = runtime(None, cfg)
    raw = str(cur.get("base_url", "")).strip()
    pid = provider_id(cur)
    if not raw:
        raw = providers.get_provider(pid)["base"]
    return providers.normalize_base(raw, protocol(cur), auto_version(cur))


def model(cfg: dict | None = None) -> str:
    cur = runtime(None, cfg)
    saved = str(cur.get("model", "")).strip()
    if saved:
        return saved
    # 自定义服务商没有默认模型时返回空串，界面才能提示“先选模型”，
    # 而不是偷偷用 gpt-4o-mini 去请求用户的私有网关。
    return str(providers.get_provider(provider_id(cur))["model"] or "")


def timeout(cfg: dict | None = None) -> float:
    try:
        return max(3.0, min(300.0, float(runtime(None, cfg).get("timeout", 60))))
    except (TypeError, ValueError):
        return 60.0


def extra_headers(cfg: dict | None = None) -> dict[str, str]:
    """高级设置里的自定义请求头，可覆盖默认鉴权头。"""
    raw = runtime(None, cfg).get("headers", {})
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            return {}
    if not isinstance(raw, dict):
        return {}
    return {str(k).strip(): str(v).strip() for k, v in raw.items()
            if str(k).strip()}


def no_proxy(cfg: dict | None = None) -> bool:
    return bool(runtime(None, cfg).get("no_proxy", False))


def is_ready(cfg: dict | None = None) -> bool:
    """本地服务免 Key；其余需 Key 或自定义鉴权头。"""
    cur = runtime(None, cfg)
    if not providers.get_provider(provider_id(cur))["key"]:
        return bool(base_url(cur))
    return bool(api_key(cur)) or bool(extra_headers(cur))


def fetch_models(cfg: dict | None = None) -> list[str]:
    cur = runtime(None, cfg)
    return providers.fetch_models(
        base_url(cur), protocol(cur), api_key(cur),
        timeout=min(timeout(cur), 20.0), extra_headers=extra_headers(cur),
        no_proxy=no_proxy(cur),
    )


def test_connection(cfg: dict | None = None) -> tuple[bool, str, list[str]]:
    cur = runtime(None, cfg)
    return providers.test_connection(
        base_url(cur), protocol(cur), api_key(cur),
        timeout=min(timeout(cur), 20.0), extra_headers=extra_headers(cur),
        no_proxy=no_proxy(cur),
    )


def latency(cfg: dict | None = None) -> tuple[bool, int, str]:
    """只测一次真实 HTTP 往返延迟，不关心模型数量。"""
    cur = runtime(None, cfg)
    return providers.probe_latency(
        base_url(cur), protocol(cur), api_key(cur),
        timeout=min(timeout(cur), 12.0), extra_headers=extra_headers(cur),
        no_proxy=no_proxy(cur),
    )


# ---------------------------------------------------------------------------
# AI 宏生成 skill（预设）：一段可复用的系统提示词
# ---------------------------------------------------------------------------
# 宏生成（builtin.macro）排第一，作为默认：它给出完整的事件格式规范，
# 模型照着就能交出能直接回放的数组。
# 自由模式（builtin.free）保留为可选项，正文为空 = 不注入任何系统提示。
BUILTIN_SKILL = {
    "id": "builtin.macro",
    "name": "宏生成",
    "prompt": system_prompt(),
    "builtin": True,
}
BUILTIN_FREE_SKILL = {
    "id": "builtin.free",
    "name": "自由模式",
    "prompt": "",
    "builtin": True,
}
BUILTIN_DEFAULT = BUILTIN_SKILL


def skills() -> list[dict]:
    """内置 skill + 用户自定义 skill；损坏的条目会被跳过。"""
    out: list[dict] = []
    for item in builtin_skills():
        # 文件里的正文为准；自由模式的正文就是空串，照样保留
        entry = dict(item)
        if entry["id"] == "builtin.macro":
            entry["prompt"] = entry.get("prompt") or system_prompt()
        out.append(entry)
    if not out:
        out = [dict(BUILTIN_SKILL), dict(BUILTIN_FREE_SKILL)]
    raw = load_cfg().get("skills", [])
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            prompt = str(item.get("prompt") or "").strip()
            if sid and name and prompt:
                out.append({"id": sid, "name": name, "prompt": prompt,
                            "builtin": False, "file": ""})
    return out


def get_skill(skill_id: str) -> dict:
    for s in skills():
        if s["id"] == skill_id:
            return s
    return dict(BUILTIN_DEFAULT)


def save_skill(name: str, prompt: str, skill_id: str = "") -> dict:
    """新建或更新自定义 skill；内置 skill 不可直接覆盖。

    传入内置 skill 的 id 时会另存为用户副本（id 变成 user.xxx），
    这样"在宏生成基础上改一版"是能直接做的事。
    """
    import uuid

    cfg = load_cfg()
    items = [s for s in cfg.get("skills", []) if isinstance(s, dict)] \
        if isinstance(cfg.get("skills", []), list) else []
    sid = str(skill_id or "").strip()
    builtin_ids = {s["id"] for s in builtin_skills()}
    builtin_ids.add(BUILTIN_SKILL["id"])
    builtin_ids.add(BUILTIN_FREE_SKILL["id"])
    if not sid or sid in builtin_ids:
        sid = f"user.{uuid.uuid4().hex[:8]}"
    found = False
    for s in items:
        if str(s.get("id")) == sid:
            s.update({"id": sid, "name": name.strip(), "prompt": prompt.strip()})
            found = True
            break
    if not found:
        items.append({"id": sid, "name": name.strip(), "prompt": prompt.strip()})
    cfg["skills"] = items
    save_cfg(cfg)
    return {"id": sid, "name": name.strip(), "prompt": prompt.strip(),
            "builtin": False, "file": ""}


def delete_skill(skill_id: str) -> bool:
    cfg = load_cfg()
    items = cfg.get("skills", [])
    if not isinstance(items, list):
        return False
    kept = [s for s in items
            if isinstance(s, dict) and str(s.get("id")) != skill_id]
    if len(kept) == len(items):
        return False
    cfg["skills"] = kept
    save_cfg(cfg)
    return True


def set_cfg(**kwargs) -> dict:
    """合并保存配置；接口类字段落到当前档案，其余保持全局。"""
    profile_keys = set(PROFILE_FIELDS)
    profile_changes = {k: v for k, v in kwargs.items() if k in profile_keys}
    other_changes = {k: v for k, v in kwargs.items() if k not in profile_keys}
    cfg = load_cfg()
    if profile_changes:
        current = get_profile(active_profile_id(), cfg)
        current.update(profile_changes)
        save_profile(current, activate=True)
        cfg = load_cfg()
    cfg.update(other_changes)
    save_cfg(cfg)
    return cfg


# ---------------------------------------------------------------------------
# AI 记忆：用户基础信息、重要数据、可修正的环境信息
# ---------------------------------------------------------------------------
def memory() -> dict:
    cfg = load_cfg()
    raw = cfg.get("memory")
    if not isinstance(raw, dict):
        raw = {}
    facts = raw.get("facts")
    return {
        "basics": str(raw.get("basics") or ""),
        "facts": [f for f in facts if isinstance(f, dict)] if isinstance(facts, list) else [],
        "env_auto": raw.get("env_auto") if isinstance(raw.get("env_auto"), dict) else {},
        "env_overrides": raw.get("env_overrides") if isinstance(
            raw.get("env_overrides"), dict) else {},
    }


def save_memory(data: dict) -> dict:
    cfg = load_cfg()
    cfg["memory"] = {
        "basics": str(data.get("basics") or ""),
        "facts": list(data.get("facts") or []),
        "env_auto": dict(data.get("env_auto") or {}),
        "env_overrides": dict(data.get("env_overrides") or {}),
    }
    save_cfg(cfg)
    return dict(cfg["memory"])


def update_memory(**kwargs) -> dict:
    current = memory()
    current.update(kwargs)
    return save_memory(current)


def remember_fact(text: str, source: str = "") -> None:
    """自动记一条重要数据，去重且只留最近 30 条，避免记忆无限膨胀。"""
    text = str(text or "").strip()
    if not text:
        return
    current = memory()
    facts = current["facts"]
    if any(str(f.get("text") or "").strip() == text for f in facts):
        return
    from datetime import datetime
    facts.insert(0, {
        "text": text[:200], "source": str(source or "")[:60],
        "updated": datetime.now().isoformat(timespec="seconds"),
    })
    current["facts"] = facts[:30]
    save_memory(current)


def memory_env(info: dict | None = None) -> dict:
    """环境检测结果 + 用户修正值；修正值优先，后续生成直接复用。"""
    saved = memory()
    out = dict(info) if isinstance(info, dict) else dict(saved["env_auto"])
    if not out:
        try:
            out = env_info()
        except Exception:                    # noqa: BLE001
            out = {}
    for key, value in saved["env_overrides"].items():
        if str(value).strip():
            out[key] = value
    return out


def sync_env_memory(info: dict) -> dict:
    """把新检测到的自动值写进记忆；用户已修正的字段保持不动。"""
    current = memory()
    current["env_auto"] = dict(info or {})
    return save_memory(current)


def set_env_overrides(overrides: dict) -> dict:
    current = memory()
    current["env_overrides"] = {
        str(k): str(v) for k, v in (overrides or {}).items() if str(v).strip()
    }
    return save_memory(current)


def remember_env(**values) -> dict:
    """增量记住若干环境字段，不动用户已修正的其它项。

    比例/分辨率这类值用户在确认卡片里填一次就该长期复用，
    但不能像 set_env_overrides 那样全量覆盖（会抹掉别的修正）。
    """
    values = {k: str(v).strip() for k, v in (values or {}).items()
              if str(v or "").strip()}
    if not values:
        return memory().get("env_overrides") or {}
    current = memory()
    merged = dict(current.get("env_overrides") or {})
    merged.update(values)
    current["env_overrides"] = merged
    save_memory(current)
    return merged


def parse_aspect(text: str) -> dict:
    """从一句自然语言里解析出分辨率/比例，用于自动记住用户的回答。

    支持「1280x960」「1280×960 4:3」「比例 4:3」「16:9」这些常见写法，
    解析不出来就返回空字典，绝不猜。
    """
    s = str(text or "").strip()
    out: dict = {}
    m = re.search(r"(\d{3,4})\s*[xX×＊]\s*(\d{3,4})", s)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
        if 320 <= w <= 7680 and 240 <= h <= 4320:
            out["game_resolution"] = f"{w}x{h}"
            # 分辨率本身能推出比例，用户没另外说就一并按它记
            from math import gcd
            g = gcd(w, h)
            out.setdefault("game_aspect", f"{w // g}:{h // g}")
    m = re.search(r"(\d{1,2})\s*[:：]\s*(\d{1,2})", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= 32 and 1 <= b <= 32:
            out["game_aspect"] = f"{a}:{b}"
    return out


def memory_text(mem: dict | None = None) -> str:
    current = mem or memory()
    lines: list[str] = []
    if current.get("basics"):
        lines.append("【用户基础信息与偏好】\n" + str(current["basics"]).strip())
    facts = current.get("facts") or []
    if facts:
        lines.append("【已记住的重要数据】\n" + "\n".join(
            f"- {f.get('text', '')}" for f in facts[:12]
        ))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# AI 会话：保留对话上下文，脚本库载入后也能继续追问
# ---------------------------------------------------------------------------
def sessions() -> list[dict]:
    cfg = load_cfg()
    raw = cfg.get("sessions")
    if not isinstance(raw, list):
        return []
    items = [dict(s) for s in raw if isinstance(s, dict) and s.get("id")]
    items.sort(key=lambda s: str(s.get("updated") or ""), reverse=True)
    return items


def get_session(sid: str) -> dict | None:
    for item in sessions():
        if str(item.get("id")) == str(sid):
            return item
    return None


def save_session(data: dict) -> dict:
    import uuid
    from datetime import datetime

    cfg = load_cfg()
    sid = str(data.get("id") or "").strip() or f"s-{uuid.uuid4().hex[:8]}"
    now = datetime.now().isoformat(timespec="seconds")
    raw = get_session(sid) or {}
    messages = [dict(m) for m in
                (data.get("messages") or raw.get("messages") or [])
                if isinstance(m, dict)]
    log = [dict(x) for x in
           (data.get("log") or raw.get("log") or []) if isinstance(x, dict)]
    # 老会话只有 messages 没有 log：首次保存时补齐事件日志，
    # 之后 session_log 只认 log，避免 user 消息在重建后消失。
    if not log:
        for m in messages:
            role = str(m.get("role") or "")
            if role not in ("user", "assistant"):
                continue
            log.append({"kind": role + "/message",
                        "content": str(m.get("content") or "")})
    item = {
        "id": sid,
        "name": str(data.get("name") or raw.get("name") or "未命名会话").strip(),
        "created": str(raw.get("created") or now),
        "updated": now,
        "idea": str(data.get("idea") or raw.get("idea") or ""),
        "script_text": str(data.get("script_text") or raw.get("script_text") or ""),
        "events": list(data.get("events") or raw.get("events") or []),
        "messages": messages,
        # 追加式事件日志：借鉴 deepseek-harness 的 session log ——
        # 消息、步骤、重试、取消都落盘，重启后能原样回放，
        # 也是「切页回来不丢 AI 视角」的唯一真源。
        "log": log,
        "source_mid": str(data.get("source_mid") or raw.get("source_mid") or ""),
        "profile_id": str(data.get("profile_id") or raw.get("profile_id") or ""),
        "skill_id": str(data.get("skill_id") or raw.get("skill_id") or ""),
        "env": dict(data.get("env") or raw.get("env") or {}),
    }
    kept = [s for s in cfg.get("sessions", [])
            if isinstance(s, dict) and str(s.get("id")) != sid] \
        if isinstance(cfg.get("sessions"), list) else []
    kept.insert(0, item)
    cfg["sessions"] = kept[:50]
    save_cfg(cfg)
    return dict(item)


def append_session_log(sid: str, kind: str, content: str = "",
                       meta: dict | None = None,
                       message_role: str = "") -> dict | None:
    """往会话追加一条耐久事件；消息类事件同步写进 messages。

    kind 约定（与 harness 的 turn/step 语义对齐）：
      turn/start、step/start、request/attempt、assistant/message、
      turn/end、turn/cancelled。UI 只负责渲染，不持有会话真源。
    """
    item = get_session(sid)
    if item is None:
        return None
    log = [dict(x) for x in (item.get("log") or []) if isinstance(x, dict)]
    entry = {"kind": str(kind or "step"), "content": str(content or "")}
    if meta:
        entry["meta"] = dict(meta)
    log.append(entry)
    payload = {**item, "log": log}
    role = "user" if message_role == "user" else (
        "assistant" if message_role == "assistant" else "")
    if role:
        messages = [dict(m) for m in (item.get("messages") or [])]
        messages.append({"role": role, "content": str(content or "")})
        payload["messages"] = messages
    return save_session(payload)


def append_session_message(sid: str, role: str, content: str) -> dict | None:
    item = get_session(sid)
    if item is None:
        return None
    return append_session_log(
        sid, "user/message" if role == "user" else "assistant/message",
        content, message_role=role)


def session_log(item: dict | None) -> list[dict]:
    """取会话事件；老会话没有 log 时按 messages 合成一份，避免丢历史。"""
    item = item or {}
    raw = [x for x in (item.get("log") or []) if isinstance(x, dict)]
    if raw:
        return [dict(x) for x in raw]
    out: list[dict] = []
    for m in (item.get("messages") or []):
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "")
        if role not in ("user", "assistant"):
            continue
        out.append({"kind": role + "/message",
                    "content": str(m.get("content") or "")})
    return out


def delete_session(sid: str) -> bool:
    cfg = load_cfg()
    raw = cfg.get("sessions")
    if not isinstance(raw, list):
        return False
    kept = [s for s in raw if isinstance(s, dict) and str(s.get("id")) != str(sid)]
    if len(kept) == len(raw):
        return False
    cfg["sessions"] = kept
    save_cfg(cfg)
    return True


# ---------------------------------------------------------------------------
# 本机环境信息（模型需要知道屏幕大小才能给坐标）
# ---------------------------------------------------------------------------
def _mouse_sensitivity() -> int | None:
    """Windows 鼠标指针速度 1~20；其它平台返回 None。"""
    if os.name != "nt":
        return None
    try:
        value = ctypes.c_int(0)
        # SPI_GETMOUSESPEED = 0x0070
        ok = ctypes.windll.user32.SystemParametersInfoW(
            0x0070, 0, ctypes.byref(value), 0
        )
        return int(value.value) if ok else None
    except Exception:
        return None


_ENV_CACHE: dict = {"t": 0.0, "v": None}


def _os_name() -> str:
    """操作系统名。Windows 上直接给 Windows，不走 platform.system()。"""
    if os.name == "nt":
        return "Windows"
    try:
        return platform.system()
    except Exception:
        return ""


def _os_version() -> str:
    """系统版本串。Windows 上 platform.version() 会触发两次 WMI 查询
    （实测 50~60ms，且会拖慢 AI 页首帧）；sys.getwindowsversion() 是
    纯内存调用，毫秒级，格式与 platform.version() 一致（10.0.26100）。"""
    if os.name == "nt":
        try:
            import sys as _sys
            v = _sys.getwindowsversion()
            return f"{v.major}.{v.minor}.{v.build}"
        except Exception:
            pass
    try:
        return platform.version()
    except Exception:
        return ""


def env_info() -> dict:
    """采集与宏生成有关的本机信息；任何失败都降级为空串，不影响主流程。

    前台窗口 / 分辨率这类查询要过 Win32 和 Qt，一次几十毫秒；AI 页和
    生成流程会连着问好几遍。2 秒内复用同一份，用户感知不到延迟。
    """
    import time as _t
    now = _t.time()
    cached = _ENV_CACHE.get("v")
    if cached and now - float(_ENV_CACHE.get("t") or 0) < 2.0:
        return dict(cached)
    info: dict = {
        "os": _os_name(),
        "os_version": _os_version(),
        "machine": platform.machine(),
        "mouse_speed": _mouse_sensitivity(),
    }
    try:
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            g = screen.geometry()
            vg = None
            for s in QGuiApplication.screens():
                vg = s.virtualGeometry() if vg is None else vg.united(s.virtualGeometry())
            info["screen"] = f"{g.width()}x{g.height()}"
            info["screen_virtual"] = (
                f"{vg.x()},{vg.y()} {vg.width()}x{vg.height()}" if vg else info["screen"]
            )
            info["dpi"] = round(screen.devicePixelRatio() * 96)
            info["cursor"] = f"{vg.x() + vg.width() // 2},{vg.y() + vg.height() // 2}" if vg else f"{g.width() // 2},{g.height() // 2}"
        elif app is None:
            info["screen"] = ""
    except Exception:
        info["screen"] = ""
    try:
        from .appinfo import current_app

        name, _exe = current_app()
        info["foreground"] = name or ""
    except Exception:
        info["foreground"] = ""
    # 前台窗口客户区 = 窗口化游戏画面在屏幕上的实际矩形。
    # 全屏独占时通常覆盖整块屏幕；拿不到就留空，让用户手动填。
    try:
        from .appinfo import foreground_geometry

        gx, gy, gw, gh = foreground_geometry()
        if gw > 0 and gh > 0:
            info["game_window"] = f"{gx},{gy} {gw}x{gh}"
    except Exception:
        pass
    _ENV_CACHE["t"] = _t.time()
    _ENV_CACHE["v"] = dict(info)
    return info


def env_text(info: dict | None = None) -> str:
    """把环境信息拼成给模型的简短说明。"""
    info = info or env_info()
    lines = [
        f"操作系统：{info.get('os', '')} {info.get('os_version', '')}".strip(),
        f"屏幕分辨率：{info.get('screen') or '未知'}",
        f"虚拟桌面：{info.get('screen_virtual') or '未知'}",
        f"DPI：{info.get('dpi') or '未知'}",
        f"鼠标速度：{info.get('mouse_speed') if info.get('mouse_speed') is not None else '未知'}",
        f"当前窗口：{info.get('foreground') or '未知'}",
        "以下四项只在进行游戏任务时使用，非游戏任务直接忽略：",
        f"  游戏内灵敏度：{info.get('game_sens') or '未填写（压枪按 2.0 估算，并提醒用户可补充）'}",
        f"  游戏窗口区域（屏幕坐标）：{info.get('game_window') or '未检测到'}",
        f"  游戏内分辨率：{info.get('game_resolution') or '未填写'}",
        f"  游戏画面比例：{info.get('game_aspect') or '未填写'}",
    ]
    # 用户在发送前确认过的目标窗口：客户区矩形是刚从窗口读出来的，
    # 比 env_info 里"前台窗口"的快照更可信，AI 必须按它换算坐标。
    targets = info.get("targets")
    if isinstance(targets, list) and targets:
        lines.append("【本次确认的目标窗口（客户区为屏幕物理像素）】")
        for i, t in enumerate(targets):
            if isinstance(t, dict):
                lines.append(
                    f"  {i + 1}. {t.get('app', '')} — {t.get('title', '')}"
                    f"｜客户区 {t.get('geometry') or '读取失败'}"
                )
        lines.append("坐标必须落在所选窗口的客户区内，不要写到黑边或窗口外。")

    if info.get("game_window") or info.get("game_resolution"):
        lines.append(
            "坐标换算：回放器只接受屏幕物理像素。游戏全屏独占时，游戏内坐标直接当屏幕坐标用；"
            "窗口化时，屏幕坐标 = 游戏窗口左上角 + 游戏内坐标 × "
            "(游戏窗口宽高 ÷ 游戏内分辨率宽高)。"
            "4:3 画面显示在 16:9 屏幕上若有黑边，请对照截图只取游戏画面内的区域，"
            "不要把黑边当成可点击区域。"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 屏幕截图
# ---------------------------------------------------------------------------
def grab_screen(path: str | Path | None = None) -> Path | None:
    """抓当前屏幕，返回 PNG 路径；失败返回 None。"""
    try:
        from PySide6.QtGui import QGuiApplication

        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return None
        pix = screen.grabWindow(0)
        if pix.isNull():
            return None
        if path is None:
            root = config.path().with_name("ai_shots")
            root.mkdir(parents=True, exist_ok=True)
            from datetime import datetime

            path = root / f"shot-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png"
        else:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
        pix.save(str(path), "PNG")
        return path
    except Exception:
        return None


def read_image(path: str | Path) -> str:
    data = Path(path).read_bytes()
    return base64.b64encode(data).decode("ascii")


# ---------------------------------------------------------------------------
# 提示词与模型调用
# ---------------------------------------------------------------------------
OUTPUT_KIND_LABELS = {
    "k": "键盘按键（k 事件）",
    "c": "鼠标点击（c 事件）",
    "m": "鼠标移动（m/r 事件）",
    "s": "滚轮（s 事件）",
}


def allowed_kind_text(kinds) -> str:
    """把输出类型集合拼成给模型看的中文名单。"""
    names = [OUTPUT_KIND_LABELS[k] for k in ("k", "c", "m", "s")
             if kinds is None or k in set(kinds)]
    return "、".join(names)


def build_user_prompt(idea: str, info: dict, with_screen: bool,
                      mem: dict | None = None, allowed_kinds=None) -> str:
    hdr = "【本机环境】\n" + env_text(memory_env(info))
    remembered = memory_text(mem)
    memory_block = ("\n\n" + remembered) if remembered else ""
    extra = "\n屏幕画面已附上，请结合画面判断按钮/图标的位置与坐标。\n" if with_screen else ""

    # 用户显式选中的窗口：AI 不能自己查看/切换窗口，必须按这里给出的
    # 窗口名与顺序生成动作，跨窗口任务（先 QQ 再微信）就是靠这段实现的。
    windows = info.get("windows") if isinstance(info, dict) else None
    window_block = ""
    if isinstance(windows, list) and windows:
        lines = [f"  {i + 1}. {w.get('app', '')} — {w.get('title', '')}"
                 for i, w in enumerate(windows) if isinstance(w, dict)]
        if lines:
            window_block = (
                "\n\n【用户指定的目标窗口（按以下顺序操作）】\n"
                + "\n".join(lines)
                + "\n说明：你无法自己查看或切换窗口。请按上面的顺序组织动作，"
                "每个窗口一段；在切换窗口的那一条事件前加注释式说明不行，"
                "所以请用 k=\"w\" 事件切换窗口（见下方事件格式），"
                "再紧跟该窗口内的点击/按键。不要假设未列出的窗口。"
            )

    # 本次允许的输出类型：写进 user prompt 而不是改 skill 文件，
    # 这样用户每次发送都能单独勾选，互不污染。
    kind_block = ""
    if allowed_kinds is not None:
        kind_block = (
            "\n\n【本次允许的输出类型（硬性限制）】\n"
            + allowed_kind_text(allowed_kinds) + "\n"
            "只允许输出上面列出的事件类型，其它类型一个都不要写。"
            "没有被勾选的类型，即使常规方案里会用到，也必须省略或改用已允许的类型。"
            "例如只允许「鼠标移动」时，不要输出点击、按键、滚轮或切窗事件；"
            "只允许「键盘按键」时，不要输出坐标和点击事件。"
        )

    # 武器弹道基线：模型不知道 AK 每发跳多少度，这里直接给数字。
    # 只给「要压枪」或「点名了枪械」的请求，避免无关任务白烧 token。
    weapon_block = ""
    weapon_key = patterns.detect(idea)
    if weapon_key or patterns.wants_recoil(idea):
        sens_raw = info.get("game_sens") if isinstance(info, dict) else None
        try:
            sens = float(str(sens_raw).strip()) if str(sens_raw or "").strip() else None
        except (TypeError, ValueError):
            sens = None
        weapon_block = "\n\n" + patterns.prompt_block(weapon_key, sens, 30)

    # 画面比例闸门（随本轮环境动态变化）：任务要点坐标却缺分辨率/比例时，
    # 直接在 user prompt 里把"先问别生成"钉死。写在这里而不是只靠 skill，
    # 是因为模型经常忽略长 skill 的中间章节，却会响应紧挨需求的那段指令。
    aspect_gate = ""
    if isinstance(info, dict):
        res = str(info.get("game_resolution") or "").strip()
        asp = str(info.get("game_aspect") or "").strip()
        if (not res or res in ("未填写", "未检测")
                or not asp or asp in ("未填写", "未检测", "比例")):
            aspect_gate = (
                "\n\n【本轮画面参数不全 — 先确认再生成（最高优先级）】\n"
                "当前环境的「游戏内分辨率」或「游戏画面比例」为空。\n"
                "- 如果本轮任务需要在屏幕上点具体位置（点击/绝对移动/滚轮带的 x/y），"
                "现在禁止生成脚本：只输出 `## 需要你确认`，一次问清分辨率和比例，"
                "一个 JSON 数组都不要给。直接猜坐标会让玩家点偏。\n"
                "- 如果本轮任务不需要坐标（纯键盘、纯 r 相对移动的压枪/转视角、切窗口），"
                "忽略这条，照常生成。\n"
                "- 用户已经明确说不用管比例时，按 16:9 全屏估算并在分析里写明假设。\n"
            )

    # 交付要求写进每一轮的 user prompt：分析档位以前被 skill 里的
    # "不超过 12 行"压死，复杂任务只能写成空话。这里明确按复杂度伸缩，
    # 并强调这套方法对非游戏任务同样成立，避免模型见到"宏"就只想着压枪。
    depth_block = (
        "\n\n【本轮交付要求（硬性）】\n"
        "1. 先写 `## 分析`，再写 `## 脚本`（单个 ```json 代码块，里面只有事件数组）。\n"
        "2. 分析第一段先给「需求验收表」：三列＝用户原文关键词（逐字照抄，不改写）/"
        "可判定的验收条件（能数能量能比，含具体数字，禁写『自然』『流畅』这类形容词）/"
        "对应事件。再给一张「反向失败条件」清单（只有点击没有 r、发数对不上、"
        "p=1 没配对 p=0、越过输出类型闸门等）。用户没说的默认值单列一行写明来源。\n"
        "3. 写完脚本必须回验收表逐行打 ✅/❌ 并把结果留在分析末尾；任何一行 ❌ 就回去"
        "改脚本再核，不许带 ❌ 交付。参数缺失用记忆里的值并写明，信息矛盾按最后/最具体的"
        "说法为准并写明取舍，做不到的步骤明写『需人工确认』，不许假装完成。\n"
        "4. 移动铁律：只要任务涉及视角/镜头/转身/瞄准/压枪/跟枪，脚本里必须有移动事件；"
        "第一人称游戏只能用 r（相对移动），m 绝对定位在游戏里等于没动。"
        "开火的 c 不能替代移动——只有点击没有 r 的压枪脚本判为完全失败。\n"
        "5. 分析深度按任务复杂度自适应：单一动作 3~6 行；多步流程 8~20 行；"
        "涉及精密换算、多窗口、长流程、不可逆操作，或用户要求仔细时，"
        "**不设行数上限**，该用小节、表格、公式推导就大胆用，把每个数字的来源写清楚。\n"
        "6. 禁止为了篇幅把复杂任务压成几条空话；也禁止在分析里贴 JSON 数组或事件片段。\n"
        "7. 这套方法是通用的：桌面 RPA、办公批处理、网页流程、文件整理、游戏操作都适用。"
        "需求与游戏无关时，不要提枪械、灵敏度、DPI、弹道，直接用通用事件编排。\n"
    )

    # 精度护栏：上一版把"方向"写成"补偿量"，模型把 dy 做反了（向上抬枪）。
    # 这里用最直白的话把坐标方向和"照抄给定数字"钉死，紧挨想法放，模型才看得见。
    precision = ""
    if weapon_block:
        precision = (
            "\n\n【压枪脚本精度红线（违反即判不合格）】\n"
            "1. 上面「每发相对上一发需要补偿的鼠标计数」是已经算好的最终数字，"
            "直接照抄，不要自己重新推算、不要四舍五入成整十、不要凭感觉改。\n"
            "2. dy 正=向下压鼠标，dx 正=向右拉鼠标。枪口上跳就往下压，"
            "所以 dy 必须是正数；写成负数等于往上抬枪，是方向错误。\n"
            "3. 每发之间只改 dy/dx，不要额外插入 m 绝对移动；"
            "事件 k 必须是 r，c/k/s/w 不能顶替 r 完成压枪。\n"
            "4. 逐发 dy/dx 与给出的数字逐项一致，第 1 发不动（dy=0、dx=0），"
            "发数=用户要的发数，不多不少。\n"
        )

    return (
        f"{hdr}{memory_block}{window_block}{kind_block}{weapon_block}{aspect_gate}{depth_block}"
        f"{precision}"
        f"\n{extra}"
        f"【用户想法】\n"
        f"{idea.strip()}\n\n"
        "现在按上面的交付要求作答：先分析（档位自选、维度齐全、结论带数字），"
        "再给完整可回放的事件数组；修改已有脚本时输出修改后的完整数组，不要只给片段。"
        "有弹道基线的任务，脚本里的 dy/dx 必须与基线逐项一致、dy 为正数。"
    )


def context_window(cfg: dict | None = None) -> int:
    """粗略估计模型上下文窗口，用来算"上下文占用百分比"。

    只用于界面展示，不参与任何硬限制；认不出就按 128K 算，
    并在提示里标明是估算值。
    """
    name = ""
    try:
        name = str(model(runtime(None, cfg)) or "").lower()
    except Exception:                        # noqa: BLE001
        name = ""
    if "claude" in name:
        return 200_000
    if "gemini" in name:
        return 1_000_000
    if "gpt-4.1" in name or "gpt-4o" in name or "o3" in name or "o4" in name:
        return 128_000
    if "qwen" in name or "glm" in name or "kimi" in name:
        return 128_000
    if "deepseek" in name:
        return 128_000
    return 128_000


def call_model(idea: str, info: dict, with_screen: bool = True,
               shot_path: str | Path | None = None,
               timeout_sec: float | None = None, cancel=None,
               skill_prompt: str | None = None,
               cfg: dict | None = None,
               history: list[dict] | None = None,
               mem: dict | None = None,
               on_attempt=None,
               allowed_kinds=None,
               on_usage=None,
               on_delta=None,
               on_reasoning=None) -> str:
    """按当前配置档案的协议调用模型；history 让二次编辑保留对话上下文。"""
    cur = runtime(None, cfg)
    image = ""
    if with_screen and shot_path is not None:
        try:
            image = read_image(shot_path)
        except Exception:                # noqa: BLE001
            image = ""                   # 读图失败降级成纯文字，不影响生成
    user = build_user_prompt(idea, info, bool(image), mem, allowed_kinds)
    # skill_prompt 为 None 表示"没指定 skill" → 用内置宏生成提示词；
    # 空串表示自由模式 → 真的一个 system 字段都不发。
    system = system_prompt() if skill_prompt is None else skill_prompt
    return providers.chat(
        system=system,
        user=user,
        protocol=protocol(cur),
        base=base_url(cur),
        model=model(cur),
        key=api_key(cur),
        image_b64=image,
        timeout=timeout(cur) if timeout_sec is None else timeout_sec,
        extra_headers=extra_headers(cur),
        no_proxy=no_proxy(cur),
        cancel=cancel,
        history=history,
        on_attempt=on_attempt,
        on_usage=on_usage,
        on_delta=on_delta,
        on_reasoning=on_reasoning,
    )


# ---------------------------------------------------------------------------
# 事件解析与校验
# ---------------------------------------------------------------------------
_ALLOWED_BUTTONS = {"left", "right", "middle", "x1", "x2"}
# 只留一个兜底上限防脏数据撑爆内存，不再用 200 条去限制模型输出。
_MAX_EVENTS = 5000


def _as_int(v, default: int = 0) -> int:
    try:
        return int(round(float(v)))
    except Exception:
        return default


def _looks_like_events(value) -> bool:
    """粗判一个数组是不是事件数组：元素是带 k 的对象。"""
    if not isinstance(value, list):
        return False
    if not value:
        return False
    for item in value[:5]:
        if isinstance(item, dict):
            return "k" in item
    return False


def extract_json(text: str) -> list:
    """从模型文本里提取事件数组。

    现在模型会先写「分析」再给 JSON，分析里可能出现 [1] 这种编号，
    所以不能再用 find("[") 一刀切：
    1. 先找 ```json 代码块，按块解析；
    2. 再全文扫描每个 '['，用 raw_decode 逐段试，只认「元素带 k 的数组」。
    """
    src = (text or "").strip()
    if not src:
        raise RuntimeError("模型没有返回内容")

    decoder = json.JSONDecoder()
    for block in re.findall(r"```(?:json)?\s*([\s\S]*?)```", src):
        chunk = block.strip()
        if not chunk:
            continue
        try:
            value = json.loads(chunk)
        except json.JSONDecodeError:
            continue
        if isinstance(value, list):
            return value

    last_error = ""
    for match in re.finditer(r"\[", src):
        try:
            value, _end = decoder.raw_decode(src[match.start():])
        except json.JSONDecodeError as exc:
            last_error = exc.msg
            continue
        if _looks_like_events(value):
            return value
    if last_error:
        raise RuntimeError(f"事件数组解析失败：{last_error}")
    raise RuntimeError("返回内容里找不到事件数组")


def is_clarification(text: str) -> bool:
    """判断模型这轮是不是在「追问信息」而不是给脚本。

    闸门命中时模型会输出 `## 需要你确认` 且不附事件数组。这种回复是
    合格交付，不能当解析失败弹错误。判据要严：既要有明确的追问标记，
    又不能同时给出合法事件数组，避免把「分析里提了一句需要确认」的
    正常脚本误判成追问。
    """
    src = str(text or "")
    if not re.search(r"需要你确认|请告诉我|请补充|还缺.{0,12}(比例|分辨率)", src):
        return False
    try:
        extract_json(src)          # 能提出合法事件数组 → 是脚本，不是追问
        return False
    except RuntimeError:
        return True


def validate_events(text: str, screen: dict | None = None,
                    allowed_kinds=None, smooth: bool = True) -> list[dict]:
    """把模型输出清洗成可直接回放的事件；非法条目丢弃，时间强制升序。

    allowed_kinds 是本次用户勾选的输出类型（k/c/m/s）。模型就算没听提示词，
    越界事件也会在这里被拦掉，不会真的发到鼠标键盘上。
    smooth=True 时把大位移拆成 10~12ms 的小步（手工编辑传 False，保持原数值）。
    """
    raw = extract_json(text)
    allowed = None if allowed_kinds is None else {
        str(x).strip().lower() for x in allowed_kinds
    }
    out: list[dict] = []
    last_t = -1
    for item in raw:
        if not isinstance(item, dict) or len(out) >= _MAX_EVENTS:
            continue
        k = str(item.get("k", "")).strip().lower()
        if allowed is not None and k not in allowed:
            # r（相对移动）属于「鼠标移动」大类：勾了移动就允许 r
            if not (k == "r" and "m" in allowed):
                continue                        # 用户没勾的类型，一条都不放行
        ev: dict = {"t": max(0, _as_int(item.get("t"), last_t + 50)), "k": k}
        ev["t"] = max(ev["t"], last_t)  # 单调不减；同刻允许并列
        if k == "m":
            ev["x"], ev["y"] = _as_int(item.get("x")), _as_int(item.get("y"))
        elif k == "r":
            # 相对移动：游戏（Raw Input）里只有这种才会真正转视角
            ev["dx"], ev["dy"] = _as_int(item.get("dx")), _as_int(item.get("dy"))
            if ev["dx"] == 0 and ev["dy"] == 0:
                continue
        elif k == "c":
            ev.update({
                "x": _as_int(item.get("x")), "y": _as_int(item.get("y")),
                "b": str(item.get("b") or "left").strip().lower(),
                "p": 1 if _as_int(item.get("p"), 1) else 0,
            })
            if ev["b"] not in _ALLOWED_BUTTONS:
                ev["b"] = "left"
        elif k == "s":
            ev.update({
                "x": _as_int(item.get("x")), "y": _as_int(item.get("y")),
                "dx": _as_int(item.get("dx")), "dy": _as_int(item.get("dy")),
            })
        elif k == "k":
            key = str(item.get("key", "")).strip().lower()
            if not key:
                continue
            ev.update({"key": key, "p": 1 if _as_int(item.get("p"), 1) else 0})
        elif k == "w":
            title = str(item.get("title") or item.get("app") or "").strip()
            if not title:
                continue
            ev.update({"title": title[:160], "app": str(item.get("app") or "")[:60]})
        else:
            continue                    # 未知类型直接丢，回放器本来也会忽略
        out.append(ev)
        last_t = ev["t"]
    if not out:
        raise RuntimeError("没有生成有效的宏事件")
    if smooth:
        out = smooth_mouse_steps(out)
    return out


def smooth_mouse_steps(events: list[dict], step_ms: int = 12,
                       max_steps: int = 48) -> list[dict]:
    """把一次大位移拆成多条小步，**总位移和总时刻都不变**。

    回放器是按 t 逐条注入的：一条 30ms 内跳 60 计数的大位移，在游戏里
    就是"一顿一顿"的瞬移。这里利用两条事件之间的空档，把位移均匀铺开
    到 10~12ms 一步——鼠标曲线立刻顺滑，而事件总数仍然可控。

    - 只处理 m（绝对移动）与 r（相对移动）；
    - 没有可用空档（gap < 2×step_ms）就不拆，避免把时间轴顶乱；
    - 手工编辑不走这里，用户写多少就是多少。
    """
    items = [dict(ev) for ev in (events or []) if isinstance(ev, dict)]
    total = len(items)
    if total < 2:
        return items

    out: list[dict] = []
    prev_xy: tuple[int, int] | None = None
    for i, ev in enumerate(items):
        k = str(ev.get("k") or "")
        t = _as_int(ev.get("t"), 0)
        nxt = None
        for j in range(i + 1, total):
            nxt = _as_int(items[j].get("t"), 0)
            break
        has_next = isinstance(nxt, int)
        gap = (nxt - t) if has_next else 0

        if k == "m":
            target = (_as_int(ev.get("x")), _as_int(ev.get("y")))
            start = prev_xy
            prev_xy = target
            if start is None:
                out.append(ev)
                continue
            dist = abs(target[0] - start[0]) + abs(target[1] - start[1])
            if not has_next:
                # 结尾没有下一条事件：给它一小段尾部时间铺开，
                # 否则最后一下永远是瞬移
                gap = min(96, max(24, dist // 4))
            if gap < step_ms * 2 or dist < 4:
                out.append(ev)
                continue
            steps = min(max_steps, max(2, gap // step_ms), max(2, dist // 2))
            if steps <= 1:
                out.append(ev)
                continue
            for s in range(1, steps + 1):
                nx = start[0] + round((target[0] - start[0]) * s / steps)
                ny = start[1] + round((target[1] - start[1]) * s / steps)
                out.append({"t": t + round(gap * s / steps), "k": "m",
                            "x": nx, "y": ny})
            continue

        if k == "r":
            dx, dy = _as_int(ev.get("dx")), _as_int(ev.get("dy"))
            dist = abs(dx) + abs(dy)
            if not has_next:
                gap = min(96, max(24, dist // 4))
            if gap < step_ms * 2 or dist < 4:
                out.append(ev)
                continue
            steps = min(max_steps, max(2, gap // step_ms), max(2, dist // 2))
            if steps <= 1:
                out.append(ev)
                continue
            done_x = done_y = 0
            for s in range(1, steps + 1):
                want_x = round(dx * s / steps)
                want_y = round(dy * s / steps)
                out.append({"t": t + round(gap * s / steps), "k": "r",
                            "dx": want_x - done_x, "dy": want_y - done_y})
                done_x, done_y = want_x, want_y
            continue

        if k in ("c", "s"):
            prev_xy = (_as_int(ev.get("x")), _as_int(ev.get("y")))
        out.append(ev)
    return out


def duration_of(events: list[dict]) -> int:
    """宏时长取最后一条事件时间 + 100ms，保证最后动作能跑完。"""
    return max((int(ev.get("t", 0)) for ev in events), default=0) + 100


def inspect_events(events: list[dict], screen: dict | None = None) -> dict:
    """给脚本编辑器用的静态自检：统计 + 常见错误提示。

    只做检查，不改事件；校验失败的条目已经被 validate_events 丢掉了。
    这里重点盯真正会让回放翻车的情况：按下没松开、时间倒退、
    错误的键名别名、点击坐标明显落在屏幕外。
    """
    items = [x for x in (events or []) if isinstance(x, dict)]
    warnings: list[str] = []
    counts: dict[str, int] = {}
    last_t = -1
    pending_click: set[str] = set()
    pending_key: set[str] = set()
    screen = screen if isinstance(screen, dict) else (env_info() or {})
    sw = _as_int(screen.get("screen_width") or screen.get("width"), 0)
    sh = _as_int(screen.get("screen_height") or screen.get("height"), 0)
    if sw <= 0 or sh <= 0:
        match = re.match(r"^\s*(\d+)\s*[xX×]\s*(\d+)", str(screen.get("screen") or ""))
        if match:
            sw, sh = int(match.group(1)), int(match.group(2))

    for ev in items:
        k = str(ev.get("k", "")).lower()
        counts[k] = counts.get(k, 0) + 1
        t = _as_int(ev.get("t"), 0)
        if t < last_t:
            warnings.append(f"时间从 {last_t}ms 倒退到 {t}ms")
        last_t = max(last_t, t)
        if k == "c":
            token = str(ev.get("b", "left")).lower()
            key = f"鼠标{token}"
            if _as_int(ev.get("p"), 0):
                if key in pending_click:
                    warnings.append(f"{key} 重复按下，缺少松开")
                pending_click.add(key)
            else:
                if key not in pending_click:
                    warnings.append(f"{key} 有松开没有按下")
                pending_click.discard(key)
            x, y = _as_int(ev.get("x"), -1), _as_int(ev.get("y"), -1)
            if sw > 0 and sh > 0 and not (0 <= x < sw and 0 <= y < sh):
                warnings.append(f"坐标 {x},{y} 超出屏幕 {sw}x{sh}")
        elif k == "r":
            dx, dy = _as_int(ev.get("dx")), _as_int(ev.get("dy"))
            if abs(dx) + abs(dy) > 160:
                warnings.append(
                    f"t={t}ms 单步相对位移 {dx},{dy} 过大，已自动拆步；"
                    "手写时建议直接写成多步")
        elif k == "k":
            token = str(ev.get("key", "")).lower()
            if token in ("control", "return", "arrowup", "arrowdown",
                         "arrowleft", "arrowright"):
                warnings.append(f"键名 {token} 不标准，回放器可能认不出来")
            if _as_int(ev.get("p"), 0):
                if token in pending_key:
                    warnings.append(f"按键 {token} 重复按下，缺少松开")
                pending_key.add(token)
            else:
                if token not in pending_key:
                    warnings.append(f"按键 {token} 有松开没有按下")
                pending_key.discard(token)
    if pending_click:
        warnings.append("未松开鼠标：" + "、".join(sorted(pending_click)))
    if pending_key:
        warnings.append("未松开按键：" + "、".join(sorted(pending_key)))

    return {
        "count": len(items),
        "duration": duration_of(items),
        "counts": counts,
        "warnings": list(dict.fromkeys(warnings))[:8],
    }


def scale_events(events: list[dict], factor: float) -> list[dict]:
    """整体缩放事件节奏；用于「半速 / 倍速」按钮，保持 t 单调不减。"""
    value = float(factor)
    if value <= 0:
        raise ValueError("缩放倍数必须大于 0")
    out: list[dict] = []
    last_t = -1
    for ev in events or []:
        item = dict(ev)
        t = _as_int(ev.get("t"), 0)
        new_t = max(last_t, int(round(t * value)))
        item["t"] = new_t
        last_t = new_t
        out.append(item)
    return out


# ---------------------------------------------------------------------------
# 效果预览：把事件按时序画成一张轨迹图（PNG），不真的注入输入
# ---------------------------------------------------------------------------
def render_preview(events: list[dict], path: str | Path) -> Path | None:
    """用 Qt 离屏画一张 1000x600 的坐标轨迹图，供用户核对落点。"""
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
        from .. import theme

        W, H = 1000, 600
        img = QImage(W, H, QImage.Format_RGB32)
        img.fill(QColor(theme.BG))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing, True)
        f = QFont(theme.FONT, 11)
        p.setFont(f)

        # 相对移动 r 没有绝对坐标：从一个虚拟准星（屏幕中心）开始累加，
        # 这样预览图能看出压枪轨迹是往下还是往左右。
        screen = env_info() or {}
        vw = _as_int(screen.get("screen_width"), 1920) or 1920
        vh = _as_int(screen.get("screen_height"), 1080) or 1080
        vx, vy = vw // 2, vh // 2
        pts: list[tuple[int, int, dict]] = []
        for ev in events:
            k = str(ev.get("k") or "")
            if k == "m":
                vx, vy = _as_int(ev.get("x")), _as_int(ev.get("y"))
            elif k == "r":
                vx += _as_int(ev.get("dx"))
                vy += _as_int(ev.get("dy"))
            elif k in ("c", "s"):
                vx, vy = _as_int(ev.get("x")), _as_int(ev.get("y"))
            else:
                continue
            pts.append((vx, vy, ev))
        if not pts:
            pts = [(vw // 2, vh // 2, events[0])] if events else []
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1 = (min(xs), max(xs)) if xs else (0, 1)
        y0, y1 = (min(ys), max(ys)) if ys else (0, 1)
        sx = (W - 120) / max(1, x1 - x0)
        sy = (H - 120) / max(1, y1 - y0)
        s = min(sx, sy, 3.0)
        ox = (W - (x1 - x0) * s) / 2
        oy = (H - (y1 - y0) * s) / 2

        def pos(pt):
            return (ox + (pt[0] - x0) * s, oy + (pt[1] - y0) * s)

        # 轨迹连线
        pen = QPen(QColor(theme.ACCENT).lighter(130), 2, Qt.DotLine)
        p.setPen(pen)
        prev = None
        for pt in pts:
            cur = pos(pt)
            if prev is not None:
                p.drawLine(int(prev[0]), int(prev[1]), int(cur[0]), int(cur[1]))
            prev = cur

        colors = {"c": theme.ACCENT, "k": theme.WARN, "m": theme.TEXT3,
                  "r": theme.ACCENT_SOFT, "s": theme.C_SCROLL}
        for i, pt in enumerate(pts[:80], 1):
            x, y = pos(pt)
            ev = pt[2]
            col = QColor(colors.get(ev.get("k"), theme.TEXT2))
            p.setPen(QPen(col, 1))
            p.setBrush(col)
            r = 6 if ev.get("k") == "c" else 4
            p.drawEllipse(int(x - r), int(y - r), r * 2, r * 2)
            if i <= 20:
                p.setPen(QColor(theme.TEXT))
                p.drawText(int(x + 8), int(y - 8), str(i))
        p.setPen(QColor(theme.TEXT2))
        p.drawText(16, 24, f"事件 {len(events)} 条 · 时长 {duration_of(events)}ms · 圆点=落点，连线=移动，编号=顺序")
        p.end()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(path), "PNG")
        return path
    except Exception:
        return None


def contract_audit(text: str, events: list[dict] | None = None) -> list[str]:
    """生成后自检：模型有没有履行 skill 的「需求验收契约」。

    不阻断回放（模型偶尔不用表格也能给出好脚本），只返回可展示的提醒，
    让「生成不还原需求」这件事在界面上当场可见、可核对。
    """
    src = str(text or "")
    problems: list[str] = []
    # 分析里是否给了验收表（容忍「需求验收表 / 验收对照 / 验收条件」等写法）
    has_table = ("验收表" in src or "验收条件" in src or "验收对照" in src)
    if not has_table:
        problems.append("这次生成没有给出「需求验收表」，无法逐条核对是否还原了你的要求")
    if "反向失败" not in src and "失败条件" not in src:
        problems.append("缺少反向失败条件清单，可能漏掉了没完成的部分")
    # 打勾核对：至少出现一个 ✅ 或明确的「核对」行
    if "✅" not in src and "核对" not in src and "打勾" not in src:
        problems.append("生成末尾没有逐行核对结果，建议让模型按验收表打 ✅")
    # 程序侧能判定的硬失败：有压枪意图却一条 r 都没有
    if events is not None:
        kinds = {str(e.get("k", "")) for e in events}
        if "r" not in kinds and "m" not in kinds:
            low = src.lower()
            wants_move = (patterns.wants_recoil(src) or
                          any(word in low for word in
                              ("镜头", "视角", "转身", "瞄准", "跟枪", "转点")))
            if wants_move:
                problems.append("需求涉及移动，但脚本里没有移动事件，视角不会动")
    return problems
