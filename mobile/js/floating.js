/* huXuh's Macro 手机版 · 页面内悬浮球与控制面板（浏览器版；原生壳由系统无障碍层显示悬浮球）
   设计要点：
   - 极简 = 三角开始 / 方块停止 + 急停图标 + 展开小胶囊；精简 / 全部 / 自定 = 折叠分组面板
   - DOM 只随模式/模块结构变化重建一次；运行状态仅原地改 textContent / class / disabled / display —— 停止与急停随时点得到，绝不闪烁 */
(function (global) {
  'use strict';
  var HX = global.HX = global.HX || {};
  var UI = global.HXUI;
  var doc = global.document;
  var t = function () { return global.HX_I18N.t.apply(null, arguments); };
  var KEY = 'huxuh.float.pos';
  var SIZE_KEY = 'huxuh.float.size';
  var PANEL_KEY = 'huxuh.float.panel';
  var MINI_KEY = 'huxuh.float.mini';
  var MIN_W = 184, MAX_W = 360;
  var ball = null, panel = null, miniBar = null, pos = null, open = false, dragging = false;
  var down = null, panelPos = null, miniPos = null, panelW = 216, structKey = '';
  var aiInputOpen = false, aiDraft = '', aiWithScreen = false, aiBusy = false, aiResult = null, aiStatusText = '', scListOpen = false;
  var origSync = null;

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function S() { return HX.state; }
  function st() { return HX.state.settings; }
  function mode() { return st().floatMode || 'compact'; }
  function panelMode() { return mode() === 'mini' ? (st().floatPrevMode || 'compact') : mode(); }
  function effModules() { return HX.effFloatModules ? HX.effFloatModules(panelMode()) : { ck: true, pts: true, pb: true, ai: true }; }
  function effCollapsed(k) { return HX.effCollapsed ? HX.effCollapsed(panelMode(), k) : false; }

  function readJSON(k, fb) { try { var v = JSON.parse(localStorage.getItem(k) || 'null'); return v || fb; } catch (e) { return fb; } }
  function writeJSON(k, v) { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }

  function enabled() {
    var s = HX.state && HX.state.settings;
    return !!(s && s.floatingBall !== false && !(HX.native && HX.native.active()));
  }
  function icon(name) { return UI.icon(name); }
  function svgGlyph(kind) {
    if (kind === 'play') return '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5 19 12 7 19.5Z" fill="currentColor"/></svg>';
    if (kind === 'stop') return '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/></svg>';
    if (kind === 'estop') return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="3"/><rect x="9" y="9" width="6" height="6" fill="currentColor" stroke="none"/></svg>';
    if (kind === 'expand') return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
    if (kind === 'grip') return '<svg width="14" height="18" viewBox="0 0 16 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="6" r="1.4"/><circle cx="11" cy="6" r="1.4"/><circle cx="5" cy="12" r="1.4"/><circle cx="11" cy="12" r="1.4"/><circle cx="5" cy="18" r="1.4"/><circle cx="11" cy="18" r="1.4"/></svg>';
    return '';
  }

  function statusText() {
    var r = HX.runtime, c = r.clicker, pb = r.pb, rec = r.rec;
    if (aiBusy || (r.ai && r.ai.generating)) return t('AI 正在识别与生成…');
    if (rec.active) return t('● 录制中') + ' · ' + (rec.native ? t('悬浮层录制中 · 完成后在悬浮层点「停止并保存」') : t('{0} 条', (rec.events || []).length));
    if (pb.active) return (pb.paused ? t('已暂停') : t('回放中')) + ' · ' + (pb.name || t('未命名')) + ' (' + pb.idx + '/' + pb.total + ')';
    if (c.running) return (c.paused ? t('已暂停') : t('连点中')) + ' · ' + c.count + ' ' + t('次');
    return t('就绪 · 可开始连点或回放');
  }

  function place() {
    var W = global.innerWidth, H = global.innerHeight, bs = 46;
    if (miniBar) {
      var mw = miniBar.offsetWidth || 164, mh = miniBar.offsetHeight || 48;
      var mx = miniPos && typeof miniPos.x === 'number' ? miniPos.x : W - mw - 14;
      var my = miniPos && typeof miniPos.y === 'number' ? miniPos.y : Math.round(H * 0.34);
      mx = clamp(mx, 8, Math.max(8, W - mw - 8)); my = clamp(my, 16, Math.max(16, H - mh - 16));
      miniBar.style.left = mx + 'px'; miniBar.style.top = my + 'px';
    }
    if (ball) {
      var x = clamp(pos && pos.px !== undefined ? pos.px : W - bs - 8, 6, W - bs - 6);
      var y = clamp((pos && pos.y || 0.34) * H, 24, H - bs - 24);
      ball.style.left = x + 'px'; ball.style.top = y + 'px';
    }
    if (panel) {
      panelW = clamp(panelW, MIN_W, Math.min(MAX_W, W - 16));
      panel.style.width = panelW + 'px';
      var pw = panelW, ph = panel.offsetHeight || 280, px, py;
      if (panelPos) { px = clamp(panelPos.x, 8, Math.max(8, W - pw - 8)); py = clamp(panelPos.y, 8, Math.max(8, H - ph - 8)); }
      else {
        var bx = ball ? parseFloat(ball.style.left) || (W - bs - 8) : W - bs - 8, by = ball ? parseFloat(ball.style.top) || H * 0.34 : H * 0.34;
        px = bx > W / 2 ? Math.max(8, bx - pw - 10) : Math.min(W - pw - 8, bx + bs + 10);
        py = Math.max(16, Math.min(H - ph - 16, by - 20));
      }
      panel.style.left = px + 'px'; panel.style.top = py + 'px';
    }
  }

  function buildPanelDOM() {
    var mods = effModules();
    var html = '<div class="hx-float-head" data-fdrag="1">' +
      '<span class="hx-float-dot" id="fpDot"></span><span class="hx-float-title">' + UI.esc(t('huXuh\'s Macro · 悬浮控制')) + '</span>' +
      '<button class="hx-float-x" type="button" data-fact="close" aria-label="' + UI.esc(t('收起')) + '">' + icon('x') + '</button></div>';
    html += '<div class="hx-float-modes">' +
      '<button class="hx-f-mode" type="button" data-fmode="mini">' + UI.esc(t('极简')) + '</button>' +
      '<button class="hx-f-mode" type="button" data-fmode="compact">' + UI.esc(t('精简')) + '</button>' +
      '<button class="hx-f-mode" type="button" data-fmode="full">' + UI.esc(t('全部')) + '</button>' +
      '<button class="hx-f-mode" type="button" data-fmode="custom">' + UI.esc(t('自定')) + '</button></div>';
    if (mode() === 'custom') {
      html += '<div class="hx-f-chips">' +
        '<button class="hx-f-chip" type="button" data-fmod="ck">' + UI.esc(t('连点')) + '</button>' +
        '<button class="hx-f-chip" type="button" data-fmod="pts">' + UI.esc(t('点位')) + '</button>' +
        '<button class="hx-f-chip" type="button" data-fmod="pb">' + UI.esc(t('回放')) + '</button>' +
        '<button class="hx-f-chip" type="button" data-fmod="ai">' + UI.esc(t('AI')) + '</button></div>';
    }
    html += '<div class="hx-float-status" id="fpStatus"></div>';

    if (mods.ck) {
      html += '<div class="hx-f-sec" data-sec-wrap="ck"><button class="hx-f-sec-h" type="button" data-fsec="ck"><span>' + UI.esc(t('连点')) + '</span><span class="hx-f-arr"></span></button><div class="hx-f-sec-b" data-sec-body="ck">' +
        '<div class="hx-float-grid">' +
          '<button class="hx-float-btn" type="button" id="fpCk" data-fact="clicker">' + UI.esc('▶ ' + t('开始连点')) + '</button>' +
          '<button class="hx-float-btn" type="button" id="fpCkP" data-fact="clickerPause">' + UI.esc(t('暂停')) + '</button>' +
        '</div>' +
        '<div class="hx-f-chips" style="margin-top:4px"><button class="hx-f-chip" type="button" data-fiv="50">50ms</button><button class="hx-f-chip" type="button" data-fiv="100">100ms</button><button class="hx-f-chip" type="button" data-fiv="200">200ms</button><button class="hx-f-chip" type="button" data-fiv="500">500ms</button></div>' +
        '<div class="hx-float-grid" style="margin-top:4px">' +
          '<button class="hx-float-btn" type="button" id="fpCkOut" data-fact="ckOut">' + UI.esc(t('输出：') + t('轻点')) + '</button>' +
          '<button class="hx-float-btn" type="button" data-fact="tryPt">' + UI.esc(t('试按 1 点')) + '</button>' +
        '</div></div></div>';
    }
    if (mods.pts) {
      html += '<div class="hx-f-sec" data-sec-wrap="pts"><button class="hx-f-sec-h" type="button" data-fsec="pts"><span>' + UI.esc(t('点位与顺序')) + '</span><span class="hx-f-arr"></span></button><div class="hx-f-sec-b" data-sec-body="pts">' +
        '<div class="hx-float-grid"><button class="hx-float-btn" type="button" data-fact="addPoint">' + UI.esc(t('全屏取点 / 加点')) + '</button><button class="hx-float-btn on" type="button" id="fpOrder" data-fact="order">' + UI.esc(t('先后点')) + '</button></div>' +
        '<div class="hx-f-note" id="fpPtsInfo"></div>' +
        '<div class="hx-float-grid three"><button class="hx-float-btn" type="button" id="fpMarks" data-fact="marks">' + UI.esc(t('标记：') + t('开')) + '</button><button class="hx-float-btn" type="button" id="fpUndoPt" data-fact="undoPt">' + UI.esc(t('减一点')) + '</button><button class="hx-float-btn" type="button" id="fpClearPt" data-fact="clearPt">' + UI.esc(t('清空点')) + '</button></div>' +
        '</div></div>';
    }
    if (mods.pb) {
      html += '<div class="hx-f-sec" data-sec-wrap="pb"><button class="hx-f-sec-h" type="button" data-fsec="pb"><span>' + UI.esc(t('录制与回放')) + '</span><span class="hx-f-arr"></span></button><div class="hx-f-sec-b" data-sec-body="pb">' +
        '<div class="hx-f-sc-row"><button class="hx-float-btn" type="button" data-fact="scPrev">‹</button><button class="hx-float-btn sc-name" type="button" id="fpScName" data-fact="scList"></button><button class="hx-float-btn" type="button" data-fact="scNext">›</button></div>' +
        '<div class="hx-f-sclist" id="fpScList" style="display:none"></div>' +
        '<div class="hx-float-grid"><button class="hx-float-btn" type="button" id="fpPb" data-fact="playback">' + UI.esc(t('回放脚本')) + '</button><button class="hx-float-btn" type="button" id="fpPbP" data-fact="playbackPause">' + UI.esc(t('暂停')) + '</button></div>' +
        '<div class="hx-float-grid"><button class="hx-float-btn" type="button" id="fpCont" data-fact="cont">' + UI.esc(t('接着上次')) + '</button><button class="hx-float-btn" type="button" id="fpOrigin" data-fact="origin">' + UI.esc(t('回原页回放')) + '</button></div>' +
        '<button class="hx-float-btn" type="button" id="fpRec" data-fact="record" style="width:100%;margin-top:4px">' + UI.esc(t('录制手势')) + '</button>' +
        '</div></div>';
    }
    if (mods.ai) {
      html += '<div class="hx-f-sec" data-sec-wrap="ai"><button class="hx-f-sec-h" type="button" data-fsec="ai"><span>' + UI.esc(t('AI 工具')) + '</span><span class="hx-f-arr"></span></button><div class="hx-f-sec-b" data-sec-body="ai">' +
        '<div class="hx-float-grid"><button class="hx-float-btn" type="button" data-fact="aiScreen">' + UI.esc(t('AI 识别屏幕')) + '</button><button class="hx-float-btn" type="button" id="fpAiBtn" data-fact="aiMacro">' + UI.esc(t('AI 宏')) + '</button></div>' +
        '<div class="hx-f-ai-box" id="fpAiBox" style="display:none">' +
          '<textarea id="floatAiText" class="hx-float-textarea" rows="2" placeholder="' + UI.esc(t('例如：点开始按钮，再向上滑两次')) + '">' + UI.esc(aiDraft) + '</textarea>' +
          '<div class="hx-float-grid"><button class="hx-f-chip" type="button" id="fpAiScr" data-fact="aiScr">' + UI.esc(t('附带屏幕识别')) + '</button><button class="hx-float-btn primary" type="button" id="fpAiGo" data-act="floatAiGo">' + UI.esc(t('生成脚本')) + '</button></div>' +
          '<div class="hx-f-ai-status" id="floatAiStatus"></div>' +
          '<div class="hx-float-grid" id="fpAiResRow" style="display:none"><button class="hx-float-btn primary" type="button" data-fact="aiReplay">' + UI.esc(t('回放')) + '</button><button class="hx-float-btn" type="button" data-fact="aiCloseInput">' + UI.esc(t('收起输入')) + '</button></div>' +
        '</div></div></div>';
    }
    html += '<div class="hx-float-grid sys" style="margin-top:4px">' +
      '<button class="hx-float-btn" type="button" data-fact="unified">' + UI.esc(t('统一触发')) + '</button>' +
      '<button class="hx-float-btn danger" type="button" data-fact="estop">■ ' + UI.esc(t('急停')) + '</button></div>' +
      '<div class="hx-float-bottom"><button class="hx-float-btn" type="button" data-fact="openSettings">' + UI.esc(t('小窗设置')) + '</button><button class="hx-float-btn" type="button" data-fact="close">' + UI.esc(t('收起')) + '</button></div>' +
      '<div class="hx-float-resize" data-fresize="1" aria-hidden="true"></div>';
    panel.innerHTML = html;
    structKey = currentStructKey();
    place();
  }

  function buildMiniDOM() {
    miniBar.innerHTML = '<span class="hx-mini-grip" data-mdrag="1">' + svgGlyph('grip') + '</span>' +
      '<button class="hx-mini-btn play" type="button" id="fpMiniPlay" data-mact="play" aria-label="' + UI.esc(t('开始连点')) + '">' + svgGlyph('play') + '</button>' +
      '<button class="hx-mini-btn est" type="button" data-mact="estop" aria-label="' + UI.esc(t('急停')) + '">' + svgGlyph('estop') + '</button>' +
      '<button class="hx-mini-btn exp" type="button" data-mact="expand" aria-label="' + UI.esc(t('展开')) + '">' + svgGlyph('expand') + '</button>';
  }

  function currentStructKey() {
    var m = effModules();
    return panelMode() + '|' + (m.ck ? 1 : 0) + (m.pts ? 1 : 0) + (m.pb ? 1 : 0) + (m.ai ? 1 : 0) + '|' + mode();
  }

  function syncPanelState() {
    if (!panel || !open) return;
    if (structKey !== currentStructKey()) { var taVal = aiDraft; buildPanelDOM(); aiDraft = taVal; var ta = panel.querySelector('#floatAiText'); if (ta && ta.value !== aiDraft) ta.value = aiDraft; }
    var c = HX.runtime.clicker, pb = HX.runtime.pb, rec = HX.runtime.rec;
    var dot = panel.querySelector('#fpDot'); if (dot) dot.classList.toggle('on', !!(c.running || pb.active || rec.active));
    var stEl = panel.querySelector('#fpStatus'); var stTxt = statusText(); if (stEl && stEl.textContent !== stTxt) stEl.textContent = stTxt;

    UI.$$('[data-fmode]', panel).forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-fmode') === mode()); });
    var fm = st().floatModules || {};
    UI.$$('[data-fmod]', panel).forEach(function (b) { b.classList.toggle('on', fm[b.getAttribute('data-fmod')] !== false); });

    UI.$$('.hx-f-sec', panel).forEach(function (sec) {
      var k = sec.getAttribute('data-sec-wrap'), c = effCollapsed(k);
      var body = sec.querySelector('[data-sec-body]'); if (body) body.style.display = c ? 'none' : 'flex';
      sec.classList.toggle('collapsed', c);
      var arr = sec.querySelector('.hx-f-arr'); if (arr) arr.textContent = c ? '▸' : '▾';
      if (k === 'pts') { var sp = sec.querySelector('.hx-f-sec-h span'); if (sp) sp.textContent = t('点位与顺序') + ' (' + (HX.clickerPoints ? HX.clickerPoints().length : 0) + ')'; }
    });

    function setB(sel, label, cls, dim) {
      var b = panel.querySelector(sel); if (!b) return;
      if (b.textContent !== label) b.textContent = label;
      var nc = 'hx-float-btn ' + (cls || '') + (dim ? ' dim' : ''); if (b.className !== nc) b.className = nc;
      if (b.disabled) b.disabled = false;
    }
    setB('#fpCk', c.running ? '■ ' + t('停止连点') : '▶ ' + t('开始连点'), c.running ? 'danger' : 'primary', rec.active || (!c.running && !HX.canRun('clicker')));
    setB('#fpCkP', c.paused ? t('继续') : t('暂停'), '', !c.running);
    var om = S().clicker.outputMode || 'tap'; setB('#fpCkOut', t('输出：') + t(om === 'hold' ? '长按' : (om === 'double' ? '双击' : '轻点')), '', false);
    UI.$$('[data-fiv]', panel).forEach(function (b) { b.classList.toggle('on', Math.abs(Number(b.getAttribute('data-fiv')) - Number(S().clicker.intervalMs)) < 0.01); });

    setB('#fpOrder', S().clicker.multiMode === 'parallel' ? t('同时点') : t('先后点'), 'on', false);
    var nPts = HX.clickerPoints ? HX.clickerPoints().length : 0;
    var info = panel.querySelector('#fpPtsInfo'); if (info) info.textContent = nPts ? t('{0} 个点 · 顺序 1→…→{0}', nPts) : t('还没有点位 · 点上方「全屏取点」');
    setB('#fpMarks', t('标记：') + (S().settings.showPointMarks !== false ? t('开') : t('关')), S().settings.showPointMarks !== false ? 'on' : '', false);
    setB('#fpUndoPt', t('减一点'), '', !nPts);
    setB('#fpClearPt', t('清空点'), '', !nPts);

    var es = HX.editorScript();
    setB('#fpScName', es.name || t('点选脚本'), 'sc-name', false);
    setB('#fpPb', pb.active ? t('停止回放') : t('回放脚本'), pb.active ? 'danger' : 'primary', c.running || rec.active || (!pb.active && !HX.canRun('macro')));
    setB('#fpPbP', pb.paused ? t('继续') : t('暂停'), '', !pb.active);
    var hasCp = HX.hasCheckpoint && HX.hasCheckpoint(), cp = S().macro.checkpoint;
    setB('#fpCont', (pb.active && pb.paused) ? t('继续回放') : (hasCp && cp && cp.idx > 0 ? t('接着 {0}', cp.idx + 1) : t('接着上次')), hasCp ? 'on' : '', !hasCp && !(pb.active && pb.paused));
    setB('#fpOrigin', t('回原页回放'), '', c.running || rec.active || !es.events.length);
    setB('#fpRec', rec.active ? t('停止并保存') : t('录制手势'), rec.active ? 'danger' : '', !rec.active && !HX.canRun('macro'));
    var scBox = panel.querySelector('#fpScList');
    if (scBox) {
      if (scListOpen) {
        scBox.style.display = 'block';
        var listH = '';
        if (!HX.state.scripts.length) listH = '<div class="hx-f-note">' + UI.esc(t('还没有脚本，去录制或 AI 生成')) + '</div>';
        HX.state.scripts.slice(0, 16).forEach(function (s) { listH += '<button class="hx-f-sc-item" type="button" data-fsc="' + UI.esc(s.id) + '">' + UI.esc(s.name) + '</button>'; });
        listH += '<button class="hx-f-sc-item" type="button" data-fact="openScripts" style="color:var(--accent)">' + UI.esc(t('打开脚本库管理')) + '</button>';
        if (scBox.getAttribute('data-sig') !== String(HX.state.scripts.length) + ':' + (es.savedId || '')) { scBox.innerHTML = listH; scBox.setAttribute('data-sig', String(HX.state.scripts.length) + ':' + (es.savedId || '')); }
      } else scBox.style.display = 'none';
    }

    var aiBox = panel.querySelector('#fpAiBox');
    if (aiBox) {
      var aiGroupOpen = !effCollapsed('ai');
      aiBox.style.display = (aiInputOpen || aiBusy) && aiGroupOpen ? 'block' : 'none';
      setB('#fpAiBtn', t('AI 宏'), aiInputOpen ? 'on' : '', false);
      var scrB = panel.querySelector('#fpAiScr'); if (scrB) scrB.classList.toggle('on', !!aiWithScreen);
      var go = panel.querySelector('#fpAiGo'); if (go) { go.disabled = false; go.classList.toggle('dim', !!aiBusy); go.textContent = t(aiBusy ? '生成中…' : '生成脚本'); }
      var stA = panel.querySelector('#floatAiStatus'); if (stA) stA.textContent = aiBusy ? t('AI 正在生成脚本…') : (aiResult ? t('已生成脚本：{0}', aiResult.name) : (aiStatusText || t('描述操作，AI 生成可回放脚本')));
      var rr = panel.querySelector('#fpAiResRow'); if (rr) rr.style.display = (aiResult && !aiBusy) ? 'grid' : 'none';
    }
    setB('[data-fact="unified"]', t('统一触发'), '', false);
    place();
  }

  function syncBallRun() {
    if (!ball) return;
    var r = HX.runtime;
    ball.classList.toggle('run', !!((r.clicker.running && !r.clicker.paused) || (r.pb.active && !r.pb.paused) || r.rec.active));
  }

  function syncMiniState() {
    if (!miniBar) return;
    var r = HX.runtime, running = r.clicker.running || r.pb.active, rec = r.rec.active;
    var pbBtn = miniBar.querySelector('#fpMiniPlay');
    if (pbBtn) {
      var want = running || rec ? 'stop' : 'play';
      if (pbBtn.getAttribute('data-kind') !== want) {
        pbBtn.setAttribute('data-kind', want);
        pbBtn.innerHTML = svgGlyph(want);
        pbBtn.classList.toggle('stop', want === 'stop');
        pbBtn.setAttribute('aria-label', t(want === 'stop' ? '停止' : '开始连点'));
      }
    }
  }

  function paintPanel(force) {
    if (!enabled()) return;
    syncBallRun();
    if (mode() === 'mini' && !open) {
      if (!miniBar) {
        if (ball) { ball.parentNode && ball.parentNode.removeChild(ball); ball = null; }
        if (panel) { panel.classList.remove('open'); panel.style.display = 'none'; }
        miniBar = doc.createElement('div'); miniBar.className = 'hx-mini-bar'; doc.body.appendChild(miniBar);
        buildMiniDOM(); place(); bindMiniEvents();
      }
      syncMiniState(); return;
    }
    if (miniBar) { if (miniBar.parentNode) miniBar.parentNode.removeChild(miniBar); miniBar = null; }
    if (!ball) ensureBall();
    if (panel && panel.style.display === 'none' && open) panel.style.display = '';
    if (!panel) {
      panel = doc.createElement('div'); panel.className = 'hx-float-panel'; panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-label', t('huXuh\'s Macro · 悬浮控制'));
      doc.body.appendChild(panel); buildPanelDOM(); bindPanelEvents();
    }
    panel.classList.toggle('open', open);
    panel.style.display = open ? 'flex' : 'none';
    if (open) syncPanelState();
  }

  function ensureBall() {
    if (ball) return;
    ball = doc.createElement('button'); ball.className = 'hx-float-ball'; ball.type = 'button'; ball.setAttribute('aria-label', t('悬浮球'));
    doc.body.appendChild(ball);
    pos = readJSON(KEY, { px: global.innerWidth - 54, y: 0.34 });
    if (pos.px === undefined) pos.px = global.innerWidth - 54;
    place(); bindBallEvents();
  }

  function setModeLocal(m) {
    var s = st();
    if (m !== 'mini' && s.floatMode !== 'mini') s.floatPrevMode = s.floatMode || 'compact';
    s.floatMode = m; HX.save();
    if (m === 'mini') { open = false; scListOpen = false; }
    else open = true;
    structKey = ''; paintPanel(); place();
    if (HX.pushOverlayConfig) HX.pushOverlayConfig();
  }

  function setOpen(v) {
    if (v && mode() === 'mini') { setModeLocal(st().floatPrevMode || 'compact'); return; }
    if (!v && mode() === 'mini') { open = false; paintPanel(); return; }
    open = !!v;
    paintPanel();
  }

  function runAi() {
    if (aiBusy) { UI.toast(t('AI 正在生成脚本…')); return; }
    var ta = panel && panel.querySelector('#floatAiText');
    var txt = String((ta ? ta.value : aiDraft) || '').trim();
    if (!txt) { UI.toast(t('先描述你想要的操作'), 'err'); return; }
    aiDraft = txt; aiBusy = true; aiResult = null; aiStatusText = t('AI 正在生成脚本…');
    syncPanelState();
    global.HX.ai.quickGenerate(txt, aiWithScreen, function (msg) {
      aiBusy = false;
      if (msg && msg.macro) {
        var saved = HX.createScript({ name: msg.macro.name, events: msg.macro.events, meta: { source: 'ai' } });
        msg.macro.savedId = saved.id; HX.setEditorFromScript(saved, true); HX.save();
        if (HX.tab === 'ai' && HX.pages.ai.renderMessages) HX.pages.ai.renderMessages();
        aiResult = { id: saved.id, name: saved.name };
        UI.toast(t('已生成脚本：{0}（点「回放」可执行）', saved.name), 'ok');
      } else {
        aiResult = null;
        aiStatusText = msg && msg.error ? t('生成失败：{0}', msg.content) : t('已生成，可在 AI 宏页查看');
        UI.toast(aiStatusText, msg && msg.error ? 'err' : 'ok');
      }
      aiInputOpen = true; syncPanelState();
    });
  }

  function panelAction(name) {
    var c = HX.runtime.clicker, pb = HX.runtime.pb, rec = HX.runtime.rec;
    switch (name) {
      case 'clicker':
        if (rec.active) { UI.toast(t('正在录制中，先停止保存录制'), 'err'); break; }
        if (c.running) HX.stopClicker();
        else { if (pb.active) HX.stopPlayback(); HX.startClicker(); }
        break;
      case 'clickerPause': if (!c.running) UI.toast(t('连点当前未在运行')); else HX.toggleClickerPause(); break;
      case 'playback':
        if (rec.active) { UI.toast(t('正在录制中，先停止保存录制'), 'err'); break; }
        if (pb.active) HX.stopPlayback();
        else if (HX.runtime.editor.events && HX.runtime.editor.events.length) { if (c.running) HX.stopClicker(); HX.startPlayback(HX.editorScript(), 'float'); }
        else { scListOpen = true; UI.toast(t('先选一个脚本，或录一段'), 'err'); }
        break;
      case 'playbackPause': if (!pb.active) UI.toast(t('当前没有在回放')); else HX.togglePlaybackPause(); break;
      case 'cont': HX.continueLastPlayback(); break;
      case 'origin':
        if (rec.active) UI.toast(t('正在录制中，先停止保存录制'), 'err');
        else if (pb.active) UI.toast(t('先停止当前回放，再去原位回放'), 'err');
        else HX.playOnOrigin(HX.runtime.editor.events.length ? HX.editorScript() : null);
        break;
      case 'record':
        if (rec.active) HX.stopRecordingSave();
        else { HX.startRecording(); }
        break;
      case 'pick': setOpen(false); if (HX.actions.pickFull) HX.actions.pickFull(); break;
      case 'addPoint': setOpen(false); if (HX.actions.addPoint) HX.actions.addPoint(); break;
      case 'order': S().clicker.multiMode = S().clicker.multiMode === 'sequence' ? 'parallel' : 'sequence'; HX.save(); break;
      case 'marks': S().settings.showPointMarks = S().settings.showPointMarks === false; HX.save(); HX.pushOverlayConfig && HX.pushOverlayConfig(); break;
      case 'undoPt': { var pts = (HX.clickerPoints ? HX.clickerPoints() : []).slice(0, -1); if (HX.commitClickerPoints) HX.commitClickerPoints(pts); HX.pushOverlayConfig && HX.pushOverlayConfig(); break; }
      case 'clearPt': if (HX.commitClickerPoints) HX.commitClickerPoints([]); HX.pushOverlayConfig && HX.pushOverlayConfig(); break;
      case 'ckOut': { var m = S().clicker.outputMode || 'tap'; S().clicker.outputMode = m === 'tap' ? 'hold' : (m === 'hold' ? 'double' : 'tap'); HX.save(); break; }
      case 'tryPt': {
        if (!HX.requireBranch('clicker')) break;
        var p0 = (HX.clickerPoints && HX.clickerPoints()[0]) || S().clicker.point || { x: 0.5, y: 0.5 };
        HX.ripple(p0.x * innerWidth, p0.y * innerHeight, 'tap'); HX.dispatchTapAt(p0.x * innerWidth, p0.y * innerHeight); break;
      }
      case 'scPrev': case 'scNext': cycleScript(name === 'scPrev' ? -1 : 1); break;
      case 'scList': scListOpen = !scListOpen; syncPanelState(); return;
      case 'openScripts': HX.go('scripts'); return;
      case 'openSettings': HX.go('settings'); return;
      case 'aiScreen': setOpen(false); if (global.HX.ai && global.HX.ai.screenRecognize) global.HX.ai.screenRecognize(); break;
      case 'aiMacro': aiInputOpen = !aiInputOpen; if (aiInputOpen) { aiWithScreen = !!(HX.state.ai && HX.state.ai.withScreen); S().settings.floatCollapsed.ai = false; } syncPanelState(); return;
      case 'aiScr': aiWithScreen = !aiWithScreen; syncPanelState(); return;
      case 'aiReplay': if (aiResult && aiResult.id) { var sc = HX.findScript(aiResult.id); if (sc && !HX.runtime.pb.active) { HX.setEditorFromScript(sc, true); HX.startPlayback(sc, 'float'); } } return;
      case 'aiCloseInput': aiInputOpen = false; syncPanelState(); return;
      case 'unified': HX.unifiedTrigger(); break;
      case 'estop': HX.estop(); break;
      case 'close': open = false; paintPanel(); return;
    }
    syncPanelState();
  }

  function cycleScript(dir) {
    var list = HX.state.scripts || []; if (!list.length) { scListOpen = true; syncPanelState(); return; }
    var curId = HX.runtime.editor.savedId || '', idx = -1;
    for (var i = 0; i < list.length; i++) if (list[i].id === curId) { idx = i; break; }
    var nxt = idx < 0 ? 0 : ((idx + dir) % list.length + list.length) % list.length;
    HX.setEditorFromScript(list[nxt], true); HX.save(); syncPanelState();
  }

  function bindDrag(target, handleSelector, onStart, onMove, onEnd) {
    var stt = null;
    target.addEventListener('pointerdown', function (e) {
      var h = e.target.closest ? e.target.closest(handleSelector) : null; if (!h) return;
      stt = onStart(e) || null; if (!stt) return;
      stt.id = e.pointerId; stt.handle = h;
      try { h.setPointerCapture(e.pointerId); } catch (err) {}
      e.preventDefault();
    });
    target.addEventListener('pointermove', function (e) { if (stt && e.pointerId === stt.id) onMove(e, stt); });
    function end(e) { if (stt && e.pointerId === stt.id) { onEnd(e, stt); stt = null; } }
    target.addEventListener('pointerup', end); target.addEventListener('pointercancel', end);
  }

  var smartDrag = null, suppressNextClick = false;
  function bindPanelSmartDrag() {
    panel.addEventListener('pointerdown', function (e) {
      if (e.button !== undefined && e.button !== 0) return;
      var tEl = e.target; if (!tEl || !tEl.closest) return;
      if (tEl.closest('[data-fresize], input, textarea, select, .hx-f-sclist')) return;
      var btn = tEl.closest('button');
      var isHead = !!tEl.closest('[data-fdrag]'), isStatus = !!tEl.closest('#fpStatus');
      var isSecH = !!(btn && btn.classList.contains('hx-f-sec-h'));
      if (btn && !isSecH && !btn.closest('[data-fdrag]')) return;
      if (!isHead && !isStatus && !isSecH && btn) return;
      var r = panel.getBoundingClientRect();
      smartDrag = { id: e.pointerId, sx: e.clientX, sy: e.clientY, px: r.left, py: r.top, moved: false };
      // 不在 pointerdown 就捕获指针：否则轻点分组头时 click 会被重定向到 panel 容器上导致折叠失效
    });
    panel.addEventListener('pointermove', function (e) {
      if (!smartDrag || e.pointerId !== smartDrag.id) return;
      var dx = e.clientX - smartDrag.sx, dy = e.clientY - smartDrag.sy;
      if (!smartDrag.moved && Math.hypot(dx, dy) > 7) { smartDrag.moved = true; try { panel.setPointerCapture(e.pointerId); } catch (err) {} }
      if (!smartDrag.moved) return;
      suppressNextClick = true;
      var r = panel.getBoundingClientRect();
      panelPos = { x: clamp(smartDrag.px + dx, 8, Math.max(8, global.innerWidth - r.width - 8)), y: clamp(smartDrag.py + dy, 8, Math.max(8, global.innerHeight - r.height - 8)) };
      place();
    });
    function endDrag(e) {
      if (!smartDrag || e.pointerId !== smartDrag.id) return;
      if (smartDrag.moved) writeJSON(PANEL_KEY, panelPos);
      smartDrag = null;
      setTimeout(function () { suppressNextClick = false; }, 0);
    }
    panel.addEventListener('pointerup', endDrag);
    panel.addEventListener('pointercancel', endDrag);
  }
  function bindPanelEvents() {
    bindPanelSmartDrag();

    bindDrag(panel, '[data-fresize]', function (e) { return { x: e.clientX, w: panelW }; }, function (e, d) {
      panelW = clamp(d.w + (e.clientX - d.x), MIN_W, Math.min(MAX_W, global.innerWidth - 16));
      panel.style.width = panelW + 'px'; place();
    }, function () { writeJSON(SIZE_KEY, { w: panelW }); place(); });

    panel.addEventListener('input', function (e) { if (e.target && e.target.id === 'floatAiText') aiDraft = e.target.value; });
    panel.addEventListener('click', function (e) {
      if (suppressNextClick) { suppressNextClick = false; e.stopPropagation(); e.preventDefault(); return; }
      var tEl = e.target;
      var mBtn = tEl.closest ? tEl.closest('[data-fmode]') : null;
      if (mBtn) { setModeLocal(mBtn.getAttribute('data-fmode')); return; }
      var modBtn = tEl.closest ? tEl.closest('[data-fmod]') : null;
      if (modBtn) {
        var k = modBtn.getAttribute('data-fmod'), fm = st().floatModules || (st().floatModules = { ck: true, pts: true, pb: true, ai: true });
        fm[k] = fm[k] === false; st().floatMode = 'custom'; HX.save(); structKey = ''; paintPanel(); return;
      }
      var secBtn = tEl.closest ? tEl.closest('[data-fsec]') : null;
      if (secBtn) { var sk = secBtn.getAttribute('data-fsec'); st().floatCollapsed[sk] = !effCollapsed(sk); HX.save(); syncPanelState(); return; }
      var ivBtn = tEl.closest ? tEl.closest('[data-fiv]') : null;
      if (ivBtn) { S().clicker.intervalMs = Number(ivBtn.getAttribute('data-fiv')); S().clicker.intervalUnit = 'ms'; HX.save(); syncPanelState(); return; }
      var scItem = tEl.closest ? tEl.closest('[data-fsc]') : null;
      if (scItem) { var sc = HX.findScript(scItem.getAttribute('data-fsc')); if (sc) { HX.setEditorFromScript(sc, true); HX.save(); scListOpen = false; syncPanelState(); } return; }
      var goBtn = tEl.closest ? tEl.closest('[data-act="floatAiGo"]') : null;
      if (goBtn) { runAi(); return; }
      var b = tEl.closest ? tEl.closest('[data-fact]') : null;
      if (b) panelAction(b.getAttribute('data-fact'));
    });
  }

  function bindMiniEvents() {
    if (!miniBar || miniBar._bound) return; miniBar._bound = true;
    bindDrag(miniBar, '.hx-mini-bar', function (e) { if (e.target.closest && e.target.closest('.hx-mini-btn')) return null; var r = miniBar.getBoundingClientRect(); return { x: e.clientX, y: e.clientY, px: r.left, py: r.top }; },
      function (e, d) { miniPos = { x: clamp(d.px + e.clientX - d.x, 8, innerWidth - 80), y: clamp(d.py + e.clientY - d.y, 16, innerHeight - 64) }; place(); },
      function () { writeJSON(MINI_KEY, miniPos); });
    miniBar.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('[data-mact]') : null; if (!b) return;
      var a = b.getAttribute('data-mact');
      if (a === 'play') {
        var r = HX.runtime;
        if (r.clicker.running) HX.stopClicker(); else if (r.pb.active) HX.stopPlayback(); else if (r.rec.active) HX.stopRecordingSave(); else HX.startClicker();
      } else if (a === 'estop') HX.estop();
      else if (a === 'expand') setOpen(true);
      syncMiniState();
    });
  }

  function bindBallEvents() {
    if (!ball || ball._bound) return; ball._bound = true;
    ball.addEventListener('pointerdown', function (e) {
      dragging = true; down = { id: e.pointerId, x: e.clientX, y: e.clientY, px: pos.px, py: pos.y * global.innerHeight, moved: false };
      try { ball.setPointerCapture(e.pointerId); } catch (err) {}
      // 按球即弹一下；拖动时由 pointermove 的弹跳移除
      UI.pop(ball, 'boing', 460);
    });
    ball.addEventListener('pointermove', function (e) {
      if (!dragging || !down || e.pointerId !== down.id) return;
      var dx = e.clientX - down.x, dy = e.clientY - down.y;
      if (Math.abs(dx) > 5 || Math.abs(dy) > 5) down.moved = true;
      if (!down.moved) return;
      pos.px = clamp(down.px + dx, 6, global.innerWidth - 52);
      pos.y = clamp((down.py + dy) / global.innerHeight, 24 / global.innerHeight, 1 - 36 / global.innerHeight);
      place();
    });
    ball.addEventListener('pointerup', function (e) {
      if (!dragging || !down || e.pointerId !== down.id) return;
      dragging = false;
      if (down.moved) { pos.px = pos.px > global.innerWidth / 2 ? global.innerWidth - 52 : 6; writeJSON(KEY, pos); place(); }
      else setOpen(!open);
      down = null;
    });
    ball.addEventListener('pointercancel', function () { dragging = false; down = null; });
  }

  function mount() {
    var wasOpen = open;
    unmount();
    if (!enabled()) return;
    panelW = clamp(Number(readJSON(SIZE_KEY, {}).w) || 216, MIN_W, MAX_W);
    panelPos = readJSON(PANEL_KEY, null);
    miniPos = readJSON(MINI_KEY, null);
    pos = readJSON(KEY, { px: global.innerWidth - 54, y: 0.34 });
    open = mode() === 'mini' ? false : (wasOpen || open);
    structKey = '';
    paintPanel(); place();

    var deb = UI.debounce(function () { syncBallRun(); if (miniBar) syncMiniState(); else if (open) syncPanelState(); }, 80);
    origSync = HX.sync;
    HX.sync = function () { try { origSync(); } catch (e) {} deb(); };
    HX._floatRestoreSync = function () { if (origSync) HX.sync = origSync; origSync = null; };
  }

  function unmount() {
    if (HX._floatRestoreSync) { HX._floatRestoreSync(); HX._floatRestoreSync = null; }
    [ball, panel, miniBar].forEach(function (el) { if (el && el.parentNode) el.parentNode.removeChild(el); });
    ball = null; panel = null; miniBar = null; structKey = '';
  }

  HX.floatBall = {
    mount: mount, unmount: unmount,
    paint: function () { paintPanel(true); },
    setOpen: setOpen,
    isOpen: function () { return open; },
    setWidth: function (w) { panelW = clamp(Number(w) || 216, MIN_W, MAX_W); writeJSON(SIZE_KEY, { w: panelW }); place(); }
  };

  var origApplySettings = null;
  function patchApplySettings() {
    if (origApplySettings || !HX.applySettings) return;
    origApplySettings = HX.applySettings;
    HX.applySettings = function () { origApplySettings(); mount(); };
  }
  function patchTranslations() {
    if (HX._floatPatched || !HX.setLang) return;
    HX._floatPatched = true;
    var origSetLang = HX.setLang;
    HX.setLang = function (l) { origSetLang(l); setTimeout(function () { mount(); }, 0); };
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', function () { patchApplySettings(); patchTranslations(); mount(); });
  else { patchApplySettings(); patchTranslations(); mount(); }
  setTimeout(function () { patchTranslations(); if (!ball && !miniBar) mount(); }, 0);
  global.addEventListener('resize', function () { place(); });
})(window);
