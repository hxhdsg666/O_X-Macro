# -*- coding: utf-8 -*-
"""多服务商协议适配层。

参考 Cherry Studio / LibreChat 等开源客户端的做法：
- 服务商用预设描述「协议 + 根地址 + 默认模型」，用户只需填 Key；
- 根地址统一补版本段，用户误粘贴完整端点时自动剥离，避免 /v1 重复导致 404；
- 模型目录与聊天请求按协议分发（OpenAI / Anthropic / Gemini / Ollama），
  鉴权差异（Bearer / x-api-key / x-goog-api-key / 无 Key）收敛在此模块；
- 自定义请求头可覆盖默认头，用于 Azure、网关等特殊鉴权。

本模块只发 HTTP，不创建线程；调用方负责放到后台线程。
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

PROTO_OPENAI = "openai"
PROTO_ANTHROPIC = "anthropic"
PROTO_GEMINI = "gemini"
PROTO_OLLAMA = "ollama"

# 不少国内中转网关挂在 Cloudflare 后面，urllib 默认的
# "Python-urllib/3.x" UA 会被 1010 直接 403。pi-ai / openai-js 都会带
# 自己的 UA，这里统一用主流浏览器 UA，实测能过的概率最高。
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# 可重试的瞬时错误（参考 pi-ai provider-retry：408/409/429/5xx）
_RETRYABLE = {408, 409, 429}


# id, 名称, 分组, 协议, 根地址, 是否需要 Key, 默认模型, 提示
PROVIDERS: list[dict] = [
    # ---------------- 国际 ----------------
    {"id": "openai", "name": "OpenAI", "group": "国际服务", "protocol": PROTO_OPENAI,
     "base": "https://api.openai.com/v1", "key": True, "model": "gpt-4o-mini",
     "note": "官方 OpenAI 接口"},
    {"id": "anthropic", "name": "Anthropic Claude", "group": "国际服务", "protocol": PROTO_ANTHROPIC,
     "base": "https://api.anthropic.com", "key": True, "model": "claude-sonnet-4-5",
     "note": "用 x-api-key 鉴权，无需填 /v1"},
    {"id": "gemini", "name": "Google Gemini", "group": "国际服务", "protocol": PROTO_GEMINI,
     "base": "https://generativelanguage.googleapis.com", "key": True,
     "model": "gemini-2.5-flash", "note": "用 x-goog-api-key 鉴权，无需填 /v1beta"},
    {"id": "openrouter", "name": "OpenRouter", "group": "国际服务", "protocol": PROTO_OPENAI,
     "base": "https://openrouter.ai/api/v1", "key": True, "model": "openai/gpt-4o-mini",
     "note": "一个 Key 调用多家模型"},
    {"id": "groq", "name": "Groq", "group": "国际服务", "protocol": PROTO_OPENAI,
     "base": "https://api.groq.com/openai/v1", "key": True, "model": "llama-3.3-70b-versatile",
     "note": "OpenAI 兼容"},
    {"id": "xai", "name": "xAI Grok", "group": "国际服务", "protocol": PROTO_OPENAI,
     "base": "https://api.x.ai/v1", "key": True, "model": "grok-3-mini",
     "note": "OpenAI 兼容"},
    {"id": "mistral", "name": "Mistral AI", "group": "国际服务", "protocol": PROTO_OPENAI,
     "base": "https://api.mistral.ai/v1", "key": True, "model": "mistral-small-latest",
     "note": "OpenAI 兼容"},
    # ---------------- 国内 ----------------
    {"id": "deepseek", "name": "DeepSeek", "group": "国内服务", "protocol": PROTO_OPENAI,
     "base": "https://api.deepseek.com/v1", "key": True, "model": "deepseek-chat",
     "note": "OpenAI 兼容"},
    {"id": "moonshot", "name": "月之暗面 Kimi", "group": "国内服务", "protocol": PROTO_OPENAI,
     "base": "https://api.moonshot.cn/v1", "key": True, "model": "moonshot-v1-8k",
     "note": "OpenAI 兼容"},
    {"id": "zhipu", "name": "智谱 GLM", "group": "国内服务", "protocol": PROTO_OPENAI,
     "base": "https://open.bigmodel.cn/api/paas/v4", "key": True, "model": "glm-4-flash",
     "note": "地址已含 /v4，不要再补 /v1"},
    {"id": "qwen", "name": "阿里通义千问", "group": "国内服务", "protocol": PROTO_OPENAI,
     "base": "https://dashscope.aliyuncs.com/compatible-mode/v1", "key": True,
     "model": "qwen-plus", "note": "OpenAI 兼容模式"},
    {"id": "ark", "name": "火山方舟 · 豆包", "group": "国内服务", "protocol": PROTO_OPENAI,
     "base": "https://ark.cn-beijing.volces.com/api/v3", "key": True,
     "model": "doubao-seed-1-6-flash", "note": "模型名可能要填接入点 ID"},
    {"id": "siliconflow", "name": "硅基流动", "group": "国内服务", "protocol": PROTO_OPENAI,
     "base": "https://api.siliconflow.cn/v1", "key": True,
     "model": "Qwen/Qwen3-8B", "note": "OpenAI 兼容"},
    # ---------------- 本地 ----------------
    {"id": "ollama", "name": "Ollama（本地）", "group": "本地服务", "protocol": PROTO_OLLAMA,
     "base": "http://127.0.0.1:11434", "key": False, "model": "qwen3:8b",
     "note": "免 Key，先在本机拉取模型"},
    {"id": "lmstudio", "name": "LM Studio（本地）", "group": "本地服务", "protocol": PROTO_OPENAI,
     "base": "http://127.0.0.1:1234/v1", "key": False, "model": "local-model",
     "note": "免 Key，在本机启动服务"},
    # ---------------- 自定义 ----------------
    {"id": "custom_openai", "name": "自定义 · OpenAI 兼容", "group": "自定义", "protocol": PROTO_OPENAI,
     "base": "", "key": True, "model": "", "note": "任意 /chat/completions 网关"},
    {"id": "custom_anthropic", "name": "自定义 · Anthropic 兼容", "group": "自定义",
     "protocol": PROTO_ANTHROPIC, "base": "", "key": True, "model": "",
     "note": "任意 /v1/messages 网关"},
    {"id": "custom_gemini", "name": "自定义 · Gemini 兼容", "group": "自定义", "protocol": PROTO_GEMINI,
     "base": "", "key": True, "model": "", "note": "任意 generateContent 网关"},
]

_GROUP_ORDER = ["国际服务", "国内服务", "本地服务", "自定义"]


class HttpError(RuntimeError):
    """带状态码的 HTTP 错误，便于给出针对性的中文提示。"""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def providers() -> list[dict]:
    return [dict(p) for p in PROVIDERS]


def get_provider(pid: str) -> dict:
    for p in PROVIDERS:
        if p["id"] == pid:
            return dict(p)
    return dict(PROVIDERS[0])


def provider_groups() -> list[tuple[str, list[dict]]]:
    return [(g, [dict(p) for p in PROVIDERS if p["group"] == g])
            for g in _GROUP_ORDER]


def protocol_of(pid: str) -> str:
    return get_provider(pid)["protocol"]


# ---------------------------------------------------------------------------
# 地址规范化：用户填根地址，路径由本模块拼；误粘贴完整端点时自动剥离
# ---------------------------------------------------------------------------
_VERSION_RE = re.compile(r"v\d+[a-z]*(?:[.-]\d+)*", re.I)   # v1 / v1beta / v4 / v3


def _strip_endpoint_suffix(url: str, protocol: str) -> str:
    """把用户粘贴的完整请求地址还原成根地址。"""
    suffixes = [
        "/chat/completions", "/responses", "/api/chat", "/api/generate",
        "/api/tags", "/messages", "/models", "/generatecontent",
        ":generatecontent", "/embeddings",
    ]
    for _ in range(6):                      # 防止极端路径死循环
        low = url.lower()
        hit = next((s for s in suffixes if low.endswith(s)), "")
        if not hit:
            if protocol == PROTO_GEMINI:
                m = re.search(r"/models/[^/]+$", url, re.I)
                if m:
                    url = url[:m.start()]
                    continue
            break
        url = url[:-len(hit)]
    return url.rstrip("/")


def normalize_base(raw: str, protocol: str = PROTO_OPENAI,
                   auto_version: bool = True) -> str:
    """把任意写法（根地址 / 带 /v1 / 完整端点）归一成协议需要的根地址。"""
    url = (raw or "").strip().rstrip("/")
    if not url:
        return ""
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    url = _strip_endpoint_suffix(url, protocol)
    parts = urllib.parse.urlsplit(url)
    segs = [s for s in parts.path.split("/") if s]

    if protocol == PROTO_ANTHROPIC:
        # Anthropic 固定路径自带 /v1：根地址不要带版本段
        if segs and _VERSION_RE.fullmatch(segs[-1]):
            segs.pop()
    elif protocol == PROTO_GEMINI:
        # Gemini 固定路径自带 /v1beta
        if segs and _VERSION_RE.fullmatch(segs[-1]):
            segs.pop()
    elif protocol == PROTO_OLLAMA:
        if segs and (segs[-1].lower() == "api" or _VERSION_RE.fullmatch(segs[-1])):
            segs.pop()
    elif auto_version:
        # 末尾不是版本号就补 /v1；智谱 /v4、方舟 /v3 等已有版本段的保持原样
        if not segs or not _VERSION_RE.search(segs[-1]):
            segs.append("v1")

    path = "/" + "/".join(segs) if segs else ""
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc, path, "", ""))


def models_url(base: str, protocol: str) -> str:
    base = base.rstrip("/")
    if protocol == PROTO_ANTHROPIC:
        return base + "/v1/models"
    if protocol == PROTO_GEMINI:
        return base + "/v1beta/models"
    if protocol == PROTO_OLLAMA:
        return base + "/api/tags"
    return base + "/models"


def chat_url(base: str, protocol: str, model: str = "") -> str:
    base = base.rstrip("/")
    if protocol == PROTO_ANTHROPIC:
        return base + "/v1/messages"
    if protocol == PROTO_GEMINI:
        name = (model or "").strip().removeprefix("models/") or "gemini-2.5-flash"
        return base + "/v1beta/models/" + urllib.parse.quote(name, safe="/:.-_") + ":generateContent"
    if protocol == PROTO_OLLAMA:
        return base + "/api/chat"
    return base + "/chat/completions"


def endpoint_preview(base: str, protocol: str, model: str = "") -> str:
    """给 UI 展示最终请求地址，用户不必猜路径有没有拼错。"""
    return chat_url(base, protocol, model)


# ---------------------------------------------------------------------------
# 请求与错误提示
# ---------------------------------------------------------------------------
def auth_headers(protocol: str, key: str = "",
                 extra: dict | None = None) -> dict[str, str]:
    # 顺序很关键：先放默认头（含 UA），再叠加用户自定义头，最后才写鉴权。
    # 这样用户在「高级设置」里显式覆盖 User-Agent / Authorization 都能生效；
    # 同时「只有 header 里带鉴权、Key 留空」的网关（pi-ai 支持）也能工作。
    headers: dict[str, str] = {
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if extra:
        for k, v in extra.items():
            headers[str(k)] = str(v)         # 允许用户覆盖任意默认头
    key = (key or "").strip()
    if key:
        if protocol == PROTO_ANTHROPIC:
            headers.setdefault("x-api-key", key)
            headers.setdefault("anthropic-version", "2023-06-01")
        elif protocol == PROTO_GEMINI:
            headers.setdefault("x-goog-api-key", key)
        elif protocol in (PROTO_OPENAI,):
            # 用户已在 extra 里给了 Authorization（如 "Bearer xxx" / "Token xxx"）
            # 时不覆盖，兼容网关自带的鉴权写法。
            if not any(k.lower() == "authorization" for k in headers):
                headers["Authorization"] = f"Bearer {key}"
    return headers


def _brief_detail(detail: str) -> str:
    """压缩网关返回的错误正文：优先取 message，避免整段 HTML/栈信息。"""
    text = (detail or "").strip()
    if not text:
        return ""
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                text = str(err.get("message") or err.get("code") or text)
            elif err:
                text = str(err)
            else:
                text = str(data.get("message") or data.get("detail") or text)
    except (json.JSONDecodeError, TypeError):
        pass
    return str(text).replace("\n", " ")[:200]


def friendly_error(exc: Exception) -> str:
    """把底层网络异常翻译成用户能照着改的话。"""
    if isinstance(exc, HttpError):
        code = exc.code
        detail = str(exc).strip()
        if code in (401, 403):
            return (f"鉴权失败（{code}）：API Key 不对、已过期或没有权限。"
                    "确认服务类型与 Key 是否匹配，以及账户是否有可用额度。")
        if code == 404:
            return ("接口地址不对（404）：多半是路径重复或缺少版本段。"
                    "地址栏只填根地址，例如 https://api.deepseek.com/v1。")
        if code == 429:
            return "请求被限流或额度不足（429），稍后重试或更换模型。"
        if code == 403 and ("cloudflare" in detail.lower() or "1010" in detail):
            return ("被 Cloudflare 拦截（403）：网关拒绝了脚本客户端，"
                    "本项目已带浏览器 UA；若仍失败，检查网络环境或换接口。")
        if code == 400:
            return f"请求被拒绝（400）：{_brief_detail(detail)}"
        if 500 <= code < 600:
            # 中转网关把「模型不存在」塞进 503，正文必须带出来，否则用户
            # 只看到「暂时不可用」，根本不知道是模型名填错了。
            low = detail.lower()
            if "model_not_found" in low or "no available channel" in low or \
                    "invalid model" in low:
                return f"模型不可用（{code}）：{_brief_detail(detail)}（可在模型列表里重新选）"
            return f"服务商暂时不可用（{code}）：{_brief_detail(detail)}"
        return f"接口返回 {code}：{_brief_detail(detail)}"
    if isinstance(exc, urllib.error.HTTPError):
        return friendly_error(HttpError(exc.code, str(exc.reason)))
    if isinstance(exc, urllib.error.URLError):
        reason = str(getattr(exc, "reason", exc))
        if "timed out" in reason.lower():
            return "连接超时：检查网络/代理，或在高级设置里加大超时时间。"
        if "refused" in reason.lower() or "拒绝" in reason:
            return "连接被拒绝：本地服务没启动，或地址/端口填错了。"
        if "certificate" in reason.lower() or "ssl" in reason.lower():
            return "证书校验失败：系统时间或代理证书有问题。"
        return f"连不上服务器：{reason}"
    if isinstance(exc, TimeoutError):
        return "连接超时：检查网络/代理，或在高级设置里加大超时时间。"
    if isinstance(exc, json.JSONDecodeError):
        return "接口返回的不是 JSON，可能地址指向了网页而不是 API。"
    return str(exc) or "未知错误"


def _opener(no_proxy: bool = False):
    if no_proxy:
        # 绕过系统代理：不少环境的 HTTP_PROXY 会拦掉 localhost 与国内接口
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


def _request(url: str, payload: dict | None, headers: dict[str, str],
             timeout: float = 20.0, no_proxy: bool = False, cancel=None,
             retries: int = 2, on_attempt=None) -> str:
    """发一次 HTTP 请求；对 408/409/429/5xx 做可取消的指数退避重试。

    参考 pi-ai 的 provider-retry：SDK 默认重试会忽略 AbortSignal，所以这里
    自己实现，每次 sleep 都检查 cancel，保证用户点停止能立刻退出。

    重试策略按错误类型分开：
    - HTTP 状态码错误（429/5xx）：服务端明确拒绝或崩了，重试有意义；
    - 网络层错误（超时 / 连不上）：请求多半还在对端处理中，重试只会把
      等待时间成倍拉长（45s 超时重试 3 次 = 用户干等 135 秒，表现为
      "消息发不出去"）。所以这类错误立刻抛出，让用户马上看到原因。
    """
    def cancelled() -> bool:
        return cancel is not None and getattr(cancel, "is_set", lambda: False)()

    def backoff(delay: float) -> None:
        """可取消的退避等待。"""
        if cancel is not None and getattr(cancel, "wait", None):
            if cancel.wait(delay):
                raise RuntimeError("已取消")
        else:
            import time as _time
            _time.sleep(delay)

    if cancelled():
        raise RuntimeError("已取消")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if data is not None else "GET")
    for attempt in range(max(0, retries) + 1):
        try:
            with _opener(no_proxy).open(req, timeout=max(3.0, float(timeout))) as resp:
                raw = resp.read()
            return raw.decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:                   # noqa: BLE001
                pass
            err = HttpError(exc.code, detail or str(exc.reason))
            retryable = exc.code in _RETRYABLE or 500 <= exc.code < 600
            if retryable and attempt < retries:
                delay = min(0.5 * (2 ** attempt), 4.0)
                if on_attempt is not None:
                    try:
                        on_attempt(attempt + 1, retries + 1, delay, str(exc.code))
                    except Exception:       # noqa: BLE001 - 回调只做 UI 展示
                        pass
                backoff(delay)
                continue
            raise err from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            # 网络层错误不重试：立刻告诉用户真实原因
            raise HttpError(0, friendly_error(exc)) from exc


# ---------------------------------------------------------------------------
# 模型列表
# ---------------------------------------------------------------------------
_BAD_MODEL = re.compile(
    r"embed|whisper|tts|speech|image|dall|rerank|moderation|realtime|audio|"
    r"transcribe|davinci|babbage|curie|ada", re.I,
)


def model_is_valid(model: str, models: list[str]) -> bool:
    """宽松匹配用户选的模型是否在可用列表里。

    中转网关返回的 ID 大小写/斜杠写法经常与用户输入略有差异，所以先精确、
    再忽略大小写比较；列表为空时返回 True（不阻塞手动填模型的用户）。
    """
    want = str(model or "").strip()
    if not want or not models:
        return True
    if want in models:
        return True
    return want.lower() in {str(m).strip().lower() for m in models}


def parse_models(raw: str, protocol: str) -> list[str]:
    """兼容各家返回结构，统一成去重的模型 ID 列表。"""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("接口返回的不是 JSON，可能地址指向了网页而不是 API") from exc
    if not isinstance(data, dict):
        raise RuntimeError("模型列表格式不对（不是对象）")

    ids: list[str] = []
    if protocol == PROTO_GEMINI:
        items = data.get("models") or []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").removeprefix("models/")
            methods = item.get("supportedGenerationMethods") or []
            if methods and isinstance(methods, list) and \
                    "generateContent" not in methods:
                continue
            if name:
                ids.append(name)
    elif protocol == PROTO_OLLAMA:
        items = data.get("models") or []
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                name = str(item.get("name") or "").strip()
                if name:
                    ids.append(name)
    else:
        items = data.get("data") or data.get("models") or []
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                name = str(item.get("id") or item.get("name") or "").strip()
                if name:
                    ids.append(name)
            elif isinstance(item, str) and item.strip():
                ids.append(item.strip())

    out: list[str] = []
    seen: set[str] = set()
    for mid in ids:
        if mid in seen or _BAD_MODEL.search(mid):
            continue
        seen.add(mid)
        out.append(mid)
        if len(out) >= 200:
            break
    return out


def fetch_models(base: str, protocol: str, key: str = "", timeout: float = 12.0,
                 extra_headers: dict | None = None, no_proxy: bool = False,
                 cancel=None) -> list[str]:
    url = models_url(base, protocol)
    headers = auth_headers(protocol, key, extra_headers)
    raw = _request(url, None, headers, timeout, no_proxy, cancel)
    return parse_models(raw, protocol)


# ---------------------------------------------------------------------------
# 聊天：把三家协议差异收敛在这里，统一返回文本
# ---------------------------------------------------------------------------
def _turns(history: list[dict] | None, user: str) -> list[dict]:
    """把会话历史收敛成 user/assistant 轮次，最后追加本轮用户想法。"""
    out: list[dict] = []
    for item in history if isinstance(history, list) else []:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        if role not in ("user", "assistant"):
            continue
        content = item.get("content", "")
        if isinstance(content, list):        # 历史里可能带着图片块，只取文字
            content = "".join(
                str(part.get("text", "")) for part in content
                if isinstance(part, dict)
            )
        text = str(content).strip()
        if text:
            out.append({"role": role, "content": text})
    out.append({"role": "user", "content": str(user or "")})
    return out


def _image_part(protocol: str, image_b64: str):
    if not image_b64:
        return None
    if protocol == PROTO_ANTHROPIC:
        return {"type": "image", "source": {
            "type": "base64", "media_type": "image/png", "data": image_b64}}
    if protocol == PROTO_GEMINI:
        return {"inline_data": {"mime_type": "image/png", "data": image_b64}}
    if protocol == PROTO_OLLAMA:
        return image_b64
    return {"type": "image_url", "image_url": {
        "url": f"data:image/png;base64,{image_b64}", "detail": "high"}}


def _chat_payload(protocol: str, model: str, system: str, user: str,
                  image_b64: str = "", history: list[dict] | None = None) -> dict:
    turns = _turns(history, user)
    image = _image_part(protocol, image_b64)
    if image:
        last = turns[-1]
        if protocol == PROTO_GEMINI:
            parts = list(last.get("parts") or [])
            if not parts:
                parts = [{"text": last["content"]}]
            parts.append(image)
            last["parts"] = parts
        elif protocol == PROTO_OLLAMA:
            last["images"] = [image]
        else:
            content = last["content"]
            last["content"] = [{"type": "text", "text": content}, image]

    # 自由模式不注入系统提示：空串就整个字段省掉，别发空 system 给网关。
    if protocol == PROTO_ANTHROPIC:
        payload = {"model": model, "max_tokens": 4096, "messages": turns}
        if system:
            payload["system"] = system
        return payload
    if protocol == PROTO_GEMINI:
        contents = []
        for turn in turns:
            parts = turn.get("parts") or [{"text": turn["content"]}]
            contents.append({
                "role": "model" if turn["role"] == "assistant" else "user",
                "parts": parts,
            })
        payload = {
            "contents": contents,
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096},
        }
        if system:
            payload["system_instruction"] = {"parts": [{"text": system}]}
        return payload
    if protocol == PROTO_OLLAMA:
        payload = {"model": model, "stream": False, "messages": turns}
        if system:
            payload["system"] = system
        return payload
    payload = {"model": model, "messages": list(turns), "temperature": 0.2}
    if system:
        payload["messages"].insert(0, {"role": "system", "content": system})
    return payload


def extract_text(raw: str, protocol: str) -> str:
    """从各协议的响应里取出模型输出文本。"""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("接口返回的不是合法 JSON") from exc
    if not isinstance(data, dict):
        raise RuntimeError("接口返回格式不对（不是对象）")

    if protocol == PROTO_ANTHROPIC:
        blocks = data.get("content") or []
        text = "".join(
            str(b.get("text", "")) for b in blocks
            if isinstance(b, dict) and b.get("type") == "text"
        )
        if not text:
            text = "".join(
                str(b.get("text", "")) for b in blocks
                if isinstance(b, dict) and "text" in b
            )
        if not text:
            raise RuntimeError("接口没有返回文本内容：" + str(data.get("stop_reason") or ""))
        return text

    if protocol == PROTO_GEMINI:
        candidates = data.get("candidates") or []
        texts: list[str] = []
        for c in candidates if isinstance(candidates, list) else []:
            if not isinstance(c, dict):
                continue
            for part in (c.get("content") or {}).get("parts") or []:
                if isinstance(part, dict) and part.get("text"):
                    texts.append(str(part["text"]))
        if not texts:
            raise RuntimeError("接口没有返回文本内容：" +
                               str((data.get("promptFeedback") or {}).get("blockReason") or ""))
        return "\n".join(texts)

    if protocol == PROTO_OLLAMA:
        msg = data.get("message") or {}
        text = str(msg.get("content") or "")
        if not text:
            raise RuntimeError("接口没有返回文本内容")
        return text

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("接口没有返回内容")
    msg = (choices[0] or {}).get("message") or {}
    text = msg.get("content", "")
    if isinstance(text, list):              # 部分网关返回分段文本
        text = "".join(
            str(part.get("text", "")) for part in text if isinstance(part, dict)
        )
    if not text:
        text = msg.get("reasoning_content") or ""
    return str(text)


def extract_usage(raw: str, protocol: str) -> dict:
    """把各家响应里的 token 用量统一成一份字典。

    协议差异：
    - OpenAI 兼容：usage.prompt_tokens / completion_tokens，
      缓存命中在 prompt_tokens_details.cached_tokens（OpenAI）或
      prompt_cache_hit_tokens（DeepSeek）；
    - Anthropic：input_tokens / output_tokens / cache_read_input_tokens；
    - Gemini：usageMetadata.promptTokenCount / candidatesTokenCount；
    - Ollama：prompt_eval_count / eval_count。

    拿不到就返回空字典——界面显示"—"，绝不编数字。
    """
    try:
        data = json.loads(raw)
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    usage = data.get("usage")
    if not isinstance(usage, dict):
        usage = data.get("usageMetadata")
    if not isinstance(usage, dict):
        usage = {}

    prompt = completion = cached = 0
    if protocol == PROTO_ANTHROPIC:
        prompt = usage.get("input_tokens") or 0
        completion = usage.get("output_tokens") or 0
        cached = usage.get("cache_read_input_tokens") or 0
    elif protocol == PROTO_GEMINI:
        prompt = usage.get("promptTokenCount") or 0
        completion = usage.get("candidatesTokenCount") or 0
        cached = usage.get("cachedContentTokenCount") or 0
    elif protocol == PROTO_OLLAMA:
        prompt = data.get("prompt_eval_count") or 0
        completion = data.get("eval_count") or 0
    else:
        prompt = usage.get("prompt_tokens") or 0
        completion = usage.get("completion_tokens") or 0
        details = usage.get("prompt_tokens_details")
        if isinstance(details, dict):
            cached = details.get("cached_tokens") or 0
        if not cached:
            cached = (usage.get("prompt_cache_hit_tokens")
                      or usage.get("cached_tokens") or 0)

    try:
        prompt = int(prompt)
        completion = int(completion)
        cached = int(cached)
    except (TypeError, ValueError):
        return {}
    if prompt <= 0 and completion <= 0:
        return {}
    total = usage.get("total_tokens")
    try:
        total = int(total)
    except (TypeError, ValueError):
        total = prompt + completion
    return {
        "prompt_tokens": max(0, prompt),
        "completion_tokens": max(0, completion),
        "cached_tokens": max(0, min(cached, prompt or cached)),
        "total_tokens": max(0, total),
    }


def _stream_url(url: str, protocol: str) -> str:
    """流式端点：Gemini 要把 generateContent 换成 streamGenerateContent。"""
    if protocol == PROTO_GEMINI and ":generateContent" in url:
        return url.replace(":generateContent", ":streamGenerateContent?alt=sse")
    return url


def _usage_acc(protocol: str) -> dict:
    """按协议准备一个「长得像非流式响应」的用量累加器。"""
    if protocol == PROTO_ANTHROPIC:
        return {"usage": {"input_tokens": 0, "output_tokens": 0,
                          "cache_read_input_tokens": 0}}
    if protocol == PROTO_GEMINI:
        return {"usageMetadata": {"promptTokenCount": 0,
                                  "candidatesTokenCount": 0}}
    if protocol == PROTO_OLLAMA:
        return {"prompt_eval_count": 0, "eval_count": 0}
    return {"usage": {"prompt_tokens": 0, "completion_tokens": 0,
                      "prompt_tokens_details": {"cached_tokens": 0},
                      "prompt_cache_hit_tokens": 0}}


def _merge_usage(protocol: str, acc: dict, data: dict) -> None:
    """把流式分片里出现的用量字段并入累加器。"""
    if not isinstance(data, dict):
        return
    if protocol == PROTO_ANTHROPIC:
        u = acc["usage"]
        for key in ("input_tokens", "output_tokens", "cache_read_input_tokens"):
            v = data.get(key)
            if v:
                u[key] = max(int(v or 0), u.get(key) or 0)
        msg = data.get("message") or {}
        if isinstance(msg, dict):
            for key in ("input_tokens", "output_tokens", "cache_read_input_tokens"):
                v = (msg.get("usage") or {}).get(key)
                if v:
                    u[key] = max(int(v or 0), u.get(key) or 0)
    elif protocol == PROTO_GEMINI:
        u = acc["usageMetadata"]
        src = data.get("usageMetadata") or {}
        if isinstance(src, dict):
            for key in ("promptTokenCount", "candidatesTokenCount",
                        "cachedContentTokenCount"):
                v = src.get(key)
                if v:
                    u[key] = max(int(v or 0), u.get(key) or 0)
    elif protocol == PROTO_OLLAMA:
        for key in ("prompt_eval_count", "eval_count"):
            v = data.get(key)
            if v:
                acc[key] = max(int(v or 0), acc.get(key) or 0)
    else:
        u = acc["usage"]
        src = data.get("usage") or {}
        if isinstance(src, dict):
            for key in ("prompt_tokens", "completion_tokens",
                        "prompt_cache_hit_tokens", "cached_tokens"):
                v = src.get(key)
                if v:
                    u[key] = max(int(v or 0), u.get(key) or 0)
            details = src.get("prompt_tokens_details") or {}
            if isinstance(details, dict) and details.get("cached_tokens"):
                u["prompt_tokens_details"]["cached_tokens"] = max(
                    int(details["cached_tokens"]),
                    u["prompt_tokens_details"]["cached_tokens"])
    return None


def _stream_delta(protocol: str, data: dict) -> str:
    """从一个流式分片里取出新增文本（没有就返回空串）。"""
    if not isinstance(data, dict):
        return ""
    if protocol == PROTO_ANTHROPIC:
        block = data.get("delta") or {}
        if isinstance(block, dict):
            return str(block.get("text") or "")
        return ""
    if protocol == PROTO_GEMINI:
        parts = (((data.get("candidates") or [{}])[0].get("content") or {})
                 .get("parts") or [])
        return "".join(str(p.get("text") or "") for p in parts
                       if isinstance(p, dict))
    if protocol == PROTO_OLLAMA:
        return str((data.get("message") or {}).get("content") or "")
    choices = data.get("choices") or []
    if not choices:
        return ""
    chunk = (choices[0] or {}).get("delta") or {}
    text = chunk.get("content", "")
    if isinstance(text, list):
        text = "".join(str(p.get("text") or "") for p in text
                       if isinstance(p, dict))
    return str(text or "")


def _stream_reasoning(protocol: str, data: dict) -> str:
    """从一个流式分片里取出思考内容（DeepSeek reasoning_content /
    Anthropic thinking / Gemini thought）。各家都把这块放在正文之外，
    不单独抽出来的话思考过程整段丢失。"""
    if not isinstance(data, dict):
        return ""
    if protocol == PROTO_ANTHROPIC:
        block = data.get("delta") or {}
        if isinstance(block, dict):
            # 流式里是 thinking_delta，非流式是 thinking 整块
            kind = str(block.get("type") or "")
            if kind.startswith("thinking"):
                return str(block.get("thinking") or "")
        return ""
    if protocol == PROTO_GEMINI:
        parts = (((data.get("candidates") or [{}])[0].get("content") or {})
                 .get("parts") or [])
        return "".join(str(p.get("text") or "") for p in parts
                       if isinstance(p, dict) and p.get("thought"))
    if protocol == PROTO_OLLAMA:
        return str((data.get("message") or {}).get("thinking") or "")
    choices = data.get("choices") or []
    if not choices:
        return ""
    chunk = (choices[0] or {}).get("delta") or {}
    if not isinstance(chunk, dict):
        return ""
    for field in ("reasoning_content", "reasoning"):
        val = chunk.get(field)
        if isinstance(val, str) and val:
            return val
        if isinstance(val, list):
            return "".join(str(p.get("text") or "") for p in val
                           if isinstance(p, dict))
    return ""


def extract_reasoning(raw: str, protocol: str) -> str:
    """非流式响应里的思考内容。"""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return ""
    if not isinstance(data, dict):
        return ""
    if protocol == PROTO_ANTHROPIC:
        blocks = data.get("content") or []
        return "".join(
            str(b.get("thinking") or "") for b in blocks
            if isinstance(b, dict) and b.get("type") == "thinking")
    if protocol == PROTO_GEMINI:
        candidates = data.get("candidates") or []
        out: list[str] = []
        for c in candidates if isinstance(candidates, list) else []:
            if not isinstance(c, dict):
                continue
            for part in (c.get("content") or {}).get("parts") or []:
                if isinstance(part, dict) and part.get("thought"):
                    out.append(str(part.get("text") or ""))
        return "".join(out)
    if protocol == PROTO_OLLAMA:
        return str((data.get("message") or {}).get("thinking") or "")
    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = (choices[0] or {}).get("message") or {}
    if not isinstance(msg, dict):
        return ""
    for field in ("reasoning_content", "reasoning"):
        val = msg.get(field)
        if isinstance(val, str) and val:
            return val
    return ""


def _open_stream(url: str, payload: dict, headers: dict, timeout: float,
                 no_proxy: bool, cancel=None, on_attempt=None, retries: int = 1):
    """发流式请求并返回响应对象；网络层错误不重试，5xx/429 按退避重试。"""
    def cancelled() -> bool:
        return cancel is not None and getattr(cancel, "is_set", lambda: False)()

    def backoff(delay: float) -> None:
        if cancel is not None and getattr(cancel, "wait", None):
            if cancel.wait(delay):
                raise RuntimeError("已取消")
        else:
            import time as _time
            _time.sleep(delay)

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    for attempt in range(retries + 1):
        if cancelled():
            raise RuntimeError("已取消")
        try:
            return _opener(no_proxy).open(req, timeout=max(3.0, float(timeout)))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:                    # noqa: BLE001
                pass
            err = HttpError(exc.code, detail or str(exc.reason))
            if exc.code in _RETRYABLE or 500 <= exc.code < 600:
                if attempt < retries:
                    delay = min(0.5 * (2 ** attempt), 4.0)
                    if on_attempt is not None:
                        try:
                            on_attempt(attempt + 1, retries + 1, delay,
                                       str(exc.code))
                        except Exception:        # noqa: BLE001
                            pass
                    backoff(delay)
                    continue
            raise err from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise HttpError(0, friendly_error(exc)) from exc
    raise RuntimeError("流式请求失败")


def chat_stream(system: str, user: str, protocol: str, base: str, model: str,
                key: str = "", image_b64: str = "", timeout: float = 60.0,
                extra_headers: dict | None = None, no_proxy: bool = False,
                cancel=None, history: list[dict] | None = None,
                on_attempt=None, on_delta=None, on_usage=None,
                on_reasoning=None) -> str:
    """流式聊天：边收边回调 on_delta，返回完整文本。

    四协议差异全部收敛在这里：OpenAI/Anthropic/Gemini 走 SSE，
    Ollama 走 NDJSON（每行一个 JSON）。用量字段在任意分片出现就累加，
    结束时统一回调一次 on_usage。
    on_reasoning 单独收思考内容（各家字段名不同），不混进正文。
    """
    url = _stream_url(chat_url(base, protocol, model), protocol)
    payload = _chat_payload(protocol, model, system, user, image_b64, history)
    if protocol == PROTO_OLLAMA:
        payload["stream"] = True
    elif protocol == PROTO_OPENAI:
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}
    elif protocol == PROTO_ANTHROPIC:
        payload["stream"] = True
    headers = auth_headers(protocol, key, extra_headers)
    if protocol != PROTO_OLLAMA:
        headers["Accept"] = "text/event-stream"

    resp = _open_stream(url, payload, headers, timeout, no_proxy,
                        cancel, on_attempt, retries=1)
    acc = _usage_acc(protocol)
    pieces: list[str] = []
    try:
        for raw in resp:
            if cancel is not None and getattr(cancel, "is_set",
                                              lambda: False)():
                raise RuntimeError("已取消")
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            if protocol == PROTO_OLLAMA:
                data_line = line
            elif line.startswith("data:"):
                data_line = line[5:].strip()
            else:
                continue                       # event: / id: / :ping
            if data_line == "[DONE]":
                break
            try:
                data = json.loads(data_line)
            except (json.JSONDecodeError, TypeError):
                continue
            if not isinstance(data, dict):
                continue
            _merge_usage(protocol, acc, data)
            if on_reasoning is not None:
                think = _stream_reasoning(protocol, data)
                if think:
                    try:
                        on_reasoning(think)
                    except Exception:          # noqa: BLE001 - 回调只做 UI
                        pass
            delta = _stream_delta(protocol, data)
            if delta:
                pieces.append(delta)
                if on_delta is not None:
                    try:
                        on_delta(delta)
                    except Exception:          # noqa: BLE001 - 回调只做 UI
                        pass
    finally:
        try:
            resp.close()
        except Exception:                      # noqa: BLE001
            pass
    text = "".join(pieces)
    if not text:
        raise RuntimeError("流式接口没有返回文本")
    if on_usage is not None:
        try:
            info = extract_usage(json.dumps(acc, ensure_ascii=False), protocol)
            if info:
                on_usage(info)
        except Exception:                      # noqa: BLE001
            pass
    return text


def chat(system: str, user: str, protocol: str, base: str, model: str,
         key: str = "", image_b64: str = "", timeout: float = 60.0,
         extra_headers: dict | None = None, no_proxy: bool = False,
         cancel=None, history: list[dict] | None = None,
         on_attempt=None, on_usage=None, on_delta=None,
         on_reasoning=None) -> str:
    """聊天入口：给了 on_delta 就走流式；流式不支持时回退非流式。"""
    if on_delta is not None:
        try:
            return chat_stream(
                system=system, user=user, protocol=protocol, base=base,
                model=model, key=key, image_b64=image_b64, timeout=timeout,
                extra_headers=extra_headers, no_proxy=no_proxy, cancel=cancel,
                history=history, on_attempt=on_attempt, on_delta=on_delta,
                on_usage=on_usage, on_reasoning=on_reasoning,
            )
        except Exception as exc:              # noqa: BLE001
            if cancel is not None and getattr(cancel, "is_set",
                                              lambda: False)():
                raise RuntimeError("已取消") from exc
            # 网关不支持流式 / 流式半途断开：回退非流式一次。
            # 注意已经吐出的 delta 无法收回，调用方用「重播完整文本」纠正。
            try:
                on_delta("__RESET__")
            except Exception:                  # noqa: BLE001
                pass
    if not base:
        raise RuntimeError("请先填写接口地址")
    if not model:
        raise RuntimeError("请先选择模型")
    if protocol != PROTO_OLLAMA and not key and \
            not (extra_headers and ("Authorization" in extra_headers or
                                    "x-api-key" in extra_headers or
                                    "x-goog-api-key" in extra_headers)):
        raise RuntimeError("请先填写 API Key（本地服务可留空）")
    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
        raise RuntimeError("已取消")
    url = chat_url(base, protocol, model)
    payload = _chat_payload(protocol, model, system, user, image_b64, history)
    headers = auth_headers(protocol, key, extra_headers)
    # 聊天请求重试 1 次：中转网关偶发 429/5xx 很常见；生成线程里可取消。
    raw = _request(url, payload, headers, timeout, no_proxy, cancel,
                   retries=1, on_attempt=on_attempt)
    text = extract_text(raw, protocol)
    if on_reasoning is not None:
        try:
            think = extract_reasoning(raw, protocol)
            if think:
                on_reasoning(think)
        except Exception:                   # noqa: BLE001
            pass
    if on_usage is not None:
        try:
            info = extract_usage(raw, protocol)
            if info:
                on_usage(info)
        except Exception:                   # 统计失败绝不影响正常出结果
            pass
    return text


def test_connection(base: str, protocol: str, key: str = "",
                    timeout: float = 12.0, extra_headers: dict | None = None,
                    no_proxy: bool = False, cancel=None) -> tuple[bool, str, list[str]]:
    """先拉模型列表；网关不支持时再发一条极短聊天确认可用。"""
    try:
        models = fetch_models(base, protocol, key, timeout,
                              extra_headers, no_proxy, cancel)
        return True, f"连接成功，可用模型 {len(models)} 个", models
    except HttpError as exc:
        if exc.code not in (404, 405, 501):
            return False, friendly_error(exc), []
    except Exception as exc:                # noqa: BLE001
        return False, friendly_error(exc), []

    # 没有 /models 的网关：用最小聊天请求探测，不依赖具体模型名
    try:
        chat("只回复 OK", "OK", protocol, base, "test", key,
             timeout=timeout, extra_headers=extra_headers,
             no_proxy=no_proxy, cancel=cancel)
        return True, "接口可连接，但不支持模型列表，请手动填写模型名", []
    except Exception as exc:                # noqa: BLE001
        return False, friendly_error(exc), []


def probe_latency(base: str, protocol: str, key: str = "",
                  timeout: float = 12.0, extra_headers: dict | None = None,
                  no_proxy: bool = False,
                  cancel=None) -> tuple[bool, int, str]:
    """测一次真实 HTTP 往返耗时（毫秒），与模型数量无关。

    只要能收到 HTTP 响应就算“连通”，401/404 也会给出延迟，
    这样用户能区分“网络慢 / 地址错 / Key 错”，而不是只看到一句失败。
    """
    if not base:
        return False, -1, "请先填写接口地址"
    if cancel is not None and getattr(cancel, "is_set", lambda: False)():
        raise RuntimeError("已取消")

    url = models_url(base, protocol)
    headers = auth_headers(protocol, key, extra_headers)
    req = urllib.request.Request(url, headers=headers, method="GET")
    started = time.perf_counter()
    try:
        with _opener(no_proxy).open(req, timeout=max(3.0, float(timeout))) as resp:
            resp.read(64)                    # 读到首块内容，延迟才算真实
            ms = int((time.perf_counter() - started) * 1000)
            return True, ms, f"连接正常 · 延迟 {ms} ms（HTTP {resp.status}）"
    except urllib.error.HTTPError as exc:
        ms = int((time.perf_counter() - started) * 1000)
        if exc.code in (401, 403):
            return True, ms, f"已连通，但鉴权失败（HTTP {exc.code}）· 延迟 {ms} ms"
        if exc.code in (404, 405, 501):
            return True, ms, f"已连通（HTTP {exc.code}，该接口无模型列表）· 延迟 {ms} ms"
        return True, ms, f"已连通，服务返回 HTTP {exc.code} · 延迟 {ms} ms"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, -1, friendly_error(exc)
