/* huXuh's Macro 手机版 · 应用外壳与运行时（连点 / 录制 / 回放 / 总开关 / 路由 / 弹层动作） */
(function (global) {
  'use strict';
  var HX = global.HX = global.HX || {};
  HX.pages = HX.pages || {};
  var doc = global.document;
  var t = global.HX_I18N.t;
  var UI = global.HXUI;
  var E = global.HXEngine;
  var VERSION = '1.3.0';

  HX.state = global.HXStore.load();
  var S = HX.state;
  global.HX_I18N.setLang(S.settings.lang || 'zh');
  HX.VERSION = VERSION;
  HX.tab = 'clicker';
  HX.tabs = [
    { id: 'clicker', icon: 'tap', label: '连点器' },
    { id: 'macro', icon: 'record', label: '宏录制' },
    { id: 'scripts', icon: 'layers', label: '脚本库' },
    { id: 'ai', icon: 'spark', label: 'AI 宏' },
    { id: 'settings', icon: 'sliders', label: '设置' }
  ];

  var R = HX.runtime = {
    clicker: { running: false, paused: false, phase: 'idle', count: 0, elapsedMs: 0, pausedElapsed: 0, timer: null, tick: null, t0: 0, pausedAt: 0, pausedTotal: 0, nextAt: 0, remaining: 0, delayTimer: null, delayStart: 0, delayLeft: 0, finishTimer: null },
    rec: { active: false, startAt: 0, events: [], down: null, tick: null, elapsedMs: 0 },
    pb: { active: false, paused: false, timeline: null, script: null, source: null, idx: 0, total: 0, loop: 0, name: '', stage: false, overlay: null },
    editor: { events: [], duration: 0, name: '', savedId: null, origin: null },
    pick: false,
    batch: false,
    selected: {},
    search: '',
    sort: 'recent',
    importMode: 'scripts',
    expandedEvents: false,
    flashId: null,
    ai: { generating: false, controller: null, retryText: '' },
    wakeLock: null,
    nativeSeq: 0,
    screen: { image: null, text: '', app: '', at: 0 },
    binding: null,
    ready: false
  };

  /* ---------- 急停 / 提示音 / 统一触发 / 工作区 / 壁纸 / 热键 ---------- */
  HX.sound = function (kind) {
    if (!S.settings.sound) return;
    try {
      var AC = global.AudioContext || global.webkitAudioContext;
      if (!AC) return;
      var ac = new AC(), osc = ac.createOscillator(), g = ac.createGain();
      var freq = kind === 'err' ? 220 : (kind === 'stop' ? 330 : 660);
      osc.frequency.value = freq; osc.type = 'sine';
      g.gain.value = Math.max(0, Math.min(0.25, (Number(S.settings.volume) || 60) / 1000));
      osc.connect(g); g.connect(ac.destination);
      osc.start(); osc.stop(ac.currentTime + 0.08);
      setTimeout(function () { try { ac.close(); } catch (e) {} }, 250);
    } catch (e) {}
  };
  HX.estop = function (silent) {
    if (R.pb.active && R.pb.idx > 0 && R.pb.idx < R.pb.total) {
      S.macro.checkpoint = { scriptId: (R.pb.script && R.pb.script.id && R.pb.script.id !== '__draft__') ? R.pb.script.id : S.macro.currentId, name: R.pb.name || '', idx: R.pb.idx, loop: R.pb.loop || 0, ts: Date.now(), events: (R.pb.script && R.pb.script.id === '__draft__') ? R.pb.script.events : null };
    }
    HX.stopClicker(); HX.stopPlayback();
    if (R.rec.active) { if (R.rec.native) HX.native.stopRecord(false); else HX.cancelRecording(); }
    if (isNative()) { try { HX.native.estop(); } catch (e) {} }
    UI.haptic(24); HX.sound('stop');
    if (!silent) UI.toast(t('已急停全部任务'), 'err');
    HX.sync();
  };
  HX.unifiedTrigger = function (opts) {
    opts = opts || {};
    if (!S.settings.unifiedEnabled && opts.fromHotkey) return;
    if (!S.settings.power) { if (!opts.silent) HX.requirePower(); return; }
    var scope = S.settings.unifiedScope || 'all';
    var running = (scope !== 'macro' && R.clicker.running) || (scope !== 'clicker' && R.pb.active);
    if (running) {
      if (R.clicker.running) HX.stopClicker();
      if (R.pb.active) HX.stopPlayback();
      return;
    }
    var canCk = (scope !== 'macro') && HX.canRun('clicker');
    var canPb = (scope !== 'clicker') && HX.canRun('macro');
    if (scope === 'macro' && !canPb) { if (!opts.silent) HX.requireBranch('macro'); return; }
    if (scope === 'clicker' && !canCk) { if (!opts.silent) HX.requireBranch('clicker'); return; }
    if (!canCk && !canPb) { if (!opts.silent) UI.toast(t('连点与宏支路均已关闭，统一触发没有可执行的分支'), 'err'); return; }
    if (scope === 'macro') { var s = HX.editorScript(); if (s.events.length) HX.startPlayback(s, 'macro'); else UI.toast(t('先选一个脚本，或录一段'), 'err'); }
    else if (scope === 'clicker') HX.startClicker();
    else { if (canPb && R.editor.events.length) HX.startPlayback(HX.editorScript(), 'macro'); else if (canCk) HX.startClicker(); else UI.toast(t('先选一个脚本，或录一段'), 'err'); }
  };
  HX.applyWallpaper = function () {
    var layer = UI.$('#wallpaperLayer');
    if (!layer) {
      layer = doc.createElement('div'); layer.id = 'wallpaperLayer'; layer.className = 'wallpaper-layer';
      doc.body.insertBefore(layer, doc.body.firstChild);
    }
    var url = S.settings.wallpaper || '';
    if (!url) { layer.style.display = 'none'; return; }
    layer.style.display = 'block';
    layer.style.backgroundImage = 'url("' + url.replace(/"/g, '%22') + '")';
    layer.style.opacity = String(Math.max(0, Math.min(60, Number(S.settings.wallpaperOpacity) || 18)) / 100);
  };
  HX.saveBackup = function (silent) {
    try { S.backup = { at: new Date().toISOString(), data: global.HXStore.exportable(S) }; save(); if (!silent) UI.toast(t('已保存恢复点'), 'ok'); } catch (e) {}
  };
  HX.restoreBackup = function () {
    if (!S.backup || !S.backup.data) { UI.toast(t('还没有恢复点'), 'err'); return; }
    UI.confirmSheet({ title: t('恢复上一次备份'), message: t('将当前脚本与设置恢复到上次保存的恢复点，继续？'), okText: t('恢复') }).then(function (ok) {
      if (!ok) return;
      var keys = JSON.parse(JSON.stringify(S.ai.keys || {}));
      HX.replaceState(S.backup.data);
      S.ai.keys = keys; save();
      UI.toast(t('已恢复备份'), 'ok');
    });
  };
  HX.workspaceSwitch = function (idx) {
    if (idx < 0 || idx >= (S.workspaces || []).length) return;
    if (anyRunning()) { UI.toast(t('先停止当前任务，再切换工作区'), 'err'); return; }
    var cur = S.settings.workspace || 0;
    if (cur === idx) return;
    S.workspaces[cur] = { name: S.workspaces[cur].name, clicker: JSON.parse(JSON.stringify(S.clicker)), macro: JSON.parse(JSON.stringify(S.macro)) };
    var next = S.workspaces[idx] || {}, defs = global.HXStore.defaults();
    var nc = next.clicker || defs.clicker, nm = next.macro || defs.macro;
    Object.keys(S.clicker).forEach(function (k) { delete S.clicker[k]; }); Object.assign(S.clicker, JSON.parse(JSON.stringify(nc)));
    Object.keys(S.macro).forEach(function (k) { delete S.macro[k]; }); Object.assign(S.macro, JSON.parse(JSON.stringify(nm)));
    S.settings.workspace = idx;
    HX.saveBackup(true); save();
    HX.applySettings(); renderView(); syncShell();
    UI.toast(t('已切换至 {0}', (next && next.name) || t('工作区 {0}', idx + 1)), 'ok');
  };
  HX.bindHotkey = function (path, label) {
    R.binding = { path: path, label: label };
    UI.toast(t('按下按键以绑定「{0}」，或点「清除」取消', label));
    if (isNative()) { try { HX.native.setBallEnabled(true); } catch (e) {} }
    var h = UI.sheet({
      title: t('绑定按键'),
      body: '<p class="sheet-msg">' + UI.esc(t('按下要绑定的按键（支持音量键 / 硬件键），或手动输入键名')) + '</p>' +
        '<div class="field"><input id="bindKeyInput" class="input" type="text" placeholder="' + UI.esc(t('例如 VOLUME_UP / F7 / Esc')) + '" value="' + UI.esc(HX.getPath(S, path) || '') + '"></div>' +
        '<div class="sheet-actions"><button class="btn btn-ghost" type="button" data-bind-act="clear">' + UI.esc(t('清除')) + '</button><button class="btn btn-primary" type="button" data-bind-act="ok">' + UI.esc(t('保存')) + '</button></div>'
    });
    var input = UI.$('#bindKeyInput', h.el);
    function finish(val) {
      R.binding = null;
      setPath(S, path, String(val || '').trim());
      save(); h.close();
      var p = HX.pages[HX.tab]; if (p && p.sync) p.sync();
      UI.toast(val ? t('已绑定：{0}', val) : t('已清除按键'), 'ok');
    }
    h.el.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('[data-bind-act]') : null;
      if (!b) return;
      if (b.getAttribute('data-bind-act') === 'clear') finish('');
      else if (input) finish(input.value);
    });
    var prevClose = h.onClose;
    h.onClose = function () { if (prevClose) prevClose(); R.binding = null; };
    setTimeout(function () { try { input.focus(); } catch (e) {} }, 80);
    return h;
  };
  var lastCkKeyAt = 0;
  HX.onNativeKey = function (key, isDown) {
    if (!key) return;
    var norm = String(key).toLowerCase();
    var ckKey = (S.clicker.triggerHotkey || '').toLowerCase();
    if (isDown === false) {
      if (ckKey && norm === ckKey && S.clicker.triggerMode === 'hold' && R.clicker.running) { HX.stopClicker(); return; }
      if (S.macro.triggerMode === 'hold' && R.pb.active && !R.pb.paused) HX.pausePlayback();
      return;
    }
    var b = R.binding;
    if (b) {
      var input = UI.$('#bindKeyInput');
      if (input) { input.value = key; HX.toast(t('已捕获：{0}', key), 'ok'); }
      return;
    }
    if (norm === (S.settings.estopHotkey || '').toLowerCase() && S.settings.estopHotkey) { HX.estop(); return; }
    if (norm === (S.settings.powerHotkey || '').toLowerCase() && S.settings.powerHotkey) { HX.togglePower(); return; }
    if (norm === (S.macro.stopHotkey || '').toLowerCase() && S.macro.stopHotkey) { HX.estop(); return; }
    // 支路关闭时启动类热键一律静默忽略；急停 / 总开关 / 停止键永远有效
    if (ckKey && norm === ckKey) {
      if (!HX.canRun('clicker')) return;
      if (S.clicker.triggerMode === 'hold') { if (!R.clicker.running) HX.startClicker({ silent: true }); }
      else { var now = Date.now(); if (now - lastCkKeyAt > 180) { lastCkKeyAt = now; if (R.clicker.running) HX.stopClicker(); else HX.startClicker({ silent: true }); } }
      return;
    }
    if (norm === (S.settings.unifiedHotkey || '').toLowerCase() && S.settings.unifiedHotkey) {
      if (!S.settings.unifiedEnabled) return;
      HX.unifiedTrigger({ silent: true, fromHotkey: true });
      return;
    }
    if (norm === (S.macro.recordHotkey || '').toLowerCase() && S.macro.recordHotkey) {
      if (R.rec.active) { HX.stopRecordingSave(); return; }
      if (HX.canRun('macro')) HX.startRecording({ silent: true });
      return;
    }
    if (norm === (S.macro.playHotkey || '').toLowerCase() && S.macro.playHotkey) {
      if (S.macro.triggerMode === 'hold') { if ((!R.pb.active || R.pb.paused) && HX.canRun('macro')) HX.continueLastPlayback({ silent: true }); }
      else if (R.pb.active) HX.stopPlayback(); else if (HX.canRun('macro') && R.editor.events.length) HX.startPlayback(HX.editorScript(), 'macro', { silent: true });
      return;
    }
    for (var i = 0; i < S.scripts.length; i++) {
      var sc = S.scripts[i];
      if (sc.hotkey && sc.hotkey.toLowerCase() === norm) { if (HX.canRun('scripts')) HX.startPlayback(sc, 'scripts', { silent: true }); break; }
    }
  };

  /* ---------- 通用 ---------- */
  function isNative() { return !!(HX.native && HX.native.active()); }
  HX.isNative = isNative;
  function branchFlagsJson() {
    return { clicker: HX.branchOn('clicker'), macro: HX.branchOn('macro'), scripts: HX.branchOn('scripts'), unified: HX.branchOn('unified') };
  }
  function clickerConfigJson() {
    var cfg = S.clicker, pt = cfg.point || { x: 0.5, y: 0.5 };
    var pts = HX.clickerPoints ? HX.clickerPoints() : [];
    if (!pts.length) pts = [{ x: pt.x, y: pt.y }];
    return { intervalMs: cfg.intervalMs, rhythm: cfg.rhythm, jitter: cfg.jitter, repeat: cfg.repeat, multiCycles: Math.max(0, Number(cfg.multiCycles) || 0), delayMs: cfg.delayMs, x: pts[0].x, y: pts[0].y, points: pts, multiMode: cfg.multiMode || 'sequence', outputMode: cfg.outputMode || 'tap', holdMs: cfg.holdMs || 0, powerOn: !!S.settings.power, branches: branchFlagsJson() };
  }
  HX.clickerConfigJson = clickerConfigJson;
  function targetAppOf(script) {
    if (!script) return '';
    if (script.meta && script.meta.pkg && script.meta.pkg !== 'com.huxuh.macro') return script.meta.pkg;
    var a = String(script.app || '');
    if (a.indexOf('.') > 0 && a !== 'com.huxuh.macro' && a.indexOf('huXuh') < 0) return a;
    return '';
  }
  HX.targetAppOf = targetAppOf;
  function playbackConfigJson(script, opts) {
    opts = opts || {};
    return {
      name: (script && script.name) || '', events: (script && script.events) || [], speed: S.macro.speed, loops: S.macro.loops,
      loopForever: !!S.macro.loopForever, gapMs: S.macro.gapMs, trimStart: !!S.macro.trimStart, holdShorten: S.macro.holdShorten || 0,
      background: !!S.macro.background, targetApp: targetAppOf(script), returnToApp: opts.returnToApp !== undefined ? !!opts.returnToApp : (S.macro.returnToApp !== false),
      startIndex: Math.max(0, Number(opts.fromIndex) || 0), startLoop: Math.max(0, Number(opts.fromLoop) || 0),
      branch: opts.branch || 'macro', powerOn: !!S.settings.power, branches: branchFlagsJson()
    };
  }
  // 小窗自定义配置：浏览器与 Android 原生悬浮窗共用同一份模式、功能模块、折叠状态与脚本列表
  function effFloatModules(mode) {
    if (mode === 'custom') {
      var fm = S.settings.floatModules || {};
      return { ck: fm.ck !== false, pts: fm.pts !== false, pb: fm.pb !== false, ai: fm.ai !== false };
    }
    if (mode === 'mini') return { ck: true, pts: false, pb: false, ai: false };
    return { ck: true, pts: true, pb: true, ai: true };
  }
  HX.effFloatModules = effFloatModules;
  function effCollapsed(mode, key) {
    var fc = S.settings.floatCollapsed || {};
    if (Object.prototype.hasOwnProperty.call(fc, key)) return !!fc[key];
    return mode === 'compact' ? (key === 'pts' || key === 'pb') : false;
  }
  HX.effCollapsed = effCollapsed;
  var pushTimer = null;
  function schedulePushOverlayConfig() {
    if (!isNative() || !HX.native.setOverlayConfig) return;
    clearTimeout(pushTimer);
    pushTimer = setTimeout(HX.pushOverlayConfig, 180);
  }
  HX.pushOverlayConfig = function () {
    if (!isNative() || !HX.native.setOverlayConfig) return;
    var mode = S.settings.floatMode || 'compact';
    var es = HX.editorScript();
    var payload = {
      mode: mode, prevMode: S.settings.floatPrevMode || 'compact', modules: effFloatModules(mode),
      collapsed: { ck: effCollapsed(mode, 'ck'), pts: effCollapsed(mode, 'pts'), pb: effCollapsed(mode, 'pb'), ai: effCollapsed(mode, 'ai') },
      showPointMarks: S.settings.showPointMarks !== false,
      powerOn: !!S.settings.power, branches: branchFlagsJson(),
      multiMode: S.clicker.multiMode || 'sequence', intervalMs: Number(S.clicker.intervalMs) || 100, outputMode: S.clicker.outputMode || 'tap',
      points: HX.clickerPoints ? HX.clickerPoints() : [],
      returnToApp: S.macro.returnToApp !== false, pbSpeed: S.macro.speed || 1, pbLoops: S.macro.loops || 1,
      pbLoopForever: !!S.macro.loopForever, pbGap: S.macro.gapMs || 0,
      currentScriptId: R.editor.savedId || '', targetApp: targetAppOf(es),
      scripts: S.scripts.slice(0, 40).map(function (s) { return { id: s.id, name: s.name, targetApp: targetAppOf(s), events: s.events || [], duration: s.duration || 0 }; })
    };
    try { HX.native.setOverlayConfig(payload); } catch (e) {}
  };
  HX.playbackConfigJson = playbackConfigJson;
  function save() {
    global.HXStore.save(S);
    if (isNative()) {
      try {
        HX.native.setClickerConfig(clickerConfigJson());
        HX.native.setPlaybackScript(playbackConfigJson(HX.editorScript()));
      } catch (e) {}
      schedulePushOverlayConfig();
    }
  }
  HX.save = save;
  HX.t = t;
  HX.icon = UI.icon;
  HX.esc = UI.esc;
  HX.haptic = UI.haptic;
  HX.toast = UI.toast;
  HX.formatClock = E.formatClock;
  HX.formatDuration = E.formatDuration;
  HX.formatTimeAgo = UI.formatTimeAgo;
  HX.uid = UI.uid;

  function setPath(obj, path, val) {
    var parts = path.split('.'), cur = obj;
    for (var i = 0; i < parts.length - 1; i++) { cur = cur[parts[i]]; if (!cur) return; }
    cur[parts[parts.length - 1]] = val;
  }
  function getPath(obj, path) {
    var parts = path.split('.'), cur = obj;
    for (var i = 0; i < parts.length; i++) { if (cur === undefined || cur === null) return undefined; cur = cur[parts[i]]; }
    return cur;
  }
  HX.getPath = getPath;
  HX.setPath = setPath;

  HX.activeEngine = function () {
    if (R.rec.active) return 'rec';
    if (R.pb.active) return 'pb';
    if (R.clicker.running) return 'clicker';
    return null;
  };
  function anyRunning() { return !!HX.activeEngine(); }
  HX.ensureIdle = function () {
    if (HX.activeEngine()) { UI.toast(t('先停止当前任务，再开始新的操作'), 'err'); return false; }
    return true;
  };
  HX.requirePower = function () {
    if (!S.settings.power) { UI.toast(t('总开关已关闭 · 先打开右上角「总开关」'), 'err'); return false; }
    return true;
  };
  HX.branchOn = function (part) {
    if (part === 'unified') return !!S.settings.unifiedEnabled;
    var b = S.settings.branches || {};
    return b[part] !== false;
  };
  HX.canRun = function (part) { return !!S.settings.power && HX.branchOn(part); };
  HX.branchLabel = function (part) {
    return t(part === 'clicker' ? '连点支路' : (part === 'scripts' ? '脚本支路' : (part === 'unified' ? '统一触发支路' : '宏支路')));
  };
  HX.branchBlockedReason = function (part) {
    if (!S.settings.power) return t('总开关已关闭 · 先打开右上角「总开关」');
    return t('{0}已关闭 · 打开对应支路开关后再开始', HX.branchLabel(part));
  };
  HX.requireBranch = function (part, silent) {
    if (HX.canRun(part)) return true;
    if (!silent) UI.toast(HX.branchBlockedReason(part), 'err');
    return false;
  };
  function branchStateText(part) { return !HX.branchOn(part) ? t('支路已关闭') : (!S.settings.power ? t('总闸断') : t('支路已开启')); }
  function branchSubText(part) {
    if (!S.settings.power) return t('总开关已关闭 · 打开总开关后才能运行');
    return HX.branchOn(part) ? t('并联于总开关 · 独立控制本功能') : t('即使总开关开着也不会触发');
  }
  HX.branchStripHtml = function (part, id) {
    var on = HX.branchOn(part);
    return '<div class="branch-strip' + (on ? '' : ' off') + (S.settings.power ? '' : ' master-off') + '"' + (id ? ' id="' + id + '"' : '') + ' data-branch-strip="' + part + '">' +
      '<div class="branch-strip-main"><div class="branch-strip-title">' + UI.esc(HX.branchLabel(part)) + '<span class="branch-tag">' + UI.esc(branchStateText(part)) + '</span></div>' +
      '<div class="branch-strip-sub">' + UI.esc(branchSubText(part)) + '</div></div>' +
      '<button class="switch" type="button" role="switch" aria-checked="' + (on ? 'true' : 'false') + '" data-act="toggleBranch" data-branch="' + part + '" aria-label="' + UI.esc(HX.branchLabel(part)) + '"></button></div>';
  };
  HX.syncBranchStrip = function (part) {
    var el = UI.$('[data-branch-strip="' + part + '"]');
    if (!el) return;
    var on = HX.branchOn(part), mp = !!S.settings.power;
    el.classList.toggle('off', !on); el.classList.toggle('master-off', !mp);
    var sw = el.querySelector('.switch'); if (sw) sw.setAttribute('aria-checked', on ? 'true' : 'false');
    var tag = el.querySelector('.branch-tag');
    if (tag) {
      var txt = branchStateText(part);
      if (tag.textContent !== txt) { tag.textContent = txt; UI.pop(tag, 'pop', 280); }
    }
    var sub = el.querySelector('.branch-strip-sub'); if (sub) sub.textContent = branchSubText(part);
  };
  HX.setBranch = function (part, value) {
    var on = !!value;
    if (part !== 'unified' && part !== 'clicker' && part !== 'macro' && part !== 'scripts') return;
    if (part === 'unified') S.settings.unifiedEnabled = on;
    else { S.settings.branches = S.settings.branches || { clicker: true, macro: true, scripts: true }; S.settings.branches[part] = on; }
    save();
    if (isNative()) { try { HX.pushOverlayConfig(); } catch (e) {} }
    if (!on && part !== 'unified') {
      if (part === 'clicker' && R.clicker.running) HX.stopClicker();
      if (part === 'macro') {
        if (R.rec.active) HX.stopRecordingSave(true);
        if (R.pb.active && (R.pb.branch || 'macro') !== 'scripts') HX.stopPlayback();
      }
      if (part === 'scripts' && R.pb.active && R.pb.branch === 'scripts') HX.stopPlayback();
    }
    UI.haptic(8);
    syncShell();
    var page = HX.pages[HX.tab]; if (page && page.sync) page.sync();
    if (HX.floatBall && HX.floatBall.paint) { try { HX.floatBall.paint(); } catch (e) {} }
    if (part === 'unified') UI.toast(on ? t('统一触发已开启') : t('统一触发已关闭'), on ? 'ok' : 'info');
    else UI.toast(on ? t('{0}已开启', HX.branchLabel(part)) : t('{0}已关闭', HX.branchLabel(part)), on ? 'ok' : 'info');
  };

  /* ---------- 屏幕常亮 ---------- */
  function acquireWakeLock() {
    if (!S.settings.keepAwake || R.wakeLock) return;
    if (isNative()) {
      R.wakeLock = { native: true };
      try { HX.native.setKeepScreenOn(true); } catch (e) {}
      return;
    }
    if (!navigator.wakeLock) return;
    try {
      navigator.wakeLock.request('screen').then(function (lock) {
        if (!anyRunning()) { try { lock.release(); } catch (e) {} return; }
        R.wakeLock = lock;
        lock.addEventListener('release', function () { if (R.wakeLock === lock) R.wakeLock = null; });
      }).catch(function () {});
    } catch (e) {}
  }
  function releaseWakeLockIfIdle() {
    if (anyRunning() || !R.wakeLock) return;
    if (R.wakeLock.native) {
      try { HX.native.setKeepScreenOn(false); } catch (e) {}
      R.wakeLock = null;
      return;
    }
    try { R.wakeLock.release(); } catch (e) {}
    R.wakeLock = null;
  }

  /* ---------- 合成点击 / 视觉反馈 ---------- */
  HX.ripple = function (px, py, kind) {
    var el = doc.createElement('div');
    el.className = 'ripple' + (kind === 'rec' ? ' rec' : '');
    el.style.left = px + 'px'; el.style.top = py + 'px';
    doc.body.appendChild(el);
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 460);
  };
  HX.trail = function (x1, y1, x2, y2) {
    var dx = x2 - x1, dy = y2 - y1;
    var len = Math.max(8, Math.sqrt(dx * dx + dy * dy));
    var ang = Math.atan2(dy, dx) * 180 / Math.PI;
    var el = doc.createElement('div');
    el.className = 'trail';
    el.style.left = x1 + 'px'; el.style.top = (y1 - 1.5) + 'px';
    el.style.width = len + 'px';
    el.style.transform = 'rotate(' + ang + 'deg)';
    doc.body.appendChild(el);
    setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 520);
  };
  var BLOCK_SELECTOR = '#runDock, #batchBar, .sheet, .sheet-backdrop, #toastRoot, .hx-float-panel, .hx-float-ball, .hx-mini-bar, .pick-overlay';
  function syntheticPointer(el, type, px, py, down) {
    try {
      el.dispatchEvent(new PointerEvent(type, {
        bubbles: true, cancelable: true, composed: true, view: global,
        clientX: px, clientY: py, pointerId: 99, pointerType: 'touch', isPrimary: true,
        button: 0, buttons: down ? 1 : 0
      }));
    } catch (e) {}
  }
  HX.dispatchTapAt = function (px, py) {
    var el = doc.elementFromPoint(px, py);
    if (!el) return false;
    if (el.closest && el.closest(BLOCK_SELECTOR)) return false;
    syntheticPointer(el, 'pointerdown', px, py, true);
    syntheticPointer(el, 'pointerup', px, py, false);
    try { if (typeof el.click === 'function') el.click(); } catch (e) {}
    return true;
  };
  HX.dispatchHoldAt = function (px, py, holdMs) {
    var el = doc.elementFromPoint(px, py);
    if (!el) return;
    if (el.closest && el.closest(BLOCK_SELECTOR)) return;
    syntheticPointer(el, 'pointerdown', px, py, true);
    HX.ripple(px, py, 'tap');
    setTimeout(function () {
      syntheticPointer(el, 'pointerup', px, py, false);
      try { if (typeof el.click === 'function') el.click(); } catch (e) {}
    }, Math.min(4000, Math.max(40, holdMs)));
  };
  HX.dispatchSwipe = function (x1, y1, x2, y2, dur) {
    var el = doc.elementFromPoint(x1, y1);
    if (!el || (el.closest && el.closest(BLOCK_SELECTOR))) return;
    syntheticPointer(el, 'pointerdown', x1, y1, true);
    var steps = 4, stepMs = Math.max(20, Math.min(120, dur / steps));
    for (var i = 1; i <= steps; i++) {
      (function (i) {
        setTimeout(function () {
          var x = x1 + (x2 - x1) * i / steps, y = y1 + (y2 - y1) * i / steps;
          var target = doc.elementFromPoint(x, y) || el;
          syntheticPointer(target, i === steps ? 'pointerup' : 'pointermove', x, y, i !== steps);
        }, stepMs * i);
      })(i);
    }
  };

  /* ---------- 连点器运行时 ---------- */
  function clickerElapsed() {
    var c = R.clicker;
    if (!c.running) return c.elapsedMs || 0;
    if (c.phase === 'delay') return 0;
    if (c.paused) return c.pausedElapsed || 0;
    return Math.max(0, performance.now() - c.t0 - c.pausedTotal);
  }
  HX.clickerElapsed = clickerElapsed;
  function clickerScheduleNext() {
    var c = R.clicker, cfg = S.clicker;
    var elapsed = performance.now() - c.t0 - c.pausedTotal;
    var wait = E.clickIntervalMs({ intervalMs: cfg.intervalMs, rhythm: cfg.rhythm, jitter: cfg.jitter }, elapsed, Math.random);
    c.nextAt = performance.now() + wait;
    c.timer = setTimeout(clickerLoop, wait);
  }
  function ptsCountFor(cfg) { return (HX.clickerPoints ? HX.clickerPoints() : []).length || 1; }
  function clickerLoop() {
    var c = R.clicker;
    if (!c.running || c.paused || c.phase !== 'run') return;
    c.timer = null;
    var cfg = S.clicker;
    var pts = HX.clickerPoints ? HX.clickerPoints() : [];
    if (!pts.length) pts = [cfg.point || { x: 0.5, y: 0.5 }];
    if (c.pointCursor === undefined) c.pointCursor = 0;
    var mode = cfg.outputMode || 'tap';
    var fire = function (pt) {
      var px = pt.x * global.innerWidth, py = pt.y * global.innerHeight;
      HX.ripple(px, py, 'tap');
      if (mode === 'hold') HX.dispatchHoldAt(px, py, cfg.holdMs || 100);
      else if (mode === 'double') { HX.dispatchTapAt(px, py); setTimeout(function () { HX.dispatchTapAt(px, py); }, 70); }
      else HX.dispatchTapAt(px, py);
    };
    var multiCycles = Math.max(0, Math.round(Number(cfg.multiCycles) || 0));
    if (multiCycles > 0) {
      if (c.cyclesDone === undefined) c.cyclesDone = 0;
      if (cfg.multiMode === 'parallel') {
        pts.forEach(fire); c.count += pts.length; c.cyclesDone += 1;
      } else {
        var idx = (c.pointCursor || 0) % pts.length; fire(pts[idx]);
        var next = (idx + 1) % pts.length; c.pointCursor = next; cfg.lastPointIdx = next; c.count += 1;
        if (next === 0) c.cyclesDone += 1;
      }
      if (c.cyclesDone >= multiCycles) { clickerFinish(); return; }
    } else {
      if (cfg.multiMode === 'parallel') { pts.forEach(fire); c.count += pts.length; }
      else { var idx2 = (c.pointCursor || 0) % pts.length; fire(pts[idx2]); c.pointCursor = (idx2 + 1) % pts.length; cfg.lastPointIdx = c.pointCursor; c.count += 1; }
      if (cfg.repeat && c.count >= cfg.repeat) { clickerFinish(); return; }
    }
    clickerScheduleNext();
  }
  function clickerFinish() {
    var c = R.clicker;
    c.elapsedMs = clickerElapsed();
    c.running = false; c.paused = false; c.phase = 'idle';
    if (c.timer) { clearTimeout(c.timer); c.timer = null; }
    if (c.delayTimer) { clearTimeout(c.delayTimer); c.delayTimer = null; }
    if (c.tick) { clearInterval(c.tick); c.tick = null; }
    releaseWakeLockIfIdle();
    save(); HX.sync();
    UI.toast(t('连点完成 · 共 {0} 次', c.count), 'ok');
  }
  HX.startClicker = function (opts) {
    opts = opts || {};
    if (!HX.requireBranch('clicker', !!opts.silent)) return false;
    if (!HX.ensureIdle()) return false;
    if (isNative()) {
      if (!HX.native.accessibilityEnabled()) { UI.toast(t('需要先开启无障碍服务'), 'err'); HX.native.openAccessibilitySettings(); return false; }
      var ncfg = clickerConfigJson();
      HX.native.setClickerConfig(ncfg);
      var nc = R.clicker;
      nc.running = true; nc.paused = false; nc.count = 0; nc.cyclesDone = 0; nc.elapsedMs = 0; nc.phase = 'run'; nc.native = true;
      HX.native.startClicker(ncfg);
      UI.haptic(12); acquireWakeLock(); HX.sync();
      return true;
    }
    var c = R.clicker;
    var cfg = S.clicker;
    if (cfg.posMode === 'fixed' && !cfg.point) cfg.point = { x: 0.5, y: 0.5 };
    c.running = true; c.paused = false; c.count = 0; c.cyclesDone = 0; c.elapsedMs = 0; c.pausedElapsed = 0; c.pausedTotal = 0;
    c.pointCursor = cfg.multiResume ? (Number(cfg.lastPointIdx) || 0) % (ptsCountFor(cfg) || 1) : 0;
    c.phase = 'delay'; c.delayLeft = Math.max(0, Number(cfg.delayMs) || 0); c.delayStart = performance.now();
    UI.haptic(12);
    acquireWakeLock();
    c.tick = setInterval(function () { if (HX.tab === 'clicker' || HX.tab === 'scripts') HX.sync(); else { syncDock(); syncShell(); } }, 120);
    if (c.delayLeft > 0) {
      c.delayTimer = setTimeout(function () {
        c.delayTimer = null;
        if (!c.running || c.paused) return;
        c.phase = 'run'; c.t0 = performance.now(); c.pausedTotal = 0;
        clickerLoop();
      }, c.delayLeft);
    } else {
      c.phase = 'run'; c.t0 = performance.now(); c.pausedTotal = 0;
      clickerLoop();
    }
    HX.sync();
  };
  HX.pauseClicker = function () {
    var c = R.clicker;
    if (!c.running || c.paused) return;
    if (isNative() && c.native) { c.paused = true; HX.native.pauseClicker(); HX.sync(); return; }
    c.paused = true;
    if (c.phase === 'delay') {
      if (c.delayTimer) { clearTimeout(c.delayTimer); c.delayTimer = null; }
      c.delayLeft = Math.max(0, c.delayLeft - (performance.now() - c.delayStart));
    } else {
      c.pausedElapsed = performance.now() - c.t0 - c.pausedTotal;
      c.pausedAt = performance.now();
      c.remaining = Math.max(0, c.nextAt - performance.now());
      if (c.timer) { clearTimeout(c.timer); c.timer = null; }
    }
    HX.sync();
  };
  HX.resumeClicker = function () {
    var c = R.clicker;
    if (!c.running || !c.paused) return;
    if (!HX.requireBranch('clicker')) return;
    if (isNative() && c.native) { c.paused = false; HX.native.resumeClicker(); HX.sync(); return; }
    c.paused = false;
    if (c.phase === 'delay') {
      c.delayStart = performance.now();
      c.delayTimer = setTimeout(function () {
        c.delayTimer = null;
        if (!c.running || c.paused) return;
        c.phase = 'run'; c.t0 = performance.now(); c.pausedTotal = 0;
        clickerLoop();
      }, c.delayLeft);
    } else {
      c.pausedTotal += performance.now() - c.pausedAt;
      c.timer = setTimeout(clickerLoop, c.remaining || 0);
    }
    HX.sync();
  };
  HX.stopClicker = function () {
    var c = R.clicker;
    if (!c.running) return;
    if (isNative() && c.native) {
      HX.native.stopClicker();
      c.running = false; c.paused = false; c.phase = 'idle'; c.native = false;
      releaseWakeLockIfIdle(); HX.sync();
      return;
    }
    c.elapsedMs = clickerElapsed();
    c.running = false; c.paused = false; c.phase = 'idle';
    if (c.timer) { clearTimeout(c.timer); c.timer = null; }
    if (c.delayTimer) { clearTimeout(c.delayTimer); c.delayTimer = null; }
    if (c.tick) { clearInterval(c.tick); c.tick = null; }
    releaseWakeLockIfIdle();
    save(); HX.sync();
  };
  HX.toggleClickerPause = function () { if (R.clicker.paused) HX.resumeClicker(); else HX.pauseClicker(); };

  /* ---------- 录制运行时 ---------- */
  function recExcluded(target) {
    return !!(target && target.closest && target.closest('.appbar, .tabbar, .rail, #runDock, #batchBar, .sheet, .sheet-backdrop, #toastRoot, [data-norecord]'));
  }
  function recDown(e) {
    var r = R.rec;
    if (!r.active) return;
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (recExcluded(e.target)) return;
    if (r.down) return;
    r.down = { id: e.pointerId, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, t0: performance.now() - r.startAt, moved: false };
  }
  function recMove(e) {
    var d = R.rec.down;
    if (!d || e.pointerId !== d.id) return;
    d.x = e.clientX; d.y = e.clientY;
    if (!d.moved) {
      var dx = e.clientX - d.x0, dy = e.clientY - d.y0;
      if (dx * dx + dy * dy > 100) d.moved = true;
    }
  }
  function recUp(e) {
    var r = R.rec, d = r.down;
    if (!d || e.pointerId !== d.id) return;
    r.down = null;
    // 触摸抬起时最后一次 pointermove 可能被合并，用 pointerup 的落点补齐终点
    if (e.type === 'pointerup' && (e.clientX || e.clientY)) {
      d.x = e.clientX; d.y = e.clientY;
      var mdx = d.x - d.x0, mdy = d.y - d.y0;
      if (mdx * mdx + mdy * mdy > 100) d.moved = true;
    }
    var now = performance.now();
    var dur = Math.max(0, Math.round(now - r.startAt - d.t0));
    var W = global.innerWidth, H = global.innerHeight;
    var ev = null;
    if (d.moved) {
      if (e.type === 'pointercancel') { /* 滚动接管时也按最后位置记一条滑动 */ }
      if (!S.macro.recordSwipes) return;
      ev = { type: 'swipe', at: Math.round(d.t0), x1: E.round(E.clamp(d.x0 / W, 0, 1), 4), y1: E.round(E.clamp(d.y0 / H, 0, 1), 4), x2: E.round(E.clamp(d.x / W, 0, 1), 4), y2: E.round(E.clamp(d.y / H, 0, 1), 4), dur: Math.max(20, dur) };
    } else {
      if (e.type === 'pointercancel') return;
      ev = { type: 'tap', at: Math.round(d.t0), x: E.round(E.clamp(d.x0 / W, 0, 1), 4), y: E.round(E.clamp(d.y0 / H, 0, 1), 4) };
      if (dur >= 400) ev.hold = dur;
    }
    r.events.push(ev);
    r.events.sort(function (a, b) { return a.at - b.at; });
    if (HX.tab === 'macro') { HX.pages.macro.renderEvents(); HX.sync(); }
    else HX.sync();
  }
  HX.startRecording = function (opts) {
    opts = opts || {};
    if (!HX.requireBranch('macro', !!opts.silent)) return false;
    if (!HX.ensureIdle()) return false;
    if (isNative()) {
      if (!HX.native.accessibilityEnabled()) { UI.toast(t('需要先开启无障碍服务'), 'err'); HX.native.openAccessibilitySettings(); return false; }
      var nr = R.rec;
      nr.silentStop = false;
      nr.active = true; nr.native = true; nr.events = []; nr.startAt = performance.now(); nr.elapsedMs = 0;
      HX.native.startRecord();
      UI.haptic(12); acquireWakeLock(); HX.sync();
      UI.toast(t('开始录制 · 在任意界面点击或滑动，完成后点「停止并保存」'), 'ok');
      return;
    }
    var r = R.rec;
    r.silentStop = false;
    r.active = true; r.startAt = performance.now(); r.events = []; r.down = null; r.elapsedMs = 0;
    r.meta = { source: 'record', tabId: HX.tab, pageUrl: location.pathname + location.search + location.hash, scrollX: global.scrollX || 0, scrollY: global.scrollY || 0 };
    doc.addEventListener('pointerdown', recDown, true);
    doc.addEventListener('pointermove', recMove, true);
    doc.addEventListener('pointerup', recUp, true);
    doc.addEventListener('pointercancel', recUp, true);
    r.tick = setInterval(function () { r.elapsedMs = performance.now() - r.startAt; if (HX.tab === 'macro') HX.sync(); else { syncDock(); syncShell(); } }, 150);
    UI.haptic(12);
    acquireWakeLock();
    if (HX.tab !== 'macro') HX.go('macro'); else { HX.pages.macro.renderEvents(); HX.sync(); }
    UI.toast(t('开始录制 · 在页面上点击或滑动，完成后点「停止并保存」'), 'ok');
  };
  function recCleanup() {
    var r = R.rec;
    r.active = false;
    r.down = null;
    doc.removeEventListener('pointerdown', recDown, true);
    doc.removeEventListener('pointermove', recMove, true);
    doc.removeEventListener('pointerup', recUp, true);
    doc.removeEventListener('pointercancel', recUp, true);
    if (r.tick) { clearInterval(r.tick); r.tick = null; }
    releaseWakeLockIfIdle();
  }
  function keepRecordingDraft(events, duration, meta) {
    R.editor = { events: events.slice(), duration: duration, name: HX.defaultScriptName(), savedId: null, origin: 'record' };
    R.editor.meta = meta || { source: 'record' };
    S.macro.currentId = null;
    save();
    if (HX.tab === 'macro' && HX.pages.macro && HX.pages.macro.renderEvents) HX.pages.macro.renderEvents();
    HX.sync();
    UI.toast(t('已停止录制，内容已保留为草稿'), 'ok');
  }
  HX.stopRecordingSave = function (silent) {
    var r = R.rec;
    if (!r.active) return;
    if (isNative() && r.native) {
      if (silent) {
        r.silentStop = true;
        if (!HX.native.stopRecordSilent || !HX.native.stopRecordSilent(true)) HX.native.stopRecord(false);
        return;
      }
      r.silentStop = false;
      HX.native.stopRecord(true); return;
    }
    r.elapsedMs = performance.now() - r.startAt;
    recCleanup();
    if (!r.events.length) { r.events = []; HX.sync(); if (!silent) UI.toast(t('这次没有抓到任何操作，检查一下录制范围'), 'err'); return; }
    var events = r.events.slice();
    var duration = E.scriptDuration(events), meta = r.meta || { source: 'record' };
    r.events = [];
    if (silent) { keepRecordingDraft(events, duration, meta); return; }
    HX.pages.macro.openSaveSheet(events, duration, meta);
  };
  HX.cancelRecording = function () {
    var r = R.rec;
    if (!r.active) return;
    r.silentStop = false;
    if (isNative() && r.native) { HX.native.stopRecord(false); return; }
    recCleanup();
    r.events = [];
    if (HX.tab === 'macro') { HX.pages.macro.renderEvents(); }
    HX.sync();
    UI.toast(t('已取消录制'));
  };

  /* ---------- 回放运行时 ---------- */
  function pbStageShow() {
    pbStageHide();
    var el = doc.createElement('div');
    el.className = 'pb-stage';
    el.id = 'pbStage';
    el.innerHTML = '<div class="pb-stage-tag">' + UI.icon('play') + '<span>' + UI.esc(t('回放舞台 · 手势回放中')) + '</span></div>';
    doc.body.appendChild(el);
    R.pb.overlay = el;
  }
  function pbStageHide() {
    var el = R.pb.overlay || UI.$('#pbStage');
    if (el && el.parentNode) el.parentNode.removeChild(el);
    R.pb.overlay = null;
  }
  HX.pbStageHide = pbStageHide;
  function pbDispatch(ev) {
    var W = global.innerWidth, H = global.innerHeight;
    var speed = E.clamp(S.macro.speed || 1, 0.1, 20);
    var stage = R.pb.stage; // 回放舞台：只重放手势，不触发界面控件
    if (ev.type === 'tap') {
      var px = ev.x * W, py = ev.y * H;
      if (ev.hold && ev.hold > 0) {
        HX.ripple(px, py, 'tap');
        if (!stage) HX.dispatchHoldAt(px, py, ev.hold / speed);
      } else {
        HX.ripple(px, py, 'tap');
        if (!stage) HX.dispatchTapAt(px, py);
      }
    } else if (ev.type === 'swipe') {
      var x1 = ev.x1 * W, y1 = ev.y1 * H, x2 = ev.x2 * W, y2 = ev.y2 * H;
      HX.trail(x1, y1, x2, y2);
      if (!stage) HX.dispatchSwipe(x1, y1, x2, y2, (ev.dur || 300) / speed);
    }
  }
  function savePbCheckpoint() {
    var pb = R.pb;
    var idx = Number(pb.idx) || 0, total = Number(pb.total) || 0;
    if (idx <= 0 || (total > 0 && idx >= total)) { S.macro.checkpoint = null; save(); return; }
    S.macro.checkpoint = {
      scriptId: (pb.script && pb.script.id && pb.script.id !== '__draft__') ? pb.script.id : (S.macro.currentId || null),
      name: pb.name || (pb.script && pb.script.name) || '', idx: idx, loop: pb.loop || 0, ts: Date.now(), branch: pb.branch || 'macro',
      events: (!pb.script || !pb.script.id || pb.script.id === '__draft__') ? (pb.script ? pb.script.events : []) : null
    };
    save();
  }
  HX.hasCheckpoint = function () { var cp = S.macro.checkpoint; return !!(cp && cp.idx > 0 && (cp.events || HX.findScript(cp.scriptId) || R.editor.events.length)); };

  HX.startPlayback = function (script, source, opts) {
    opts = opts || {};
    var branch = opts.branch || (source === 'scripts' ? 'scripts' : 'macro');
    if (!HX.requireBranch(branch, !!opts.silent)) return false;
    if (!HX.ensureIdle()) return false;
    if (!script || !script.events || !script.events.length) { UI.toast(t('这条录制没有事件'), 'err'); return false; }
    var fromIndex = Math.max(0, Math.min(script.events.length - 1, Number(opts.fromIndex) || 0));
    var fromLoop = Math.max(0, Number(opts.fromLoop) || 0);
    if (isNative()) {
      if (!HX.native.accessibilityEnabled()) { UI.toast(t('需要先开启无障碍服务'), 'err'); HX.native.openAccessibilitySettings(); return false; }
      var npb = R.pb;
      npb.active = true; npb.paused = false; npb.script = script; npb.source = source || 'macro'; npb.branch = branch;
      npb.idx = fromIndex; npb.total = script.events.length; npb.loop = fromLoop; npb.name = script.name || t('未命名');
      npb.stage = false; npb.native = true; npb.timeline = null;
      pbStageHide();
      var pcfg = playbackConfigJson(script, { fromIndex: fromIndex, fromLoop: fromLoop, returnToApp: opts.returnToApp, branch: branch });
      HX.native.setPlaybackScript(pcfg);
      HX.native.startPlayback(pcfg);
      UI.haptic(12); acquireWakeLock(); HX.sync();
      return true;
    }
    // 浏览器：先切回录制时的标签页（等同电脑端切回录制窗口），再恢复滚动位置直接在真实页面回放
    if (script.meta && script.meta.tabId && HX.tab !== script.meta.tabId && HX.pages[script.meta.tabId]) {
      try { HX.go(script.meta.tabId); } catch (e) {}
    }
    if (script.meta && script.meta.scrollY !== undefined && script.meta.scrollY !== null && (!script.meta.pageUrl || script.meta.pageUrl === (location.pathname + location.search + location.hash))) {
      try { global.scrollTo(Number(script.meta.scrollX) || 0, Number(script.meta.scrollY) || 0); } catch (e) {}
    }
    var pb = R.pb;
    pb.active = true; pb.paused = false; pb.script = script; pb.source = source || 'macro'; pb.branch = branch;
    pb.idx = fromIndex; pb.total = script.events.length; pb.loop = fromLoop; pb.name = script.name || t('未命名');
    pb.stage = opts.realUi ? false : !S.macro.tapUi;
    if (pb.stage) pbStageShow(); else pbStageHide();
    var tl = new E.Timeline({
      events: script.events, speed: S.macro.speed, loops: S.macro.loopForever ? 1 : S.macro.loops,
      loopForever: S.macro.loopForever, gapMs: S.macro.gapMs, trimStart: S.macro.trimStart, startIndex: fromIndex, startLoop: fromLoop,
      onEvent: function (ev) { pbDispatch(ev); },
      onProgress: function (p) { pb.idx = p.idx; pb.total = p.total; pb.loop = p.loop; HX.sync(); },
      onLoop: function (loop) { pb.loop = loop; },
      onDone: function () { pbFinish(); }
    });
    pb.timeline = tl;
    UI.haptic(12);
    acquireWakeLock();
    tl.start();
    HX.sync();
    return true;
  };

  // 接着上次：暂停态直接继续；已停止/急停则从保存的断点位置继续（和电脑端断点续接一致）
  HX.continueLastPlayback = function (opts) {
    opts = opts || {};
    var cp0 = S.macro.checkpoint;
    var branch = opts.branch || (cp0 && cp0.branch) || 'macro';
    if (!HX.requireBranch(branch, !!opts.silent)) return false;
    if (R.pb.active && R.pb.paused) { HX.resumePlayback(); return true; }
    if (R.pb.active) return false;
    var cp = cp0, script = null;
    if (cp) {
      if (cp.scriptId) script = HX.findScript(cp.scriptId);
      if (!script && cp.events && cp.events.length) script = { id: '__cp__', name: cp.name || t('断点回放'), events: cp.events };
    }
    if (!script || !script.events || !script.events.length) {
      script = HX.editorScript();
      if (!script.events.length) { UI.toast(t('还没有可回放的脚本'), 'err'); return false; }
      return HX.startPlayback(script, 'resume', { returnToApp: opts.returnToApp, branch: branch, silent: opts.silent });
    }
    var idx = cp ? cp.idx : 0;
    if (idx >= script.events.length) idx = 0;
    if (idx > 0) UI.toast(t('从第 {0} 条接着回放', idx + 1), 'ok');
    return HX.startPlayback(script, 'resume', { fromIndex: idx, fromLoop: cp ? cp.loop || 0 : 0, returnToApp: opts.returnToApp, branch: branch, silent: opts.silent });
  };

  // 去录制时的页面回放：原生切回录制的 App（运行中的任务直接置顶不重启动）；浏览器回到原页面滚动位置点真实控件
  HX.playOnOrigin = function (script, opts) {
    opts = opts || {};
    var branch = opts.branch || 'macro';
    if (!HX.requireBranch(branch)) return false;
    if (!script) { script = HX.editorScript(); }
    if (!script || !script.events || !script.events.length) { UI.toast(t('先选一个脚本，或录一段'), 'err'); return false; }
    if (isNative()) {
      var ok = HX.startPlayback(script, 'origin', { returnToApp: true, branch: branch });
      if (ok) UI.toast(t('正在回到录制时的页面回放'), 'ok');
      return ok;
    }
    var meta = script.meta || {}, curUrl = location.pathname + location.search + location.hash;
    if (meta.pageUrl && meta.pageUrl !== curUrl) {
      UI.confirmSheet({ title: t('回到录制页面回放'), message: t('这条脚本录制在另一个页面，现在跳过去并直接回放？'), okText: t('去回放') }).then(function (ok) {
        if (!ok) return;
        try { sessionStorage.setItem('huxuh_autoplay', JSON.stringify({ scriptId: script.id, ts: Date.now(), branch: branch })); } catch (e) {}
        location.href = meta.pageUrl;
      });
      return false;
    }
    try { global.scrollTo(Number(meta.scrollX) || 0, Number(meta.scrollY) || 0); } catch (e) {}
    var ok2 = HX.startPlayback(script, 'origin', { realUi: true, returnToApp: true, branch: branch });
    if (ok2) UI.toast(t('已在录制页面直接回放'), 'ok');
    return ok2;
  };
  function pbFinish() {
    var pb = R.pb;
    if (!pb.active) return;
    pb.active = false; pb.paused = false; pb.timeline = null; pb.script = null;
    S.macro.checkpoint = null;
    pbStageHide();
    releaseWakeLockIfIdle();
    save(); HX.sync();
    UI.toast(t('回放完成'), 'ok');
  }
  HX.pausePlayback = function () {
    var pb = R.pb;
    if (!pb.active || pb.paused) return;
    if (isNative() && pb.native) { pb.paused = true; HX.native.pausePlayback(); savePbCheckpoint(); HX.sync(); return; }
    if (!pb.timeline) return;
    pb.timeline.pause(); pb.paused = true; savePbCheckpoint(); HX.sync();
  };
  HX.resumePlayback = function () {
    var pb = R.pb;
    if (!pb.active || !pb.paused) return;
    if (!HX.requireBranch(pb.branch || 'macro')) return;
    if (isNative() && pb.native) { pb.paused = false; HX.native.resumePlayback(); HX.sync(); return; }
    if (!pb.timeline) return;
    pb.timeline.resume(); pb.paused = false; HX.sync();
  };
  HX.stopPlayback = function () {
    var pb = R.pb;
    if (!pb.active) return;
    savePbCheckpoint();
    if (isNative() && pb.native) {
      HX.native.stopPlayback();
      pb.active = false; pb.paused = false; pb.native = false; pb.script = null; pb.timeline = null;
      pbStageHide(); releaseWakeLockIfIdle(); HX.sync();
      return;
    }
    if (pb.timeline) pb.timeline.stop();
    pb.active = false; pb.paused = false; pb.timeline = null; pb.script = null;
    pbStageHide();
    releaseWakeLockIfIdle();
    HX.sync();
  };
  HX.togglePlaybackPause = function () { if (R.pb.paused) HX.resumePlayback(); else HX.pausePlayback(); };

  /* ---------- 编辑器（当前脚本 / 未保存草稿） ---------- */
  HX.setEditorFromScript = function (script, silent) {
    if (!script) { HX.clearEditor(silent); return; }
    R.editor = {
      events: JSON.parse(JSON.stringify(script.events || [])),
      duration: E.scriptDuration(script.events || []),
      name: script.name, savedId: script.id, origin: 'script'
    };
    S.macro.currentId = script.id;
    save();
    R.expandedEvents = false;
    if (!silent && HX.tab === 'macro') { HX.pages.macro.renderEvents(); HX.sync(); }
  };
  HX.clearEditor = function (silent) {
    R.editor = { events: [], duration: 0, name: '', savedId: null, origin: null };
    S.macro.currentId = null;
    save();
    R.expandedEvents = false;
    if (!silent && HX.tab === 'macro') { HX.pages.macro.renderEvents(); HX.sync(); }
  };
  HX.editorScript = function () {
    var ed = R.editor;
    return { id: ed.savedId || '__draft__', name: ed.name || t('未保存的录制'), events: ed.events, duration: ed.duration || E.scriptDuration(ed.events) };
  };
  HX.createScript = function (opts) {
    var now = new Date().toISOString();
    var script = {
      id: UI.uid(), name: String(opts.name || '').trim().slice(0, 40) || t('未命名'),
      app: (opts.app || (opts.meta && opts.meta.pkg) || 'huXuh 手机版'), created: now, duration: E.scriptDuration(opts.events || []),
      events: JSON.parse(JSON.stringify(opts.events || [])), meta: opts.meta || { source: 'record' }
    };
    S.scripts.unshift(script);
    save();
    return script;
  };
  HX.findScript = function (id) {
    for (var i = 0; i < S.scripts.length; i++) if (S.scripts[i].id === id) return S.scripts[i];
    return null;
  };
  HX.defaultScriptName = function () {
    var d = new Date();
    var base = t('录制') + ' ' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
    return base;
  };

  /* ---------- 外壳渲染 ---------- */
  function pageLabel(id) {
    for (var i = 0; i < HX.tabs.length; i++) if (HX.tabs[i].id === id) return t(HX.tabs[i].label);
    return '';
  }
  HX.pageLabel = pageLabel;
  function statusInfo() {
    if (R.rec.active) return { state: 'rec', text: t('录制中') };
    if (R.pb.active) return { state: R.pb.paused ? 'pause' : 'run', text: R.pb.paused ? t('已暂停') : t('回放中') };
    if (R.clicker.running) return { state: R.clicker.paused ? 'pause' : 'run', text: R.clicker.paused ? t('已暂停') : t('连点中') };
    return { state: 'idle', text: t('就绪') };
  }
  function navHTML(cls) {
    var html = '';
    HX.tabs.forEach(function (tab) {
      html += '<button class="' + cls + (HX.tab === tab.id ? ' active' : '') + '" type="button" data-act="go" data-tab="' + tab.id + '" aria-label="' + UI.esc(t(tab.label)) + '">' + UI.icon(tab.icon) + '<span>' + UI.esc(t(tab.label)) + '</span></button>';
    });
    return html;
  }
  function renderShell() {
    var appbar = UI.$('#appbar'), rail = UI.$('#rail'), tabbar = UI.$('#tabbar');
    appbar.innerHTML =
      '<div class="brand"><img class="brand-photo" src="assets/logo.jpg" alt=""><span class="brand-word">huXuh</span></div>' +
      '<span class="appbar-title" id="appbarTitle"></span>' +
      '<div class="appbar-right">' +
        '<span class="readout" id="statusChip" data-state="idle"><span class="led" id="statusLed"></span><span id="statusText"></span></span>' +
        '<button class="estop-btn" id="estopBtn" type="button" data-act="estop" aria-label="' + UI.esc(t('急停')) + '" title="' + UI.esc(t('急停')) + '">' + UI.icon('stop') + '</button>' +
        '<button class="power-toggle" id="powerPill" type="button" role="switch" aria-checked="true" data-act="togglePower"><span class="label">' + UI.esc(t('总开关')) + '</span><span class="track"></span></button>' +
      '</div>';
    rail.innerHTML =
      '<div class="rail-brand"><img class="brand-photo" src="assets/logo.jpg" alt=""><span class="brand-word">huXuh</span></div>' +
      '<nav class="rail-nav">' + navHTML('rail-item') + '</nav>' +
      '<div class="rail-foot">' +
        '<button class="power-toggle on" id="railPower" type="button" role="switch" aria-checked="true" data-act="togglePower"><span class="label">' + UI.esc(t('总开关')) + '</span><span class="track"></span></button>' +
        '<span class="rail-ver">v' + VERSION + '</span>' +
      '</div>';
    tabbar.innerHTML = navHTML('tab');
    rail.setAttribute('aria-label', t('侧边导航'));
    tabbar.setAttribute('aria-label', t('主导航'));
    syncShell();
  }
  function syncShell() {
    var st = statusInfo();
    var chip = UI.$('#statusChip');
    if (chip) { chip.setAttribute('data-state', st.state); var stx = UI.$('#statusText'); if (stx) stx.textContent = st.text; var led = UI.$('#statusLed'); if (led) led.className = 'led' + (st.state === 'idle' ? '' : ' ' + st.state); }
    var eb = UI.$('#estopBtn'); if (eb) eb.classList.toggle('show', !!HX.activeEngine());
    var on = !!S.settings.power;
    ['#powerPill', '#railPower'].forEach(function (sel) {
      var el = UI.$(sel); if (!el) return;
      el.setAttribute('aria-checked', on ? 'true' : 'false');
      el.classList.toggle('on', on); el.classList.toggle('off', !on);
    });
    UI.$$('.rail-item, .tab').forEach(function (el) {
      el.classList.toggle('active', el.getAttribute('data-tab') === HX.tab);
    });
    var title = UI.$('#appbarTitle'); if (title) title.textContent = pageLabel(HX.tab);
  }
  HX.syncShell = syncShell;

  /* ---------- 运行浮条 ---------- */
  function buildDock(dock, mode) {
    if (!mode) { dock.innerHTML = ''; return; }
    var info = '<span class="dock-dot"></span><div class="dock-info"><div class="dock-title" id="dockTitle"></div><div class="dock-sub" id="dockSub"></div></div>';
    if (mode === 'rec') {
      dock.innerHTML = info +
        '<button class="btn btn-danger btn-sm" type="button" data-act="recSave" id="dockStop">' + UI.esc(t('停止并保存')) + '</button>' +
        '<button class="icon-btn" type="button" data-act="recCancel" aria-label="' + UI.esc(t('取消')) + '">' + UI.icon('x') + '</button>';
    } else if (mode === 'pb') {
      dock.innerHTML = info +
        '<button class="icon-btn" type="button" data-act="pbToggle" id="dockToggle" aria-label="' + UI.esc(t('暂停')) + '"></button>' +
        '<button class="btn btn-danger btn-sm" type="button" data-act="pbStop" id="dockStop">' + UI.esc(t('停止')) + '</button>';
    } else {
      dock.innerHTML = info +
        '<button class="icon-btn" type="button" data-act="clickerTogglePause" id="dockToggle" aria-label="' + UI.esc(t('暂停')) + '"></button>' +
        '<button class="btn btn-danger btn-sm" type="button" data-act="clickerStop" id="dockStop">' + UI.esc(t('停止')) + '</button>';
    }
  }
  function syncDock() {
    var dock = UI.$('#runDock');
    if (!dock) return;
    var mode = R.rec.active ? 'rec' : (R.pb.active ? 'pb' : (R.clicker.running ? 'clicker' : ''));
    if (dock.getAttribute('data-mode') !== mode) { dock.setAttribute('data-mode', mode); buildDock(dock, mode); }
    if (!mode) { dock.className = 'run-dock'; return; }
    var paused = (mode === 'pb' && R.pb.paused) || (mode === 'clicker' && R.clicker.paused);
    dock.className = 'run-dock show' + (mode === 'rec' ? ' rec' : (paused ? ' pause' : ''));
    var titleEl = UI.$('#dockTitle', dock), subEl = UI.$('#dockSub', dock);
    if (mode === 'rec') {
      if (titleEl) titleEl.textContent = t('正在录制');
      if (subEl) subEl.textContent = t('{0} 条事件 · {1}', R.rec.events.length, E.formatClock(R.rec.elapsedMs || 0));
    } else if (mode === 'pb') {
      if (titleEl) titleEl.textContent = (R.pb.paused ? t('已暂停 · {0}', R.pb.name) : t('回放中 · {0}', R.pb.name));
      if (subEl) subEl.textContent = t('{0}/{1} 条 · 第 {2} 轮', R.pb.idx, R.pb.total, (R.pb.loop || 0) + 1);
      var tg = UI.$('#dockToggle', dock); if (tg) { tg.innerHTML = UI.icon(R.pb.paused ? 'play' : 'pause'); tg.setAttribute('aria-label', R.pb.paused ? t('继续') : t('暂停')); }
    } else {
      if (titleEl) titleEl.textContent = R.clicker.paused ? t('连点已暂停') : t('连点中 · 已点击 {0} 次', R.clicker.count);
      if (subEl) subEl.textContent = t('间隔 {0} ms · {1}', Math.round(S.clicker.intervalMs), E.formatClock(clickerElapsed()));
      var tg2 = UI.$('#dockToggle', dock); if (tg2) { tg2.innerHTML = UI.icon(R.clicker.paused ? 'play' : 'pause'); tg2.setAttribute('aria-label', R.clicker.paused ? t('继续') : t('暂停')); }
    }
  }
  HX.syncDock = syncDock;

  /* ---------- 路由 ---------- */
  HX._cleanups = [];
  HX.onCleanup = function (fn) { HX._cleanups.push(fn); };
  function renderView() {
    var view = UI.$('#view');
    var page = HX.pages[HX.tab];
    if (!page) return;
    for (var ci = 0; ci < HX._cleanups.length; ci++) { try { HX._cleanups[ci](); } catch (e) {} }
    HX._cleanups = [];
    view.innerHTML = '<section class="page" data-page="' + HX.tab + '">' + page.render() + '</section>';
    if (page.mount) { try { page.mount(); } catch (e) { console.error(e); } }
    if (page.sync) { try { page.sync(); } catch (e) { console.error(e); } }
    syncDock();
  }
  HX.renderView = renderView;
  HX.go = function (tab) {
    if (!HX.pages[tab]) return;
    if (tab !== 'scripts') { R.pick = false; if (R.batch) { R.batch = false; R.selected = {}; } }
    HX.tab = tab;
    renderView();
    syncShell();
    syncBatchBar();
    try { global.scrollTo(0, 0); } catch (e) {}
  };
  HX.sync = function () {
    syncShell();
    syncDock();
    syncBatchBar();
    var page = HX.pages[HX.tab];
    if (page && page.sync) { try { page.sync(); } catch (e) {} }
  };
  function syncBatchBar() {
    var bar = UI.$('#batchBar');
    if (!bar) return;
    if (HX.tab !== 'scripts' || !R.batch) { bar.className = 'batch-bar'; bar.innerHTML = ''; return; }
    var ids = Object.keys(R.selected).filter(function (id) { return R.selected[id]; });
    var allIds = HX.pages.scripts.filteredIds ? HX.pages.scripts.filteredIds() : [];
    var allOn = allIds.length > 0 && allIds.every(function (id) { return R.selected[id]; });
    bar.className = 'batch-bar show';
    bar.innerHTML =
      '<span class="batch-count">' + UI.esc(t('已选 {0} 条', ids.length)) + '</span>' +
      '<button class="btn btn-soft btn-sm" type="button" data-act="batchAll">' + UI.esc(allOn ? t('取消全选') : t('全选')) + '</button>' +
      '<button class="btn btn-soft btn-sm" type="button" data-act="batchExport"' + (ids.length ? '' : ' disabled') + '>' + UI.esc(t('导出')) + '</button>' +
      '<button class="btn btn-danger-ghost btn-sm" type="button" data-act="batchDelete"' + (ids.length ? '' : ' disabled') + '>' + UI.esc(t('删除')) + '</button>';
  }
  HX.syncBatchBar = syncBatchBar;

  /* ---------- 主题 / 语言 / 设备 ---------- */
  HX.applySettings = function () {
    UI.applyTheme(S.settings.theme);
    global.HX_I18N.setLang(S.settings.lang || 'zh');
    doc.documentElement.lang = S.settings.lang === 'en' ? 'en' : 'zh-CN';
    UI.applyDeviceAttrs();
    doc.documentElement.classList.toggle('no-anim', S.settings.animations === false);
    HX.applyWallpaper();
    doc.title = S.settings.lang === 'en' ? 'huXuh\'s Macro · Mobile' : 'huXuh\'s Macro · 手机版';
    var rail = UI.$('#rail'), tabbar = UI.$('#tabbar');
    if (rail) rail.setAttribute('aria-label', t('侧边导航'));
    if (tabbar) tabbar.setAttribute('aria-label', t('主导航'));
  };
  HX.setTheme = function (key) {
    S.settings.theme = key; save(); UI.applyTheme(key);
    if (HX.tab === 'settings') renderView();
    UI.haptic(6);
  };
  HX.setLang = function (lang) {
    S.settings.lang = lang === 'en' ? 'en' : 'zh'; save();
    global.HX_I18N.setLang(S.settings.lang);
    doc.documentElement.lang = S.settings.lang === 'en' ? 'en' : 'zh-CN';
    doc.title = S.settings.lang === 'en' ? 'huXuh\'s Macro · Mobile' : 'huXuh\'s Macro · 手机版';
    renderShell(); renderView(); syncShell(); syncBatchBar();
    UI.toast(t('界面语言已切换'));
  };
  HX.togglePower = function () {
    S.settings.power = !S.settings.power;
    if (!S.settings.power) {
      if (R.clicker.running) HX.stopClicker();
      if (R.pb.active) HX.stopPlayback();
      if (R.rec.active) HX.stopRecordingSave(true);
      if (isNative()) { try { if (HX.native.stopAll) HX.native.stopAll(); } catch (e) {} }
    }
    save();
    if (isNative()) { try { HX.pushOverlayConfig(); } catch (e) {} }
    UI.haptic(8);
    syncShell();
    var page = HX.pages[HX.tab]; if (page && page.sync) page.sync();
    if (HX.floatBall && HX.floatBall.paint) { try { HX.floatBall.paint(); } catch (e) {} }
    UI.toast(S.settings.power ? t('总开关已开启') : t('总开关已关闭，全部任务已停止'), S.settings.power ? 'ok' : 'info');
  };
  var onViewportChange = UI.debounce(function () {
    UI.applyDeviceAttrs();
    if (isNative()) { try { HX.native.setClickerConfig(clickerConfigJson()); } catch (e) {} }
    if (HX.tab === 'settings') { renderView(); }
    else { var page = HX.pages[HX.tab]; if (page && page.sync) page.sync(); }
    syncShell(); syncDock();
  }, 160);

  /* ---------- 数据导入导出 ---------- */
  HX.exportData = function () {
    var data = global.HXStore.exportable(S);
    var d = new Date();
    var name = 'huxuh-macro-backup-' + d.getFullYear() + String(d.getMonth() + 1).padStart(2, '0') + String(d.getDate()).padStart(2, '0') + '.json';
    var ok = UI.download(name, JSON.stringify(data, null, 2));
    UI.toast(ok ? t('已导出数据（不含 API Key）') : t('导出失败'), ok ? 'ok' : 'err');
  };
  HX.replaceState = function (incoming) {
    var fresh = global.HXStore.merge(global.HXStore.defaults(), incoming || {});
    Object.keys(S).forEach(function (k) { delete S[k]; });
    Object.keys(fresh).forEach(function (k) { S[k] = fresh[k]; });
    // API Key 不从备份覆盖/清除
    HX.applySettings();
    var cur = HX.findScript(S.macro.currentId);
    if (cur) HX.setEditorFromScript(cur, true); else HX.clearEditor(true);
    renderShell(); renderView(); syncShell(); syncBatchBar();
  };
  HX.handleImportFile = function (file) {
    if (!file) return;
    var mode = R.importMode || 'scripts';
    var reader = new FileReader();
    reader.onload = function () {
      var data = null;
      try { data = JSON.parse(String(reader.result || '')); } catch (e) { UI.toast(t('文件不是有效的 JSON'), 'err'); return; }
      if (mode === 'data') { importData(data); } else { importScripts(data); }
    };
    reader.onerror = function () { UI.toast(t('读取文件失败'), 'err'); };
    reader.readAsText(file);
  };
  function importScripts(data) {
    var list = null;
    if (Array.isArray(data)) list = data;
    else if (data && Array.isArray(data.scripts)) list = data.scripts;
    else if (data && data.events) list = [data];
    else if (data && data.script) list = [data.script];
    if (!list) { UI.toast(t('文件里没有可导入的录制'), 'err'); return; }
    var count = 0;
    list.forEach(function (raw) {
      var normalized = E.normalizeScript(raw);
      if (!normalized) return;
      var created = raw && raw.created && !isNaN(new Date(raw.created).getTime()) ? new Date(raw.created).toISOString() : new Date().toISOString();
      var meta = (raw && raw.meta && typeof raw.meta === 'object') ? raw.meta : {};
      S.scripts.unshift({
        id: UI.uid(), name: normalized.name, app: (raw && raw.app) || 'huXuh 手机版',
        created: created, duration: normalized.duration, events: normalized.events, meta: meta
      });
      count += 1;
    });
    if (!count) { UI.toast(t('文件里没有可导入的录制'), 'err'); return; }
    save();
    UI.toast(t('导入了 {0} 条录制', count), 'ok');
    if (HX.tab === 'scripts') renderView();
  }
  function importData(data) {
    if (!data || typeof data !== 'object' || Array.isArray(data)) { UI.toast(t('文件不是有效的备份'), 'err'); return; }
    UI.confirmSheet({ title: t('导入数据'), message: t('导入将覆盖当前脚本与设置（API Key 保留），继续？'), okText: t('导入'), danger: false }).then(function (ok) {
      if (!ok) return;
      var keys = JSON.parse(JSON.stringify(S.ai.keys || {}));
      HX.replaceState(data);
      S.ai.keys = keys; save();
      UI.toast(t('已导入数据'), 'ok');
    });
  }
  HX.triggerImport = function (mode) {
    R.importMode = mode;
    var input = UI.$('#fileImport');
    if (!input) return;
    input.value = '';
    input.click();
  };

  /* ---------- 全局事件 ---------- */
  var actions = HX.actions = HX.actions || {};
  function bindGlobalEvents() {
    doc.addEventListener('click', function (e) {
      var el = e.target.closest ? e.target.closest('[data-act]') : null;
      if (!el) return;
      var name = el.getAttribute('data-act');
      var fn = actions[name];
      if (!fn) return;
      try { fn(el, e); } catch (err) { console.error(err); UI.toast(t('操作未能完成，请重试一次'), 'err'); }
    });
    function onField(e) {
      var el = e.target;
      if (!el || !el.getAttribute) return;
      var path = el.getAttribute('data-bind');
      if (!path) return;
      if (path === 'ui.search') { R.search = el.value; if (HX.pages.scripts) HX.pages.scripts.renderList(); return; }
      var kind = el.getAttribute('data-kind') || 'str';
      var val = el.type === 'checkbox' ? el.checked : el.value;
      if (kind === 'num' || kind === 'int' || kind === 'float') {
        val = Number(String(val).replace(',', '.'));
        if (!isFinite(val)) return;
        var lo = parseFloat(el.getAttribute('data-min')), hi = parseFloat(el.getAttribute('data-max'));
        if (!isNaN(lo)) val = Math.max(lo, val);
        if (!isNaN(hi)) val = Math.min(hi, val);
        if (kind === 'int') val = Math.round(val);
      } else if (kind === 'bool') { val = !!val; }
      if (path === 'clicker._intervalDisplay') {
        var unit = S.clicker.intervalUnit === 's' ? 1000 : 1;
        S.clicker.intervalMs = Math.max(1, Math.min(600000, Math.round(val * unit)));
      } else {
        setPath(S, path, val);
      }
      save();
      var page = HX.pages[HX.tab];
      if (page && page.onBind) { try { page.onBind(path, el, e); } catch (err) {} }
      syncDock(); syncShell(); syncBatchBar();
    }
    doc.addEventListener('input', onField);
    doc.addEventListener('change', function (e) {
      var el = e.target;
      if (el && el.id === 'fileImport') { HX.handleImportFile(el.files && el.files[0]); return; }
      onField(e);
    });
    global.addEventListener('online', function () { var p = HX.pages[HX.tab]; if (p && p.sync) p.sync(); });
    global.addEventListener('offline', function () { var p = HX.pages[HX.tab]; if (p && p.sync) p.sync(); });
  }

  actions.go = function (el) { UI.haptic(6); HX.go(el.getAttribute('data-tab')); };
  actions.togglePower = function () { HX.togglePower(); };
  actions.clickerStart = function () { HX.startClicker(); };
  actions.clickerStop = function () { HX.stopClicker(); };
  actions.clickerTogglePause = function () { HX.toggleClickerPause(); };
  actions.recStart = function () { HX.startRecording(); };
  actions.recSave = function () { HX.stopRecordingSave(); };
  actions.recCancel = function () { HX.cancelRecording(); };
  actions.pbStart = function () {
    var ed = R.editor;
    if (!ed.events.length) { UI.toast(t('先选一个脚本，或录一段'), 'err'); return; }
    HX.startPlayback(HX.editorScript(), 'macro');
  };
  actions.pbStop = function () { HX.stopPlayback(); };
  actions.pbToggle = function () { HX.togglePlaybackPause(); };
  actions.estop = function () { HX.estop(); };
  actions.unified = function () { HX.unifiedTrigger(); };
  actions.toggleBranch = function (el) { var part = el.getAttribute('data-branch'); if (part) HX.setBranch(part, !HX.branchOn(part)); };
  actions.toggleAnimations = function () { S.settings.animations = S.settings.animations === false; HX.save(); HX.applySettings(); var page = HX.pages[HX.tab]; if (page && page.sync) page.sync(); };

  /* ---------- 原生桥：状态同步 ---------- */
  function applyNativeState(st) {
    if (!st) return;
    // 状态事件带序号：忽略比已处理状态更旧的事件，避免停止后又被旧状态拉回“运行中”
    if (typeof st.seq === 'number') {
      if (st.seq < R.nativeSeq) return;
      R.nativeSeq = st.seq;
    }
    if (HX.native && HX.native.info) HX.native.info.accessibility = st.accessibility !== false;
    var c = R.clicker, sc = st.clicker || {};
    c.running = !!sc.running; c.paused = !!sc.paused; c.count = Number(sc.count) || 0; c.elapsedMs = Number(sc.elapsedMs) || 0;
    c.phase = c.running ? 'run' : 'idle';
    c.native = !!c.running; // 浮球启动的连点也要走原生停止分支
    var pb = R.pb, sp = st.playback || {};
    pb.active = !!sp.active; pb.paused = !!sp.paused; pb.idx = Number(sp.idx) || 0; pb.total = Number(sp.total) || pb.total || 0; pb.loop = Number(sp.loop) || 0;
    if (pb.active) {
      pb.native = true;
      if (!pb.script) pb.script = HX.editorScript();
      if (sp.name) pb.name = sp.name;
      if (sp.branch) pb.branch = sp.branch; else if (!pb.branch) pb.branch = 'macro';
    } else if (pb.native) {
      pb.native = false; pb.script = null; pb.timeline = null; pb.paused = false;
    }
    var rec = R.rec, sr = st.recording || {};
    if (sr.active) {
      if (!rec.active) { rec.active = true; rec.native = true; rec.events = []; rec.startAt = performance.now(); rec.elapsedMs = 0; }
    } else if (rec.native && rec.active) {
      rec.active = false; rec.native = false;
    }
    if (st.checkpoint && st.checkpoint.ts) {
      var oldCp = S.macro.checkpoint;
      if (!oldCp || Number(st.checkpoint.ts) >= Number(oldCp.ts || 0)) {
        S.macro.checkpoint = { scriptId: (pb.script && pb.script.id) || S.macro.currentId || null, name: st.checkpoint.name || '', idx: st.checkpoint.idx || 0, loop: st.checkpoint.loop || 0, ts: st.checkpoint.ts };
      }
    }
    if (st.multiMode && (st.multiMode === 'sequence' || st.multiMode === 'parallel')) S.clicker.multiMode = st.multiMode;
    if (!c.running && !pb.active && !rec.active) releaseWakeLockIfIdle();
    try { global.HXStore.save(S); } catch (e) {}
    HX.sync();
  }
  HX.applyNativeState = applyNativeState;
  function syncNativeState() {
    if (!isNative()) return;
    var st = HX.native.getState();
    if (st) applyNativeState(st);
  }
  HX.syncNativeState = syncNativeState;

  function bindNative() {
    if (!isNative()) return;
    HX.native.on('state', function (st) { applyNativeState(st); });
    HX.native.on('picked', function (d) {
      if (!d || !d.w || !d.h) return;
      var nx = E.round(E.clamp(Number(d.x) / Number(d.w), 0, 1), 4);
      var ny = E.round(E.clamp(Number(d.y) / Number(d.h), 0, 1), 4);
      var pts = HX.clickerPoints ? HX.clickerPoints().slice() : [];
      var idx = (typeof d.index === 'number') ? d.index : -1;
      if (idx >= 0 && idx < pts.length) pts[idx] = { x: nx, y: ny };
      else { pts.push({ x: nx, y: ny }); idx = pts.length - 1; }
      if (HX.commitClickerPoints) HX.commitClickerPoints(pts);
      else { S.clicker.points = pts; S.clicker.point = pts[0]; S.clicker.pointSet = true; S.clicker.presetId = null; save(); }
      S.clicker.posMode = 'fixed'; save();
      if (HX.tab === 'clicker' && HX.pages.clicker.refresh) HX.pages.clicker.refresh();
      UI.toast(t('已保存第 {0} 点 · {1}', idx + 1, E.formatPct(nx) + ', ' + E.formatPct(ny)), 'ok');
    });
    HX.native.on('pickedList', function (d) {
      var pts = (d && Array.isArray(d.points)) ? d.points : [];
      if (HX.commitClickerPoints) HX.commitClickerPoints(pts);
      S.clicker.multiMode = (d && d.multiMode === 'parallel') ? 'parallel' : 'sequence';
      S.clicker.posMode = 'fixed';
      save();
      if (HX.tab === 'clicker' && HX.pages.clicker.refresh) HX.pages.clicker.refresh();
      HX.pushOverlayConfig();
      UI.toast(pts.length ? t('已保存 {0} 个点位', pts.length) : t('已清空点位'), 'ok');
    });
    HX.native.on('overlayCmd', function (d) {
      if (!d || !d.action) return;
      switch (d.action) {
        case 'setFloatMode':
          if (d.mode !== 'mini' && S.settings.floatMode !== 'mini') S.settings.floatPrevMode = S.settings.floatMode || 'compact';
          S.settings.floatMode = d.mode; save();
          if (HX.floatBall && HX.floatBall.paint) HX.floatBall.paint();
          break;
        case 'toggleSec':
          S.settings.floatCollapsed = S.settings.floatCollapsed || {};
          S.settings.floatCollapsed[d.key] = !!d.val; save();
          if (HX.floatBall && HX.floatBall.paint) HX.floatBall.paint();
          break;
        case 'setInterval':
          S.clicker.intervalMs = Math.max(1, Number(d.ms) || 100); S.clicker.intervalUnit = 'ms'; save();
          if (HX.tab === 'clicker' && HX.pages.clicker.refresh) HX.pages.clicker.refresh();
          break;
        case 'setMultiMode':
          S.clicker.multiMode = d.mode === 'parallel' ? 'parallel' : 'sequence'; save();
          if (HX.tab === 'clicker' && HX.pages.clicker.refresh) HX.pages.clicker.refresh();
          break;
        case 'setOutputMode':
          S.clicker.outputMode = d.mode || 'tap'; save();
          if (HX.tab === 'clicker' && HX.pages.clicker.refresh) HX.pages.clicker.refresh();
          break;
        case 'toggleMarks':
          S.settings.showPointMarks = S.settings.showPointMarks === false; save();
          HX.pushOverlayConfig();
          if (HX.tab === 'clicker' && HX.pages.clicker.refresh) HX.pages.clicker.refresh();
          break;
        case 'pointsChanged':
          if (Array.isArray(d.points) && HX.commitClickerPoints) HX.commitClickerPoints(d.points); else save();
          HX.pushOverlayConfig();
          if (HX.tab === 'clicker' && HX.pages.clicker.refresh) HX.pages.clicker.refresh();
          break;
        case 'selectScript': {
          var sc = HX.findScript(d.id); if (sc) HX.setEditorFromScript(sc, true);
          break;
        }
        case 'openSettings': HX.go('settings'); break;
        case 'openScripts': HX.go('scripts'); break;
      }
    });
    HX.native.on('recorded', function (d) {
      var rec = R.rec;
      var silent = !!rec.silentStop || !!(d && d.silent);
      rec.silentStop = false;
      rec.active = false; rec.native = false;
      releaseWakeLockIfIdle();
      var norm = E.normalizeScript({ events: (d && d.events) || [] });
      if (!norm) { HX.sync(); if (!silent) UI.toast(t('这次没有抓到任何操作，检查一下录制范围'), 'err'); return; }
      var pkg = (d && d.app && d.app !== 'com.huxuh.macro') ? d.app : '';
      var meta = { source: 'record', pkg: pkg, pageUrl: location.pathname + location.search + location.hash, scrollX: 0, scrollY: 0 };
      if (silent) { keepRecordingDraft(norm.events, norm.duration, meta); return; }
      if (HX.tab !== 'macro') HX.go('macro');
      HX.pages.macro.openSaveSheet(norm.events, norm.duration, meta);
      HX.sync();
    });
    HX.native.on('recordCancel', function (d) {
      var rec = R.rec;
      var silent = !!rec.silentStop || !!(d && d.silent);
      rec.silentStop = false;
      rec.active = false; rec.native = false;
      releaseWakeLockIfIdle(); HX.sync();
      if (!silent) UI.toast(t('已取消录制'));
    });
    HX.native.on('service', function (d) {
      if (d && d.enabled === false) {
        R.clicker.running = false; R.clicker.paused = false; R.clicker.native = false;
        R.pb.active = false; R.pb.paused = false; R.pb.native = false; R.pb.script = null; R.pb.timeline = null; pbStageHide();
        R.rec.active = false; R.rec.native = false;
        releaseWakeLockIfIdle(); HX.sync();
      } else {
        syncNativeState();
      }
      var p = HX.pages[HX.tab]; if (p && p.sync) p.sync();
    });
    HX.native.on('resume', function () {
      syncNativeState();
      var p = HX.pages[HX.tab]; if (p && p.sync) p.sync();
    });
    HX.native.on('key', function (d) { if (d && d.key) HX.onNativeKey(d.key, d.down !== false); });
    HX.native.on('foreground', function (d) { R.screen.app = (d && d.app) || ''; var p = HX.pages[HX.tab]; if (p && p.sync) p.sync(); });
    HX.native.on('screen', function (d) {
      R.screen.image = (d && d.image) || null;
      R.screen.text = (d && d.text) || '';
      R.screen.app = (d && d.app) || R.screen.app;
      R.screen.at = Date.now();
      if (d && (d.image || d.text || d.app)) { S.ai.withScreen = true; save(); }
      if (HX._onScreenCaptured) { var fn = HX._onScreenCaptured; HX._onScreenCaptured = null; try { fn(d || {}); } catch (e) {} }
      var p = HX.pages[HX.tab]; if (p && p.sync) p.sync();
    });
    HX.native.on('floatAiScreen', function (d) {
      R.screen.image = (d && d.image) || null;
      R.screen.text = (d && d.text) || '';
      R.screen.app = (d && d.app) || R.screen.app;
      R.screen.at = Date.now();
      S.ai.withScreen = !!(d && (d.image || d.text)); save();
      HX.go('ai');
      if (HX.ai && HX.ai.screenRecognizeFromData) HX.ai.screenRecognizeFromData(d || {});
    });
    HX.native.on('floatAiMacro', function (d) {
      if (!d || !d.text) return;
      if (d.withScreen) {
        if (d.image) R.screen.image = d.image;
        if (d.tree !== undefined) R.screen.text = d.tree || '';
        if (d.app) R.screen.app = d.app;
        R.screen.at = Date.now();
      }
      if (HX.ai && HX.ai.quickGenerate) {
        HX.ai.quickGenerate(d.text, !!d.withScreen, function (msg) {
          if (msg && msg.macro) {
            var saved = HX.createScript({ name: msg.macro.name, events: msg.macro.events, meta: { source: 'ai' } });
            msg.macro.savedId = saved.id;
            HX.setEditorFromScript(saved, true);
            HX.save();
            if (HX.tab === 'ai' && HX.pages.ai.renderMessages) HX.pages.ai.renderMessages();
            if (HX.native && HX.native.notifyAiResult) HX.native.notifyAiResult(t('已生成脚本：{0}（点悬浮球「回放当前脚本」可执行）', saved.name), true);
          } else if (msg && msg.error) {
            if (HX.native && HX.native.notifyAiResult) HX.native.notifyAiResult(t('生成失败：{0}', msg.content), false);
          }
        }, { skipCapture: true });
      }
    });
    syncNativeState();
  }

  /* ---------- 初始化 ---------- */
  function init() {
    HX.applySettings();
    var cur = HX.findScript(S.macro.currentId);
    if (cur) HX.setEditorFromScript(cur, true); else HX.clearEditor(true);
    renderShell();
    bindGlobalEvents();
    bindNative();
    HX.go('clicker');
    HX.pushOverlayConfig();
    // 从「回到录制页面回放」跳页回来时自动开始原位回放
    setTimeout(function () {
      try {
        var raw = sessionStorage.getItem('huxuh_autoplay');
        if (!raw) return;
        sessionStorage.removeItem('huxuh_autoplay');
        var ap = JSON.parse(raw);
        if (ap && ap.scriptId && Date.now() - Number(ap.ts || 0) < 20000) { var sc = HX.findScript(ap.scriptId); if (sc) HX.startPlayback(sc, 'origin', { realUi: true, branch: ap.branch || 'macro' }); }
      } catch (e) {}
    }, 650);
    global.addEventListener('resize', onViewportChange);
    global.addEventListener('orientationchange', function () { setTimeout(onViewportChange, 220); });
    doc.addEventListener('keydown', function (e) {
      if (R.binding && e.key && !/^F5$|^Escape$/.test(e.key)) {
        var input = UI.$('#bindKeyInput');
        if (input) { input.value = (e.altKey ? 'Alt+' : '') + (e.ctrlKey ? 'Ctrl+' : '') + e.key.toUpperCase(); e.preventDefault(); }
      }
    });
    doc.addEventListener('visibilitychange', function () {
      if (doc.hidden) return;
      if (isNative()) syncNativeState();
      if (anyRunning() && !R.wakeLock) acquireWakeLock();
    });
    global.addEventListener('focus', function () { if (isNative()) syncNativeState(); });
    if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
      try { navigator.serviceWorker.register('sw.js').catch(function () {}); } catch (e) {}
    }
    R.ready = true;
    HX.ready = true;
    hideSplash();
  }
  function hideSplash() {
    var sp = doc.getElementById('splash');
    if (!sp) return;
    var reduce = false; try { reduce = !!(global.matchMedia && global.matchMedia('(prefers-reduced-motion: reduce)').matches); } catch (e) {}
    setTimeout(function () {
      sp.classList.add('out');
      setTimeout(function () { if (sp.parentNode) sp.parentNode.removeChild(sp); }, reduce ? 20 : 420);
    }, reduce ? 40 : 720);
  }
  HX.init = init;
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', init);
  else init();
})(window);
