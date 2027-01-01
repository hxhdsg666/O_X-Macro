/* huXuh's Macro · 宏录制（仪器面板） */
(function (global) {
  'use strict';
  var HX = global.HX, UI = global.HXUI, E = global.HXEngine;
  var t = function () { return global.HX_I18N.t.apply(null, arguments); };
  function S() { return HX.state; }
  function R() { return HX.runtime; }
  function isNative() { return !!(global.HX.native && global.HX.native.active()); }

  function rowToggle(title, hint, id, checked, act) {
    return '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t(title)) + '</div><div class="row-hint">' + UI.esc(t(hint)) + '</div></div>' +
      '<button class="switch" id="' + id + '" type="button" role="switch" aria-checked="' + (checked ? 'true' : 'false') + '" data-act="' + act + '" aria-label="' + UI.esc(t(title)) + '"></button></div>';
  }
  function rowBind(title, hint, path) {
    return '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t(title)) + '</div><div class="row-hint">' + UI.esc(t(hint)) + '</div></div>' +
      '<button class="link-btn" type="button" data-act="bindHotkey" data-path="' + path + '" data-label="' + UI.esc(t(title)) + '">' + UI.esc(HX.getPath(S, path) || t('绑定')) + '</button></div>';
  }

  function render() {
    var m = S().macro, h = '';
    h += '<div class="page-head"><div class="page-head-main"><h1 class="page-title">' + UI.esc(t('宏录制')) + '</h1><p class="page-sub">' + UI.esc(t('录下触控手势，按原节奏回放')) + '</p></div></div>';
    if (isNative()) h += '<section class="panel"><div class="panel-body"><p class="note">' + UI.esc(t('原生模式：录制使用全屏悬浮层，回放通过无障碍服务在任意应用上执行')) + '</p></div></section>';
    h += '<div class="page-grid"><div class="col">';
    // 主控
    h += '<section class="panel">' + HX.branchStripHtml('macro');
    h += '<div class="state-line"><span class="led" id="mcLed"></span><span class="state" id="mcState"></span><span class="detail" id="mcDetail"></span></div>';
    h += '<div class="hero-actions"><button class="btn btn-primary btn-lg btn-block" id="mcMain" type="button" data-act="macroMain"></button>' +
      '<button class="icon-btn" id="mcSub" type="button" data-act="macroSub" style="display:none"></button></div>';
    h += '<div class="panel-foot"><p class="note" id="mcHint"></p></div></section>';
    // 当前脚本
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('layers') + UI.esc(t('当前脚本')) + '</h2><button class="link-btn" type="button" data-act="pickScript">' + UI.esc(t('选择脚本')) + '</button></div>';
    h += '<div class="panel-body"><div class="cur-script"><div class="cur-script-main"><div id="mcScriptName" style="font-size:16px;font-weight:700"></div><div id="mcScriptMeta" class="note" style="margin-top:4px"></div></div><button class="btn btn-sm" id="mcSaveDraft" type="button" data-act="saveDraft" style="display:none">' + UI.esc(t('保存')) + '</button></div>';
    h += '<button class="btn btn-block" id="mcPlay" type="button" data-act="macroPlay" style="margin-top:12px"></button>';
    h += '<div class="btn-row" style="margin-top:8px"><button class="btn btn-sm btn-primary" id="mcPlayOrigin" type="button" data-act="macroPlayOrigin">' + UI.esc(t('去原页面回放')) + '</button><button class="btn btn-sm" id="mcCont" type="button" data-act="macroResumeLast">' + UI.esc(t('接着上次')) + '</button></div>';
    h += '<button class="btn btn-block btn-ghost" id="mcHoldBtn" type="button" style="margin-top:8px">' + UI.esc(t('按住接着放（松手停在断点）')) + '</button>';
    h += '<p class="note" style="margin-top:8px">' + UI.esc(t('和电脑端一样：按住播放，松手停在断点，再按住从上次的动作接着放；点「接着上次」可直接续接上次急停/暂停的位置')) + '</p></div></section>';
    // 事件流
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('record') + UI.esc(t('事件流')) + '</h2><span class="panel-meta" id="mcEvCount"></span><button class="link-btn" type="button" id="mcClear" data-act="clearEvents">' + UI.esc(t('清空')) + '</button></div>';
    h += '<div class="panel-body tight" id="macroEvents"></div></section>';
    h += '</div><div class="col">';
    // 录制范围
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('record') + UI.esc(t('录制范围')) + '</h2></div>';
    h += rowToggle('录制点击', '记录轻点动作', 'mcRecTaps', m.recordTaps, 'toggleRecTaps');
    h += rowToggle('录制长按', '按住超过阈值的点击记为长按', 'mcRecLong', m.recordLong, 'toggleRecLong');
    h += rowToggle('录制滑动', '关闭后只录点击', 'mcRecSwipes', m.recordSwipes, 'toggleRecordSwipes');
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('长按阈值')) + '</span><span class="val">' + (m.holdLongMs || 400) + ' ms</span></div><input class="range" type="range" min="200" max="1500" step="50" data-bind="macro.holdLongMs" data-kind="int" value="' + (m.holdLongMs || 400) + '"></div>';
    h += '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('目标范围')) + '</div><div class="row-hint">' + UI.esc(t('全局屏幕或指定应用')) + '</div></div><div class="seg" style="flex:0 0 132px" id="mcScope"><button type="button" data-act="setScope" data-scope="global">' + UI.esc(t('全局')) + '</button><button type="button" data-act="setScope" data-scope="app">' + UI.esc(t('目标应用')) + '</button></div></div>';
    if (isNative()) h += '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('当前前台应用')) + '</div></div><span class="row-val" id="mcTargetApp">' + UI.esc(R().screen.app || '—') + '</span></div>';
    h += '</section>';
    // 回放参数
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('play') + UI.esc(t('回放参数')) + '</h2></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('回放速度')) + '</span><span class="val" id="mcSpeedVal">' + Number(m.speed).toFixed(1) + '×</span></div><input class="range" id="mcSpeed" type="range" min="0.5" max="5" step="0.1" data-bind="macro.speed" data-kind="float" data-min="0.5" data-max="5" value="' + UI.esc(m.speed) + '"></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('循环次数')) + '</span></div><input class="input num" id="mcLoops" type="number" min="1" max="999" step="1" data-bind="macro.loops" data-kind="int" data-min="1" data-max="999" value="' + UI.esc(m.loops) + '"></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('循环间隙')) + '</span></div><input class="input num" id="mcGap" type="number" min="0" max="60000" step="100" data-bind="macro.gapMs" data-kind="int" data-min="0" data-max="60000" value="' + UI.esc(m.gapMs) + '"><p class="field-hint">' + UI.esc(t('单位 ms，0 = 无间隔')) + '</p></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('长按压短')) + '</span><span class="val">' + (m.holdShorten || 0) + ' ms</span></div><input class="range" type="range" min="0" max="1000" step="50" data-bind="macro.holdShorten" data-kind="int" value="' + (m.holdShorten || 0) + '"><p class="field-hint">' + UI.esc(t('超过该时长的长按压成一次短按，0 = 不压缩')) + '</p></div>';
    h += rowToggle('循环回放', '一直重复直到手动停止', 'mcLoopForever', m.loopForever, 'toggleLoopForever');
    h += rowToggle('跳过开头等待', '跳过第一个动作前的等待', 'mcTrimStart', m.trimStart, 'toggleTrimStart');
    h += rowToggle('轨迹重锚', '按录制时的相对坐标回放', 'mcReanchor', m.reanchor, 'toggleReanchor');
    if (isNative()) {
      h += rowToggle('回放前切回录制页面', '自动回到录制时的 App 再回放（已开应用只置顶不重启）', 'mcReturnApp', m.returnToApp !== false, 'toggleReturnApp');
      h += rowToggle('后台投递', '不抢前台焦点直接发手势（实验）', 'mcBackground', m.background, 'toggleBackground');
    } else h += rowToggle('在真实页面回放', '直接点击页面上的真实按钮；关闭只在舞台预览轨迹', 'mcTapUi', !!m.tapUi, 'toggleTapUi');
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('回放触发方式')) + '</span></div><div class="seg" id="mcTrigSeg"><button type="button" data-act="setMacroTrigMode" data-mode="toggle">' + UI.esc(t('按一下切换')) + '</button><button type="button" data-act="setMacroTrigMode" data-mode="hold">' + UI.esc(t('按住接着放')) + '</button></div></div>';
    h += '</section>';
    // 快捷键
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('key') + UI.esc(t('快捷键')) + '</h2></div>';
    h += rowBind('录制键', '按一下进入待命，再按一下开始或结束', 'macro.recordHotkey');
    h += rowBind('回放键', '回放当前选中的脚本', 'macro.playHotkey');
    h += rowBind('停止键', '录制与回放都能立刻中断', 'macro.stopHotkey');
    h += '</section>';
    h += '</div></div>';
    return h;
  }
  function typeIcon(ev) { return ev.type === 'swipe' ? 'swipe' : (ev.hold ? 'clock' : 'tap'); }
  function shortMs(ms) { return ms < 1000 ? Math.round(ms) + ' ms' : E.formatDuration(ms); }
  function eventDesc(ev) {
    if (ev.type === 'swipe') return t('滑动') + ' · ' + E.formatPct(ev.x1) + ',' + E.formatPct(ev.y1) + ' → ' + E.formatPct(ev.x2) + ',' + E.formatPct(ev.y2) + ' · ' + shortMs(ev.dur || 0);
    if (ev.type === 'wait') return t('等待') + ' ' + shortMs(ev.ms || 0);
    return (ev.hold ? t('长按') + ' ' + (ev.hold / 1000).toFixed(1) + 's · ' : t('点击') + ' · ') + E.formatPct(ev.x) + ', ' + E.formatPct(ev.y);
  }
  function currentEvents() { return R().rec.active ? R().rec.events : R().editor.events; }
  function renderEvents() {
    var box = UI.$('#macroEvents'); if (!box) return;
    var r = R(), evs = currentEvents(), live = r.rec.active;
    if (UI.$('#mcEvCount')) UI.$('#mcEvCount').textContent = evs.length ? t('{0} 条', evs.length) : '';
    var cb = UI.$('#mcClear'); if (cb) cb.style.display = (!live && evs.length) ? '' : 'none';
    if (!evs.length) {
      box.innerHTML = '<div class="empty"><div class="empty-title">' + UI.esc(t(live ? '等待第一个动作' : '还没有事件')) + '</div><div class="empty-hint">' + UI.esc(t(live ? '在屏幕上点击、长按或滑动' : '点「开始录制」录一段，或从脚本库选一个脚本')) + '</div></div>';
      return;
    }
    var limit = live ? Math.min(evs.length, 200) : (r.expandedEvents ? Math.min(evs.length, 300) : Math.min(evs.length, 10));
    var rows = '';
    for (var i = 0; i < limit; i++) { var ev = evs[i];
      rows += '<div class="ev-row"><span class="ev-idx">' + (i + 1) + '</span><span class="ev-ic">' + UI.icon(typeIcon(ev)) + '</span><span class="ev-desc">' + UI.esc(eventDesc(ev)) + '</span><span class="ev-time">' + E.formatDuration(ev.at || 0) + '</span></div>';
    }
    var html = rows;
    if (!live && evs.length > 10) html += '<div class="panel-foot"><button class="btn btn-sm btn-block" type="button" data-act="toggleEvents">' + UI.esc(r.expandedEvents ? t('收起预览') : t('展开全部 {0} 条', evs.length)) + '</button></div>';
    if (!live && r.editor.savedId && evs.length !== (HX.findScript(r.editor.savedId) || { events: [] }).events.length) html += '<div class="panel-foot"><button class="btn btn-sm btn-block" type="button" data-act="previewEvents">' + UI.esc(t('重新载入脚本预览')) + '</button></div>';
    box.innerHTML = html;
  }
  function sync() {
    var r = R(), pb = r.pb, rec = r.rec, ed = r.editor, m = S().macro;
    var led = UI.$('#mcLed'); if (!led) return;
    var status, meta, mainIcon, mainText, mainCls, subShow = false, subIcon = 'x', subLabel = t('取消录制'), hint = '';
    if (rec.active) {
      led.className = 'led rec'; status = t('录制中');
      meta = rec.native ? t('悬浮层录制') : t('{0} 条 · {1}', rec.events.length, E.formatClock(rec.elapsedMs || 0));
      mainIcon = 'stop'; mainText = t('停止并保存'); mainCls = 'btn-danger'; subShow = true; subLabel = t('取消录制');
      hint = t(rec.native ? '在悬浮层点击或滑动，完成后点悬浮层上的「停止并保存」' : '在页面上点击或滑动，完成后点「停止并保存」');
    } else if (pb.active) {
      led.className = 'led ' + (pb.paused ? 'pause' : 'run'); status = pb.paused ? t('已暂停') : t('回放中');
      meta = t('{0}/{1} · 第 {2} 轮', pb.idx, pb.total, (pb.loop || 0) + 1);
      if (pb.paused) { mainIcon = 'play'; mainText = t('继续回放'); mainCls = 'btn-primary'; subShow = true; subIcon = 'stop'; subLabel = t('结束回放'); }
      else { mainIcon = 'stop'; mainText = t('停止回放'); mainCls = 'btn-danger'; subShow = true; subIcon = 'pause'; subLabel = t('暂停'); }
      hint = t('回放中可随时暂停或停止');
    } else {
      led.className = 'led'; status = ed.events.length ? t('待回放') : t('未运行');
      meta = ed.events.length ? t('时长 {0}', E.formatDuration(ed.duration)) : '';
      mainIcon = 'record'; mainText = t('开始录制'); mainCls = 'btn-primary';
      hint = t(ed.events.length ? '已选好脚本，调好参数后点「开始回放」' : '点「开始录制」，或先从脚本库选一个脚本');
    }
    var brOk = HX.canRun('macro');
    if (!rec.active && !pb.active && !brOk) {
      status = !S().settings.power ? t('总开关已关') : t('支路已关闭');
      mainIcon = 'record'; mainText = status; mainCls = 'btn-primary';
      hint = HX.branchBlockedReason('macro');
    } else if (pb.active && pb.paused && !HX.canRun(pb.branch || 'macro')) {
      mainText = t('支路已关闭'); mainCls = 'btn-primary';
    }
    if (UI.$('#mcState')) UI.flashText(UI.$('#mcState'), status);
    if (UI.$('#mcDetail')) UI.$('#mcDetail').textContent = meta;
    var main = UI.$('#mcMain');
    if (main) {
      main.className = 'btn btn-lg btn-block ' + mainCls; main.disabled = !rec.active && !pb.active && !brOk; main.innerHTML = UI.icon(mainIcon) + '<span>' + UI.esc(mainText) + '</span>';
      // 运行状态翻转（空闲→录制 / 回放→停止 等）时主按钮弹一下
      var stKey = rec.active ? 'r' : (pb.active ? (pb.paused ? 'p' : 'b') : 'i');
      if (r._lastMainState !== undefined && r._lastMainState !== stKey) UI.pop(main, 'state-pop');
      r._lastMainState = stKey;
    }
    var sub = UI.$('#mcSub'); if (sub) { sub.style.display = subShow ? '' : 'none'; sub.innerHTML = UI.icon(subIcon); sub.setAttribute('aria-label', subLabel); }
    if (UI.$('#mcHint')) UI.$('#mcHint').textContent = hint;
    if (UI.$('#mcScriptName')) UI.$('#mcScriptName').textContent = ed.events.length || ed.name ? (ed.name || t('未保存的录制')) : t('未选择脚本');
    var sm = UI.$('#mcScriptMeta'); if (sm) sm.innerHTML = ed.events.length ? UI.esc(t('{0} 条事件 · 时长 {1}', ed.events.length, E.formatDuration(ed.duration))) + ' · <span class="tag">' + UI.esc(ed.savedId ? t('已保存') : t('未保存')) + '</span>' : UI.esc(t('从脚本库挑一个，或先录一段'));
    var sd = UI.$('#mcSaveDraft'); if (sd) sd.style.display = (!rec.active && ed.events.length && !ed.savedId) ? '' : 'none';
    var pl = UI.$('#mcPlay'); if (pl) { pl.className = 'btn btn-block ' + (pb.active ? 'btn-danger' : 'btn-primary'); pl.disabled = !pb.active && (!ed.events.length || !brOk); pl.innerHTML = UI.icon(pb.active ? 'stop' : 'play') + '<span>' + UI.esc(pb.active ? t('停止回放') : (!brOk ? status : t('开始回放'))) + '</span>'; }
    var originBtn = UI.$('#mcPlayOrigin'); if (originBtn) originBtn.disabled = !pb.active && !brOk;
    var holdBtn = UI.$('#mcHoldBtn'); if (holdBtn) holdBtn.disabled = !brOk;
    HX.syncBranchStrip('macro');
    var set = function (id, on) { var e = UI.$(id); if (e) e.setAttribute('aria-checked', on ? 'true' : 'false'); };
    set('#mcRecTaps', m.recordTaps); set('#mcRecLong', m.recordLong); set('#mcRecSwipes', m.recordSwipes);
    set('#mcLoopForever', m.loopForever); set('#mcTrimStart', m.trimStart); set('#mcReanchor', m.reanchor); set('#mcBackground', m.background); set('#mcTapUi', !!m.tapUi); set('#mcReturnApp', m.returnToApp !== false);
    UI.$$('[data-act="setMacroTrigMode"]').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-mode') === (m.triggerMode || 'toggle')); });
    var cbtn = UI.$('#mcCont'); if (cbtn) { var cp = S().macro.checkpoint, has = HX.hasCheckpoint && HX.hasCheckpoint(); cbtn.disabled = !has && !pb.active; cbtn.textContent = (pb.active && pb.paused) ? t('继续回放') : (has && cp && cp.idx > 0 ? t('接着第 {0} 条', cp.idx + 1) : t('接着上次')); }
    UI.$$('#mcScope button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-scope') === (m.scope || 'global')); });
    var sp = UI.$('#mcSpeed'); if (sp && doc.activeElement !== sp) sp.value = m.speed;
    if (UI.$('#mcSpeedVal')) UI.$('#mcSpeedVal').textContent = Number(m.speed).toFixed(1) + '×';
    var lp = UI.$('#mcLoops'); if (lp) { if (doc.activeElement !== lp) lp.value = m.loops; lp.disabled = !!m.loopForever; }
    var gp = UI.$('#mcGap'); if (gp && doc.activeElement !== gp) gp.value = m.gapMs;
    UI.$$('[data-act="bindHotkey"]').forEach(function (b) { var p = b.getAttribute('data-path'); b.textContent = HX.getPath(S, p) || t('绑定'); });
    var ta = UI.$('#mcTargetApp'); if (ta) ta.textContent = R().screen.app || '—';
  }
  function openSaveSheet(events, duration, meta) {
    var def = HX.defaultScriptName();
    var h = UI.sheet({ title: t('保存录制'), body: '<div class="field"><div class="field-label"><span>' + UI.esc(t('脚本名称')) + '</span></div><input id="mcSaveName" class="input" type="text" maxlength="40" value="' + UI.esc(def) + '"></div><p class="note" style="margin-top:12px">' + UI.esc(t('{0} 条事件 · 时长 {1}', events.length, E.formatDuration(duration))) + '</p><div class="sheet-actions"><button class="btn btn-ghost" type="button" data-save="0">' + UI.esc(t('取消')) + '</button><button class="btn btn-primary" type="button" data-save="1">' + UI.esc(t('保存')) + '</button></div>' });
    var input = UI.$('#mcSaveName', h.el), done = false;
    function finish(save) {
      if (done) return; done = true;
      if (!h._closed) h.close();
      if (save) {
        var m2 = Object.assign({ source: 'record' }, meta || {});
        var script = HX.createScript({ name: input.value.trim() || def, events: events, meta: m2, app: m2.pkg || 'huXuh 手机版' });
        HX.setEditorFromScript(script, true); R().flashId = script.id; HX.go('scripts');
        UI.toast(t('已保存：{0}', script.name), 'ok');
      } else {
        R().editor = { events: events, duration: duration, name: def, savedId: null, origin: 'record' }; R().editor.meta = meta || { source: 'record' };
        S().macro.currentId = null; HX.save(); if (HX.tab === 'macro') { renderEvents(); sync(); }
      }
    }
    h.el.addEventListener('click', function (e) { var b = e.target.closest ? e.target.closest('[data-save]') : null; if (b) finish(b.getAttribute('data-save') === '1'); });
    if (input) input.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); finish(true); } });
    var prev = h.onClose; h.onClose = function () { if (prev) prev(); finish(false); };
    setTimeout(function () { try { input.focus(); input.select(); } catch (e) {} }, 80);
  }
  function bindHoldPlay() {
    var hb = UI.$('#mcHoldBtn'); if (!hb) return;
    var holding = false;
    function startHold(e) {
      e.preventDefault(); if (holding) return; holding = true; hb.classList.add('btn-primary');
      if (R().pb.active && R().pb.paused) HX.resumePlayback(); else if (!R().pb.active) HX.continueLastPlayback();
    }
    function endHold() {
      if (!holding) return; holding = false; hb.classList.remove('btn-primary');
      if (R().pb.active && !R().pb.paused) HX.pausePlayback();
    }
    hb.addEventListener('pointerdown', startHold);
    hb.addEventListener('pointerup', endHold); hb.addEventListener('pointerleave', endHold); hb.addEventListener('pointercancel', endHold);
  }
  HX.pages.macro = { render: render, mount: function () { renderEvents(); sync(); bindHoldPlay(); }, renderEvents: renderEvents, sync: sync, openSaveSheet: openSaveSheet,
    onBind: function (path) { if (path === 'macro.speed') { var v = UI.$('#mcSpeedVal'); if (v) v.textContent = Number(S().macro.speed).toFixed(1) + '×'; } } };
  var doc = global.document, actions = HX.actions;
  actions.macroMain = function () {
    var r = R();
    if (r.rec.active) { HX.stopRecordingSave(); return; }
    if (r.pb.active) { if (r.pb.paused) HX.resumePlayback(); else HX.stopPlayback(); return; }
    HX.startRecording();
  };
  actions.macroSub = function () { var r = R(); if (r.rec.active) HX.cancelRecording(); else if (r.pb.active) { if (r.pb.paused) HX.stopPlayback(); else HX.pausePlayback(); } };
  actions.macroPlay = function () { var r = R(); if (r.pb.active) HX.stopPlayback(); else if (r.editor.events.length) HX.startPlayback(HX.editorScript(), 'macro'); else UI.toast(t('先选一个脚本，或录一段'), 'err'); };
  actions.pickScript = function () { if (R().rec.active || R().pb.active) { UI.toast(t('先停止当前任务，再选择脚本'), 'err'); return; } R().pick = true; HX.go('scripts'); };
  actions.saveDraft = function () {
    var ed = R().editor; if (!ed.events.length) return;
    UI.promptSheet({ title: t('保存到脚本库'), label: t('脚本名称'), value: ed.name || HX.defaultScriptName(), okText: t('保存') }).then(function (name) {
      if (name === null) return;
      var s = HX.createScript({ name: name || ed.name || HX.defaultScriptName(), events: ed.events, meta: Object.assign({ source: 'record' }, ed.meta || {}), app: (ed.meta && ed.meta.pkg) || 'huXuh 手机版' });
      HX.setEditorFromScript(s, true); R().flashId = s.id; renderEvents(); sync(); UI.toast(t('已保存：{0}', s.name), 'ok');
    });
  };
  actions.toggleEvents = function () { R().expandedEvents = !R().expandedEvents; renderEvents(); };
  actions.clearEvents = function () { var r = R(); if (r.rec.active) return; HX.clearEditor(false); };
  actions.previewEvents = function () { var s = HX.findScript(R().editor.savedId); if (s) { HX.setEditorFromScript(s, true); renderEvents(); sync(); } };
  actions.toggleLoopForever = function () { S().macro.loopForever = !S().macro.loopForever; HX.save(); sync(); };
  actions.toggleRecordSwipes = function () { S().macro.recordSwipes = !S().macro.recordSwipes; HX.save(); sync(); };
  actions.toggleRecTaps = function () { S().macro.recordTaps = !S().macro.recordTaps; HX.save(); sync(); };
  actions.toggleRecLong = function () { S().macro.recordLong = !S().macro.recordLong; HX.save(); sync(); };
  actions.toggleTrimStart = function () { S().macro.trimStart = !S().macro.trimStart; HX.save(); sync(); };
  actions.toggleReanchor = function () { S().macro.reanchor = !S().macro.reanchor; HX.save(); sync(); };
  actions.toggleBackground = function () { S().macro.background = !S().macro.background; HX.save(); sync(); };
  actions.toggleTapUi = function () { S().macro.tapUi = !S().macro.tapUi; HX.save(); sync(); };
  actions.toggleReturnApp = function () { S().macro.returnToApp = S().macro.returnToApp === false; HX.save(); sync(); };
  actions.setMacroTrigMode = function (el) { S().macro.triggerMode = el.getAttribute('data-mode') === 'hold' ? 'hold' : 'toggle'; HX.save(); sync(); };
  actions.macroPlayOrigin = function () { HX.playOnOrigin(R().editor.events.length ? HX.editorScript() : null); };
  actions.macroResumeLast = function () { HX.continueLastPlayback(); };
  actions.setScope = function (el) { S().macro.scope = el.getAttribute('data-scope'); HX.save(); sync(); };
  actions.bindHotkey = function (el) { HX.bindHotkey(el.getAttribute('data-path'), el.getAttribute('data-label')); };
})(window);