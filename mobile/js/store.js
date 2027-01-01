/* huXuh's Macro 手机版 · 本机存储（localStorage，单一 JSON） */
(function (global) {
  'use strict';
  var KEY = 'huxuh.macro.v1';
  function defaults() {
    return {
      v: 3,
      settings: {
        theme: 'muyun', lang: 'zh', power: true, powerHotkey: '', estopHotkey: '',
        haptics: true, keepAwake: true, floatingBall: true, sound: true, volume: 60,
        unifiedEnabled: false, unifiedScope: 'all', unifiedMode: 'toggle', unifiedHotkey: '', allowConflicts: false,
        branches: { clicker: true, macro: true, scripts: true }, animations: true,
        wallpaper: '', wallpaperOpacity: 18, workspace: 0, ballAutoHide: false, showPointMarks: true,
        floatMode: 'compact', floatPrevMode: 'compact', floatModules: { ck: true, pts: true, pb: true, ai: true }, floatCollapsed: {}
      },
      workspaces: [
        { name: '工作区 1', clicker: null, macro: null },
        { name: '工作区 2', clicker: null, macro: null },
        { name: '工作区 3', clicker: null, macro: null }
      ],
      clicker: {
        intervalMs: 100, intervalUnit: 'ms', rhythm: 'steady', jitter: 0, repeat: 0, multiCycles: 0, delayMs: 0,
        outputMode: 'tap', holdMs: 0, triggerMode: 'toggle', triggerHotkey: '',
        posMode: 'fixed', point: { x: 0.5, y: 0.5 }, pointSet: false, points: [], multiMode: 'sequence', multiResume: false, lastPointIdx: 0, presetId: null, presets: []
      },
      macro: {
        speed: 1, loops: 1, loopForever: false, gapMs: 0, recordSwipes: true, recordTaps: true, recordLong: true,
        holdLongMs: 400, holdShorten: 0, trimStart: false, tapUi: true, reanchor: true, background: false, returnToApp: true, triggerMode: 'toggle', checkpoint: null,
        recordHotkey: '', playHotkey: '', stopHotkey: '', scope: 'global', targetApp: '', currentId: null
      },
      scripts: [],
      backup: null,
      ai: {
        provider: 'deepseek', protocol: 'openai', base: 'https://api.deepseek.com/v1',
        model: 'deepseek-chat', keys: {}, headers: '', skill: 'macro',
        withScreen: false, memory: '', customSkill: '', sessions: [], currentSessionId: null, quickModels: []
      }
    };
  }
  function isObj(v) { return v && typeof v === 'object' && !Array.isArray(v); }
  function merge(base, saved) {
    if (!isObj(saved)) return base;
    Object.keys(saved).forEach(function (k) {
      if (isObj(base[k]) && isObj(saved[k])) base[k] = merge(base[k], saved[k]);
      else if (saved[k] !== undefined) base[k] = saved[k];
    });
    return base;
  }
  function load() {
    var base = defaults();
    try {
      var raw = global.localStorage ? global.localStorage.getItem(KEY) : null;
      if (!raw && global.localStorage) {
        // 迁移旧版 *.mobile.v1 存储键：先写入新键成功后再删旧键，避免「清空数据」后被旧键恢复
        for (var i = global.localStorage.length - 1; i >= 0; i--) {
          var k = global.localStorage.key(i);
          if (k && k !== KEY && k.slice(-10) === '.mobile.v1') {
            var legacyRaw = global.localStorage.getItem(k);
            if (legacyRaw) {
              global.localStorage.setItem(KEY, legacyRaw);
              raw = legacyRaw;
            }
            global.localStorage.removeItem(k);
            break;
          }
        }
      }
      if (!raw) return base;
      var savedObj = JSON.parse(raw);
      base = merge(base, savedObj);
      // v3 一次性迁移：旧版默认在回放舞台空放（tapUi=false），升级为默认在真实页面回放
      if (savedObj && Number(savedObj.v || 1) < 3) { base.macro.tapUi = true; base.macro.returnToApp = true; base.v = 3; }
    } catch (e) { /* 坏数据回退默认，不让应用打不开 */ }
    if (!Array.isArray(base.scripts)) base.scripts = [];
    if (!Array.isArray(base.clicker.presets)) base.clicker.presets = [];
    if (!Array.isArray(base.clicker.points)) base.clicker.points = [];
    if (base.clicker.multiMode !== 'parallel' && base.clicker.multiMode !== 'sequence') base.clicker.multiMode = 'sequence';
    if (base.settings.showPointMarks === undefined) base.settings.showPointMarks = true;
    if (!isObj(base.settings.branches)) base.settings.branches = { clicker: true, macro: true, scripts: true };
    ['clicker', 'macro', 'scripts'].forEach(function (k) { base.settings.branches[k] = base.settings.branches[k] !== false; });
    base.settings.animations = base.settings.animations !== false;
    base.clicker.multiCycles = Math.max(0, Math.round(Number(base.clicker.multiCycles) || 0));
    if (!Array.isArray(base.workspaces)) base.workspaces = defaults().workspaces;
    if (!isObj(base.ai.keys)) base.ai.keys = {};
    if (!Array.isArray(base.ai.sessions)) base.ai.sessions = [];
    return base;
  }
  var warned = false;
  function save(state) {
    try {
      if (global.localStorage) global.localStorage.setItem(KEY, JSON.stringify(state));
      return true;
    } catch (e) {
      if (!warned) { warned = true; try { console.warn('huXuh 存储写入失败', e); } catch (e2) {} }
      return false;
    }
  }
  function reset() { try { if (global.localStorage) global.localStorage.removeItem(KEY); } catch (e) {} }
  function exportable(state) {
    var copy = JSON.parse(JSON.stringify(state));
    if (copy.ai) copy.ai.keys = {};
    return copy;
  }
  global.HXStore = { KEY: KEY, defaults: defaults, load: load, save: save, reset: reset, merge: merge, exportable: exportable };
})(typeof window !== 'undefined' ? window : globalThis);
if (typeof module !== 'undefined' && module.exports) module.exports = globalThis.HXStore;
