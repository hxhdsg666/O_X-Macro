/* huXuh's Macro 手机版 · Service Worker（网络优先 + 离线回退；仅 https / localhost 生效） */
var CACHE = 'huxuh-macro-1.3.0';
var ASSETS = [
  './', './index.html', './manifest.webmanifest', './css/app.css',
  './js/theme.js', './js/i18n.js', './js/skill-data.js', './js/engine.js', './js/store.js', './js/ui.js', './js/native.js', './js/floating.js', './js/app.js',
  './js/pages-clicker.js', './js/pages-macro.js', './js/pages-scripts.js', './js/pages-ai.js', './js/pages-settings.js',
  './assets/logo.jpg', './icons/icon-192.png', './icons/icon-512.png', './icons/favicon-32.png', './icons/apple-touch-icon.png'
];
self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(ASSETS); }).then(function () { return self.skipWaiting(); }));
});
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});
self.addEventListener('fetch', function (e) {
  if (e.request.method !== 'GET') return;
  var url = new URL(e.request.url);
  if (url.origin !== self.location.origin) return;
  // 网络优先：本地服务改文件后刷新即生效；断网时回退缓存
  e.respondWith(fetch(e.request).then(function (res) {
    if (res && res.ok) { var copy = res.clone(); caches.open(CACHE).then(function (c) { c.put(e.request, copy); }); }
    return res;
  }).catch(function () {
    return caches.match(e.request).then(function (hit) { return hit || caches.match('./index.html'); });
  }));
});
