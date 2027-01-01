/* huXuh's Macro 手机版 · Android 原生桥（悬浮球 / 无障碍全局手势 / 屏幕识别） */
(function (global) {
  'use strict';
  var HX = global.HX = global.HX || {};
  var bridge = global.HXBridge || null;
  var info = { native: false };
  if (bridge) { try { info = JSON.parse(bridge.info() || '{}'); } catch (e) { info = {}; } info.native = true; }
  var handlers = {};
  function on(type, fn) { (handlers[type] = handlers[type] || []).push(fn); }
  global.HXBridgeEvent = function (type, data) {
    var list = handlers[type] || [];
    for (var i = 0; i < list.length; i++) { try { list[i](data || {}); } catch (e) {} }
  };
  function call(name) {
    if (!bridge || typeof bridge[name] !== 'function') return null;
    try { return bridge[name].apply(bridge, Array.prototype.slice.call(arguments, 1)); } catch (e) { return null; }
  }
  function parse(s, fb) { try { return JSON.parse(s === null || s === undefined ? '' : s); } catch (e) { return fb; } }
  var N = {
    active: function () { return !!bridge; },
    info: info, on: on,
    accessibilityEnabled: function () { return call('isAccessibilityEnabled') === true; },
    openAccessibilitySettings: function () { call('openAccessibilitySettings'); },
    getState: function () { return parse(call('getState'), null); },
    startClicker: function (cfg) { call('startClicker', JSON.stringify(cfg)); },
    pauseClicker: function () { call('pauseClicker'); },
    resumeClicker: function () { call('resumeClicker'); },
    stopClicker: function () { call('stopClicker'); },
    setClickerConfig: function (cfg) { call('setClickerConfig', JSON.stringify(cfg)); },
    setOverlayConfig: function (cfg) { call('setOverlayConfig', JSON.stringify(cfg || {})); },
    continuePlayback: function () { call('continuePlayback'); },
    testTap: function (x, y) { call('testTap', x, y); },
    accessibilityInfo: function () { var i = parse(call('getAccessibilityState'), null); if (i) return i; var on = call('isAccessibilityEnabled') === true; return { enabled: on, connected: on }; },
    openBatterySettings: function () { call('openBatterySettings'); },
    openAutostartSettings: function () { call('openAutostartSettings'); },
    pickPoint: function (payload) { call('pickPoint', JSON.stringify(payload || {})); },
    viewportToScreen: function (x, y) { return parse(call('viewportToScreen', x, y), null); },
    screenToViewport: function (x, y) { return parse(call('screenToViewport', x, y), null); },
    screenSize: function () { return parse(call('screenSize'), null) || { w: global.innerWidth, h: global.innerHeight, density: 1 }; },
    startRecord: function () { call('startRecord'); },
    stopRecord: function (save) { call('stopRecord', !!save); },
    stopRecordSilent: function (save) { if (!bridge || typeof bridge.stopRecordSilent !== 'function') return false; call('stopRecordSilent', !!save); return true; },
    setPlaybackScript: function (cfg) { call('setPlaybackScript', JSON.stringify(cfg)); },
    startPlayback: function (cfg) { call('startPlayback', JSON.stringify(cfg)); },
    pausePlayback: function () { call('pausePlayback'); },
    resumePlayback: function () { call('resumePlayback'); },
    stopPlayback: function () { call('stopPlayback'); },
    stopAll: function () { call('stopAll'); },
    estop: function () { call('estop'); },
    setBallEnabled: function (on) { call('setBallEnabled', !!on); },
    isBallEnabled: function () { return call('isBallEnabled') === true; },
    captureScreen: function () { call('captureScreen'); },
    setAiStatus: function (busy, label) { call('setAiStatus', !!busy, String(label || '')); },
    notifyAiResult: function (msg, ok) { call('notifyAiResult', String(msg || ''), !!ok); },
    screenInfo: function () { return parse(call('screenInfo'), null); },
    foregroundApp: function () { return parse(call('foregroundApp'), null); },
    vibrate: function (ms) { call('vibrate', ms || 8); },
    toast: function (msg) { call('toast', String(msg)); },
    openApp: function () { call('openApp'); },
    setKeepScreenOn: function (on) { call('setKeepScreenOn', !!on); }
  };
  HX.native = N;
})(window);
