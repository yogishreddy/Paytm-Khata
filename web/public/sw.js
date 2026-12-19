/* Paytm Khata service worker — installable PWA with an offline app shell. */
var CACHE = 'paytm-khata-v16';
var SHELL = [
  '/', '/index.html', '/user', '/user.html', '/user.css?v=1', '/user.js?v=1', '/styles.css?v=14', '/receipts.css?v=14', '/receipts.js?v=14', '/app.js?v=14',
  '/manifest.webmanifest', '/icons/icon.svg',
];

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return; // never cache writes/auth POSTs
  var url = new URL(req.url);

  // API: always go to the network (data must be fresh); no offline fallback.
  if (url.pathname.indexOf('/api/') === 0) return;

  // Navigations: serve cached shell when offline.
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).catch(function () { return caches.match(url.pathname.indexOf('/user') === 0 ? '/user.html' : '/index.html'); }));
    return;
  }

  // Static assets: cache-first, then network (and cache the result).
  e.respondWith(caches.match(req).then(function (hit) {
    return hit || fetch(req).then(function (res) {
      var copy = res.clone();
      caches.open(CACHE).then(function (c) { c.put(req, copy); });
      return res;
    }).catch(function () { return hit; });
  }));
});
