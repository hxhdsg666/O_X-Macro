/* huXuh's Macro 手机版 · 核心逻辑（纯函数 + 时间线调度，浏览器与 Node 测试共用） */
(function (global) {
  'use strict';

  function now() {
    return (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
  }

  function clamp(v, lo, hi) {
    v = Number(v);
    if (!isFinite(v)) return lo;
    return Math.min(hi, Math.max(lo, v));
  }

  function round(v, digits) {
    var f = Math.pow(10, digits || 0);
    return Math.round(v * f) / f;
  }

  // 连点节奏：与桌面端 ClickerEngine._interval 一致
  // steady 恒定 / ramp 8 秒内从 1.7 倍收紧到 0.9 倍 / wave 2.4 秒呼吸 ±35% / jitter 百分比抖动
  function clickIntervalMs(cfg, elapsedMs, rnd) {
    var r = typeof rnd === 'function' ? rnd : Math.random;
    var base = Math.max(1, Number(cfg && cfg.intervalMs) || 1);
    if (cfg && cfg.rhythm === 'ramp') base *= 1.7 - 0.8 * Math.min(1, Math.max(0, elapsedMs) / 8000);
    else if (cfg && cfg.rhythm === 'wave') base *= 1 + 0.35 * Math.sin((Math.max(0, elapsedMs) * 2 * Math.PI) / 2400);
    var j = clamp(cfg && cfg.jitter, 0, 95) / 100;
    if (j > 0) base *= (1 - j + r() * 2 * j);
    return Math.max(1, base);
  }

  function eventEnd(ev) {
    var at = Number(ev.at) || 0;
    if (ev.type === 'swipe') return at + (Number(ev.dur) || 0);
    if (ev.type === 'wait') return at + (Number(ev.ms) || 0);
    return at + (Number(ev.hold) || 0);
  }

  function scriptDuration(events) {
    var end = 0;
    var list = events || [];
    for (var i = 0; i < list.length; i++) end = Math.max(end, eventEnd(list[i]));
    return Math.round(end);
  }

  function normalizeEvent(raw) {
    if (!raw || typeof raw !== 'object') return null;
    var type = String(raw.type || '').toLowerCase();
    var at = Math.max(0, Number(raw.at) || 0);
    if (type === 'tap' || type === 'click' || type === 'longpress' || type === 'long_press') {
      var ev = { type: 'tap', at: Math.round(at), x: round(clamp(raw.x, 0, 1), 4), y: round(clamp(raw.y, 0, 1), 4) };
      if (type === 'longpress' || type === 'long_press') {
        ev.hold = Math.max(100, Math.round(Number(raw.dur || raw.hold || raw.ms) || 600));
      } else if (Number(raw.hold) > 0) {
        ev.hold = Math.round(Number(raw.hold));
      }
      return ev;
    }
    if (type === 'swipe' || type === 'drag') {
      return {
        type: 'swipe', at: Math.round(at),
        x1: round(clamp(raw.x1, 0, 1), 4), y1: round(clamp(raw.y1, 0, 1), 4),
        x2: round(clamp(raw.x2, 0, 1), 4), y2: round(clamp(raw.y2, 0, 1), 4),
        dur: Math.max(20, Math.round(Number(raw.dur || raw.ms) || 300))
      };
    }
    if (type === 'wait' || type === 'sleep' || type === 'delay') {
      return { type: 'wait', at: Math.round(at), ms: Math.max(0, Math.round(Number(raw.ms || raw.dur || raw.wait) || 0)) };
    }
    return null;
  }

  // 校验并规整任意来源的脚本（录制 / AI / 导入）
  function normalizeScript(raw, fallbackName) {
    if (!raw || typeof raw !== 'object') return null;
    var isArr = Array.isArray(raw);
    var list = isArr ? raw : (raw.events || raw.actions || raw.steps);
    if (!Array.isArray(list)) return null;
    var events = [];
    for (var i = 0; i < list.length; i++) {
      var ev = normalizeEvent(list[i]);
      if (ev) events.push(ev);
    }
    if (!events.length) return null;
    events.sort(function (a, b) { return a.at - b.at; });
    var duration = scriptDuration(events);
    var rawName = (!isArr && raw.name) || fallbackName || '';
    var name = String(rawName).trim().slice(0, 40) || '未命名';
    return { name: name, events: events, duration: duration };
  }

  // 找到文本里第一个完整 JSON 对象（括号配对，忽略字符串内的括号）
  function findJsonSpan(s) {
    var first = s.indexOf('{');
    if (first < 0) return null;
    var depth = 0, inStr = false, escp = false, end = -1;
    for (var i = first; i < s.length; i++) {
      var ch = s.charAt(i);
      if (inStr) {
        if (escp) escp = false;
        else if (ch === '\\') escp = true;
        else if (ch === '"') inStr = false;
        continue;
      }
      if (ch === '"') { inStr = true; continue; }
      if (ch === '{') depth++;
      else if (ch === '}') { depth--; if (depth === 0) { end = i; break; } }
    }
    if (end < 0) return null;
    return { start: first, end: end, text: s.slice(first, end + 1) };
  }

  // 从 AI 回复里抠出第一个完整 JSON 对象（容忍代码块围栏与前后说明文字）
  function extractJson(text) {
    if (!text) return null;
    var s = String(text).trim();
    var fence = s.match(/```(?:json|JSON)?\s*([\s\S]*?)```/);
    if (fence) s = fence[1].trim();
    var span = findJsonSpan(s);
    if (!span) return null;
    try { return JSON.parse(span.text); } catch (e) { return null; }
  }

  function stripJsonText(text) {
    var out = String(text || '').replace(/```(?:json|JSON)?\s*[\s\S]*?```/g, ' ');
    var span = findJsonSpan(out);
    if (span) out = out.slice(0, span.start) + ' ' + out.slice(span.end + 1);
    return out.replace(/[ \t]+\n/g, '\n').replace(/[ \t]{2,}/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
  }

  function parseAIResult(text) {
    var obj = extractJson(text);
    if (!obj) return null;
    var raw = (obj.script && typeof obj.script === 'object') ? obj.script : obj;
    var normalized = normalizeScript(raw, obj.name);
    if (!normalized) return null;
    return { name: normalized.name, events: normalized.events, duration: normalized.duration, display: stripJsonText(text) };
  }
  function formatDuration(ms) {
    ms = Math.max(0, Number(ms) || 0);
    var total = ms / 1000;
    if (total < 60) return total.toFixed(1) + 's';
    var m = Math.floor(total / 60), s = Math.floor(total % 60);
    return m + ':' + String(s).padStart(2, '0');
  }

  function formatClock(ms) {
    ms = Math.max(0, Number(ms) || 0);
    var total = Math.floor(ms / 1000);
    var m = Math.floor(total / 60), s = total % 60;
    return String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
  }

  function formatPct(v) { return Math.round((Number(v) || 0) * 100) + '%'; }

  // 回放时间线：按 at/speed 调度，支持暂停/继续/循环/无限循环/循环间隙/跳过开头等待
  function Timeline(opts) {
    opts = opts || {};
    this.events = (opts.events || []).slice().sort(function (a, b) { return a.at - b.at; });
    this.speed = clamp(opts.speed || 1, 0.1, 20);
    this.loops = Math.max(1, Math.floor(opts.loops || 1));
    this.loopForever = !!opts.loopForever;
    this.gapMs = Math.max(0, Number(opts.gapMs) || 0);
    this.trimStart = !!opts.trimStart;
    this.onEvent = opts.onEvent || function () {};
    this.onProgress = opts.onProgress || function () {};
    this.onLoop = opts.onLoop || function () {};
    this.onDone = opts.onDone || function () {};
    this._timers = [];
    this._running = false;
    this._paused = false;
    this._loop = 0;
    this._idx = 0;
    this._loopStartWall = 0;
    this._elapsed = 0;
    this._gapTimer = null;
    var firstAt = this.events.length ? this.events[0].at : 0;
    this._offset = (this.trimStart && firstAt > 0) ? firstAt : 0;
    this._duration = Math.max(0, scriptDuration(this.events) - this._offset);
    this._startIndex = Math.max(0, Math.min(this.events.length ? this.events.length - 1 : 0, Math.floor(Number(opts.startIndex) || 0)));
    this._startLoopIdx = Math.max(0, Math.floor(Number(opts.startLoop) || 0));
    this._baseAt = this._offset;
    this._loopDur = this._duration;
  }

  Object.defineProperty(Timeline.prototype, 'paused', { get: function () { return this._paused; } });
  Object.defineProperty(Timeline.prototype, 'running', { get: function () { return this._running; } });

  Timeline.prototype.start = function () {
    if (this._running) return;
    if (!this.events.length) { this.onDone(); return; }
    this._running = true;
    this._paused = false;
    this._startLoop(this._startLoopIdx, this._startIndex);
  };

  Timeline.prototype._startLoop = function (loop, fromIdx) {
    fromIdx = fromIdx || 0;
    this._loop = loop;
    this._idx = fromIdx;
    this._elapsed = 0;
    var base = this._offset;
    if (fromIdx > 0 && fromIdx < this.events.length) base = this.events[fromIdx].at;
    this._baseAt = base;
    this._loopDur = Math.max(0, scriptDuration(this.events) - base);
    this._loopStartWall = now();
    this.onLoop(loop);
    this.onProgress({ idx: fromIdx, total: this.events.length, loop: loop });
    this._schedule(0, fromIdx);
  };

  Timeline.prototype._schedule = function (elapsed, minIdx) {
    var self = this;
    minIdx = minIdx || 0;
    this._clearTimers();
    for (var i = 0; i < this.events.length; i++) {
      if (i < minIdx) continue;
      (function (ev, i) {
        var due = (ev.at - self._baseAt) / self.speed;
        if (due < elapsed - 0.5) return; // 暂停前已经触发过
        var delay = Math.max(0, due - elapsed);
        self._timers.push(setTimeout(function () {
          if (!self._running || self._paused) return;
          self._idx = i + 1;
          try { self.onEvent(ev, i); } catch (e) {}
          self.onProgress({ idx: i + 1, total: self.events.length, loop: self._loop });
        }, delay));
      })(this.events[i], i);
    }
    var endDue = this._loopDur / this.speed;
    var endDelay = Math.max(0, endDue - elapsed);
    this._timers.push(setTimeout(function () { self._finishLoop(); }, endDelay));
  };

  Timeline.prototype._finishLoop = function () {
    var self = this;
    if (!this._running) return;
    var more = this.loopForever || this._loop + 1 < this.loops;
    if (!more) { this._done(); return; }
    var nextLoop = this._loop + 1;
    this._clearTimers();
    this._timers.push(setTimeout(function () {
      if (self._running && !self._paused) self._startLoop(nextLoop);
    }, this.gapMs));
  };

  Timeline.prototype._done = function () {
    this._running = false;
    this._paused = false;
    this._clearTimers();
    this.onDone();
  };

  Timeline.prototype.pause = function () {
    if (!this._running || this._paused) return;
    this._paused = true;
    this._elapsed = Math.min(this._loopDur / this.speed, now() - this._loopStartWall);
    this._clearTimers();
  };

  Timeline.prototype.resume = function () {
    if (!this._running || !this._paused) return;
    this._paused = false;
    this._loopStartWall = now() - this._elapsed;
    this._schedule(this._elapsed, this._idx);
  };

  Timeline.prototype.stop = function () {
    if (!this._running) return;
    this._running = false;
    this._paused = false;
    this._clearTimers();
  };

  Timeline.prototype._clearTimers = function () {
    for (var i = 0; i < this._timers.length; i++) clearTimeout(this._timers[i]);
    this._timers = [];
  };

  var HXEngine = {
    clamp: clamp, round: round, clickIntervalMs: clickIntervalMs,
    eventEnd: eventEnd, scriptDuration: scriptDuration,
    normalizeEvent: normalizeEvent, normalizeScript: normalizeScript,
    extractJson: extractJson, parseAIResult: parseAIResult,
    formatDuration: formatDuration, formatClock: formatClock, formatPct: formatPct,
    Timeline: Timeline
  };
  global.HXEngine = HXEngine;
  if (typeof module !== 'undefined' && module.exports) module.exports = HXEngine;
})(typeof window !== 'undefined' ? window : globalThis);
