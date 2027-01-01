/* huXuh's Macro · 设置（仪器面板，桌面端全部设置整合） */
(function (global) {
  'use strict';
  var HX = global.HX, UI = global.HXUI, t = function () { return global.HX_I18N.t.apply(null, arguments); };
  function S() { return HX.state; }
  function isEn() { return global.HX_I18N.getLang() === 'en'; }
  function isNative() { return !!(global.HX.native && global.HX.native.active()); }
  var doc = global.document;
  function sw(id, title, hint, on, act, extraAttr) {
    return '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t(title)) + '</div><div class="row-hint">' + UI.esc(t(hint)) + '</div></div>' +
      '<button class="switch" id="' + id + '" type="button" role="switch" aria-checked="' + (on ? 'true' : 'false') + '" data-act="' + act + '" ' + (extraAttr || '') + ' aria-label="' + UI.esc(t(title)) + '"></button></div>';
  }
  function rowBind(title, hint, path) {
    return '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t(title)) + '</div><div class="row-hint">' + UI.esc(t(hint)) + '</div></div>' +
      '<button class="link-btn" type="button" data-act="bindHotkey" data-path="' + path + '" data-label="' + UI.esc(t(title)) + '">' + UI.esc(HX.getPath(S, path) || t('绑定')) + '</button></div>';
  }
  function themeCard(th, active) {
    return '<button class="theme-card' + (active ? ' on' : '') + '" type="button" data-act="setTheme" data-key="' + UI.esc(th.key) + '" aria-pressed="' + (active ? 'true' : 'false') + '">' +
      '<span class="theme-prev" style="background:' + th.bg + '"><span class="tp-card" style="background:' + th.card + '"></span><span class="tp-line" style="background:' + th.text + '"></span><span class="tp-accent" style="background:' + th.accent + '"></span></span>' +
      '<span class="theme-name">' + UI.esc(isEn() ? th.en : th.name) + '</span></button>';
  }
  function deviceRows(env) {
    var rows = [
      [t('运行环境'), isNative() ? (t('Android 原生壳') + (global.HX.native.accessibilityEnabled() ? ' · ' + t('无障碍已开启') : ' · ' + t('无障碍未开启'))) : t('浏览器 (PWA)')],
      [t('设备类型'), UI.deviceLabel(env.device)], [t('系统'), env.os], [t('浏览器'), env.browser],
      [t('屏幕'), env.w + ' × ' + env.h], [t('方向'), env.orientation === 'portrait' ? t('竖屏') : t('横屏')],
      [t('布局'), env.layout === 'rail' ? t('侧边栏 + 双栏') : t('底部标签栏')],
      [t('触控点数'), String(env.touch)], [t('网络'), env.online ? t('在线') : t('离线')]
    ];
    if (HX.runtime.screen.app) rows.push([t('前台应用'), HX.runtime.screen.app]);
    if (env.cores) rows.push([t('CPU 核心'), String(env.cores)]);
    if (env.memory) rows.push([t('内存'), env.memory + ' GB']);
    return rows.map(function (r) { return '<div class="row"><span class="row-title">' + UI.esc(r[0]) + '</span><span class="row-val">' + UI.esc(r[1]) + '</span></div>'; }).join('');
  }
  function render() {
    var st = S().settings, env = UI.detectEnv(), h = '';
    h += '<div class="page-head"><div class="page-head-main"><h1 class="page-title">' + UI.esc(t('设置')) + '</h1><p class="page-sub">' + UI.esc(t('外观、运行、工作区与数据')) + '</p></div></div>';
    h += '<div class="page-grid settings-grid"><div class="col">';
    // 外观
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('sliders') + UI.esc(t('外观')) + '</h2></div>';
    h += '<div class="panel-body"><div class="theme-grid">' + global.HX_THEMES.list.map(function (th) { return themeCard(th, th.key === st.theme && !st.customAccent); }).join('') + '</div></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('自定义主色')) + '</span><button class="link-btn" type="button" data-act="clearAccent">' + UI.esc(t('恢复主题色')) + '</button></div>' +
      '<div class="field-row"><input id="setAccent" class="input" type="color" data-bind="settings.customAccent" style="width:64px;padding:4px;flex:none" value="' + UI.esc(st.customAccent || global.HX_THEMES.get(st.theme).accent) + '"><span class="note">' + UI.esc(t('只改变主操作与选中态，背景文字不变')) + '</span></div></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('界面语言')) + '</span></div><div class="seg" id="setLangSeg"><button type="button" data-act="setLang" data-lang="zh">中文</button><button type="button" data-act="setLang" data-lang="en">English</button></div></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('壁纸层')) + '</span><button class="link-btn" type="button" data-act="pickWallpaper">' + UI.esc(t('选择图片')) + '</button></div>' +
      '<div class="field-row"><input class="range" type="range" min="0" max="60" step="2" data-bind="settings.wallpaperOpacity" data-kind="int" value="' + (st.wallpaperOpacity || 18) + '"><span class="row-val" style="flex:none">' + (st.wallpaperOpacity || 18) + '%</span></div>' +
      '<button class="link-btn" type="button" data-act="clearWallpaper" style="margin-top:8px">' + UI.esc(t('关闭壁纸层')) + '</button></div>';
    h += sw('setAnimations', '界面动效', '弹窗弹出收回、下拉关闭手势、按钮回弹与卡片入场', st.animations !== false, 'toggleAnimations');
    h += '</section>';
    // 运行
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('bolt') + UI.esc(t('运行')) + '</h2></div>';
    h += sw('setPower', '总开关', '关闭后连点、录制、回放都无法开始，正在运行的立即停下', st.power, 'togglePower');
    h += rowBind('总开关热键', '关掉时也能用它打开', 'settings.powerHotkey');
    h += rowBind('急停键', '按下立即停止全部任务', 'settings.estopHotkey');
    h += '<div class="field branch-group-head"><div class="field-label" style="margin:0"><span>' + UI.esc(t('支路开关（并联）')) + '</span><span class="val" id="setBranchSummary"></span></div><p class="field-hint">' + UI.esc(t('总开关是总闸，支路像并联电路各自独立：只想用哪一个就只开哪一个，避免其它键位误触。支路关闭后热键不触发、按钮置灰。')) + '</p></div>';
    h += sw('setBrClicker', '连点支路', '控制连点器启停、连点触发键与小窗连点', HX.branchOn('clicker'), 'toggleBranch', 'data-branch="clicker"');
    h += sw('setBrMacro', '宏支路', '控制宏录制、当前宏回放与对应热键', HX.branchOn('macro'), 'toggleBranch', 'data-branch="macro"');
    h += sw('setBrScripts', '脚本支路', '控制脚本库回放与每条脚本的独立热键', HX.branchOn('scripts'), 'toggleBranch', 'data-branch="scripts"');
    h += sw('setUnified', '统一触发', '一个开始键同时管连点与宏回放', st.unifiedEnabled, 'toggleUnified');
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('统一触发范围')) + '</span></div><div class="seg" id="setUnifiedScope"><button type="button" data-act="setUnifiedScope" data-v="all">' + UI.esc(t('全部')) + '</button><button type="button" data-act="setUnifiedScope" data-v="clicker">' + UI.esc(t('连点器')) + '</button><button type="button" data-act="setUnifiedScope" data-v="macro">' + UI.esc(t('宏回放')) + '</button></div></div>';
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('统一触发方式')) + '</span></div><div class="seg" id="setUnifiedMode"><button type="button" data-act="setUnifiedMode" data-v="toggle">' + UI.esc(t('按一下切换')) + '</button><button type="button" data-act="setUnifiedMode" data-v="hold">' + UI.esc(t('按住才执行')) + '</button></div></div>';
    h += rowBind('统一触发开始键', '按一下开始，再按一下全部停止', 'settings.unifiedHotkey');
    h += sw('setAllowConflicts', '允许键位冲突', '打开后只提醒不拦截，急停键仍受保护', st.allowConflicts, 'toggleAllowConflicts');
    h += sw('setSound', '提示音', '开始 / 停止 / 急停时短促提示', st.sound, 'toggleSound');
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('提示音量')) + '</span><span class="val" id="setVolumeVal">' + (st.volume || 60) + '%</span></div><input class="range" type="range" min="0" max="100" step="5" data-bind="settings.volume" data-kind="int" value="' + (st.volume || 60) + '"></div>';
    h += sw('setHaptics', '触觉反馈', '按下主要按钮时轻微振动', st.haptics, 'toggleHaptic');
    h += sw('setKeepAwake', '运行时保持屏幕常亮', '连点、录制或回放期间不让屏幕熄灭', st.keepAwake, 'toggleKeepAwake');
    h += sw('setPointMarks', '显示取点标记', '全屏取点与点击舞台上用圆圈和序号标出每个点位', st.showPointMarks !== false, 'togglePointMarks');
    h += '</section>';
    h += '</div><div class="col">';
    // 悬浮窗
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('tablet') + UI.esc(t('悬浮窗与无障碍')) + '</h2></div>';
    var accInfo = isNative() && global.HX.native.accessibilityInfo ? global.HX.native.accessibilityInfo() : { enabled: false, connected: false };
    if (isNative()) {
      h += '<div class="row"><div class="row-main"><div class="row-title">' + UI.esc(t('无障碍服务')) + '</div><div class="row-hint" id="setAccHint">' + UI.esc(accInfo.enabled ? (accInfo.connected ? t('已授权且已连接，重启覆盖安装后保持') : t('已授权，服务正在自动连接…')) : t('用于任意 App 上的手势与系统悬浮层')) + '</div></div><span class="row-val" id="setAccState">' + UI.esc(accInfo.enabled ? t('已开启') : t('未开启')) + '</span><button class="btn btn-sm" type="button" data-act="openAccessibility" style="margin-left:8px">' + UI.esc(accInfo.enabled ? t('管理') : t('去开启')) + '</button></div>';
      h += sw('setBall', '悬浮球', '屏幕边缘显示小孩照片悬浮球；极简模式显示三角/方块小胶囊', global.HX.native.isBallEnabled(), 'toggleBall');
      h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('保持权限与后台存活')) + '</span></div><div class="btn-row"><button class="btn btn-sm" type="button" data-act="openBatteryOpt">' + UI.esc(t('电池无限制')) + '</button><button class="btn btn-sm" type="button" data-act="openAutostart">' + UI.esc(t('自启动设置')) + '</button></div><p class="field-hint">' + UI.esc(t('本版已固定签名：以后覆盖安装 APK 不会清空无障碍授权。请不要在最近任务里强划掉 huXuh；给电池无限制和自启动后，系统会一直保持服务。')) + '</p></div>';
    } else {
      h += sw('setFloatBall', '悬浮球（页面内）', '拖动贴边，点开控制面板；Android 原生壳自带系统级悬浮球', st.floatingBall !== false, 'toggleFloatBall');
      h += '<div class="field"><button class="btn btn-sm btn-block" type="button" data-act="resetFloatPos">' + UI.esc(t('重置悬浮球位置与小窗大小')) + '</button></div>';
    }
    // 悬浮小窗模式与功能自定义（浏览器与原生共用）
    h += '<div class="field"><div class="field-label"><span>' + UI.esc(t('悬浮小窗模式')) + '</span></div><div class="seg" id="setFloatMode">' +
      '<button type="button" data-act="setFloatMode" data-mode="mini">' + UI.esc(t('极简')) + '</button>' +
      '<button type="button" data-act="setFloatMode" data-mode="compact">' + UI.esc(t('精简')) + '</button>' +
      '<button type="button" data-act="setFloatMode" data-mode="full">' + UI.esc(t('全部')) + '</button>' +
      '<button type="button" data-act="setFloatMode" data-mode="custom">' + UI.esc(t('自定')) + '</button></div>' +
      '<p class="field-hint">' + UI.esc(t('极简：只留 ▶三角开始 / ■方块停止、急停和展开图标；精简：连点展开、其余分组折叠；全部：所有分组展开；自定：按下方勾选组合。')) + '</p></div>';
    h += sw('setModCk', '小窗显示「连点控制」', '三角/方块启停、暂停、间隔速调与试按点位', (st.floatModules || {}).ck !== false, 'toggleFloatMod', 'data-mod="ck"');
    h += sw('setModPts', '小窗显示「点位与顺序」', '小窗直接加连点点位、先后/同时切换、圆圈标记与清空', (st.floatModules || {}).pts !== false, 'toggleFloatMod', 'data-mod="pts"');
    h += sw('setModPb', '小窗显示「录制与回放」', '录制手势、回放脚本、切脚本、接着上次与回原页回放', (st.floatModules || {}).pb !== false, 'toggleFloatMod', 'data-mod="pb"');
    h += sw('setModAi', '小窗显示「AI 工具」', 'AI 识别屏幕与悬浮 AI 宏生成', (st.floatModules || {}).ai !== false, 'toggleFloatMod', 'data-mod="ai"');
    h += '</section>';
    // 工作区
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('layers') + UI.esc(t('工作区')) + '</h2><span class="panel-meta">' + UI.esc(t('独立参数槽')) + '</span></div>';
    (S().workspaces || []).forEach(function (w, i) {
      var on = (st.workspace || 0) === i;
      h += '<div class="ws-item' + (on ? ' on' : '') + '" data-act="switchWorkspace" data-idx="' + i + '" style="cursor:pointer"><div class="ws-main"><div class="ws-name">' + UI.esc(w.name && /^工作区 \d+$/.test(w.name) ? t('工作区 {0}', i + 1) : (w.name || t('工作区 {0}', i + 1))) + '</div><div class="ws-meta">' + UI.esc(t('连点间隔 {0} ms · 回放 {1}×', w.clicker ? w.clicker.intervalMs : S().clicker.intervalMs, w.macro ? w.macro.speed : S().macro.speed)) + '</div></div><button class="btn btn-sm ' + (on ? 'btn-primary' : 'btn-ghost') + '" type="button">' + UI.esc(on ? t('当前') : t('切换')) + '</button></div>';
    });
    h += '<div class="panel-foot"><button class="link-btn" type="button" data-act="renameWorkspace">' + UI.esc(t('重命名当前工作区')) + '</button></div></section>';
    // 数据
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('copy') + UI.esc(t('数据')) + '</h2><span class="panel-meta" id="setStorage"></span></div>';
    h += '<div class="panel-body"><div class="btn-row"><button class="btn btn-sm" type="button" data-act="exportData">' + UI.esc(t('导出全部')) + '</button><button class="btn btn-sm" type="button" data-act="importData">' + UI.esc(t('导入数据')) + '</button></div>' +
      '<button class="btn btn-sm btn-block" type="button" data-act="saveBackup" style="margin-top:8px">' + UI.esc(t('保存恢复点')) + '</button>' +
      '<button class="btn btn-sm btn-block" type="button" data-act="restoreBackup" style="margin-top:8px">' + UI.esc(t('恢复上一次备份')) + '</button>' +
      '<button class="btn btn-sm btn-block" type="button" data-act="clearAllData" style="margin-top:8px;border-color:var(--danger);color:var(--danger)">' + UI.esc(t('清空所有数据')) + '</button>' +
      '<p class="note" style="margin-top:12px">' + UI.esc(t('导出备份包含脚本、设置与对话，不含 API Key；数据只保存在本机')) + '</p></div></section>';
    // 设备
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('info') + UI.esc(t('设备')) + '</h2><button class="link-btn" type="button" data-act="refreshEnv">' + UI.esc(t('重新检测')) + '</button></div><div class="panel-body tight" id="setDeviceRows">' + deviceRows(env) + '</div></section>';
    // 关于
    h += '<section class="panel"><div class="panel-head"><h2 class="panel-title">' + UI.icon('info') + UI.esc(t('关于')) + '</h2></div><div class="panel-body"><p class="note">' + UI.esc(t('huXuh\'s Macro 手机版 v{0} · 与桌面端功能对齐 · 本机 JSON 存储、不上传', HX.VERSION)) + '</p></div></section>';
    h += '</div></div>';
    h += '<input type="file" id="setWallpaperFile" accept="image/*" hidden>';
    return h;
  }
  function sync() {
    var st = S().settings, env = UI.detectEnv();
    var set = function (id, on) { var e = UI.$(id); if (e) e.setAttribute('aria-checked', on ? 'true' : 'false'); };
    set('#setPower', st.power); set('#setUnified', st.unifiedEnabled); set('#setAllowConflicts', st.allowConflicts);
    set('#setBrClicker', HX.branchOn('clicker')); set('#setBrMacro', HX.branchOn('macro')); set('#setBrScripts', HX.branchOn('scripts'));
    set('#setAnimations', st.animations !== false);
    var bs = UI.$('#setBranchSummary'); if (bs) bs.textContent = (!HX.branchOn('clicker') || !HX.branchOn('macro') || !HX.branchOn('scripts')) ? t('部分支路已关闭') : t('支路全部开启');
    set('#setSound', st.sound); set('#setHaptics', st.haptics); set('#setKeepAwake', st.keepAwake); set('#setPointMarks', st.showPointMarks !== false);
    set('#setFloatBall', st.floatingBall !== false); set('#setBall', isNative() && global.HX.native.isBallEnabled());
    var fm = st.floatModules || {};
    set('#setModCk', fm.ck !== false); set('#setModPts', fm.pts !== false); set('#setModPb', fm.pb !== false); set('#setModAi', fm.ai !== false);
    UI.$$('[data-act="setFloatMode"]').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-mode') === (st.floatMode || 'compact')); });
    if (isNative() && global.HX.native.accessibilityInfo) {
      var ai = global.HX.native.accessibilityInfo(), stEl = UI.$('#setAccState'), hintEl = UI.$('#setAccHint');
      if (stEl) stEl.textContent = ai.enabled ? t('已开启') : t('未开启');
      if (hintEl) hintEl.textContent = ai.enabled ? (ai.connected ? t('已授权且已连接，重启覆盖安装后保持') : t('已授权，服务正在自动连接…')) : t('用于任意 App 上的手势与系统悬浮层');
    }
    UI.$$('#setLangSeg button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-lang') === (st.lang || 'zh')); });
    UI.$$('#setUnifiedScope button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-v') === (st.unifiedScope || 'all')); });
    UI.$$('#setUnifiedMode button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-v') === (st.unifiedMode || 'toggle')); });
    var rows = UI.$('#setDeviceRows'); if (rows) rows.innerHTML = deviceRows(env);
    var acc = UI.$('#setAccState'); if (acc) acc.textContent = global.HX.native.accessibilityEnabled() ? t('已开启') : t('未开启');
    var vl = UI.$('#setVolumeVal'); if (vl) vl.textContent = (st.volume || 60) + '%';
    var ss = UI.$('#setStorage'); if (ss) { var n = 0; try { n = JSON.stringify(S()).length; } catch (e) {} ss.textContent = t('已用 {0} KB', (n / 1024).toFixed(1)); }
    UI.$$('[data-act="bindHotkey"]').forEach(function (b) { b.textContent = HX.getPath(S, b.getAttribute('data-path')) || t('绑定'); });
  }
  HX.pages.settings = { render: render, mount: function () {
    sync();
    if (isNative()) {
      var timer = setInterval(function () { if (HX.tab !== 'settings') { clearInterval(timer); return; } if (global.HX.native.syncNativeState) global.HX.native.syncNativeState(); if (HX.syncNativeState) HX.syncNativeState(); sync(); }, 2000);
      HX.onCleanup(function () { clearInterval(timer); });
    }
    var f = UI.$('#setWallpaperFile');
    if (f) f.addEventListener('change', function () { if (f.files && f.files[0]) loadWallpaper(f.files[0]); f.value = ''; });
  }, sync: sync, onBind: function (path) { if (path === 'settings.customAccent') { HX.applySettings(); renderView(); } else sync(); } };
  function renderView() { HX.renderView(); }
  function loadWallpaper(file) {
    var reader = new FileReader();
    reader.onload = function () { var img = new Image(); img.onload = function () {
      var max = 1280, sc = Math.min(1, max / Math.max(img.width, img.height)), c = doc.createElement('canvas');
      c.width = Math.round(img.width * sc); c.height = Math.round(img.height * sc);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      S().settings.wallpaper = c.toDataURL('image/jpeg', 0.7); HX.save(); HX.applyWallpaper(); renderView(); UI.toast(t('壁纸已设置'), 'ok');
    }; img.src = String(reader.result || ''); };
    reader.readAsDataURL(file);
  }
  var actions = HX.actions;
  actions.setTheme = function (el) { var k = el.getAttribute('data-key'); S().settings.theme = k; S().settings.customAccent = ''; HX.save(); HX.applySettings(); renderView(); };
  actions.clearAccent = function () { S().settings.customAccent = ''; HX.save(); HX.applySettings(); renderView(); };
  actions.setLang = function (el) { var l = el.getAttribute('data-lang'); if (l !== (S().settings.lang || 'zh')) HX.setLang(l); };
  actions.togglePower = function () { HX.togglePower(); sync(); };
  actions.toggleUnified = function () { HX.setBranch('unified', !S().settings.unifiedEnabled); sync(); };
  actions.toggleAnimations = function () { S().settings.animations = S().settings.animations === false; HX.save(); HX.applySettings(); sync(); };
  actions.toggleAllowConflicts = function () { S().settings.allowConflicts = !S().settings.allowConflicts; HX.save(); sync(); };
  actions.toggleSound = function () { S().settings.sound = !S().settings.sound; HX.save(); HX.sound('ok'); sync(); };
  actions.toggleHaptic = function () { S().settings.haptics = !S().settings.haptics; HX.save(); HX.haptic(10); sync(); };
  actions.toggleKeepAwake = function () { S().settings.keepAwake = !S().settings.keepAwake; HX.save(); sync(); };
  actions.togglePointMarks = function () { S().settings.showPointMarks = S().settings.showPointMarks === false; HX.save(); if (HX.tab === 'clicker' && HX.pages.clicker) HX.pages.clicker.refresh(); sync(); };
  actions.toggleFloatBall = function () { S().settings.floatingBall = S().settings.floatingBall === false; HX.save(); if (HX.floatBall) { if (S().settings.floatingBall) HX.floatBall.mount(); else HX.floatBall.unmount(); } sync(); UI.toast(S().settings.floatingBall ? t('已开启悬浮球') : t('已关闭悬浮球'), 'ok'); };
  actions.setUnifiedScope = function (el) { S().settings.unifiedScope = el.getAttribute('data-v'); HX.save(); sync(); };
  actions.setUnifiedMode = function (el) { S().settings.unifiedMode = el.getAttribute('data-v'); HX.save(); sync(); };
  actions.bindHotkey = function (el) { HX.bindHotkey(el.getAttribute('data-path'), el.getAttribute('data-label')); };
  actions.setFloatMode = function (el) {
    var m = el.getAttribute('data-mode') || 'compact', st = S().settings;
    if (m !== 'mini' && st.floatMode !== 'mini') st.floatPrevMode = st.floatMode || 'compact';
    st.floatMode = m; HX.save();
    if (HX.floatBall) { HX.floatBall.mount(); HX.floatBall.setOpen(m !== 'mini'); }
    if (isNative() && HX.pushOverlayConfig) HX.pushOverlayConfig();
    sync(); UI.toast(t('小窗模式已切换'), 'ok');
  };
  actions.toggleFloatMod = function (el) {
    var k = el.getAttribute('data-mod'); if (!k) return;
    var st = S().settings; st.floatModules = st.floatModules || { ck: true, pts: true, pb: true, ai: true };
    st.floatModules[k] = st.floatModules[k] === false;
    st.floatMode = 'custom'; HX.save();
    if (HX.floatBall) { HX.floatBall.mount(); HX.floatBall.setOpen(true); }
    if (isNative() && HX.pushOverlayConfig) HX.pushOverlayConfig();
    sync();
  };
  actions.resetFloatPos = function () {
    try { localStorage.removeItem('huxuh.float.pos'); localStorage.removeItem('huxuh.float.size'); localStorage.removeItem('huxuh.float.panel'); } catch (e) {}
    if (HX.floatBall) { HX.floatBall.mount(); HX.floatBall.setOpen(true); }
    UI.toast(t('已重置悬浮窗位置与大小'), 'ok');
  };
  actions.openBatteryOpt = function () { if (global.HX.native && global.HX.native.openBatterySettings) global.HX.native.openBatterySettings(); };
  actions.openAutostart = function () { if (global.HX.native && global.HX.native.openAutostartSettings) global.HX.native.openAutostartSettings(); };
  actions.pickWallpaper = function () { var f = UI.$('#setWallpaperFile'); if (f) f.click(); };
  actions.clearWallpaper = function () { S().settings.wallpaper = ''; HX.save(); HX.applyWallpaper(); renderView(); };
  actions.openAccessibility = function () { if (global.HX.native) global.HX.native.openAccessibilitySettings(); };
  actions.toggleBall = function () {
    if (!isNative()) return;
    if (!global.HX.native.accessibilityEnabled()) { UI.toast(t('先开启无障碍服务，再打开悬浮球'), 'err'); global.HX.native.openAccessibilitySettings(); return; }
    var cur = global.HX.native.isBallEnabled(); global.HX.native.setBallEnabled(!cur);
    UI.toast(!cur ? t('已开启悬浮球') : t('已关闭悬浮球'), 'ok'); setTimeout(sync, 220);
  };
  actions.switchWorkspace = function (el) { HX.workspaceSwitch(Number(el.getAttribute('data-idx'))); };
  actions.renameWorkspace = function () {
    var i = S().settings.workspace || 0, cur = S().workspaces[i];
    UI.promptSheet({ title: t('重命名工作区'), label: t('名称'), value: cur.name || t('工作区 {0}', i + 1), okText: t('保存') }).then(function (name) {
      if (name === null) return; cur.name = name.slice(0, 24) || t('工作区 {0}', i + 1); HX.save(); renderView();
    });
  };
  actions.saveBackup = function () { HX.saveBackup(); };
  actions.restoreBackup = function () { HX.restoreBackup(); };
  actions.exportData = function () { HX.exportData(); };
  actions.importData = function () { HX.triggerImport('data'); };
  actions.refreshEnv = function () { UI.applyDeviceAttrs(); sync(); UI.toast(t('已重新检测')); };
  actions.clearAllData = function () {
    UI.confirmSheet({ title: t('清空所有数据'), message: t('脚本、设置与 AI 对话都会被删除，且无法恢复。') + '\\n' + t('API Key 也会一并清除。'), okText: t('清空'), danger: true }).then(function (ok) {
      if (!ok) return; global.HXStore.reset(); HX.replaceState({}); HX.save(); UI.toast(t('已清空所有数据'), 'ok');
    });
  };
})(window);
