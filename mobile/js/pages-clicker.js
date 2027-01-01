/* huXuh's Macro · 连点器（仪器面板 · 多点位顺序 / 同时点 + 圆圈取点确认） */
(function (global) {
  'use strict';
  var HX = global.HX, UI = global.HXUI, E = global.HXEngine;
  var t = function () { return global.HX_I18N.t.apply(null, arguments); };
  var doc = global.document;
  function S() { return HX.state; }
  function R() { return HX.runtime; }
  function isNative() { return !!(global.HX.native && global.HX.native.active()); }
  var QUICK = [50, 100, 200, 500, 1000];
  var RHYTHMS = [['steady','稳定'],['ramp','越点越快'],['wave','呼吸节奏']];
  function pointFromClient(clientX, clientY) {
    if (isNative()) {
      var sp = global.HX.native.viewportToScreen(clientX, clientY), ss = global.HX.native.screenSize();
      if (sp && ss && ss.w && ss.h) return { x: E.round(E.clamp(sp.x / ss.w, 0, 1), 4), y: E.round(E.clamp(sp.y / ss.h, 0, 1), 4) };
    }
    return { x: E.round(E.clamp(clientX / global.innerWidth, 0, 1), 4), y: E.round(E.clamp(clientY / global.innerHeight, 0, 1), 4) };
  }
  function showMarks() { return S().settings.showPointMarks !== false; }
  function normPoints() {
    var c = S().clicker, list = [];
    if (Array.isArray(c.points) && c.points.length) {
      c.points.forEach(function (p) {
        if (p && isFinite(p.x) && isFinite(p.y)) list.push({ x: E.round(E.clamp(Number(p.x), 0, 1), 4), y: E.round(E.clamp(Number(p.y), 0, 1), 4) });
      });
    }
    if (!list.length && c.point && c.pointSet) list.push({ x: E.round(E.clamp(Number(c.point.x), 0, 1), 4), y: E.round(E.clamp(Number(c.point.y), 0, 1), 4) });
    return list;
  }
  function commitPoints(list) {
    var c = S().clicker;
    c.points = (list || []).map(function (p) { return { x: E.round(E.clamp(Number(p.x), 0, 1), 4), y: E.round(E.clamp(Number(p.y), 0, 1), 4) }; });
    c.point = c.points.length ? { x: c.points[0].x, y: c.points[0].y } : { x: 0.5, y: 0.5 };
    c.pointSet = c.points.length > 0;
    c.presetId = null; c.lastPointIdx = 0;
    HX.save();
  }
  HX.clickerPoints = normPoints;
  HX.commitClickerPoints = commitPoints;
  HX.clickerShowMarks = showMarks;

  function render() {
    var c = S().clicker, iv = c.intervalUnit === 's' ? (Number(c.intervalMs) / 1000) : c.intervalMs;
    var h = '';
    h += '<div class="page-head"><div class="page-head-main"><h1 class="page-title">' + UI.esc(t('连点器')) + '</h1><p class="page-sub">' + UI.esc(t('按设定节奏自动点击指定位置')) + '</p></div></div>';
    h += '<div class="page-grid"><div class="col">';
    h += '<section class="panel">';
    h += HX.branchStripHtml('clicker');
    h += '<div class="state-line"><span class="led" id="ckLed"></span><span class="state" id="ckState"></span><span class="detail" id="ckDetail"></span></div>';
    h += '<div class="metrics"><div class="metric"><div class="metric-label">' + UI.esc(t('已点击')) + '</div><div class="metric-val" id="ckCount">0</div></div>' +
      '<div class="metric"><div class="metric-label">' + UI.esc(t('实际频率')) + '</div><div class="metric-val" id="ckRate">0.0<span>' + UI.esc(t('次/秒')) + '</span></div></div>' +
      '<div class="metric"><div class="metric-label">' + UI.esc(t('运行时长')) + '</div><div class="metric-val" id="ckTime">00:00</div></div></div>';
    h += '<div class="hero-actions"><button class="btn btn-primary btn-lg btn-block" id="ckMain" type="button" data-act="clickerMain"></button>' +
      '<button class="icon-btn" id="ckPause" type="button" data-act="clickerTogglePause" aria-label="' + UI.esc(t('暂停')) + '">' + UI.icon('pause') + '</button></div>';
    h += '<div class="panel-foot"><p class="note" id="ckNote"></p></div></section>';
    // 点击位置
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('tap') + UI.esc(t('点击位置')) + '</h2><button class="btn btn-sm btn-primary" type="button" data-act="pickFull">' + UI.icon('plus') + UI.esc(t('全屏取点')) + '</button></div>';
    h += '<div class="panel-body tight"><div class="field"><div class="field-label"><span>' + UI.esc(t('位置模式')) + '</span></div><div class="seg" id="ckPosSeg">' +
      '<button type="button" data-act="setPosMode" data-mode="fixed">' + UI.esc(t('固定坐标')) + '</button>' +
      '<button type="button" data-act="setPosMode" data-mode="follow"' + (isNative() ? ' disabled' : '') + '>' + UI.esc(t('跟随触点')) + '</button></div></div>';
    if (isNative()) h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('目标应用')) + '</span><span class="val" id="ckTargetApp">' + UI.esc(R().screen.app || t('全局屏幕')) + '</span></div><p class="field-hint">' + UI.esc(t('原生模式在整块屏幕上执行，悬浮层取点可覆盖在任意应用上')) + '</p></div>';
    h += '<div class="stage" id="ckStage" aria-label="' + UI.esc(t('点击舞台')) + '"><span class="stage-corner" id="ckCoord"></span><span class="stage-corner stage-corner-r">' + UI.esc(t('整屏缩略图')) + '</span>' +
      '<div class="stage-frame" id="ckFrame"></div><div class="pt-marks" id="ckMarks"></div>' +
      '<div class="stage-hint" id="ckStageHint"></div></div>';
    h += '<div class="panel-body tight"><div class="point-list" id="ckPoints"></div></div>';
    h += '<div class="panel-foot btn-row"><button class="btn btn-sm" type="button" data-act="addPoint">' + UI.icon('plus') + UI.esc(t('添加点位')) + '</button><button class="btn btn-sm btn-ghost" type="button" data-act="clearPoints">' + UI.esc(t('清空点位')) + '</button></div>';
    h += '<div class="field" id="ckMultiField"><div class="field-label"><span>' + UI.esc(t('多点方式')) + '</span><span class="val" id="ckPointCount"></span></div><div class="seg" id="ckMultiSeg">' +
      '<button type="button" data-act="setMultiMode" data-mode="sequence">' + UI.esc(t('先后点')) + '</button>' +
      '<button type="button" data-act="setMultiMode" data-mode="parallel">' + UI.esc(t('同时点')) + '</button></div><p class="field-hint">' + UI.esc(t('先后点：按 1→2→… 轮流点击；同时点：每个节拍同时点所有点位')) + '</p></div>';
    h += '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('接着上次位置点')) + '</div><div class="row-hint" id="ckResumeHint">' + UI.esc(t('记住上次先后点停在哪一格，下次开始接着点')) + '</div></div><button class="switch" id="ckMultiResume" type="button" role="switch" aria-checked="' + (c.multiResume ? 'true' : 'false') + '" data-act="toggleMultiResume" aria-label="' + UI.esc(t('接着上次位置点')) + '"></button></div></div></section>';
    // 节奏参数
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('bolt') + UI.esc(t('节奏参数')) + '</h2></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('点击间隔')) + '</span></div><div class="field-row"><input class="input num" id="ckInterval" type="number" inputmode="decimal" min="0.001" max="600" step="any" data-bind="clicker._intervalDisplay" data-kind="float" value="' + UI.esc(iv) + '"><div class="seg" style="flex:0 0 96px"><button type="button" data-act="setUnit" data-unit="ms">ms</button><button type="button" data-act="setUnit" data-unit="s">s</button></div></div>';
    h += '<div class="chips" style="margin-top:8px">' + QUICK.map(function (v) { return '<button class="chip quick-chip" type="button" data-act="setInterval" data-ms="' + v + '">' + v + ' ms</button>'; }).join('') + '</div></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('节奏曲线')) + '</span></div><div class="seg" id="ckRhythm">' + RHYTHMS.map(function (r) { return '<button type="button" data-act="setRhythm" data-rhythm="' + r[0] + '">' + UI.esc(t(r[1])) + '</button>'; }).join('') + '</div></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('抖动幅度')) + '</span><span class="val" id="ckJitterVal">' + Math.round(c.jitter || 0) + '%</span></div><input class="range" id="ckJitter" type="range" min="0" max="50" step="1" data-bind="clicker.jitter" data-kind="int" value="' + (c.jitter || 0) + '"></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('循环次数（轮）')) + '</span><span class="val">' + UI.esc(t('多点位专用')) + '</span></div><input class="input num" id="ckMultiCycles" type="number" inputmode="numeric" min="0" max="1000000" step="1" data-bind="clicker.multiCycles" data-kind="int" data-min="0" data-max="1000000" value="' + (c.multiCycles || 0) + '"><p class="field-hint">' + UI.esc(t('0 = 无限；1 = 所有点位按规则完整走一遍，不与首点混淆')) + '</p></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('点击次数')) + '</span></div><input class="input num" id="ckRepeat" type="number" inputmode="numeric" min="0" max="1000000" step="1" data-bind="clicker.repeat" data-kind="int" data-min="0" data-max="1000000" value="' + (c.repeat || 0) + '"><p class="field-hint" id="ckRepeatHint">' + UI.esc(t('0 = 无限循环')) + '</p></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('启动延迟')) + '</span></div><input class="input num" id="ckDelay" type="number" inputmode="numeric" min="0" max="60000" step="100" data-bind="clicker.delayMs" data-kind="int" data-min="0" data-max="60000" value="' + (c.delayMs || 0) + '"><p class="field-hint">' + UI.esc(t('单位 ms，留出挪开手的时间')) + '</p></div></section>';
    h += '</div><div class="col">';
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('layers') + UI.esc(t('触发与输出')) + '</h2></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('输出动作')) + '</span></div><div class="seg" id="ckOutputSeg">' +
      [['tap','轻点'],['hold','长按'],['double','双击']].map(function (o) { return '<button type="button" data-act="setOutput" data-mode="' + o[0] + '">' + UI.esc(t(o[1])) + '</button>'; }).join('') + '</div></div>';
    h += '<div class="field" id="ckHoldField"><div class="field-label"><span>' + UI.esc(t('按住时长')) + '</span><span class="val" id="ckHoldVal">' + (c.holdMs || 100) + ' ms</span></div><input class="range" id="ckHold" type="range" min="40" max="2000" step="20" data-bind="clicker.holdMs" data-kind="int" value="' + (c.holdMs || 100) + '"></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('触发方式')) + '</span></div><div class="seg" id="ckTriggerSeg"><button type="button" data-act="setTriggerMode" data-mode="toggle">' + UI.esc(t('按一下切换')) + '</button><button type="button" data-act="setTriggerMode" data-mode="hold">' + UI.esc(t('按住才连点')) + '</button></div></div>';
    h += '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('连点器触发键')) + '</div><div class="row-hint">' + UI.esc(t('悬浮球或硬件键触发开始 / 停止')) + '</div></div><button class="link-btn" type="button" data-act="bindHotkey" data-path="clicker.triggerHotkey" data-label="' + UI.esc(t('连点器触发键')) + '">' + UI.esc(c.triggerHotkey || t('绑定')) + '</button></div>';
    h += '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('统一触发')) + '</div><div class="row-hint">' + UI.esc(t('一个按键同时管连点与宏回放')) + '</div></div><button class="switch" id="ckUnified" type="button" role="switch" aria-checked="' + (S().settings.unifiedEnabled ? 'true' : 'false') + '" data-act="toggleUnified" aria-label="' + UI.esc(t('统一触发')) + '"></button></div>';
    h += '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('急停键')) + '</div><div class="row-hint">' + UI.esc(t('按下立即停止全部任务')) + '</div></div><button class="link-btn" type="button" data-act="bindHotkey" data-path="settings.estopHotkey" data-label="' + UI.esc(t('急停键')) + '">' + UI.esc(S().settings.estopHotkey || t('绑定')) + '</button></div></section>';
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('tap') + UI.esc(t('坐标预设')) + '</h2><span class="panel-meta" id="ckPresetCount"></span></div><div class="panel-body tight" id="ckPresets"></div><div class="panel-foot"><button class="btn btn-sm btn-block" type="button" data-act="addPreset">' + UI.esc(t('保存当前位置')) + '</button></div></section>';
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('info') + UI.esc(t('使用说明')) + '</h2></div><div class="panel-body"><p class="note">' + UI.esc(t(isNative() ? '原生模式通过无障碍服务在整块屏幕上执行，可切到其他 App 继续使用；取点圆圈可直接点屏添加、拖动微调，顶部「确认」才保存。' : '浏览器版连点作用于本应用页面（不会点到悬浮球与小窗）；安装 Android 原生壳后可在任意 App 上使用悬浮球与全局连点。')) + '</p></div></section>';
    h += '</div></div>';
    return h;
  }

  function stageFrame() {
    var stage = UI.$('#ckStage'); if (!stage) return null;
    var rect = stage.getBoundingClientRect(), W = global.innerWidth, H = global.innerHeight;
    var pad = 12, availW = Math.max(10, rect.width - pad * 2), availH = Math.max(10, rect.height - pad * 2);
    var scale = Math.min(availW / W, availH / H);
    var fw = W * scale, fh = H * scale;
    var fx = rect.left + (rect.width - fw) / 2, fy = rect.top + (rect.height - fh) / 2;
    return { rect: rect, fx: fx, fy: fy, fw: fw, fh: fh, W: W, H: H };
  }
  function pointFromStageEvent(e) {
    var fr = stageFrame(); if (!fr) return null;
    var nx = E.clamp((e.clientX - fr.fx) / fr.fw, 0, 1), ny = E.clamp((e.clientY - fr.fy) / fr.fh, 0, 1);
    return { x: E.round(nx, 4), y: E.round(ny, 4) };
  }
  function updateMarker() {
    var fr = stageFrame(); if (!fr) return;
    var list = normPoints(), marks = UI.$('#ckMarks'), frameEl = UI.$('#ckFrame');
    if (frameEl) {
      frameEl.style.left = (fr.fx - fr.rect.left) + 'px'; frameEl.style.top = (fr.fy - fr.rect.top) + 'px';
      frameEl.style.width = fr.fw + 'px'; frameEl.style.height = fr.fh + 'px';
    }
    if (marks) {
      if (!showMarks() || !list.length) marks.innerHTML = '';
      else marks.innerHTML = list.map(function (pt, i) {
        var mx = fr.fx + pt.x * fr.fw - fr.rect.left, my = fr.fy + pt.y * fr.fh - fr.rect.top;
        return '<span class="pt-mark" style="left:' + mx + 'px;top:' + my + 'px">' + (i + 1) + '</span>';
      }).join('');
    }
    var first = list[0] || { x: 0.5, y: 0.5 };
    var co = UI.$('#ckCoord'); if (co) co.textContent = list.length ? ('P1 X ' + E.formatPct(first.x) + ' · Y ' + E.formatPct(first.y)) : 'X — · Y —';
    var hint = UI.$('#ckStageHint');
    if (hint) hint.textContent = list.length ? t('轻点缩略图选点 · 手指滑动照常滚屏') : t('轻点选点（滑动不触发）· 或点上方「全屏取点」');
  }
  function renderPoints() {
    var box = UI.$('#ckPoints'); if (!box) return;
    var list = normPoints();
    var cnt = UI.$('#ckPointCount'); if (cnt) cnt.textContent = list.length ? t('{0} 个点位', list.length) : '';
    if (!list.length) { box.innerHTML = '<p class="note" style="padding:12px 16px">' + UI.esc(t('还没有点位，点「全屏取点」选择要点击的位置')) + '</p>'; return; }
    box.innerHTML = list.map(function (p, i) {
      return '<div class="point-row"><span class="point-num">' + (i + 1) + '</span>' +
        '<div class="point-main"><span class="point-coord num">' + E.formatPct(p.x) + ' · ' + E.formatPct(p.y) + '</span></div>' +
        '<div class="pt-order-btns">' +
        '<button class="icon-btn" type="button" data-act="movePoint" data-idx="' + i + '" data-dir="-1" aria-label="' + UI.esc(t('前移')) + '"' + (i === 0 ? ' disabled' : '') + '>↑</button>' +
        '<button class="icon-btn" type="button" data-act="movePoint" data-idx="' + i + '" data-dir="1" aria-label="' + UI.esc(t('后移')) + '"' + (i === list.length - 1 ? ' disabled' : '') + '>↓</button></div>' +
        '<button class="btn btn-sm btn-ghost" type="button" data-act="editPoint" data-idx="' + i + '">' + UI.esc(t('修改')) + '</button>' +
        '<button class="icon-btn danger" type="button" data-act="deletePoint" data-idx="' + i + '" aria-label="' + UI.esc(t('删除')) + '">' + UI.icon('trash') + '</button></div>';
    }).join('');
  }
  function renderPresets() {
    var box = UI.$('#ckPresets'); if (!box) return;
    var cfg = S().clicker, list = cfg.presets || [];
    var cnt = UI.$('#ckPresetCount'); if (cnt) cnt.textContent = list.length ? t('{0} 条', list.length) : '';
    if (!list.length) { box.innerHTML = '<p class="note" style="padding:16px">' + UI.esc(t('还没有预设，选好位置后点下方保存')) + '</p>'; return; }
    box.innerHTML = list.map(function (p) {
      var on = cfg.presetId === p.id;
      return '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(p.name) + '</div><div class="row-hint num">' + E.formatPct(p.x) + ' · ' + E.formatPct(p.y) + '</div></div>' +
        '<button class="btn btn-sm ' + (on ? 'btn-primary' : 'btn-ghost') + '" type="button" data-act="applyPreset" data-id="' + UI.esc(p.id) + '">' + UI.esc(on ? t('取消') : t('套用')) + '</button>' +
        '<button class="icon-btn danger" type="button" data-act="deletePreset" data-id="' + UI.esc(p.id) + '" aria-label="' + UI.esc(t('删除')) + '">' + UI.icon('trash') + '</button></div>';
    }).join('');
  }
  function sync() {
    var c = R().clicker, cfg = S().clicker;
    var led = UI.$('#ckLed'); if (!led) return;
    led.className = 'led' + (c.running ? (c.paused ? ' pause' : ' run') : '');
    var brOk = HX.canRun('clicker');
    var st = !c.running ? (!brOk ? (!S().settings.power ? t('总开关已关') : t('支路已关闭')) : (c.count > 0 ? t('已停止') : t('未运行'))) : (c.paused ? t('已暂停') : t('连点中'));
    if (UI.$('#ckState')) UI.flashText(UI.$('#ckState'), st);
    var det = UI.$('#ckDetail'); if (det) det.textContent = c.running ? t('间隔 {0} ms', Math.round(cfg.intervalMs)) : (c.count ? t('上次 {0} 次', c.count) : '');
    var elapsed = HX.clickerElapsed();
    if (UI.$('#ckCount')) UI.$('#ckCount').textContent = String(c.count);
    var rate = elapsed > 0 ? c.count / (elapsed / 1000) : 0;
    if (UI.$('#ckRate')) UI.$('#ckRate').innerHTML = rate.toFixed(1) + '<span>' + UI.esc(t('次/秒')) + '</span>';
    if (UI.$('#ckTime')) UI.$('#ckTime').textContent = E.formatClock(elapsed);
    var main = UI.$('#ckMain');
    if (main) {
      main.className = 'btn btn-lg btn-block ' + (c.running ? 'btn-danger' : 'btn-primary'); main.disabled = !c.running && !brOk; main.innerHTML = UI.icon(c.running ? 'stop' : 'play') + '<span>' + UI.esc(c.running ? t('停止连点') : (!brOk ? (!S().settings.power ? t('总开关已关') : t('支路已关闭')) : t('开始连点'))) + '</span>';
      // 运行状态翻转时主按钮弹一下
      if (R().clicker._lastRunning !== undefined && R().clicker._lastRunning !== c.running) UI.pop(main, 'state-pop');
      R().clicker._lastRunning = c.running;
    }
    var pb = UI.$('#ckPause'); if (pb) { pb.disabled = !c.running; pb.innerHTML = UI.icon(c.paused ? 'play' : 'pause'); pb.setAttribute('aria-label', c.paused ? t('继续') : t('暂停')); }
    var note = UI.$('#ckNote'); if (note) note.textContent = !S().settings.power ? t('总开关已关闭，打开后才能开始') : (!HX.branchOn('clicker') ? t('连点支路已关闭 · 打开上方支路开关后再开始') : (Number(cfg.multiCycles) > 0 ? t('循环轮数 {0} 轮生效中（多点位按整轮计）', Number(cfg.multiCycles)) : ''));
    UI.$$('#ckPosSeg button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-mode') === cfg.posMode); if (b.getAttribute('data-mode') === 'follow' && isNative()) b.disabled = true; });
    UI.$$('#ckRhythm button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-rhythm') === cfg.rhythm); });
    UI.$$('#ckOutputSeg button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-mode') === (cfg.outputMode || 'tap')); });
    UI.$$('#ckTriggerSeg button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-mode') === (cfg.triggerMode || 'toggle')); });
    UI.$$('[data-act="setUnit"]').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-unit') === (cfg.intervalUnit || 'ms')); });
    UI.$$('#ckMultiSeg button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-mode') === (cfg.multiMode || 'sequence')); });
    var mr = UI.$('#ckMultiResume'); if (mr) mr.setAttribute('aria-checked', cfg.multiResume ? 'true' : 'false');
    var rh = UI.$('#ckResumeHint'); if (rh && cfg.multiResume) rh.textContent = t('下次开始将从第 {0} 点接着点', (Number(cfg.lastPointIdx) || 0) + 1);
    else if (rh) rh.textContent = t('记住上次先后点停在哪一格，下次开始接着点');
    UI.$$('.quick-chip').forEach(function (b) { b.classList.toggle('on', Math.abs(Number(b.getAttribute('data-ms')) - Number(cfg.intervalMs)) < 0.001); });
    var holdField = UI.$('#ckHoldField'); if (holdField) holdField.style.display = (cfg.outputMode === 'hold') ? '' : 'none';
    var hv = UI.$('#ckHoldVal'); if (hv) hv.textContent = (cfg.holdMs || 100) + ' ms';
    var iv = UI.$('#ckInterval'); if (iv && doc.activeElement !== iv) iv.value = cfg.intervalUnit === 's' ? Number(cfg.intervalMs) / 1000 : cfg.intervalMs;
    var jr = UI.$('#ckJitter'); if (jr && doc.activeElement !== jr) jr.value = cfg.jitter || 0;
    var mcyc = Math.max(0, Number(cfg.multiCycles) || 0);
    var mce = UI.$('#ckMultiCycles'); if (mce && doc.activeElement !== mce) mce.value = mcyc;
    var rp = UI.$('#ckRepeat'); if (rp) { if (doc.activeElement !== rp) rp.value = cfg.repeat || 0; rp.disabled = mcyc > 0; }
    var rph = UI.$('#ckRepeatHint'); if (rph) rph.textContent = mcyc > 0 ? t('已由「循环次数（轮）」接管 · 轮数设为 0 可恢复') : t('0 = 无限循环');
    HX.syncBranchStrip('clicker');
    var dl = UI.$('#ckDelay'); if (dl && doc.activeElement !== dl) dl.value = cfg.delayMs || 0;
    var un = UI.$('#ckUnified'); if (un) un.setAttribute('aria-checked', S().settings.unifiedEnabled ? 'true' : 'false');
    var ta = UI.$('#ckTargetApp'); if (ta) ta.textContent = R().screen.app || t('全局屏幕');
    renderPoints(); updateMarker();
  }

  function closePicker() {
    var ov = R().clicker.pickOverlay; if (ov && ov.parentNode) ov.parentNode.removeChild(ov);
    R().clicker.pickOverlay = null; R().clicker.pickState = null;
  }

  // 浏览器全屏取点：与原生一致 —— 点空白处即落圆圈+序号+脉冲，圆圈可拖动/点选调序删除，试按让真实页面响应，顶部「确认」才写入
  function openPicker(initCand) {
    closePicker();
    var cands = normPoints().map(function (p) { return { x: p.x, y: p.y }; });
    var mode = S().clicker.multiMode === 'parallel' ? 'parallel' : 'sequence';
    var sel = -1, ov = doc.createElement('div'); ov.className = 'pick-overlay';
    ov.innerHTML = '<svg class="pick-svg" id="pickSvg"></svg><div class="pick-marks" id="pickMarks"></div>' +
      '<div class="pick-bar"><div class="pick-top-row"><div class="pick-info"><span class="pick-title" id="pickTitle"></span><span class="pick-coord num" id="pickCoord"></span></div>' +
      '<div class="pick-actions"><button class="btn btn-sm btn-ghost" type="button" data-act="pickCancel">' + UI.esc(t('取消')) + '</button><button class="btn btn-sm btn-primary" type="button" id="pickConfirm" data-act="pickConfirm">' + UI.esc(t('确认')) + '</button></div></div>' +
      '<div class="pick-sub-row">' +
      '<button class="btn btn-sm" type="button" id="pickModeBtn" data-pk="mode"></button>' +
      '<button class="btn btn-sm btn-ghost" type="button" data-pk="undo">' + UI.esc(t('撤销')) + '</button>' +
      '<button class="btn btn-sm btn-ghost" type="button" data-pk="clear">' + UI.esc(t('清空')) + '</button>' +
      '<button class="btn btn-sm" type="button" data-pk="test">' + UI.esc(t('试按')) + '</button></div></div>' +
      '<div class="pick-sel-bar" id="pickSelBar" style="display:none"><span class="pick-sel-info" id="pickSelInfo"></span><div class="pick-actions">' +
      '<button class="btn btn-sm" type="button" data-pk="up">' + UI.esc(t('前移')) + '</button>' +
      '<button class="btn btn-sm" type="button" data-pk="dn">' + UI.esc(t('后移')) + '</button>' +
      '<button class="btn btn-sm btn-danger" type="button" data-pk="del">' + UI.esc(t('删除')) + '</button></div></div>' +
      '<div class="pick-hint">' + UI.esc(t('点空白加圈 · 拖圆圈微调 · 点圆圈调顺序 · 试按看真实响应')) + '</div>';
    doc.body.appendChild(ov);
    R().clicker.pickOverlay = ov;
    var st = { cands: cands, sel: -1, mode: mode }; R().clicker.pickState = st;
    function pctTag(p) { return E.formatPct(p.x) + ' · ' + E.formatPct(p.y); }
    function draw() {
      var marksEl = UI.$('#pickMarks', ov), svg = UI.$('#pickSvg', ov);
      UI.$('#pickTitle', ov).textContent = st.sel >= 0 ? t('第 {0} 点 · 已选 {1} 点', st.sel + 1, st.cands.length) : t('点屏幕加圆圈 · 已选 {0} 点', st.cands.length);
      UI.$('#pickCoord', ov).textContent = st.sel >= 0 && st.cands[st.sel] ? pctTag(st.cands[st.sel]) : '';
      UI.$('#pickModeBtn', ov).textContent = st.mode === 'sequence' ? t('先后 1→2') : t('同时点');
      var mh = '', sh = '';
      if (st.mode === 'sequence' && st.cands.length > 1) {
        var poly = st.cands.map(function (p) { return (p.x * global.innerWidth) + ',' + (p.y * global.innerHeight); }).join(' ');
        sh = '<polyline points="' + poly + '" fill="none" stroke="var(--accent)" stroke-width="2" opacity="0.55"/>';
      }
      svg.innerHTML = sh;
      st.cands.forEach(function (p, i) {
        mh += '<div class="pt-mark pick-mark' + (st.sel === i ? ' sel' : '') + '" data-pidx="' + i + '" style="left:' + (p.x * 100) + '%;top:' + (p.y * 100) + '%">' + (i + 1) + '</div>' +
          (st.sel === i ? '<div class="pick-tag" style="left:' + (p.x * 100) + '%;top:' + (p.y * 100) + '%">' + UI.esc(pctTag(p)) + '</div>' : '');
      });
      marksEl.innerHTML = mh;
      var sb = UI.$('#pickSelBar', ov);
      if (st.sel >= 0 && st.cands[st.sel]) { sb.style.display = 'flex'; UI.$('#pickSelInfo', ov).textContent = t('第 {0} 点', st.sel + 1) + ' ' + pctTag(st.cands[st.sel]); }
      else sb.style.display = 'none';
    }
    function pulse(clientX, clientY) {
      var ring = doc.createElement('div'); ring.className = 'pick-pulse'; ring.style.left = clientX + 'px'; ring.style.top = clientY + 'px';
      ov.appendChild(ring); setTimeout(function () { if (ring.parentNode) ring.parentNode.removeChild(ring); }, 380);
    }
    st.setSel = function (i) { st.sel = (i >= 0 && i < st.cands.length) ? i : -1; draw(); };
    draw();
    if (initCand && typeof initCand.x === 'number' && typeof initCand.y === 'number') { st.cands.push({ x: initCand.x, y: initCand.y }); draw(); pulse(initCand.x * global.innerWidth, initCand.y * global.innerHeight); }
    var drag = null;
    ov.addEventListener('pointerdown', function (e) {
      if (e.target.closest && e.target.closest('.pick-bar, .pick-sel-bar')) return;
      var markEl = e.target.closest ? e.target.closest('.pick-mark[data-pidx]') : null;
      e.preventDefault();
      if (markEl) {
        var idx = Number(markEl.getAttribute('data-pidx')); st.sel = idx; drag = { type: 'circle', idx: idx, sx: e.clientX, sy: e.clientY, moved: false, id: e.pointerId };
      } else {
        st.sel = -1; drag = { type: 'blank', sx: e.clientX, sy: e.clientY, moved: false, id: e.pointerId };
      }
      draw();
      try { ov.setPointerCapture(e.pointerId); } catch (err) {}
    });
    ov.addEventListener('pointermove', function (e) {
      if (!drag || e.pointerId !== drag.id) return;
      if (Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) > 5) drag.moved = true;
      if (drag.type === 'circle' && drag.moved && st.cands[drag.idx]) {
        st.cands[drag.idx] = { x: E.round(E.clamp(e.clientX / global.innerWidth, 0, 1), 4), y: E.round(E.clamp(e.clientY / global.innerHeight, 0, 1), 4) };
        draw();
      }
    });
    function up(e) {
      if (!drag || (e.pointerId !== undefined && e.pointerId !== drag.id)) return;
      if (drag.type === 'blank') {
        var p = pointFromClient(e.clientX !== undefined ? e.clientX : drag.sx, e.clientY !== undefined ? e.clientY : drag.sy);
        st.cands.push(p); pulse(e.clientX !== undefined ? e.clientX : drag.sx, e.clientY !== undefined ? e.clientY : drag.sy);
      }
      drag = null; draw();
    }
    ov.addEventListener('pointerup', up); ov.addEventListener('pointercancel', function () { drag = null; });
    ov.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('[data-pk]') : null; if (!b) return;
      var k = b.getAttribute('data-pk');
      if (k === 'mode') { st.mode = st.mode === 'sequence' ? 'parallel' : 'sequence'; draw(); }
      else if (k === 'undo') { st.cands.pop(); if (st.sel >= st.cands.length) st.sel = -1; draw(); }
      else if (k === 'clear') { st.cands = []; st.sel = -1; draw(); }
      else if (k === 'up' && st.sel > 0) { var t1 = st.cands.splice(st.sel, 1)[0]; st.cands.splice(st.sel - 1, 0, t1); st.sel--; draw(); }
      else if (k === 'dn' && st.sel >= 0 && st.sel < st.cands.length - 1) { var t2 = st.cands.splice(st.sel, 1)[0]; st.cands.splice(st.sel + 1, 0, t2); st.sel++; draw(); }
      else if (k === 'del' && st.sel >= 0) { st.cands.splice(st.sel, 1); st.sel = -1; draw(); }
      else if (k === 'test') {
        var target = (st.sel >= 0 && st.cands[st.sel]) ? st.cands[st.sel] : st.cands[st.cands.length - 1];
        if (!target) { UI.toast(t('先点屏幕加一个圆圈'), 'err'); return; }
        var tx = target.x * global.innerWidth, ty = target.y * global.innerHeight;
        pulse(tx, ty);
        ov.style.visibility = 'hidden';
        HX.dispatchTapAt(tx, ty);
        setTimeout(function () { if (ov.parentNode) ov.style.visibility = 'visible'; }, 260);
      }
    });
  }

  function mount() {
    if (isNative() && S().clicker.posMode === 'follow') { S().clicker.posMode = 'fixed'; HX.save(); }
    var stage = UI.$('#ckStage');
    if (stage) {
      // 只有「轻点」（手指按下到抬起位移 < 12px、< 650ms）才触发取点；上下滑动滚屏绝不误触
      var press = null;
      stage.addEventListener('pointerdown', function (e) {
        press = { x: e.clientX, y: e.clientY, t: performance.now(), id: e.pointerId, cancel: false };
      });
      stage.addEventListener('pointermove', function (e) {
        if (!press || e.pointerId !== press.id) return;
        if (Math.hypot(e.clientX - press.x, e.clientY - press.y) > 12) press.cancel = true;
        if (S().clicker.posMode === 'follow' && e.buttons && press.moved) setFollowPoint(e);
      });
      function setFollowPoint(e) { var pt = pointFromClient(e.clientX, e.clientY); commitPoints([pt]); sync(); }
      stage.addEventListener('pointerup', function (e) {
        if (!press || e.pointerId !== press.id) return;
        var dx = e.clientX - press.x, dy = e.clientY - press.y, dt = performance.now() - press.t;
        var isTap = !press.cancel && Math.hypot(dx, dy) < 12 && dt < 650;
        press = null;
        if (!isTap) return;
        HX.ripple(e.clientX, e.clientY); HX.haptic(6);
        var spt = pointFromStageEvent(e);
        if (isNative()) { var ss = global.HX.native.screenSize(); openNativePicker(spt && ss ? { x: spt.x * ss.w, y: spt.y * ss.h } : null); }
        else openPicker(spt);
      });
      stage.addEventListener('pointercancel', function () { press = null; });
    }
    function onDocDown(e) {
      if (S().clicker.posMode !== 'follow' || !R().clicker.running) return;
      if (e.target && e.target.closest && e.target.closest('.appbar,.tabbar,.rail,#runDock,#batchBar,.sheet,.sheet-backdrop,#toastRoot,.panel,.pick-overlay,.hx-float-panel,.hx-float-ball')) return;
      commitPoints([pointFromClient(e.clientX, e.clientY)]); sync();
    }
    doc.addEventListener('pointerdown', onDocDown, true);
    HX.onCleanup(function () { doc.removeEventListener('pointerdown', onDocDown, true); closePicker(); });
    renderPresets(); renderPoints(); sync();
  }

  function openNativePicker(candidatePx) {
    if (!global.HX.native.accessibilityEnabled()) { UI.toast(t('需要先开启无障碍服务'), 'err'); global.HX.native.openAccessibilitySettings(); return; }
    var payload = { points: normPoints(), multiMode: S().clicker.multiMode || 'sequence', showMarks: showMarks() };
    if (candidatePx) { payload.cx = Math.round(candidatePx.x); payload.cy = Math.round(candidatePx.y); }
    global.HX.native.pickPoint(payload);
  }

  var actions = HX.actions;
  actions.clickerMain = function () { if (R().clicker.running) HX.stopClicker(); else HX.startClicker(); };
  actions.setInterval = function (el) { var v = Number(el.getAttribute('data-ms')); S().clicker.intervalMs = v; S().clicker.intervalUnit = 'ms'; HX.save(); sync(); };
  actions.setUnit = function (el) {
    var u = el.getAttribute('data-unit'), iv = UI.$('#ckInterval');
    var val = Number(iv && iv.value); if (!isFinite(val)) return;
    S().clicker.intervalUnit = u;
    S().clicker.intervalMs = u === 's' ? Math.round(val * 1000) : Math.round(val);
    S().clicker.intervalMs = Math.max(1, Math.min(600000, S().clicker.intervalMs));
    HX.save(); sync();
  };
  actions.setRhythm = function (el) { S().clicker.rhythm = el.getAttribute('data-rhythm'); HX.save(); sync(); };
  actions.setOutput = function (el) { S().clicker.outputMode = el.getAttribute('data-mode'); HX.save(); sync(); };
  actions.setTriggerMode = function (el) { S().clicker.triggerMode = el.getAttribute('data-mode'); HX.save(); sync(); };
  actions.setPosMode = function (el) {
    var m = el.getAttribute('data-mode'); if (m === 'follow' && isNative()) return;
    S().clicker.posMode = m; if (m === 'follow') S().clicker.presetId = null; HX.save(); renderPresets(); sync();
  };
  actions.setMultiMode = function (el) { S().clicker.multiMode = el.getAttribute('data-mode') === 'parallel' ? 'parallel' : 'sequence'; HX.save(); sync(); };
  actions.toggleMultiResume = function () { S().clicker.multiResume = !S().clicker.multiResume; HX.save(); sync(); };
  actions.movePoint = function (el) {
    var idx = Number(el.getAttribute('data-idx')), dir = Number(el.getAttribute('data-dir')), list = normPoints();
    var ni = idx + dir; if (idx < 0 || idx >= list.length || ni < 0 || ni >= list.length) return;
    var tmp = list[idx]; list[idx] = list[ni]; list[ni] = tmp;
    commitPoints(list); renderPoints(); sync();
  };
  actions.clearPoints = function () { commitPoints([]); renderPoints(); sync(); UI.toast(t('已清空点位')); };
  actions.pickFull = function () { if (isNative()) openNativePicker(); else openPicker(); };
  actions.addPoint = function () { if (isNative()) openNativePicker(); else openPicker(); };
  actions.editPoint = function (el) {
    var idx = Number(el.getAttribute('data-idx'));
    if (isNative()) { openNativePicker(); return; }
    openPicker();
    var st = R().clicker.pickState; if (st && st.setSel) st.setSel(idx);
  };
  actions.deletePoint = function (el) {
    var idx = Number(el.getAttribute('data-idx')), list = normPoints(); if (!(idx >= 0 && idx < list.length)) return;
    list.splice(idx, 1); commitPoints(list); renderPoints(); sync();
    UI.toast(t('已删除第 {0} 点', idx + 1));
  };
  actions.pickCancel = function () { closePicker(); };
  actions.pickConfirm = function () {
    var st = R().clicker.pickState; if (!st) return;
    commitPoints(st.cands || []);
    S().clicker.multiMode = st.mode === 'parallel' ? 'parallel' : 'sequence';
    HX.save(); closePicker(); HX.haptic(8); renderPoints(); sync();
    UI.toast(t('已保存 {0} 个点位', (st.cands || []).length), 'ok');
  };
  actions.addPreset = function () {
    var cfg = S().clicker, pt = cfg.point || { x: 0.5, y: 0.5 }, n = (cfg.presets || []).length + 1;
    UI.promptSheet({ title: t('保存坐标预设'), label: t('预设名称'), value: t('位置 {0}', n), okText: t('保存') }).then(function (name) {
      if (name === null) return;
      var p = { id: UI.uid(), name: name.slice(0, 24) || t('位置 {0}', n), x: pt.x, y: pt.y };
      cfg.presets = cfg.presets || []; cfg.presets.unshift(p);
      cfg.presetId = p.id; cfg.posMode = 'fixed'; HX.save(); renderPresets(); sync();
      UI.toast(t('已保存预设：{0}', p.name), 'ok');
    });
  };
  actions.applyPreset = function (el) {
    var id = el.getAttribute('data-id'), cfg = S().clicker, p = (cfg.presets || []).filter(function (x) { return x.id === id; })[0];
    if (!p) return;
    if (cfg.presetId === id) { cfg.presetId = null; cfg.posMode = isNative() ? 'fixed' : 'follow'; UI.toast(t('已取消套用')); }
    else { commitPoints([{ x: p.x, y: p.y }]); cfg.presetId = id; cfg.posMode = 'fixed'; UI.toast(t('已套用：{0}', p.name), 'ok'); }
    HX.save(); renderPresets(); sync();
  };
  actions.deletePreset = function (el) {
    var id = el.getAttribute('data-id'), cfg = S().clicker;
    cfg.presets = (cfg.presets || []).filter(function (x) { return x.id !== id; });
    if (cfg.presetId === id) cfg.presetId = null;
    HX.save(); renderPresets(); sync();
  };
  actions.bindHotkey = function (el) { HX.bindHotkey(el.getAttribute('data-path'), el.getAttribute('data-label')); };
  actions.toggleUnified = function () { HX.setBranch('unified', !S().settings.unifiedEnabled); sync(); };

  HX.pages.clicker = {
    render: render, mount: mount, sync: sync, refresh: function () { renderPresets(); renderPoints(); sync(); },
    onBind: function (path) { if (path === 'clicker.jitter' || path === 'clicker.holdMs' || path === 'clicker._intervalDisplay' || path === 'clicker.multiCycles') sync(); }
  };
})(window);
