/* WorldCams service worker: caches the app shell and recently viewed map tiles. */
var VERSION = 'worldcams-202701020038';
var SHELL = [
  '/', '/index.html', '/about.html', '/manifest.json',
  '/assets/styles.css?v=20270108', '/assets/app.js?v=20270107',
  '/vendor/leaflet.js', '/vendor/leaflet.css', '/vendor/markercluster.js',
  '/vendor/markercluster.css', '/vendor/markercluster.default.css', '/vendor/hls.min.js',
  '/icons/favicon.svg', '/icons/icon-192.png', '/icons/icon-512.png'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(VERSION).then(function (cache) {
      return Promise.all(SHELL.map(function (u) {
        return cache.add(new Request(u, { cache: 'reload' })).catch(function () {});
      }));
    }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== VERSION; }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // never touch publisher streams or map tiles

  // Data files: network first, fall back to cache (so fresh catalogue data wins).
  if (url.pathname.indexOf('/data/') === 0) {
    event.respondWith(
      fetch(req).then(function (res) {
        if (res && res.ok) {
          var copy = res.clone();
          caches.open(VERSION).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () { return caches.match(req); })
    );
    return;
  }

  // Pages: network first so a new build is picked up at once, cache as offline fallback.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).then(function (res) {
        if (res && res.ok) {
          var copy = res.clone();
          caches.open(VERSION).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () { return caches.match(req).then(function (hit) { return hit || caches.match('/index.html'); }); })
    );
    return;
  }

  // App shell and vendors: cache first, update in background.
  event.respondWith(
    caches.match(req).then(function (hit) {
      if (hit) return hit;
      return fetch(req).then(function (res) {
        if (res && res.ok && url.origin === self.location.origin) {
          var copy = res.clone();
          caches.open(VERSION).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () {
        if (req.mode === 'navigate') return caches.match('/index.html');
        throw new Error('offline');
      });
    })
  );
});
