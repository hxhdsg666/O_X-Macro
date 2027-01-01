/* huXuh's Macro 手机版 · UI 基础工具（转义 / 图标 / Toast / 底部弹层 / 环境检测 / 主题） */
(function (global) {
  'use strict';
  var doc = global.document;
  var HX = global.HX = global.HX || {};
  HX.pages = HX.pages || {};
  HX.actions = HX.actions || {};

  function $(sel, root) { return (root || doc).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || doc).querySelectorAll(sel)); }
  function esc(v) {
    return String(v === undefined || v === null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function icon(name, cls) {
    return '<svg class="ic' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="#i-' + name + '"></use></svg>';
  }
  function pad2(n) { return String(n).padStart(2, '0'); }
  function uid() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 7); }
  function debounce(fn, ms) {
    var timer = null;
    return function () {
      var args = arguments, self = this;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(self, args); }, ms);
    };
  }
  function haptic(ms) {
    try {
      if (global.HX && global.HX.state && global.HX.state.settings.haptics === false) return;
      if (navigator.vibrate) navigator.vibrate(ms || 8);
    } catch (e) {}
  }

  /* ---------- Toast ---------- */
  function toast(msg, kind) {
    var root = $('#toastRoot');
    if (!root) return;
    while (root.children.length >= 3) root.removeChild(root.firstChild);
    var el = doc.createElement('div');
    el.className = 'toast' + (kind ? ' toast-' + kind : '');
    el.setAttribute('role', 'status');
    el.innerHTML = '<span class="toast-dot"></span><span class="toast-text">' + esc(msg) + '</span>';
    root.appendChild(el);
    setTimeout(function () { el.classList.add('out'); }, 2300);
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 2550);
  }

  /* ---------- 底部弹层（平板居中成对话框） ---------- */
  var sheetStack = [];
  function closeSheet(handle) {
    if (!handle || handle._closed) return;
    handle._closed = true;
    handle.el._dragState = null;
    handle.el.style.transition = '';
    void handle.el.offsetHeight;
    handle.backdrop.style.opacity = '';
    handle.el.classList.remove('open');
    handle.el.classList.add('closing');
    handle.el.style.pointerEvents = 'none';
    handle.backdrop.classList.remove('open');
    handle.backdrop.classList.add('closing');
    handle.backdrop.style.pointerEvents = 'none';
    var idx = sheetStack.indexOf(handle);
    if (idx >= 0) sheetStack.splice(idx, 1);
    if (!sheetStack.length) doc.documentElement.classList.remove('sheet-open');
    setTimeout(function () {
      if (handle.el.parentNode) handle.el.parentNode.removeChild(handle.el);
      if (handle.backdrop.parentNode) handle.backdrop.parentNode.removeChild(handle.backdrop);
    }, 260);
    if (typeof handle.onClose === 'function') { try { handle.onClose(); } catch (e) {} }
  }
  function bindSheetDrag(el, backdrop, handle) {
    // 平板居中弹层不启用底部下拉手势
    if (global.matchMedia && global.matchMedia('(min-width:720px) and (min-height:560px)').matches) return;
    var drag = null;
    function onDown(e) {
      if (handle._closed || e.target.closest('button, input, textarea, select, a, [data-sheet-close]')) return;
      if (e.button !== undefined && e.button !== 0) return;
      drag = { id: e.pointerId, startY: e.clientY, startX: e.clientX, dy: 0, lastY: e.clientY, lastT: performance.now(), vy: 0, active: false };
      try { el.setPointerCapture(e.pointerId); } catch (err) {}
    }
    function onMove(e) {
      if (!drag || e.pointerId !== drag.id || handle._closed) return;
      var rawDy = e.clientY - drag.startY, dx = e.clientX - drag.startX;
      if (!drag.active) {
        if (Math.abs(rawDy) < 6) return;
        if (Math.abs(dx) > Math.abs(rawDy)) { drag = null; return; }
        drag.active = true;
      }
      var now = performance.now(), dt = Math.max(1, now - drag.lastT);
      drag.vy = (e.clientY - drag.lastY) / dt; drag.lastY = e.clientY; drag.lastT = now;
      drag.dy = rawDy > 0 ? rawDy : rawDy * 0.18;
      el.style.transition = 'none';
      el.style.transform = 'translateY(' + drag.dy.toFixed(1) + 'px)';
      backdrop.style.opacity = String(Math.max(0.15, Math.min(1, 1 - Math.max(0, drag.dy) / Math.max(220, el.offsetHeight) * 1.1)));
    }
    function onUp(e) {
      if (!drag || (e.pointerId !== undefined && e.pointerId !== drag.id)) return;
      var d = drag; drag = null;
      if (handle._closed) return;
      try { if (el.hasPointerCapture && el.hasPointerCapture(d.id)) el.releasePointerCapture(d.id); } catch (err) {}
      if (!d.active) return;
      var shouldClose = (d.dy > 100 || (d.dy > 28 && d.vy > 0.45));
      if (shouldClose) {
        closeSheet(handle);
      } else {
        el.style.transition = '';
        el.style.transform = '';
        backdrop.style.opacity = '';
      }
    }
    $$('.sheet-grip, .sheet-head', el).forEach(function (h) {
      h.addEventListener('pointerdown', onDown);
    });
    // 指针捕获在 el 上，move/up 也必须监听在 el 上（事件冒泡不向下传给子元素）
    el.addEventListener('pointermove', onMove);
    el.addEventListener('pointerup', onUp);
    el.addEventListener('pointercancel', onUp);
    el.addEventListener('lostpointercapture', onUp);
  }
  function sheet(opts) {
    opts = opts || {};
    var root = $('#sheetRoot');
    var backdrop = doc.createElement('div');
    backdrop.className = 'sheet-backdrop';
    var el = doc.createElement('div');
    el.className = 'sheet' + (opts.modal ? ' sheet-modal' : '') + (opts.size === 'full' ? ' sheet-full' : '') + (opts.size === 'tall' ? ' sheet-tall' : '');
    el.setAttribute('role', 'dialog');
    el.setAttribute('aria-modal', 'true');
    el.setAttribute('aria-label', opts.title || '');
    el.innerHTML =
      '<div class="sheet-grip" aria-hidden="true"></div>' +
      '<div class="sheet-head"><h2 class="sheet-title">' + esc(opts.title || '') + '</h2>' +
      '<button class="icon-btn sheet-x" type="button" data-sheet-close aria-label="' + esc(global.HX_I18N.t('关闭')) + '">' + icon('x') + '</button></div>' +
      '<div class="sheet-body">' + (opts.body || '') + '</div>';
    root.appendChild(backdrop);
    root.appendChild(el);
    doc.documentElement.classList.add('sheet-open');
    var handle = { el: el, backdrop: backdrop, body: $('.sheet-body', el), close: function () { closeSheet(handle); } };
    sheetStack.push(handle);
    backdrop.addEventListener('click', function () { closeSheet(handle); });
    el.addEventListener('click', function (e) {
      var closer = e.target.closest ? e.target.closest('[data-sheet-close]') : null;
      if (closer) { closeSheet(handle); }
    });
    if (!opts.modal) bindSheetDrag(el, backdrop, handle);
    void el.offsetHeight;
    // 背景滚动锁定在 html 上；弹层自身在 .sheet-body 内滚动
    requestAnimationFrame(function () { if (!handle._closed) { el.classList.add('open'); backdrop.classList.add('open'); } });
    return handle;
  }
  function confirmSheet(opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      var h = sheet({
        modal: true,
        title: opts.title || '',
        body: '<p class="sheet-msg">' + esc(opts.message || '') + '</p>' +
          '<div class="sheet-actions">' +
          '<button class="btn btn-ghost" type="button" data-answer="0">' + esc(opts.cancelText || global.HX_I18N.t('取消')) + '</button>' +
          '<button class="btn ' + (opts.danger ? 'btn-danger' : 'btn-primary') + '" type="button" data-answer="1">' + esc(opts.okText || global.HX_I18N.t('确定')) + '</button>' +
          '</div>'
      });
      var done = false;
      h.el.addEventListener('click', function (e) {
        var b = e.target.closest ? e.target.closest('[data-answer]') : null;
        if (!b || done) return;
        done = true;
        resolve(b.getAttribute('data-answer') === '1');
        h.close();
      });
      var prev = h.onClose;
      h.onClose = function () { if (prev) prev(); if (!done) { done = true; resolve(false); } };
    });
  }
  function promptSheet(opts) {
    opts = opts || {};
    return new Promise(function (resolve) {
      var h = sheet({
        modal: true,
        title: opts.title || '',
        body: (opts.label ? '<label class="field-label" for="promptInput">' + esc(opts.label) + '</label>' : '') +
          '<input id="promptInput" class="input" type="text" maxlength="' + (opts.maxLength || 40) + '" value="' + esc(opts.value || '') + '" placeholder="' + esc(opts.placeholder || '') + '" autocomplete="off" enterkeyhint="done">' +
          (opts.hint ? '<p class="field-hint">' + esc(opts.hint) + '</p>' : '') +
          '<div class="sheet-actions">' +
          '<button class="btn btn-ghost" type="button" data-answer="0">' + esc(global.HX_I18N.t('取消')) + '</button>' +
          '<button class="btn btn-primary" type="button" data-answer="1">' + esc(opts.okText || global.HX_I18N.t('保存')) + '</button>' +
          '</div>'
      });
      var input = $('#promptInput', h.el);
      var done = false;
      function submit() {
        if (done) return;
        done = true;
        var v = input.value.trim();
        resolve(v);
        h.close();
      }
      h.el.addEventListener('click', function (e) {
        var b = e.target.closest ? e.target.closest('[data-answer]') : null;
        if (!b) return;
        if (b.getAttribute('data-answer') === '1') { submit(); }
        else if (!done) { done = true; resolve(null); h.close(); }
      });
      input.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
      var prev = h.onClose;
      h.onClose = function () { if (prev) prev(); if (!done) { done = true; resolve(null); } };
      setTimeout(function () { try { input.focus(); input.select(); } catch (e) {} }, 60);
    });
  }
  doc.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && sheetStack.length) closeSheet(sheetStack[sheetStack.length - 1]);
  });

  /* ---------- 主题：9 套中性色阶 + 唯一强调色，线条用实色明度台阶 ---------- */
  function cssAlpha(v) {
    if (typeof v !== 'string') return v;
    return v.replace(/rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)/g, function (m, r, g, b, a) {
      var n = Number(a); if (n > 1) n = n / 255;
      return 'rgba(' + r + ',' + g + ',' + b + ',' + Math.round(n * 1000) / 1000 + ')';
    });
  }
  function hexRgb(hex) {
    var h = String(hex || '').replace('#', '');
    if (h.length === 3) h = h[0]+h[0]+h[1]+h[1]+h[2]+h[2];
    var n = parseInt(h, 16);
    return isFinite(n) ? [(n>>16)&255, (n>>8)&255, n&255] : [0,0,0];
  }
  function mix(a, b, t) {
    var x = hexRgb(a), y = hexRgb(b);
    return '#' + [0,1,2].map(function (i) { return ('0' + Math.round(x[i] + (y[i]-x[i])*t).toString(16)).slice(-2); }).join('');
  }
  function applyTheme(key) {
    var t = global.HX_THEMES.get(key);
    var root = doc.documentElement;
    // 中性色阶 + 1px 实色细线（不用透明度随机的 rgba）
    var line = mix(t.bg, t.text, t.is_light ? 0.18 : 0.16);
    var line2 = mix(t.bg, t.text, t.is_light ? 0.30 : 0.28);
    var vars = {
      '--bg': t.bg, '--surface': t.card, '--surface-2': t.card2, '--inset': t.inset,
      '--line': line, '--line-2': line2,
      '--text': t.text, '--text-2': t.text2, '--text-3': t.text3,
      '--accent': t.accent, '--on-accent': t.on_accent,
      '--danger': t.danger, '--on-danger': global.HX_THEMES.onColor(t.danger), '--warn': t.warn
    };
    // 兼容旧变量名
    vars['--sidebar'] = t.sidebar; vars['--card'] = t.card; vars['--card2'] = t.card2;
    vars['--text2'] = t.text2; vars['--text3'] = t.text3;
    vars['--accent-soft'] = cssAlpha(t.accent_soft); vars['--danger-soft'] = cssAlpha(t.danger_soft);
    vars['--hover'] = cssAlpha(t.hover); vars['--track'] = cssAlpha(t.track); vars['--dash'] = cssAlpha(t.dash);
    // 自定义主色（只覆盖强调色，背景文字不变）
    var custom = false;
    try { custom = global.HX && global.HX.state && global.HX.state.settings && global.HX.state.settings.customAccent; } catch (e) {}
    if (custom) {
      vars['--accent'] = custom;
      var rgb = hexRgb(custom), lum = (0.2126*rgb[0] + 0.7152*rgb[1] + 0.0722*rgb[2]) / 255;
      vars['--on-accent'] = lum > 0.55 ? '#14161A' : '#FFFFFF';
    }
    Object.keys(vars).forEach(function (k) { root.style.setProperty(k, vars[k]); });
    root.setAttribute('data-theme', t.key);
    root.setAttribute('data-light', t.is_light ? '1' : '0');
    root.style.colorScheme = t.is_light ? 'light' : 'dark';
    var meta = doc.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', t.bg);
    return t;
  }
  /* ---------- 环境检测：手机 / 平板 / iPad + 布局 ---------- */
  function detectEnv(uaOverride, touchOverride) {
    var ua = uaOverride !== undefined ? String(uaOverride) : (navigator.userAgent || '');
    var touch = touchOverride !== undefined ? Number(touchOverride) : (navigator.maxTouchPoints || 0);
    var w = global.innerWidth || 390, h = global.innerHeight || 844;
    var iPad = /iPad/i.test(ua) || (/Macintosh/i.test(ua) && touch > 1);
    var android = /Android/i.test(ua);
    var tabletUA = /Tablet|PlayBook|Silk/i.test(ua) || (android && !/Mobile/i.test(ua));
    var coarse = (global.matchMedia && global.matchMedia('(pointer: coarse)').matches) || touch > 0;
    var isTablet = iPad || tabletUA || (Math.min(w, h) >= 600 && coarse);
    var device = iPad ? 'ipad' : (isTablet ? 'tablet' : 'phone');
    var os = 'Unknown';
    if (iPad) os = 'iPadOS';
    else if (/iPhone|iPod/i.test(ua)) os = 'iOS';
    else if (/HarmonyOS|OpenHarmony/i.test(ua)) os = 'HarmonyOS';
    else if (android) os = 'Android';
    else if (/Windows/i.test(ua)) os = 'Windows';
    else if (/CrOS/i.test(ua)) os = 'ChromeOS';
    else if (/Mac OS X|Macintosh/i.test(ua)) os = 'macOS';
    else if (/Linux/i.test(ua)) os = 'Linux';
    var browser = 'Unknown';
    if (/MicroMessenger/i.test(ua)) browser = 'WeChat';
    else if (/Edg\//i.test(ua)) browser = 'Edge';
    else if (/OPR\//i.test(ua)) browser = 'Opera';
    else if (/SamsungBrowser/i.test(ua)) browser = 'Samsung Internet';
    else if (/Firefox\//i.test(ua)) browser = 'Firefox';
    else if (/CriOS\//i.test(ua)) browser = 'Chrome';
    else if (/Chrome\//i.test(ua)) browser = 'Chrome';
    else if (/Version\/[\d.]+.*Safari\//i.test(ua)) browser = 'Safari';
    var layout = (global.matchMedia && global.matchMedia('(min-width: 720px) and (min-height: 560px)').matches) ? 'rail' : 'tab';
    var orientation = w > h ? 'landscape' : 'portrait';
    var conn = '';
    try {
      var c = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
      if (c) conn = c.effectiveType || c.type || '';
    } catch (e) {}
    return {
      device: device, os: os, browser: browser, w: w, h: h, dpr: Math.round((global.devicePixelRatio || 1) * 100) / 100,
      orientation: orientation, touch: touch, layout: layout, online: navigator.onLine !== false,
      cores: navigator.hardwareConcurrency || 0, memory: navigator.deviceMemory || 0,
      lang: navigator.language || '', conn: conn, ua: ua
    };
  }
  function deviceLabel(device) {
    var t = global.HX_I18N.t;
    if (device === 'ipad') return 'iPad';
    if (device === 'tablet') return t('平板');
    return t('手机');
  }
  function envSummary(env) {
    var t = global.HX_I18N.t;
    var parts = [deviceLabel(env.device), env.os, env.browser, env.w + '×' + env.h, t(env.orientation === 'portrait' ? '竖屏' : '横屏')];
    if (env.touch) parts.push(t('触控') + ' ' + env.touch + t(' 点'));
    return parts.join(' · ');
  }
  function applyDeviceAttrs() {
    var env = detectEnv();
    var root = doc.documentElement;
    root.setAttribute('data-device', env.device);
    root.setAttribute('data-layout', env.layout);
    return env;
  }

  /* ---------- 时间 / 文本 / 文件 ---------- */
  function formatTimeAgo(iso) {
    var t = global.HX_I18N.t;
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '—';
    var now = new Date();
    var hm = pad2(d.getHours()) + ':' + pad2(d.getMinutes());
    var day0 = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
    var dayD = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    var diff = Math.round((day0 - dayD) / 86400000);
    if (diff === 0) return t('今天') + ' ' + hm;
    if (diff === 1) return t('昨天') + ' ' + hm;
    if (d.getFullYear() === now.getFullYear()) return pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + hm;
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + hm;
  }
  function maskKey(key) {
    key = String(key || '');
    if (!key) return '';
    if (key.length <= 8) return '••••••••';
    return key.slice(0, 3) + '••••••' + key.slice(-4);
  }
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return fallbackCopy(text); });
    }
    return Promise.resolve(fallbackCopy(text));
  }
  function fallbackCopy(text) {
    try {
      var ta = doc.createElement('textarea');
      ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
      doc.body.appendChild(ta); ta.focus(); ta.select();
      var ok = doc.execCommand('copy');
      doc.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }
  function download(filename, text, mime) {
    try {
      var blob = new Blob([text], { type: mime || 'application/json;charset=utf-8' });
      var url = URL.createObjectURL(blob);
      var a = doc.createElement('a');
      a.href = url; a.download = filename;
      doc.body.appendChild(a); a.click(); doc.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
      return true;
    } catch (e) { return false; }
  }

  /* ---------- 全局点击涟漪：所有按钮 / 胶囊 / 列表行按下时从触点扩散 ---------- */
  function installInk() {
    doc.addEventListener('pointerdown', function (e) {
      try {
        if (doc.documentElement.classList.contains('no-anim')) return;
        var t0 = e.target;
        var el = t0 && t0.closest ? t0.closest('button, .chip, .quick-chip, .script-item') : null;
        if (!el || el.disabled) return;
        if (el.getAttribute && el.getAttribute('data-no-ink')) return;
        var r = el.getBoundingClientRect();
        if (r.width < 8 || r.height < 8) return;
        var d = Math.max(r.width, r.height) * 2.2;
        var ink = doc.createElement('span');
        ink.className = 'ink';
        ink.style.width = d + 'px';
        ink.style.height = d + 'px';
        ink.style.left = (e.clientX - r.left - d / 2) + 'px';
        ink.style.top = (e.clientY - r.top - d / 2) + 'px';
        if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
        el.appendChild(ink);
        setTimeout(function () { if (ink.parentNode) ink.parentNode.removeChild(ink); }, 520);
      } catch (err) {}
    }, true);
  }
  installInk();

  /* ---------- 状态文本闪现：文本变化时从强调色沉落回正 ---------- */
  function flashText(el, text) {
    if (!el) return;
    var str = String(text);
    var changed = el.textContent !== str;
    el.textContent = str;
    if (!changed || doc.documentElement.classList.contains('no-anim')) return;
    el.classList.remove('txt-flash');
    void el.offsetWidth;
    el.classList.add('txt-flash');
    setTimeout(function () { el.classList.remove('txt-flash'); }, 380);
  }

  /* ---------- 通用一次性动画类：状态切换弹跳 / 支路标签弹跳 / 悬浮球弹跳 ---------- */
  function pop(el, cls, ms) {
    if (!el || doc.documentElement.classList.contains('no-anim')) return;
    cls = cls || 'state-pop';
    el.classList.remove(cls);
    void el.offsetWidth;
    el.classList.add(cls);
    setTimeout(function () { el.classList.remove(cls); }, ms || 340);
  }

  global.HXUI = {
    $: $, $$: $$, esc: esc, icon: icon, uid: uid, debounce: debounce, haptic: haptic,
    toast: toast, sheet: sheet, confirmSheet: confirmSheet, promptSheet: promptSheet, closeSheet: closeSheet,
    applyTheme: applyTheme, detectEnv: detectEnv, deviceLabel: deviceLabel, envSummary: envSummary, applyDeviceAttrs: applyDeviceAttrs,
    formatTimeAgo: formatTimeAgo, maskKey: maskKey, copyText: copyText, download: download,
    flashText: flashText, pop: pop
  };
})(typeof window !== 'undefined' ? window : globalThis);