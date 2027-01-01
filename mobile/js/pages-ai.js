/* huXuh's Macro · AI 宏（仪器面板 + 屏幕识别多模态） */
(function (global) {
  'use strict';
  var HX = global.HX, UI = global.HXUI, E = global.HXEngine;
  var t = function () { return global.HX_I18N.t.apply(null, arguments); };
  function S() { return HX.state; }
  function R() { return HX.runtime; }
  function R() { return HX.runtime; }
  function isEn() { return global.HX_I18N.getLang() === 'en'; }
  function isNative() { return !!(global.HX.native && global.HX.native.active()); }

  var PROVIDERS = [
    { id:'openai', name:'OpenAI', nameEn:'OpenAI', group:'国际服务', protocol:'openai', base:'https://api.openai.com/v1', model:'gpt-4o-mini', note:'官方 OpenAI 接口', noteEn:'Official OpenAI API', key:true },
    { id:'anthropic', name:'Anthropic Claude', nameEn:'Anthropic Claude', group:'国际服务', protocol:'anthropic', base:'https://api.anthropic.com', model:'claude-sonnet-4-5', note:'用 x-api-key 鉴权', noteEn:'Uses x-api-key auth', key:true },
    { id:'gemini', name:'Google Gemini', nameEn:'Google Gemini', group:'国际服务', protocol:'gemini', base:'https://generativelanguage.googleapis.com', model:'gemini-2.5-flash', note:'用 x-goog-api-key 鉴权', noteEn:'Uses x-goog-api-key auth', key:true },
    { id:'openrouter', name:'OpenRouter', nameEn:'OpenRouter', group:'国际服务', protocol:'openai', base:'https://openrouter.ai/api/v1', model:'openai/gpt-4o-mini', note:'一个 Key 调用多家模型', noteEn:'One key for many models', key:true },
    { id:'groq', name:'Groq', nameEn:'Groq', group:'国际服务', protocol:'openai', base:'https://api.groq.com/openai/v1', model:'llama-3.3-70b-versatile', note:'OpenAI 兼容', noteEn:'OpenAI compatible', key:true },
    { id:'xai', name:'xAI Grok', nameEn:'xAI Grok', group:'国际服务', protocol:'openai', base:'https://api.x.ai/v1', model:'grok-3-mini', note:'OpenAI 兼容', noteEn:'OpenAI compatible', key:true },
    { id:'mistral', name:'Mistral AI', nameEn:'Mistral AI', group:'国际服务', protocol:'openai', base:'https://api.mistral.ai/v1', model:'mistral-small-latest', note:'OpenAI 兼容', noteEn:'OpenAI compatible', key:true },
    { id:'deepseek', name:'DeepSeek', nameEn:'DeepSeek', group:'国内服务', protocol:'openai', base:'https://api.deepseek.com/v1', model:'deepseek-chat', note:'OpenAI 兼容', noteEn:'OpenAI compatible', key:true },
    { id:'moonshot', name:'月之暗面 Kimi', nameEn:'Moonshot Kimi', group:'国内服务', protocol:'openai', base:'https://api.moonshot.cn/v1', model:'moonshot-v1-8k', note:'OpenAI 兼容', noteEn:'OpenAI compatible', key:true },
    { id:'zhipu', name:'智谱 GLM', nameEn:'Zhipu GLM', group:'国内服务', protocol:'openai', base:'https://open.bigmodel.cn/api/paas/v4', model:'glm-4-flash', note:'地址已含 /v4', noteEn:'Base already has /v4', key:true },
    { id:'qwen', name:'阿里通义千问', nameEn:'Alibaba Qwen', group:'国内服务', protocol:'openai', base:'https://dashscope.aliyuncs.com/compatible-mode/v1', model:'qwen-plus', note:'OpenAI 兼容模式', noteEn:'OpenAI-compatible mode', key:true },
    { id:'ark', name:'火山方舟 · 豆包', nameEn:'Volcengine Ark (Doubao)', group:'国内服务', protocol:'openai', base:'https://ark.cn-beijing.volces.com/api/v3', model:'doubao-seed-1-6-flash', note:'模型名可能填接入点 ID', noteEn:'Model may be endpoint ID', key:true },
    { id:'siliconflow', name:'硅基流动', nameEn:'SiliconFlow', group:'国内服务', protocol:'openai', base:'https://api.siliconflow.cn/v1', model:'Qwen/Qwen3-8B', note:'OpenAI 兼容', noteEn:'OpenAI compatible', key:true },
    { id:'ollama', name:'Ollama（本地）', nameEn:'Ollama (Local)', group:'本地服务', protocol:'ollama', base:'http://127.0.0.1:11434', model:'qwen3:8b', note:'免 Key', noteEn:'No key needed', key:false },
    { id:'lmstudio', name:'LM Studio（本地）', nameEn:'LM Studio (Local)', group:'本地服务', protocol:'openai', base:'http://127.0.0.1:1234/v1', model:'local-model', note:'免 Key', noteEn:'No key needed', key:false },
    { id:'custom_openai', name:'自定义 · OpenAI 兼容', nameEn:'Custom · OpenAI', group:'自定义', protocol:'openai', base:'', model:'', note:'任意 /chat/completions 网关', noteEn:'Any /chat/completions gateway', key:true },
    { id:'custom_anthropic', name:'自定义 · Anthropic 兼容', nameEn:'Custom · Anthropic', group:'自定义', protocol:'anthropic', base:'', model:'', note:'任意 /v1/messages 网关', noteEn:'Any /v1/messages gateway', key:true },
    { id:'custom_gemini', name:'自定义 · Gemini 兼容', nameEn:'Custom · Gemini', group:'自定义', protocol:'gemini', base:'', model:'', note:'任意 generateContent 网关', noteEn:'Any generateContent gateway', key:true }
  ];
  var GROUPS = ['国际服务','国内服务','本地服务','自定义'];
  function pname(p) { return isEn() ? (p.nameEn || p.name) : p.name; }
  function pnote(p) { return isEn() ? (p.noteEn || p.note) : p.note; }
  function pgroup(g) { var m = {'国际服务':'International','国内服务':'China','本地服务':'Local','自定义':'Custom'}; return isEn() ? (m[g] || g) : g; }
  function providerById(id) { for (var i=0;i<PROVIDERS.length;i++) if (PROVIDERS[i].id === id) return PROVIDERS[i]; return PROVIDERS[7]; }
  function currentCfg() { var a = S().ai, p = providerById(a.provider); return { provider:a.provider||p.id, protocol:a.protocol||p.protocol, base:a.base!==undefined?a.base:p.base, model:a.model!==undefined?a.model:p.model, key:(a.keys&&a.keys[a.provider])||'', headers:a.headers||'' }; }
  function needsKey(cfg) { return !!providerById(cfg.provider).key; }
  function extraHeaders(raw) { try { return raw && raw.trim() ? JSON.parse(raw.trim()) : {}; } catch (e) { return {}; } }

  function render() {
    var h = '';
    h += '<div class="ai-wrap"><div class="ai-main">';
    h += '<div class="page-head"><div class="page-head-main"><h1 class="page-title">' + UI.esc(t('AI 宏')) + '</h1><p class="page-sub">' + UI.esc(t('描述操作或识别屏幕，自动生成触控脚本')) + '</p></div><div class="page-actions">' +
      '<button class="icon-btn" type="button" data-act="aiOpenEnv" aria-label="' + UI.esc(t('设备环境')) + '">' + UI.icon('tablet') + '</button>' +
      '<button class="icon-btn" type="button" data-act="aiOpenHistory" aria-label="' + UI.esc(t('历史对话')) + '">' + UI.icon('history') + '</button>' +
      '<button class="icon-btn" type="button" data-act="aiOpenConfig" aria-label="' + UI.esc(t('接口配置')) + '">' + UI.icon('sliders') + '</button></div></div>';
    h += '<div class="ai-messages" id="aiMessages"></div>';
    h += '<div class="ai-composer"><div style="flex:1;min-width:0">';
    h += '<button class="screen-chip" id="aiScreenChip" type="button" data-act="aiScreenMenu"></button>';
    h += '<div style="display:flex;gap:8px;align-items:flex-end"><textarea class="composer-input" id="aiComposer" rows="1" placeholder="' + UI.esc(t('描述你想要的操作')) + '" autocomplete="off"></textarea><button class="send-btn" id="aiSend" type="button" data-act="aiSend" aria-label="' + UI.esc(t('发送')) + '">' + UI.icon('send') + '</button></div>';
    h += '</div></div></div>';
    h += '<aside class="ai-side">';
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('tablet') + UI.esc(t('设备环境')) + '</h2><button class="link-btn" type="button" data-act="aiRefreshEnv">' + UI.esc(t('重新检测')) + '</button></div><div class="panel-body tight" id="aiEnvRows"></div><div class="panel-foot"><button class="btn btn-sm btn-block" type="button" data-act="aiOpenMemory">' + UI.esc(t('记忆与偏好')) + '</button></div></section>';
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('sliders') + UI.esc(t('接口配置')) + '</h2><button class="link-btn" type="button" data-act="aiOpenConfig">' + UI.esc(t('修改')) + '</button></div><div class="panel-body tight" id="aiConfigSummary"></div></section>';
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('info') + UI.esc(t('屏幕识别')) + '</h2></div><div class="panel-body"><p class="note">' + UI.esc(t(isNative() ? '原生模式可通过无障碍服务截取当前屏幕并读取界面文字，一起发送给支持视觉的模型，按画面里的按钮生成脚本。' : '浏览器版需要从相册选择一张屏幕截图；请求会直接发往你填写的兼容视觉模型接口。')) + '</p></div></section>';
    h += '</aside></div>';
    h += '<input type="file" id="aiScreenFile" accept="image/*" hidden>';
    return h;
  }
  function envRowsHTML(env) {
    var nativeOn = isNative(), rows = [
      [t('运行环境'), nativeOn ? (t('Android 原生壳') + (global.HX.native.accessibilityEnabled() ? ' · ' + t('无障碍已开启') : ' · ' + t('无障碍未开启'))) : t('浏览器 (PWA)')],
      [t('设备类型'), UI.deviceLabel(env.device)], [t('系统'), env.os], [t('浏览器'), env.browser],
      [t('屏幕'), env.w + ' × ' + env.h], [t('像素比'), '@' + env.dpr + 'x'],
      [t('方向'), env.orientation === 'portrait' ? t('竖屏') : t('横屏')],
      [t('布局'), env.layout === 'rail' ? t('侧边栏 + 双栏') : t('底部标签栏')],
      [t('触控点数'), String(env.touch)], [t('网络'), env.online ? t('在线') : t('离线')]
    ];
    if (R().screen.app) rows.push([t('前台应用'), R().screen.app]);
    if (env.cores) rows.push([t('CPU 核心'), String(env.cores)]);
    if (env.memory) rows.push([t('内存'), env.memory + ' GB']);
    if (env.conn) rows.push([t('连接类型'), env.conn]);
    return rows.map(function (r) { return '<div class="row"><span class="row-title">' + UI.esc(r[0]) + '</span><span class="row-val">' + UI.esc(r[1]) + '</span></div>'; }).join('');
  }
  function currentSession() { var a = S().ai; if (!a.currentSessionId) return null; for (var i=0;i<a.sessions.length;i++) if (a.sessions[i].id === a.currentSessionId) return a.sessions[i]; return null; }
  function ensureSession() { var a = S().ai, s = currentSession(); if (s) return s; s = { id: UI.uid(), title: t('新对话'), created: new Date().toISOString(), updated: new Date().toISOString(), messages: [] }; a.sessions.unshift(s); a.currentSessionId = s.id; return s; }
  function trimSession(s) { if (s.messages.length > 60) s.messages = s.messages.slice(-60); if (S().ai.sessions.length > 24) S().ai.sessions = S().ai.sessions.slice(0, 24); }
  function suggestions() { return isEn() ? ['Tap the center of the screen','Tap every 0.5s, 5 times','Recognize screen and locate buttons'] : ['点一下屏幕中央','每隔 0.5 秒点屏幕中央，重复 5 次','识别当前屏幕并告诉我按钮在哪里']; }
  function macroCard(m, idx) {
    return '<div class="msg-macro"><div class="msg-macro-title">' + UI.icon('record') + '<span>' + UI.esc(m.macro.name) + '</span></div>' +
      '<div class="msg-macro-meta">' + UI.esc(t('{0} 条事件 · 时长 {1}', (m.macro.events||[]).length, E.formatDuration(m.macro.duration||0))) + '</div>' +
      '<div class="msg-macro-actions"><button class="btn btn-sm" type="button" data-act="aiPlayMacro" data-idx="' + idx + '">' + UI.esc(t('回放')) + '</button>' +
      '<button class="btn btn-sm ' + (m.macro.savedId ? 'btn-ghost' : 'btn-primary') + '" type="button" data-act="aiSaveMacro" data-idx="' + idx + '"' + (m.macro.savedId ? ' disabled' : '') + '>' + UI.esc(m.macro.savedId ? t('已保存') : t('保存到脚本库')) + '</button></div></div>';
  }
  function renderMessages() {
    var box = UI.$('#aiMessages'); if (!box) return;
    var sess = currentSession(), html = '';
    if (!sess || !sess.messages.length) {
      if (!R().ai.generating) {
        html += '<div class="empty" style="padding-top:32px"><div class="empty-title" style="font-size:20px">' + UI.esc(t('描述你想要的操作')) + '</div><div class="empty-hint">' + UI.esc(t('AI 会生成可回放的点击、长按、滑动与等待脚本，也能结合屏幕识别定位按钮。')) + '</div><div class="chips" style="justify-content:flex-start">' +
          suggestions().map(function (s) { return '<button class="chip" type="button" data-act="aiUsePrompt" data-text="' + UI.esc(s) + '">' + UI.esc(s) + '</button>'; }).join('') + '</div></div>';
      }
    } else sess.messages.forEach(function (m, idx) {
      if (m.role === 'user') html += '<div class="msg user"><div class="msg-bubble">' + (m.screen ? '[' + UI.esc(t('屏幕截图')) + '] ' : '') + UI.esc(m.content) + '</div></div>';
      else html += '<div class="msg assistant' + (m.error ? ' error' : '') + '"><div class="msg-bubble">' + (m.error ? UI.esc(m.content) : '<div class="msg-role">' + UI.esc(t('AI 输出')) + '</div>' + UI.esc(m.content || '')) + (m.macro ? macroCard(m, idx) : '') + (m.error ? '<div style="margin-top:12px"><button class="btn btn-sm" type="button" data-act="aiRetry">' + UI.esc(t('重试')) + '</button></div>' : '') + '</div></div>';
    });
    if (R().ai.generating) html += '<div class="msg assistant"><div class="msg-bubble"><div class="msg-role">' + UI.esc(t('AI 输出')) + '</div><span class="typing"><i></i><i></i><i></i></span> <span id="aiTypingText">' + UI.esc(R().ai.retryText || t('正在生成…')) + '</span></div></div>';
    box.innerHTML = html; scrollBottom();
  }
  function scrollBottom() { var b = UI.$('#aiMessages'); if (!b) return; var go = function () { try { b.scrollTop = b.scrollHeight; } catch (e) {} }; go(); if (global.requestAnimationFrame) global.requestAnimationFrame(go); }
  function autoGrow(ta) { try { ta.style.height = 'auto'; ta.style.height = Math.min(112, Math.max(40, ta.scrollHeight)) + 'px'; } catch (e) {} }
  function setComposer(text) { var ta = UI.$('#aiComposer'); if (!ta) return; ta.value = text; autoGrow(ta); try { ta.focus(); } catch (e) {} }
  var _envSig = '', _cfgSig = '';
  function sync() {
    var env = UI.detectEnv();
    var chip = UI.$('#aiScreenChip');
    if (chip) {
      var on = !!S().ai.withScreen, img = R().screen.image;
      chip.className = 'screen-chip' + (on ? ' on' : '');
      chip.innerHTML = UI.icon('eye') + (img ? '<img class="screen-thumb" src="' + img + '" alt="">' : '') + '<span>' + UI.esc(on ? (img ? (R().screen.app ? t('屏幕已识别 · {0}', R().screen.app) : t('屏幕截图已附加')) : t('屏幕识别：点击抓取')) : t('屏幕识别：关闭')) + '</span>';
    }
    var es = [env.device,env.os,env.browser,env.w,env.h,env.dpr,env.orientation,env.layout,env.touch,env.online,env.cores,env.memory,env.conn,R().screen.app].join('|');
    var rows = UI.$('#aiEnvRows'); if (rows && es !== _envSig) { rows.innerHTML = envRowsHTML(env); _envSig = es; }
    var sum = UI.$('#aiConfigSummary');
    if (sum) {
      var cfg = currentCfg(), p = providerById(cfg.provider), keyTxt = cfg.key ? UI.maskKey(cfg.key) : (needsKey(cfg) ? t('未填写') : t('无需 Key'));
      var cs = [cfg.provider,cfg.model,cfg.base,cfg.key,S().settings.lang].join('|');
      if (cs !== _cfgSig) { _cfgSig = cs;
        sum.innerHTML = [
          [t('服务商'), pname(p)], [t('模型'), cfg.model || '—'], [t('接口地址'), cfg.base || '—'], [t('API Key'), keyTxt],
          [t('脚本模板'), S().ai.skill === 'free' ? t('自由模式') : (S().ai.skill === 'tap' ? t('连点模式') : t('宏脚本模式'))]
        ].map(function (r) { return '<div class="row"><span class="row-title">' + UI.esc(r[0]) + '</span><span class="row-val">' + UI.esc(r[1]) + '</span></div>'; }).join('');
      }
    }
    var send = UI.$('#aiSend'); if (send) { var g = R().ai.generating; send.className = 'send-btn' + (g ? ' stop' : ''); send.innerHTML = UI.icon(g ? 'stop' : 'send'); send.setAttribute('aria-label', g ? t('取消生成') : t('发送')); }
    var tt = UI.$('#aiTypingText'); if (tt) tt.textContent = R().ai.retryText || t('正在生成…');
  }
  function mount() {
    renderMessages(); sync();
    var ta = UI.$('#aiComposer');
    if (ta) { ta.addEventListener('input', function () { autoGrow(ta); }); ta.addEventListener('keydown', function (e) { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); var b = UI.$('#aiSend'); if (b) b.click(); } }); }
    var file = UI.$('#aiScreenFile');
    if (file) file.addEventListener('change', function () { if (file.files && file.files[0]) loadScreenFile(file.files[0]); file.value = ''; });
  }
  function captureScreenAsync(cb) {
    if (!isNative()) { if (cb) cb(R().screen.image ? { image: R().screen.image, text: R().screen.text || '', app: R().screen.app || '' } : null); return; }
    if (!global.HX.native.accessibilityEnabled()) {
      UI.toast(t('需要先开启无障碍服务'), 'err');
      global.HX.native.openAccessibilitySettings();
      if (cb) cb(null);
      return;
    }
    var done = false;
    var timer = setTimeout(function () {
      if (done) return; done = true;
      if (HX._onScreenCaptured === handler) HX._onScreenCaptured = null;
      // 超时兜底：同步读一次文字树
      var info = global.HX.native.screenInfo ? global.HX.native.screenInfo() : null;
      if (info && (info.text || info.app)) {
        R().screen.text = info.text || ''; R().screen.app = info.app || R().screen.app; R().screen.at = Date.now();
        S().ai.withScreen = true; HX.save(); sync();
        if (cb) cb({ image: R().screen.image || null, text: R().screen.text, app: R().screen.app });
      } else if (cb) cb(null);
    }, 5000);
    function handler(d) {
      if (done) return; done = true; clearTimeout(timer);
      if (cb) cb(d || {});
    }
    HX._onScreenCaptured = handler;
    global.HX.native.captureScreen();
  }
  function screenRecognizeFromData(d) {
    var has = d && (d.image || d.text || R().screen.image || R().screen.text);
    if (!has) { UI.toast(t('屏幕识别失败，请重试或选择截图'), 'err'); return; }
    send(t('识别当前屏幕内容：列出画面里的文字、按钮和可点击元素，并给出每个元素中心的 0~1 相对坐标。'), { skill: 'free', withScreen: true });
  }
  function screenRecognize() {
    if (isNative()) {
      UI.toast(t('正在抓取屏幕…'));
      captureScreenAsync(function (res) {
        if (res && (res.image || res.text || res.app)) screenRecognizeFromData(res);
        else UI.toast(t('屏幕识别失败，请重试或选择截图'), 'err');
      });
      return;
    }
    if (!R().screen.image && !R().screen.text) {
      UI.toast(t('请先点「选择截图」附加一张屏幕截图'), 'err');
      var f2 = UI.$('#aiScreenFile'); if (f2) f2.click();
      return;
    }
    screenRecognizeFromData({ image: R().screen.image, text: R().screen.text, app: R().screen.app });
  }
  function quickGenerate(text, withScreen, cb, opts) {
    opts = opts || {};
    function go(useScreen) {
      if (isNative() && global.HX.native.setAiStatus) global.HX.native.setAiStatus(true, t('AI 正在生成脚本…'));
      var started = send(text, { skill: opts.skill || 'macro', withScreen: useScreen, onDone: function (msg) {
        if (isNative() && global.HX.native.setAiStatus) global.HX.native.setAiStatus(false, msg && msg.macro ? msg.macro.name : '');
        if (cb) cb(msg);
      } });
      if (!started) {
        if (isNative() && global.HX.native.setAiStatus) global.HX.native.setAiStatus(false, '');
        if (cb) cb(null);
      }
    }
    if (withScreen && isNative() && !opts.skipCapture) {
      if (global.HX.native.setAiStatus) global.HX.native.setAiStatus(true, t('AI 正在识别屏幕…'));
      captureScreenAsync(function (res) { go(!!(res && (res.image || res.text))); });
    } else {
      go(!!withScreen);
    }
  }
  function openSkillManager() {
    var def = (global.HX_SKILLS && global.HX_SKILLS.macro) || '';
    var body = '<p class="note" style="margin-bottom:12px">' + UI.esc(t('移动端宏生成技能，与桌面端 app/skills/macro.md 同级精度：〇.7 坐标闸门、逐词复刻、滑动独立输出、验收契约、屏幕识别定位、三种事件硬约束、自检清单。留空则使用内置技能。')) + '</p>' +
      '<div class="field"><div class="field-label"><span>' + UI.esc(t('技能正文')) + '</span><span class="val">' + UI.esc((S().ai.customSkill || def).length + ' ' + t('字')) + '</span></div>' +
      '<textarea id="skillBody" class="input" rows="10" spellcheck="false" style="font-size:12px;line-height:1.4">' + UI.esc(S().ai.customSkill || def) + '</textarea></div>' +
      '<div class="sheet-actions"><button class="btn" type="button" id="skillReset">' + UI.esc(t('恢复内置技能')) + '</button><button class="btn btn-primary" type="button" id="skillSave">' + UI.esc(t('保存技能')) + '</button></div>';
    var h = UI.sheet({ title: t('移动端宏生成技能'), body: body });
    var ta = UI.$('#skillBody', h.el);
    UI.$('#skillReset', h.el).addEventListener('click', function () { S().ai.customSkill = ''; HX.save(); h.close(); UI.toast(t('已恢复内置技能'), 'ok'); sync(); });
    UI.$('#skillSave', h.el).addEventListener('click', function () { S().ai.customSkill = ta.value; HX.save(); h.close(); UI.toast(t('技能已保存'), 'ok'); sync(); });
  }
  function captureScreen() {
    if (isNative()) {
      UI.toast(t('正在抓取屏幕…'));
      captureScreenAsync(function (res) {
        if (res && (res.image || res.text || res.app)) {
          UI.toast(res.image ? t('已识别当前屏幕') : t('已读取屏幕文字（当前系统不支持截图）'), 'ok');
        } else UI.toast(t('屏幕识别失败，请重试或选择截图'), 'err');
      });
      return;
    }
    var f = UI.$('#aiScreenFile'); if (f) f.click();
  }
  function loadScreenFile(file) {
    var reader = new FileReader();
    reader.onload = function () {
      var img = new Image();
      img.onload = function () {
        var max = 1280, sc = Math.min(1, max / Math.max(img.width, img.height));
        var c = doc.createElement('canvas'); c.width = Math.round(img.width * sc); c.height = Math.round(img.height * sc);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        R().screen.image = c.toDataURL('image/jpeg', 0.72); R().screen.at = Date.now();
        S().ai.withScreen = true; HX.save(); sync(); UI.toast(t('已附加屏幕截图'), 'ok');
      };
      img.onerror = function () { UI.toast(t('读取图片失败'), 'err'); };
      img.src = String(reader.result || '');
    };
    reader.readAsDataURL(file);
  }
  function screenMenu() {
    var on = !!S().ai.withScreen;
    var body = '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('随请求发送屏幕')) + '</div><div class="row-hint">' + UI.esc(t('把当前屏幕截图与界面文字发给支持视觉的模型')) + '</div></div>' +
      '<button class="switch" id="aiScrOn" type="button" role="switch" aria-checked="' + (on ? 'true' : 'false') + '"></button></div>';
    body += '<div class="field"><div class="btn-row"><button class="btn btn-sm btn-primary" type="button" id="aiScrCapture">' + UI.esc(t(isNative() ? '识别当前屏幕' : '选择截图')) + '</button>' +
      '<button class="btn btn-sm" type="button" id="aiScrAsk">' + UI.esc(t('识别屏幕内容')) + '</button></div></div>';
    body += '<div class="field"><div class="btn-row"><button class="btn btn-sm" type="button" id="aiScrClear">' + UI.esc(t('清除截图')) + '</button><button class="btn btn-sm" type="button" id="aiScrSkill">' + UI.esc(t('查看移动端技能')) + '</button></div></div>';
    body += '<p class="note" style="margin-top:12px">' + UI.esc(R().screen.text ? t('已读取界面文字：{0}', R().screen.text.slice(0, 120)) : t('尚未抓取屏幕')) + '</p>';
    var h = UI.sheet({ title: t('屏幕识别'), body: body });
    var sw = UI.$('#aiScrOn', h.el); sw.addEventListener('click', function () { var v = sw.getAttribute('aria-checked') !== 'true'; sw.setAttribute('aria-checked', v ? 'true' : 'false'); S().ai.withScreen = v; HX.save(); sync(); });
    UI.$('#aiScrCapture', h.el).addEventListener('click', function () { h.close(); captureScreen(); });
    UI.$('#aiScrAsk', h.el).addEventListener('click', function () { h.close(); screenRecognize(); });
    UI.$('#aiScrSkill', h.el).addEventListener('click', function () { h.close(); openSkillManager(); });
    UI.$('#aiScrClear', h.el).addEventListener('click', function () { R().screen.image = null; R().screen.text = ''; S().ai.withScreen = false; HX.save(); h.close(); sync(); UI.toast(t('已清除屏幕信息')); });
  }
  function normalizeBase(base) { return String(base || '').trim().replace(/\/+$/, ''); }
  function buildRequest(cfg, messages, maxTokens, image, extra) {
    var base = normalizeBase(cfg.base), headers = Object.assign({ 'Content-Type': 'application/json' }, extraHeaders(cfg.headers)), url, body, parse;
    var userPart = function (txt) {
      if (!image) return txt;
      var b64 = String(image).split(',')[1] || '';
      if (cfg.protocol === 'anthropic') return [{ type:'text', text:txt }, { type:'image', source:{ type:'base64', media_type:'image/jpeg', data:b64 } }];
      if (cfg.protocol === 'openai') return [{ type:'text', text:txt }, { type:'image_url', image_url:{ url:image } }];
      return txt;
    };
    var msgs = messages.map(function (m, i) { return { role:m.role, content:(i === extra.lastUserIdx) ? userPart(m.content) : m.content }; });
    if (cfg.protocol === 'anthropic') {
      var ab = base;
      if (/\/messages$/.test(ab)) url = ab; else if (/\/v1$/.test(ab)) url = ab + '/messages';
      else { var path='/'; try { path = new URL(ab).pathname; } catch(e) {} url = (path==='/'||path==='') ? ab+'/v1/messages' : ab+'/messages'; }
      headers['x-api-key'] = cfg.key || ''; headers['anthropic-version'] = '2023-06-01'; headers['anthropic-dangerous-direct-browser-access'] = 'true';
      var sysA = messages.filter(function (m) { return m.role === 'system'; }).map(function (m) { return m.content; }).join('\n\n');
      body = { model:cfg.model, max_tokens:maxTokens||2048, system:sysA, messages:msgs.filter(function (m) { return m.role !== 'system'; }) };
      parse = function (d) { return (d.content || []).map(function (p) { return p.text || ''; }).join(''); };
    } else if (cfg.protocol === 'gemini') {
      var gb = base;
      if (/\/v1beta$/.test(gb)) gb += '/models'; else if (!/\/v1beta\/models$/.test(gb)) { var gp='/'; try { gp = new URL(gb).pathname; } catch(e) {} gb = (gp==='/'||gp==='') ? gb+'/v1beta/models' : gb+'/models'; }
      url = gb + '/' + encodeURIComponent(cfg.model) + ':generateContent'; headers['x-goog-api-key'] = cfg.key || '';
      var sysG = messages.filter(function (m) { return m.role === 'system'; }).map(function (m) { return m.content; }).join('\n\n');
      var contents = msgs.filter(function (m) { return m.role !== 'system'; }).map(function (m, i, arr) {
        var role = m.role === 'assistant' ? 'model' : 'user', parts;
        if (image && i === arr.length - 1 && role === 'user') parts = [{ text:m.content }, { inline_data:{ mime_type:'image/jpeg', data:String(image).split(',')[1] || '' } }];
        else parts = [{ text:m.content }];
        return { role:role, parts:parts };
      });
      body = { system_instruction:{ parts:[{ text:sysG }] }, contents:contents, generationConfig:{ temperature:0.3, maxOutputTokens:maxTokens||2048 } };
      parse = function (d) { var c = (d.candidates && d.candidates[0]) || {}, parts = (c.content && c.content.parts) || []; return parts.map(function (p) { return p.text || ''; }).join(''); };
    } else if (cfg.protocol === 'ollama') {
      url = /\/api\/chat$/.test(base) ? base : base + '/api/chat';
      var omsgs = msgs.map(function (m, i) { var o = { role:m.role, content:m.content }; if (image && i === extra.lastUserIdx && m.role === 'user') o.images = [String(image).split(',')[1] || '']; return o; });
      body = { model:cfg.model, messages:omsgs, stream:false, options:{ temperature:0.3 } };
      parse = function (d) { return (d.message && d.message.content) || ''; };
    } else {
      if (/\/chat\/completions$/.test(base)) url = base; else { var op='/'; try { op = new URL(base).pathname; } catch(e) {} url = (op==='/'||op==='') ? base+'/v1/chat/completions' : base+'/chat/completions'; }
      if (cfg.key) headers['Authorization'] = 'Bearer ' + cfg.key;
      body = { model:cfg.model, messages:msgs, temperature:0.3, stream:false };
      parse = function (d) { var c = (d.choices && d.choices[0]) || {}; return (c.message && c.message.content) || ''; };
    }
    return { url:url, headers:headers, body:body, parse:parse };
  }
  function requestOnce(req, signal) {
    return fetch(req.url, { method:'POST', headers:req.headers, body:JSON.stringify(req.body), signal:signal }).then(function (res) {
      return res.text().then(function (txt) {
        var data = null; try { data = JSON.parse(txt); } catch (e) {}
        if (!res.ok) {
          var msg = ''; if (data) msg = (data.error && (data.error.message || data.error)) || data.message || data.msg || '';
          if (typeof msg !== 'string') msg = JSON.stringify(msg);
          if (!msg) msg = String(txt || '').slice(0, 200) || ('HTTP ' + res.status);
          var err = new Error(String(msg).slice(0, 300)); err.status = res.status; throw err;
        }
        if (!data) throw new Error(t('接口返回的不是 JSON'));
        var out = req.parse(data); if (!out) throw new Error(t('接口没有返回内容')); return out;
      });
    }).catch(function (err) { if (err && (err.name === 'TypeError' || /Failed to fetch|NetworkError|Load failed/i.test(String(err.message || '')))) err.isNetwork = true; throw err; });
  }
  function callModel(cfg, messages, maxTokens, image, lastUserIdx, onRetry) {
    var req = buildRequest(cfg, messages, maxTokens, image, { lastUserIdx: lastUserIdx });
    return new Promise(function (resolve, reject) {
      var controller = new AbortController(); R().ai.controller = controller;
      var timedOut = false, timer = setTimeout(function () { timedOut = true; try { controller.abort(); } catch (e) {} }, 120000), attempt = 0;
      function finish(err, out) { clearTimeout(timer); if (R().ai.controller === controller) R().ai.controller = null; if (err) reject(err); else resolve(out); }
      function run() {
        attempt += 1;
        requestOnce(req, controller.signal).then(function (out) { finish(null, out); }).catch(function (err) {
          if (timedOut) { var e1 = new Error(t('请求超时，请检查网络或稍后重试')); e1.timeout = true; finish(e1); return; }
          if (controller.signal.aborted) { var e2 = new Error('aborted'); e2.aborted = true; finish(e2); return; }
          var retryable = !err.status || err.status === 408 || err.status === 409 || err.status === 429 || err.status >= 500;
          if (retryable && attempt < 2) { if (onRetry) onRetry(attempt, 2); setTimeout(function () { if (controller.signal.aborted) { var e3 = new Error('aborted'); e3.aborted = true; finish(e3); return; } run(); }, 800); }
          else finish(err);
        });
      }
      run();
    });
  }
  function fetchModels(cfg) {
    var base = normalizeBase(cfg.base), headers = Object.assign({}, extraHeaders(cfg.headers)), url;
    if (cfg.protocol === 'anthropic') { var ab = /\/v1$/.test(base) ? base : base + '/v1'; url = ab + '/models'; headers['x-api-key']=cfg.key||''; headers['anthropic-version']='2023-06-01'; headers['anthropic-dangerous-direct-browser-access']='true'; }
    else if (cfg.protocol === 'gemini') { var gb = /\/v1beta$/.test(base) ? base : base + '/v1beta'; url = gb + '/models'; headers['x-goog-api-key']=cfg.key||''; }
    else if (cfg.protocol === 'ollama') url = base + '/api/tags';
    else { if (/\/chat\/completions$/.test(base)) base = base.replace(/\/chat\/completions$/, ''); else { var p='/'; try { p = new URL(base).pathname; } catch(e) {} if (p==='/'||p==='') base += '/v1'; } url = base + '/models'; if (cfg.key) headers['Authorization'] = 'Bearer ' + cfg.key; }
    return fetch(url, { method:'GET', headers:headers }).then(function (res) { return res.text().then(function (txt) {
      var data = null; try { data = JSON.parse(txt); } catch (e) {}
      if (!res.ok) { var m = data && (data.error && (data.error.message || data.error) || data.message); throw new Error(String(m || txt || ('HTTP ' + res.status)).slice(0, 200)); }
      var out = [];
      if (cfg.protocol === 'ollama') out = (data.models || []).map(function (x) { return x.name; });
      else if (cfg.protocol === 'gemini') out = (data.models || []).map(function (x) { return String(x.name || '').replace(/^models\//, ''); });
      else out = (data.data || data.models || []).map(function (x) { return x.id || x.name; });
      return out.filter(Boolean);
    }); });
  }
  function buildSystemPrompt(skillOverride, useScreenOverride) {
    var env = UI.detectEnv(), mem = String(S().ai.memory || '').trim();
    var skill = skillOverride || S().ai.skill || 'macro';
    var useScreen = useScreenOverride !== undefined ? !!useScreenOverride : !!S().ai.withScreen;
    var sizeText = env.w + '×' + env.h;
    if (isNative()) {
      var ss = global.HX.native.screenSize();
      if (ss && ss.w && ss.h) sizeText = ss.w + '×' + ss.h + '（物理像素，视口 ' + env.w + '×' + env.h + '）';
    }
    var envLines = [
      '## 运行环境（由本机自动注入，真实值）',
      '- 设备：' + UI.envSummary(env) + '（屏幕 ' + sizeText + '，像素比 @' + env.dpr + 'x，' + (env.orientation === 'portrait' ? '竖屏' : '横屏') + '，布局：' + (env.layout === 'rail' ? '侧边栏 + 双栏' : '底部标签栏') + '）',
      '- 执行方式：' + (isNative() ? 'Android 原生壳，通过无障碍服务 dispatchGesture 在整块屏幕 / 任意 App 上执行 tap / swipe / wait 手势；屏幕坐标为 0~1 相对物理屏幕' : '浏览器网页版，回放只在本应用页面内生效；屏幕坐标为 0~1 相对页面视口'),
      '- 录制范围：录制点击=' + (S().macro.recordTaps ? '开启' : '关闭') + '，录制长按=' + (S().macro.recordLong ? '开启' : '关闭') + '，录制滑动=' + (S().macro.recordSwipes ? '开启' : '关闭') + '，长按阈值=' + (S().macro.holdLongMs || 400) + 'ms',
      '- 前台应用：' + (R().screen.app || '未获取（原生模式可识别）')
    ];
    if (useScreen && R().screen.text) envLines.push('- 界面元素文字树（含归一化边界 [x1,y1-x2,y2] 与中心 center）：\n' + String(R().screen.text).slice(0, 2800));
    if (useScreen && R().screen.image) envLines.push('- 随本条消息附带当前屏幕截图，请按画面中真实元素中心给出 0~1 坐标，不要臆造不存在的元素。');
    if (mem) envLines.push('- 用户记忆与偏好：' + mem);
    var envBlock = envLines.join('\n');
    if (skill === 'free') return envBlock + '\n\n（当前为自由模式，不注入宏格式约束；只回答用户问题。涉及屏幕识别时，列出画面里真实可见的文字、按钮与可点击元素，以及每个元素中心的 0~1 相对坐标。）';
    var skillBody = (S().ai.customSkill && S().ai.customSkill.trim()) ? S().ai.customSkill.trim() : ((global.HX_SKILLS && global.HX_SKILLS.macro) || '');
    if (skill === 'tap') envBlock += '\n- 当前模式：连点模式。优先生成简洁的定点重复点击与 wait 序列，间隔不低于 60ms。';
    return skillBody + '\n\n---\n\n' + envBlock;
  }
  function historyMessages(sess) {
    var out = [];
    sess.messages.forEach(function (m) {
      if (m.error) return;
      var c = String(m.content || '');
      if (m.role === 'assistant' && m.macro) c += '\n（已生成脚本：' + m.macro.name + '，' + (m.macro.events || []).length + ' 条事件）';
      if (!c.trim()) return;
      out.push({ role: m.role === 'assistant' ? 'assistant' : 'user', content: c });
    });
    return out.slice(-12);
  }
  function friendlyError(err) {
    if (!err) return t('生成失败，请重试');
    if (err.aborted) return t('已取消生成');
    var st = err.status, base = '';
    if (st === 401 || st === 403) base = t('API Key 无效或没有权限');
    else if (st === 404) base = t('接口地址或模型名不正确');
    else if (st === 429) base = t('请求过于频繁，请稍后再试');
    else if (st >= 500) base = t('服务端出错，请稍后再试');
    else if (err.isNetwork) base = t('网络请求失败，请检查网络或接口地址');
    else if (err.timeout) base = err.message;
    else base = t('生成失败：{0}', err.message || '');
    var detail = String(err.message || '').slice(0, 160);
    if (detail && base.indexOf(detail) < 0 && !err.isNetwork && !err.timeout) base += ' (' + detail + ')';
    return base;
  }
  function send(text, opts) {
    opts = opts || {};
    text = String(text || '').trim(); if (!text || R().ai.generating) return false;
    var cfg = currentCfg();
    if (needsKey(cfg) && !cfg.key) { UI.toast(t('先填写 API Key'), 'err'); openConfig(); return false; }
    if (!cfg.model || !cfg.base) { UI.toast(t('先填写接口地址与模型名'), 'err'); openConfig(); return false; }
    var skill = opts.skill || S().ai.skill || 'macro';
    var wantScreen = opts.withScreen !== undefined ? !!opts.withScreen : !!S().ai.withScreen;
    var useScreen = wantScreen && !!R().screen.image;
    var useText = wantScreen && !!R().screen.text;
    var sess = ensureSession();
    sess.messages.push({ role:'user', content:text, screen:useScreen || useText, skill:skill, at:new Date().toISOString() });
    if (!sess.title || sess.title === t('新对话')) sess.title = text.slice(0, 24);
    sess.updated = new Date().toISOString(); trimSession(sess); HX.save();
    if (HX.tab === 'ai') { renderMessages(); setComposer(''); }
    run(sess, useScreen ? R().screen.image : null, { skill: skill, withScreen: wantScreen, onDone: opts.onDone });
    return true;
  }
  function run(sess, image, opts) {
    opts = opts || {};
    var skill = opts.skill || S().ai.skill || 'macro';
    var withScreen = opts.withScreen !== undefined ? !!opts.withScreen : !!S().ai.withScreen;
    R().ai.generating = true; R().ai.retryText = '';
    if (HX.tab === 'ai') { renderMessages(); sync(); }
    var cfg = currentCfg(), msgs = [{ role:'system', content:buildSystemPrompt(skill, withScreen) }].concat(historyMessages(sess)), lastUserIdx = -1;
    for (var i = msgs.length - 1; i >= 0; i--) if (msgs[i].role === 'user') { lastUserIdx = i; break; }
    callModel(cfg, msgs, 2048, image, lastUserIdx, function (attempt, max) {
      R().ai.retryText = t('已重试模型请求 ({0}/{1}) · 0s', attempt, max);
      if (HX.tab === 'ai') { var el = UI.$('#aiTypingText'); if (el) el.textContent = R().ai.retryText; }
    }).then(function (content) {
      R().ai.generating = false; R().ai.retryText = '';
      var parsed = skill === 'free' ? null : E.parseAIResult(content);
      var msg = { role:'assistant', content:parsed ? (parsed.display || t('已生成脚本，可直接回放或保存到脚本库。')) : content, at:new Date().toISOString() };
      if (parsed) msg.macro = { name:parsed.name, events:parsed.events, duration:parsed.duration, savedId:null };
      sess.messages.push(msg); sess.updated = new Date().toISOString(); trimSession(sess); HX.save();
      if (HX.tab === 'ai') { renderMessages(); sync(); }
      if (opts.onDone) opts.onDone(msg);
    }).catch(function (err) {
      R().ai.generating = false; R().ai.retryText = '';
      if (err && err.aborted) { if (HX.tab === 'ai') { renderMessages(); sync(); } UI.toast(t('已取消生成')); if (opts.onDone) opts.onDone(null); return; }
      var emsg = { role:'assistant', error:true, content:friendlyError(err), at:new Date().toISOString() };
      sess.messages.push(emsg); sess.updated = new Date().toISOString(); trimSession(sess); HX.save();
      if (HX.tab === 'ai') { renderMessages(); sync(); }
      if (opts.onDone) opts.onDone(emsg);
    });
  }
  function cancel() { if (R().ai.controller) { try { R().ai.controller.abort(); } catch (e) {} } }
  function retry() {
    if (R().ai.generating) return;
    var sess = currentSession(); if (!sess) return;
    while (sess.messages.length && sess.messages[sess.messages.length - 1].error) sess.messages.pop();
    if (!sess.messages.some(function (m) { return m.role === 'user'; })) return;
    HX.save(); if (HX.tab === 'ai') renderMessages();
    var lastUser = null; for (var i = sess.messages.length - 1; i >= 0; i--) if (sess.messages[i].role === 'user') { lastUser = sess.messages[i]; break; }
    var useScr = !!(lastUser && lastUser.screen && (S().ai.withScreen || R().screen.image || R().screen.text));
    run(sess, (useScr && R().screen.image) ? R().screen.image : null, { skill: (lastUser && lastUser.skill) || S().ai.skill || 'macro', withScreen: useScr });
  }
  function saveMacro(idx, silent) {
    var sess = currentSession(); if (!sess || !sess.messages[idx]) return null;
    var m = sess.messages[idx]; if (!m.macro) return null;
    if (m.macro.savedId) { var ex = HX.findScript(m.macro.savedId); if (ex) return ex; m.macro.savedId = null; }
    var script = HX.createScript({ name:m.macro.name, events:m.macro.events, meta:{ source:'ai' } });
    m.macro.savedId = script.id; sess.updated = new Date().toISOString(); HX.save();
    if (!silent) { UI.toast(t('已保存到脚本库'), 'ok'); if (HX.tab === 'ai') { renderMessages(); sync(); } }
    return script;
  }
  function playMacro(idx) { var s = saveMacro(idx, true); if (s) { HX.setEditorFromScript(s, true); HX.go('macro'); HX.startPlayback(s, 'macro'); } }

  function openConfig() {
    var cur = currentCfg(), draft = { provider:cur.provider, protocol:cur.protocol, base:cur.base, model:cur.model, key:cur.key, headers:cur.headers, skill:S().ai.skill || 'macro' };
    var opts = '';
    GROUPS.forEach(function (g) { var items = PROVIDERS.filter(function (p) { return p.group === g; }); if (!items.length) return;
      opts += '<optgroup label="' + UI.esc(pgroup(g)) + '">' + items.map(function (p) { return '<option value="' + p.id + '"' + (p.id === draft.provider ? ' selected' : '') + '>' + UI.esc(pname(p)) + '</option>'; }).join('') + '</optgroup>'; });
    var body = '<div class="field"><div class="field-label"><span>' + UI.esc(t('服务商')) + '</span></div><div class="select-wrap"><select id="aiCfgProvider" class="input">' + opts + '</select>' + UI.icon('chevron-down') + '</div><p class="field-hint" id="aiCfgNote"></p></div>';
    body += '<div class="field"><div class="field-label"><span>' + UI.esc(t('接口地址')) + '</span></div><input id="aiCfgBase" class="input" type="url" inputmode="url" autocapitalize="off" spellcheck="false" value="' + UI.esc(draft.base) + '"></div>';
    body += '<div class="field"><div class="field-label"><span>' + UI.esc(t('模型')) + '</span><button class="link-btn" type="button" id="aiFetchModels">' + UI.esc(t('获取模型')) + '</button></div><input id="aiCfgModel" class="input" list="aiModelList" autocapitalize="off" spellcheck="false" value="' + UI.esc(draft.model) + '"><datalist id="aiModelList"></datalist></div>';
    body += '<div class="field"><div class="field-label"><span>' + UI.esc(t('API Key')) + '</span></div><div class="input-wrap"><input id="aiCfgKey" class="input has-tail" type="password" autocomplete="off" autocapitalize="off" value="' + UI.esc(draft.key) + '"><button class="icon-btn tail-btn" type="button" id="aiKeyEye">' + UI.icon('eye') + '</button></div><p class="field-hint">' + UI.esc(t('只保存在本机，不会上传')) + '</p></div>';
    body += '<div class="field"><div class="field-label"><span>' + UI.esc(t('自定义请求头（JSON）')) + '</span></div><input id="aiCfgHeaders" class="input" type="text" spellcheck="false" placeholder="{}" value="' + UI.esc(draft.headers || '') + '"></div>';
    body += '<div class="field"><div class="field-label"><span>' + UI.esc(t('脚本模板')) + '</span></div><div class="seg" id="aiSkillSeg"><button type="button" data-skill="macro">' + UI.esc(t('宏脚本模式')) + '</button><button type="button" data-skill="tap">' + UI.esc(t('连点模式')) + '</button><button type="button" data-skill="free">' + UI.esc(t('自由模式')) + '</button></div></div>';
    body += '<div class="field"><button class="btn btn-sm btn-block" type="button" id="aiOpenSkill">' + UI.esc(t('查看 / 编辑移动端技能')) + '</button></div>';
    body += '<p class="note" id="aiCfgStatus" style="min-height:18px;margin-top:12px"></p><div class="sheet-actions"><button class="btn" type="button" id="aiCfgTest">' + UI.esc(t('测试连接')) + '</button><button class="btn btn-primary" type="button" id="aiCfgSave">' + UI.esc(t('保存')) + '</button></div>';
    var h = UI.sheet({ title: t('接口配置'), body: body });
    var sel = UI.$('#aiCfgProvider', h.el), baseEl = UI.$('#aiCfgBase', h.el), modelEl = UI.$('#aiCfgModel', h.el), keyEl = UI.$('#aiCfgKey', h.el), hdrEl = UI.$('#aiCfgHeaders', h.el), statusEl = UI.$('#aiCfgStatus', h.el), dl = UI.$('#aiModelList', h.el), noteEl = UI.$('#aiCfgNote', h.el);
    function collect() { draft.base = baseEl.value.trim(); draft.model = modelEl.value.trim(); draft.key = keyEl.value.trim(); draft.headers = hdrEl.value.trim(); return draft; }
    // 每次输入 / 切换 / 获取模型都立即写回本机，关闭弹窗再回来不会丢
    function persist() {
      collect();
      var a = S().ai; a.provider = draft.provider; a.protocol = draft.protocol; a.base = draft.base; a.model = draft.model;
      a.headers = draft.headers; a.skill = draft.skill; a.keys = a.keys || {}; a.keys[draft.provider] = draft.key;
      HX.save(); _cfgSig = ''; sync();
    }
    var saveTimer = null;
    function scheduleSave() { clearTimeout(saveTimer); saveTimer = setTimeout(persist, 150); }
    function applyProvider(id) {
      var p = providerById(id); draft.provider = id; draft.protocol = p.protocol;
      draft.base = p.base; draft.model = p.model; draft.key = (S().ai.keys && S().ai.keys[id]) || '';
      baseEl.value = draft.base; modelEl.value = draft.model; keyEl.value = draft.key;
      noteEl.textContent = pnote(p); statusEl.textContent = '';
    }
    // 初次打开保留已保存的接口地址 / 模型 / Key，只在用户主动切换服务商时才换默认值
    noteEl.textContent = pnote(providerById(draft.provider));
    hdrEl.value = draft.headers || '';
    sel.addEventListener('change', function () { persist(); applyProvider(sel.value); persist(); });
    [baseEl, modelEl, keyEl, hdrEl].forEach(function (el) {
      el.addEventListener('input', scheduleSave);
      el.addEventListener('change', function () { clearTimeout(saveTimer); persist(); });
    });
    var eye = UI.$('#aiKeyEye', h.el); eye.addEventListener('click', function () { var show = keyEl.type === 'password'; keyEl.type = show ? 'text' : 'password'; eye.innerHTML = UI.icon(show ? 'eye-off' : 'eye'); });
    UI.$('#aiOpenSkill', h.el).addEventListener('click', function () { persist(); h.close(); openSkillManager(); });
    UI.$('#aiFetchModels', h.el).addEventListener('click', function () {
      clearTimeout(saveTimer); persist();
      statusEl.textContent = t('正在获取模型列表…');
      fetchModels(draft).then(function (list) {
        dl.innerHTML = list.map(function (m) { return '<option value="' + UI.esc(m) + '"></option>'; }).join('');
        if (list.length && !modelEl.value.trim()) modelEl.value = list[0];
        persist();
        statusEl.textContent = list.length ? t('获取到 {0} 个模型', list.length) : t('没有获取到模型，请手动填写');
      }).catch(function (e) { statusEl.textContent = friendlyError(e); });
    });
    UI.$('#aiCfgTest', h.el).addEventListener('click', function () { if (R().ai.generating) { statusEl.textContent = t('正在生成中，请稍后再测试'); return; } clearTimeout(saveTimer); var c = collect(); persist(); if (!c.base || !c.model) { statusEl.textContent = t('先填写接口地址和模型名'); return; } statusEl.textContent = t('正在测试连接…'); callModel(c, [{ role:'user', content:'回复 OK' }], 16, null, 0).then(function () { statusEl.textContent = t('连接成功'); UI.toast(t('连接成功'), 'ok'); }).catch(function (e) { statusEl.textContent = friendlyError(e); }); });
    UI.$('#aiCfgSave', h.el).addEventListener('click', function () { clearTimeout(saveTimer); var c = collect(); if (!c.model || !c.base) { statusEl.textContent = t('先填写接口地址与模型名'); return; } persist(); h.close(); UI.toast(t('配置已保存'), 'ok'); });
    UI.$$('#aiSkillSeg button', h.el).forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-skill') === draft.skill); b.addEventListener('click', function () { UI.$$('#aiSkillSeg button', h.el).forEach(function (x) { x.classList.remove('on'); }); b.classList.add('on'); draft.skill = b.getAttribute('data-skill'); persist(); }); });
    var prevClose = h.onClose; h.onClose = function () { if (prevClose) prevClose(); clearTimeout(saveTimer); persist(); };
  }
  function openMemory() {
    var h = UI.sheet({ title: t('记忆与偏好'), body: '<div class="field"><div class="field-label"><span>' + UI.esc(t('记忆与偏好')) + '</span></div><textarea id="aiMemory" class="input" rows="6" maxlength="2000" placeholder="' + UI.esc(t('例如：点击后多等 1 秒；脚本名用英文；坐标尽量靠屏幕中间')) + '">' + UI.esc(S().ai.memory || '') + '</textarea></div><div class="sheet-actions"><button class="btn" type="button" id="aiMemClear">' + UI.esc(t('清空')) + '</button><button class="btn btn-primary" type="button" id="aiMemSave">' + UI.esc(t('保存')) + '</button></div>' });
    var ta = UI.$('#aiMemory', h.el);
    UI.$('#aiMemClear', h.el).addEventListener('click', function () { ta.value = ''; ta.focus(); });
    UI.$('#aiMemSave', h.el).addEventListener('click', function () { S().ai.memory = ta.value.trim().slice(0, 2000); HX.save(); h.close(); UI.toast(t('记忆已保存'), 'ok'); });
  }
  function openEnv() {
    var env = UI.detectEnv();
    var h = UI.sheet({ title: t('设备环境'), body: '<div class="panel-body tight" id="aiEnvSheetRows">' + envRowsHTML(env) + '</div><div class="sheet-actions"><button class="btn" type="button" id="aiEnvMemory">' + UI.esc(t('记忆与偏好')) + '</button><button class="btn btn-primary" type="button" id="aiEnvRefresh">' + UI.esc(t('重新检测')) + '</button></div>' });
    UI.$('#aiEnvRefresh', h.el).addEventListener('click', function () { var rows = UI.$('#aiEnvSheetRows', h.el); if (rows) rows.innerHTML = envRowsHTML(UI.detectEnv()); UI.toast(t('已重新检测')); sync(); });
    UI.$('#aiEnvMemory', h.el).addEventListener('click', function () { h.close(); openMemory(); });
  }
  function openHistory() {
    var h = UI.sheet({ title: t('历史对话'), body: '<button class="btn btn-primary btn-block" type="button" id="aiNewChat" style="margin-bottom:12px">' + UI.icon('plus') + UI.esc(t('新对话')) + '</button><div id="aiHistoryList"></div>' });
    function paint() { var list = UI.$('#aiHistoryList', h.el), a = S().ai;
      if (!a.sessions.length) { list.innerHTML = '<div class="empty"><div class="empty-title">' + UI.esc(t('还没有对话')) + '</div></div>'; return; }
      list.innerHTML = a.sessions.map(function (s) { return '<div class="session-row' + (s.id === a.currentSessionId ? ' on' : '') + '" data-session="' + UI.esc(s.id) + '"><div class="session-main"><div class="session-title">' + UI.esc(s.title || t('新对话')) + '</div><div class="session-meta">' + UI.esc(UI.formatTimeAgo(s.updated || s.created)) + ' · ' + UI.esc(t('{0} 条消息', (s.messages || []).length)) + '</div></div><button class="icon-btn danger" type="button" data-del="' + UI.esc(s.id) + '">' + UI.icon('trash') + '</button></div>'; }).join('');
    }
    paint();
    h.el.addEventListener('click', function (e) {
      var del = e.target.closest ? e.target.closest('[data-del]') : null;
      if (del) { var id = del.getAttribute('data-del'); UI.confirmSheet({ title: t('删除对话'), message: t('删除这段对话？删除后无法恢复。'), okText: t('删除'), danger: true }).then(function (ok) { if (!ok) return; var a = S().ai; a.sessions = a.sessions.filter(function (s) { return s.id !== id; }); if (a.currentSessionId === id) a.currentSessionId = a.sessions.length ? a.sessions[0].id : null; HX.save(); paint(); if (HX.tab === 'ai') { renderMessages(); sync(); } }); return; }
      var row = e.target.closest ? e.target.closest('[data-session]') : null;
      if (row) { S().ai.currentSessionId = row.getAttribute('data-session'); HX.save(); h.close(); if (HX.tab === 'ai') { renderMessages(); sync(); } }
    });
    UI.$('#aiNewChat', h.el).addEventListener('click', function () { var a = S().ai, s = { id: UI.uid(), title: t('新对话'), created: new Date().toISOString(), updated: new Date().toISOString(), messages: [] }; a.sessions.unshift(s); a.currentSessionId = s.id; HX.save(); h.close(); if (HX.tab === 'ai') { renderMessages(); sync(); setComposer(''); } });
  }
  var doc = global.document;
  HX.pages.ai = { render:render, mount:mount, sync:sync, renderMessages:renderMessages, setComposer:setComposer, openConfig:openConfig, openMemory:openMemory, openEnv:openEnv, openHistory:openHistory, screenMenu:screenMenu, captureScreen:captureScreen };
  HX.ai = { send:send, cancel:cancel, retry:retry, saveMacro:saveMacro, playMacro:playMacro, screenRecognize:screenRecognize, screenRecognizeFromData:screenRecognizeFromData, captureScreenAsync:captureScreenAsync, quickGenerate:quickGenerate, openSkillManager:openSkillManager, _buildRequest:buildRequest, _fetchModels:fetchModels, _friendlyError:friendlyError, _buildSystemPrompt:buildSystemPrompt, _providers:PROVIDERS };
  var actions = HX.actions;
  actions.aiSend = function () { if (R().ai.generating) { cancel(); return; } var ta = UI.$('#aiComposer'); send(ta ? ta.value : ''); };
  actions.aiUsePrompt = function (el) { setComposer(el.getAttribute('data-text') || ''); };
  actions.aiRetry = function () { retry(); };
  actions.aiSaveMacro = function (el) { saveMacro(Number(el.getAttribute('data-idx'))); };
  actions.aiPlayMacro = function (el) { playMacro(Number(el.getAttribute('data-idx'))); };
  actions.aiOpenConfig = function () { openConfig(); };
  actions.aiOpenMemory = function () { openMemory(); };
  actions.aiOpenEnv = function () { openEnv(); };
  actions.aiOpenHistory = function () { openHistory(); };
  actions.aiRefreshEnv = function () { sync(); UI.toast(t('已重新检测')); };
  actions.aiScreenMenu = function () { screenMenu(); };
  actions.aiScreenRecognize = function () { screenRecognize(); };
  actions.aiOpenSkill = function () { openSkillManager(); };
})(window);
