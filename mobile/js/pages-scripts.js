/* huXuh's Macro · 脚本库（仪器面板） */
(function (global) {
  'use strict';
  var HX = global.HX, UI = global.HXUI, E = global.HXEngine;
  var t = function () { return global.HX_I18N.t.apply(null, arguments); };
  function S() { return HX.state; }
  function R() { return HX.runtime; }

  function render() {
    var r = R(), h = '';
    h += '<div class="page-head"><div class="page-head-main"><h1 class="page-title">' + UI.esc(t('脚本库')) + '</h1><p class="page-sub" id="scSub"></p></div></div>';
    h += '<div class="banner" id="scPickBanner" style="display:none;border:1px solid var(--accent);padding:12px 16px;margin-bottom:16px;font-size:14px">' + UI.esc(t('选择模式 · 点「选择」带回宏录制页')) + ' <button class="link-btn" type="button" data-act="cancelPick" style="margin-left:8px">' + UI.esc(t('取消')) + '</button></div>';
    h += HX.branchStripHtml('scripts');
    h += '<section class="panel"><div class="toolbar">';
    h += '<div class="toolbar-row"><div class="input-wrap search-wrap" style="flex:1;min-width:0">' + UI.icon('search') + '<input id="scriptSearch" class="input has-icon has-tail" type="search" placeholder="' + UI.esc(t('搜索名称 / 应用')) + '" value="' + UI.esc(r.search || '') + '" data-bind="ui.search" autocomplete="off"><button class="icon-btn tail-btn" id="scClearSearch" type="button" data-act="clearSearch" aria-label="' + UI.esc(t('清空搜索')) + '">' + UI.icon('x') + '</button></div></div>';
    h += '<div class="toolbar-row tool-btns"><div class="seg" id="scSort"><button type="button" data-act="setSort" data-sort="recent">' + UI.esc(t('最近')) + '</button><button type="button" data-act="setSort" data-sort="name">' + UI.esc(t('名称')) + '</button><button type="button" data-act="setSort" data-sort="duration">' + UI.esc(t('时长')) + '</button></div>' +
      '<button class="btn btn-sm" id="scBatchBtn" type="button" data-act="toggleBatch">' + UI.esc(t('批量')) + '</button>' +
      '<button class="icon-btn" type="button" data-act="importScripts" aria-label="' + UI.esc(t('导入')) + '">' + UI.icon('upload') + '</button>' +
      '<button class="icon-btn" type="button" data-act="exportScripts" aria-label="' + UI.esc(t('导出')) + '">' + UI.icon('download') + '</button></div>';
    h += '</div><div class="panel-body tight" id="scriptsGrid"></div></section>';
    return h;
  }
  function filtered() {
    var r = R(), list = S().scripts.slice(), q = String(r.search || '').trim().toLowerCase();
    if (q) list = list.filter(function (s) { return (String(s.name || '') + ' ' + String(s.app || '')).toLowerCase().indexOf(q) >= 0; });
    if (r.sort === 'name') list.sort(function (a, b) { return String(a.name || '').localeCompare(String(b.name || ''), 'zh-Hans-CN'); });
    else if (r.sort === 'duration') list.sort(function (a, b) { return (b.duration || 0) - (a.duration || 0); });
    else list.sort(function (a, b) { return new Date(b.created || 0) - new Date(a.created || 0); });
    return list;
  }
  function metaLine(s) {
    var ai = !!(s.meta && s.meta.source === 'ai');
    return '<span class="tag' + (ai ? ' ai' : '') + '">' + UI.esc(ai ? t('AI 生成') : t('录制')) + '</span>' +
      '<span>' + UI.esc(t('{0} 条', (s.events || []).length)) + '</span><span>·</span><span>' + UI.esc(E.formatDuration(s.duration || 0)) + '</span><span>·</span><span>' + UI.esc(UI.formatTimeAgo(s.created)) + '</span>';
  }
  function renderList() {
    var grid = UI.$('#scriptsGrid'); if (!grid) return;
    var r = R(), all = S().scripts, pick = r.pick, batch = r.batch, pb = r.pb;
    if (r.flashId) { r.search = ''; var inp = UI.$('#scriptSearch'); if (inp) inp.value = ''; }
    var list = filtered();
    var sub = UI.$('#scSub'); if (sub) sub.textContent = pick ? t('选择模式 · 共 {0} 条 · 点「选择」带回', all.length) : (String(r.search || '').trim() ? t('找到 {0} / {1} 条', list.length, all.length) : t('共 {0} 条 · 本地保存', all.length));
    var banner = UI.$('#scPickBanner'); if (banner) banner.style.display = pick ? 'block' : 'none';
    var bb = UI.$('#scBatchBtn'); if (bb) { bb.textContent = batch ? t('完成') : t('批量'); bb.className = 'btn btn-sm ' + (batch ? 'btn-primary' : ''); bb.style.display = pick ? 'none' : ''; }
    UI.$$('#scSort button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-sort') === r.sort); });
    var cs = UI.$('#scClearSearch'); if (cs) cs.style.display = String(r.search || '').length ? '' : 'none';
    if (!all.length) {
      grid.innerHTML = '<div class="empty"><div class="empty-title">' + UI.esc(t('还没有录制')) + '</div><div class="empty-hint">' + UI.esc(t('在宏录制页点「开始录制」，录完保存到脚本库')) + '</div><button class="btn btn-primary" type="button" data-act="goMacroRecord">' + UI.icon('record') + UI.esc(t('去录一段')) + '</button></div>';
      HX.syncBatchBar && HX.syncBatchBar(); return;
    }
    if (!list.length) { grid.innerHTML = '<div class="empty"><div class="empty-title">' + UI.esc(t('没有匹配的脚本')) + '</div><div class="empty-hint">' + UI.esc(t('换个关键词，或清空搜索框')) + '</div></div>'; HX.syncBatchBar && HX.syncBatchBar(); return; }
    var html = '';
    list.forEach(function (s) {
      var playing = pb.active && pb.script && pb.script.id === s.id, paused = playing && pb.paused, checked = !!r.selected[s.id];
      var cls = 'script-item' + (playing ? ' playing' : '') + (checked ? ' selected' : '') + (pick ? ' pickable' : '');
      var attrs = ' data-script-id="' + UI.esc(s.id) + '"';
      if (pick) attrs += ' data-act="pickScriptCard" data-id="' + UI.esc(s.id) + '"';
      else if (batch) attrs += ' data-act="toggleSelect" data-id="' + UI.esc(s.id) + '"';
      html += '<div class="' + cls + '"' + attrs + '><div class="script-top">';
      if (batch && !pick) html += '<span class="check' + (checked ? ' on' : '') + '">' + UI.icon('check') + '</span>';
      html += '<div class="script-main"><div class="script-name">' + UI.esc(s.name) + '</div><div class="script-meta">' + metaLine(s) + '</div></div></div>';
      html += '<div class="script-actions">';
      if (pick) html += '<button class="btn btn-primary btn-sm btn-play script-play" type="button" data-act="pickScriptCard" data-id="' + UI.esc(s.id) + '">' + UI.esc(t('选择')) + '</button>';
      else if (batch) html += '<span class="note">' + UI.esc(checked ? t('已选中') : t('点条目勾选')) + '</span>';
      else {
        var sCan = HX.canRun('scripts');
        html += '<button class="btn btn-sm script-play ' + (playing ? 'btn-danger' : '') + '" type="button" data-act="playScript" data-role="play" data-id="' + UI.esc(s.id) + '"' + (!playing && !sCan ? ' disabled' : '') + '>' + UI.icon(playing ? 'stop' : 'play') + '<span>' + UI.esc(playing ? (paused ? t('继续') : t('停止')) : (sCan ? t('回放') : t('支路已关闭'))) + '</span></button>';
        html += '<button class="btn btn-sm" type="button" data-act="playScriptOrigin" data-role="origin" data-id="' + UI.esc(s.id) + '" title="' + UI.esc(sCan ? t('回到录制时的页面回放') : HX.branchBlockedReason('scripts')) + '"' + (!sCan ? ' disabled' : '') + '>' + UI.esc(t('原位回放')) + '</button>';
        if (playing && !paused) html += '<button class="btn btn-sm" type="button" data-act="pbToggle">' + UI.esc(t('暂停')) + '</button>';
        html += '<button class="icon-btn" type="button" data-act="bindScriptHotkey" data-id="' + UI.esc(s.id) + '" title="' + UI.esc(t('独立热键')) + '">' + UI.icon('key') + '</button>';
        html += '<button class="icon-btn" type="button" data-act="editScript" data-id="' + UI.esc(s.id) + '" title="' + UI.esc(t('编辑')) + '">' + UI.icon('edit') + '</button>';
        html += '<button class="icon-btn" type="button" data-act="duplicateScript" data-id="' + UI.esc(s.id) + '" title="' + UI.esc(t('复制')) + '">' + UI.icon('copy') + '</button>';
        html += '<button class="icon-btn danger" type="button" data-act="deleteScript" data-id="' + UI.esc(s.id) + '" title="' + UI.esc(t('删除')) + '">' + UI.icon('trash') + '</button>';
      }
      html += '</div>';
      if (!pick && !batch && s.hotkey) html += '<div class="script-meta" style="margin-top:8px">' + UI.esc(t('独立热键')) + ' <span class="tag">' + UI.esc(s.hotkey) + '</span></div>';
      html += '</div>';
    });
    grid.innerHTML = html;
    HX.syncBatchBar && HX.syncBatchBar();
    if (r.flashId) { var card = UI.$('.script-item[data-script-id="' + r.flashId + '"]', grid); r.flashId = null; if (card) { try { card.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) {} } }
  }
  function sync() {
    var pb = R().pb, sCan = HX.canRun('scripts');
    HX.syncBranchStrip('scripts');
    UI.$$('.script-item').forEach(function (item) {
      var id = item.getAttribute('data-script-id'), playing = !!(pb.active && pb.script && pb.script.id === id);
      item.classList.toggle('playing', !!playing);
      var bp = item.querySelector('[data-role="play"]');
      if (bp) {
        bp.disabled = !playing && !sCan;
        if (!playing) { bp.className = 'btn btn-sm script-play'; bp.innerHTML = UI.icon('play') + '<span>' + UI.esc(sCan ? t('回放') : t('支路已关闭')) + '</span>'; }
      }
      var bo = item.querySelector('[data-role="origin"]'); if (bo) bo.disabled = !sCan;
    });
  }
  function exportList(list) {
    if (!list.length) { UI.toast(t('没有可导出的录制'), 'err'); return; }
    var payload = { version: 1, kind: 'huxuh-macro', exportedAt: new Date().toISOString(), scripts: list }, d = new Date();
    var ok = UI.download('huxuh-macro-' + d.getFullYear() + String(d.getMonth()+1).padStart(2,'0') + String(d.getDate()).padStart(2,'0') + '.json', JSON.stringify(payload, null, 2));
    UI.toast(ok ? t('已导出 {0} 条录制', list.length) : t('导出失败'), ok ? 'ok' : 'err');
  }
  HX.pages.scripts = { render: render, mount: function () { renderList(); sync(); }, sync: sync, renderList: renderList, filteredIds: function () { return filtered().map(function (s) { return s.id; }); } };
  var actions = HX.actions;
  actions.setSort = function (el) { R().sort = el.getAttribute('data-sort'); HX.save(); renderList(); };
  actions.clearSearch = function () { R().search = ''; var i = UI.$('#scriptSearch'); if (i) i.value = ''; renderList(); };
  actions.toggleBatch = function () { var r = R(); if (r.pick) return; r.batch = !r.batch; r.selected = {}; renderList(); };
  actions.toggleSelect = function (el) { var r = R(); if (!r.batch || r.pick) return; var id = el.getAttribute('data-id'); r.selected[id] = !r.selected[id]; renderList(); };
  actions.batchAll = function () { var r = R(), ids = HX.pages.scripts.filteredIds(), allOn = ids.length && ids.every(function (id) { return r.selected[id]; }); ids.forEach(function (id) { if (allOn) delete r.selected[id]; else r.selected[id] = true; }); renderList(); };
  actions.batchExport = function () { var r = R(), ids = Object.keys(r.selected).filter(function (id) { return r.selected[id]; }); exportList(S().scripts.filter(function (s) { return ids.indexOf(s.id) >= 0; })); };
  actions.batchDelete = function () {
    var r = R(), ids = Object.keys(r.selected).filter(function (id) { return r.selected[id]; }); if (!ids.length) return;
    UI.confirmSheet({ title: t('删除选中脚本'), message: t('删除这 {0} 条录制？\n删除后无法恢复。', ids.length), okText: t('删除'), danger: true }).then(function (ok) {
      if (!ok) return;
      S().scripts = S().scripts.filter(function (s) { return ids.indexOf(s.id) < 0; });
      if (r.editor.savedId && ids.indexOf(r.editor.savedId) >= 0) HX.clearEditor(true);
      if (r.pb.active && r.pb.script && ids.indexOf(r.pb.script.id) >= 0) HX.stopPlayback();
      r.selected = {}; r.batch = false; HX.save(); renderList(); sync(); HX.sync(); UI.toast(t('已删除 {0} 条', ids.length), 'ok');
    });
  };
  actions.exportScripts = function () { exportList(S().scripts.slice()); };
  actions.importScripts = function () { HX.triggerImport('scripts'); };
  actions.playScript = function (el) {
    var id = el.getAttribute('data-id'), pb = R().pb;
    if (pb.active && pb.script && pb.script.id === id) { HX.stopPlayback(); sync(); return; }
    var s = HX.findScript(id); if (s) HX.startPlayback(s, 'scripts'); sync();
  };
  actions.pbToggle = function () { HX.togglePlaybackPause(); renderList(); };
  actions.playScriptOrigin = function (el) {
    var id = el.getAttribute('data-id'), s = HX.findScript(id); if (!s) return;
    if (R().pb.active) { UI.toast(t('先停止当前回放，再去原位回放'), 'err'); return; }
    HX.playOnOrigin(s, { branch: 'scripts' }); renderList();
  };
  actions.pickScriptCard = function (el) {
    var s = HX.findScript(el.getAttribute('data-id')); if (!s) return;
    R().pick = false; R().batch = false; R().selected = {};
    HX.setEditorFromScript(s, true); HX.go('macro'); UI.toast(t('已选择：{0}', s.name), 'ok');
  };
  actions.cancelPick = function () { R().pick = false; HX.go('macro'); };
  actions.bindScriptHotkey = function (el) {
    var s = HX.findScript(el.getAttribute('data-id')); if (!s) return;
    var h = UI.sheet({ title: t('独立热键'), body: '<p class="sheet-msg">' + UI.esc(t('按下要用这条脚本的按键，或手动输入键名')) + '</p><div class="field"><input id="scriptHotkeyInput" class="input" value="' + UI.esc(s.hotkey || '') + '" placeholder="' + UI.esc(t('例如 F7 / VOLUME_UP')) + '"></div><div class="sheet-actions"><button class="btn btn-ghost" type="button" data-act="clear">' + UI.esc(t('清除')) + '</button><button class="btn btn-primary" type="button" data-act="ok">' + UI.esc(t('保存')) + '</button></div>' });
    var input = UI.$('#scriptHotkeyInput', h.el), done = false;
    function finish(v) { if (done) return; done = true; s.hotkey = String(v || '').trim(); HX.save(); h.close(); renderList(); UI.toast(s.hotkey ? t('已绑定：{0}', s.hotkey) : t('已清除按键'), 'ok'); }
    h.el.addEventListener('click', function (e) { var b = e.target.closest ? e.target.closest('[data-act]') : null; if (!b) return; if (b.getAttribute('data-act') === 'clear') finish(''); else finish(input.value); });
    var prev = h.onClose; h.onClose = function () { if (prev) prev(); finish(input ? input.value : s.hotkey); };
    setTimeout(function () { try { input.focus(); } catch (e) {} }, 80);
  };
  actions.editScript = function (el) {
    var s = HX.findScript(el.getAttribute('data-id')); if (!s) return;
    var h = UI.sheet({ title: t('编辑脚本'), body: '<div class="field"><div class="field-label"><span>' + UI.esc(t('名称')) + '</span></div><input id="scEditName" class="input" maxlength="40" value="' + UI.esc(s.name) + '"></div><p class="note" style="margin-top:12px">' + UI.esc(t('{0} 条事件 · 时长 {1}', (s.events || []).length, E.formatDuration(s.duration || 0))) + '</p><div class="sheet-actions"><button class="btn btn-ghost" type="button" data-edit="0">' + UI.esc(t('取消')) + '</button><button class="btn btn-primary" type="button" data-edit="1">' + UI.esc(t('保存')) + '</button></div>' });
    var input = UI.$('#scEditName', h.el), done = false;
    function go(save) { if (done) return; done = true; if (save && input) { s.name = input.value.trim().slice(0,40) || t('未命名'); if (R().editor.savedId === s.id) R().editor.name = s.name; HX.save(); UI.toast(t('已保存修改'), 'ok'); } h.close(); renderList(); sync(); }
    h.el.addEventListener('click', function (e) { var b = e.target.closest ? e.target.closest('[data-edit]') : null; if (b) go(b.getAttribute('data-edit') === '1'); });
    if (input) input.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); go(true); } });
    var prev = h.onClose; h.onClose = function () { if (prev) prev(); if (!done) { done = true; renderList(); sync(); } };
    setTimeout(function () { try { input.focus(); input.select(); } catch (e) {} }, 80);
  };
  actions.duplicateScript = function (el) { var s = HX.findScript(el.getAttribute('data-id')); if (!s) return; var c = HX.createScript({ name: t('{0} 副本', s.name), events: s.events, meta: Object.assign({}, s.meta || {}) }); c.app = s.app || 'huXuh 手机版'; HX.save(); renderList(); sync(); UI.toast(t('已复制一份'), 'ok'); };
  actions.deleteScript = function (el) {
    var s = HX.findScript(el.getAttribute('data-id')); if (!s) return;
    UI.confirmSheet({ title: t('删除脚本'), message: t('删除这条录制？\n{0}\n删除后无法恢复。', s.name), okText: t('删除'), danger: true }).then(function (ok) {
      if (!ok) return; S().scripts = S().scripts.filter(function (x) { return x.id !== s.id; });
      var r = R(); if (r.editor.savedId === s.id) HX.clearEditor(true); if (r.pb.active && r.pb.script && r.pb.script.id === s.id) HX.stopPlayback();
      delete r.selected[s.id]; HX.save(); renderList(); sync(); HX.sync(); UI.toast(t('已删除'), 'ok');
    });
  };
  actions.goMacroRecord = function () { HX.go('macro'); };
})(window);
