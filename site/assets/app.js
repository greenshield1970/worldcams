/* WorldCams — live camera map. Vanilla JS + Leaflet + hls.js. */
(function () {
  'use strict';

  var TYPE_LABEL = { hls: 'HLS', mjpeg: 'MJPEG', embed: 'Player' };
  var SOURCE_LABEL = { opencctv: 'OpenCCTV public catalogue', caltrans: 'Caltrans CWWP2', les: 'Live Environment Streams (CC BY 4.0)', house: 'Public house cams (owner-published)', bar: 'Public bar & nightlife cams (owner-published)' };

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function fmt(n) { return Number(n).toLocaleString('en-US'); }

  // ---------- State ------------------------------------------------------
  var meta = null;
  var manifest = null;
  var allIndex = null;        // compact records for search + filters
  var indexPromise = null;
  var countryName = {};
  var categoryName = {};
  var sourceName = {};
  var viewName = {};
  var state = {
    q: '', country: '', category: '', view: '', publisher: '', type: '', live: false,
    favsOnly: false,          // true = show only saved favorites
    mode: 'tiles',            // 'tiles' | 'results'
    results: null,            // array of records in result mode
    resultSig: '',
    lastTileSig: ''
  };
  var map, cluster;
  var tileMarkers = new Map();     // tileKey -> [markers]
  var tileQueue = [];
  var tileActive = 0;
  var resultMarkers = new Map();   // id -> marker
  var camById = new Map();         // records loaded from tiles
  var currentRec = null, currentMarker = null;
  var playerToken = 0;
  var hlsInstance = null;
  var playerTimers = [];
  var toastTimer = null;

  // ---------- Boot -------------------------------------------------------
  function boot() {
    initMap();
    bindUI();
    Promise.all([
      fetchJSON('/data/cams-meta.json').then(function (m) { meta = m; buildFilterOptions(); }),
      fetchJSON('/data/manifest.json').then(function (m) { manifest = m; })
    ]).then(function () {
      updateResultBar();
      loadTilesForView(true);
      handleDeepLink();
      // Warm the search index in the background after the first map view.
      setTimeout(function () { loadIndex().catch(function () {}); }, 1200);
    }).catch(function (e) {
      showMapNote('Could not load the camera catalogue. Please reload the page.');
      console.error(e);
    });
    registerServiceWorker();
  }

  function fetchJSON(url) {
    return fetch(url, { headers: { 'Accept': 'application/json' } }).then(function (r) {
      if (!r.ok) throw new Error(url + ' -> HTTP ' + r.status);
      return r.json();
    });
  }

  function loadIndex() {
    if (allIndex) return Promise.resolve(allIndex);
    if (indexPromise) return indexPromise;
    showLoadingHint(true);
    indexPromise = fetchJSON('/data/index.json').then(function (d) {
      allIndex = d.cams || [];
      allIndex.forEach(function (rec) {
        camById.set(rec.i, rec);
        rec._s = searchText(rec);
      });
      showLoadingHint(false);
      return allIndex;
    }).catch(function (e) {
      indexPromise = null;
      showLoadingHint(false);
      toast('Could not load the camera index. Check your connection and try again.');
      throw e;
    });
    return indexPromise;
  }

  function showLoadingHint(on) {
    $('loadingHint').hidden = !on;
    if (on) $('emptyHint').hidden = true;
  }

  function searchText(rec) {
    var parts = [rec.n, rec.l, rec.r, rec.k, countryName[rec.k] || '', categoryName[rec.c] || rec.c,
      rec.p || '', rec.s || '', sourceName[rec.s] || '', TYPE_LABEL[rec.t] || rec.t];
    (rec.z || []).forEach(function (z) { if (viewName[z]) parts.push(viewName[z]); });
    return fold(parts.join(' '));
  }
  function fold(s) {
    return (s || '').toString().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }

  // ---------- Favorites (browser only) -----------------------------------
  // One list of camera ids, saved in localStorage. Nothing is sent anywhere.
  var FAV_KEY = 'worldcams.favorites.v1';
  var favs = readFavs();

  function readFavs() {
    var map = {};
    try {
      var raw = window.localStorage.getItem(FAV_KEY);
      var arr = raw ? JSON.parse(raw) : [];
      if (Array.isArray(arr)) arr.forEach(function (id) { if (id != null) map[String(id)] = true; });
    } catch (e) { /* storage is off or the value is bad: start with an empty list */ }
    return map;
  }
  function writeFavs() {
    try { window.localStorage.setItem(FAV_KEY, JSON.stringify(Object.keys(favs))); } catch (e) { /* ignore */ }
  }
  function isFav(id) { return favs[String(id)] === true; }
  function favCount() { return Object.keys(favs).length; }
  function toggleFav(id) {
    id = String(id);
    if (favs[id]) delete favs[id]; else favs[id] = true;
    writeFavs();
    refreshFavUI();
    return !!favs[id];
  }
  function updatePlayerFav() {
    var b = $('pFav');
    if (!b) return;
    var on = currentRec ? isFav(currentRec.i) : false;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.title = on ? 'Remove from favorites' : 'Add to favorites';
    b.querySelector('.star').textContent = on ? '★' : '☆';
    b.querySelector('.fav-txt').textContent = on ? 'Saved to favorites' : 'Add to favorites';
  }
  function updateFavMarkers() {
    function upd(m) {
      var el = m.getElement && m.getElement();
      if (el) el.classList.toggle('fav', isFav(m._camId));
    }
    tileMarkers.forEach(function (list) { list.forEach(upd); });
    resultMarkers.forEach(upd);
  }
  function refreshFavUI() {
    document.querySelectorAll('#results .star-btn').forEach(function (b) {
      var on = isFav(b.dataset.favId);
      b.textContent = on ? '★' : '☆';
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.title = on ? 'Remove from favorites' : 'Add to favorites';
      if (b.parentNode && b.parentNode.classList) b.parentNode.classList.toggle('fav', on);
    });
    var fc = $('favCount');
    if (fc) fc.textContent = favCount();
    var fb = $('favBtn');
    if (fb) { fb.classList.toggle('on', state.favsOnly); fb.setAttribute('aria-pressed', state.favsOnly ? 'true' : 'false'); }
    updatePlayerFav();
    updateFavMarkers();
    if (state.mode === 'results' && state.favsOnly) runResults();
  }
  window.addEventListener('storage', function (e) {
    if (e.key !== FAV_KEY) return;
    favs = readFavs();
    refreshFavUI();
    updateResultBar();
  });

  // ---------- Map --------------------------------------------------------
  function initMap() {
    map = L.map('map', {
      center: [24, 6], zoom: 2, minZoom: 2, maxZoom: 18, worldCopyJump: true,
      zoomControl: true, attributionControl: true, preferCanvas: false
    });
    map.zoomControl.setPosition('topright');
    map.attributionControl.setPrefix(false);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, minZoom: 2,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'
    }).addTo(map);

    cluster = L.markerClusterGroup({
      chunkedLoading: true,
      chunkDelay: 40,
      chunkInterval: 120,
      maxClusterRadius: 56,
      showCoverageOnHover: false,
      spiderfyOnMaxZoom: true,
      removeOutsideVisibleBounds: true,
      disableClusteringAtZoom: 16,
      iconCreateFunction: clusterIcon
    });
    map.addLayer(cluster);
    map.on('moveend zoomend', function () {
      if (state.mode === 'tiles') loadTilesForView(false);
      else renderResultMarkers();
    });
    map.on('click', function () { /* keep map drag/zoom simple */ });
  }

  function clusterIcon(c) {
    var n = c.getChildCount();
    var size = n < 100 ? 32 : n < 1000 ? 38 : n < 10000 ? 46 : 54;
    return L.divIcon({
      html: '<div style="width:' + size + 'px;height:' + size + 'px">' + fmt(n) + '</div>',
      className: 'cluster-pin' + (n >= 1000 ? ' large' : ''),
      iconSize: L.point(size, size)
    });
  }

  function pinIcon(type, fav) {
    return L.divIcon({ className: 'cam-pin ' + type + (fav ? ' fav' : ''), html: '<span></span>', iconSize: [14, 14], iconAnchor: [7, 7] });
  }

  function makeMarker(rec) {
    var m = L.marker([rec.a, rec.o], { icon: pinIcon(rec.t, isFav(rec.i)), title: rec.n, keyboard: false, riseOnHover: true });
    m._camId = rec.i;
    m.on('click', function () { openPlayer(rec, m); });
    return m;
  }

  // ---------- Tiles ------------------------------------------------------
  function tileKeyFor(lat, lon, size) {
    var x = Math.floor((lon + 180) / size);
    var y = Math.floor((lat + 90) / size);
    var xmax = Math.round(360 / size) - 1, ymax = Math.round(180 / size) - 1;
    x = Math.max(0, Math.min(xmax, x));
    y = Math.max(0, Math.min(ymax, y));
    return { x: x, y: y };
  }

  function wrapLon(lon) {
    var x = ((lon + 180) % 360 + 360) % 360 - 180;
    return x;
  }

  function levelInfo() {
    var z = map.getZoom();
    if (z <= manifest.coarseMaxZoom) return { lvl: 'c', size: manifest.coarseSize };
    return { lvl: 'f', size: manifest.fineSize };
  }

  function tilesForView() {
    var b = map.getBounds();
    var info = levelInfo();
    var size = info.size;
    var south = Math.max(-90, b.getSouth()), north = Math.min(90, b.getNorth());
    var west = b.getWest(), east = b.getEast();
    var padLat = (north - south) * 0.18, padLon = (east - west) * 0.18;
    south -= padLat; north += padLat; west -= padLon; east += padLon;
    var keys = [];
    var seen = {};
    var latSteps = Math.max(1, Math.ceil((Math.min(90, north) - Math.max(-90, south)) / size) + 1);
    var lonSteps = Math.max(1, Math.ceil((Math.min(540, east) - Math.max(-180, west)) / size) + 1);
    if (lonSteps > 80) lonSteps = Math.round(360 / size);
    var avail;
    if (!manifest._avail) {
      manifest._avail = { c: {}, f: {} };
      manifest.tiles.c.forEach(function (k) { manifest._avail.c[k] = 1; });
      manifest.tiles.f.forEach(function (k) { manifest._avail.f[k] = 1; });
    }
    avail = manifest._avail[info.lvl];
    for (var i = 0; i < lonSteps; i++) {
      var lon = Math.max(-180, west) + i * size;
      if (lon > 180) lon = wrapLon(lon);
      for (var j = 0; j < latSteps; j++) {
        var lat = Math.max(-90, south) + j * size;
        if (lat >= 90) continue;
        var t = tileKeyFor(Math.min(89.99, lat), Math.max(-180, Math.min(180, lon)), size);
        var key = info.lvl + '_' + t.x + '_' + t.y;
        if (!seen[key] && avail[key]) { seen[key] = 1; keys.push(key); }
      }
    }
    return { keys: keys, lvl: info.lvl };
  }

  function loadTilesForView(force) {
    if (state.mode !== 'tiles') return;
    var t = tilesForView();
    var sig = t.lvl + '|' + t.keys.join(',');
    if (!force && sig === state.lastTileSig) return;
    state.lastTileSig = sig;
    // Drop markers from tiles far outside the view.
    tileMarkers.forEach(function (markers, key) {
      if (t.keys.indexOf(key) === -1 && tileMarkers.size > 48) {
        cluster.removeLayers(markers);
        tileMarkers.delete(key);
      }
    });
    t.keys.forEach(function (key) {
      if (tileMarkers.has(key) || tileLoading.has(key)) return;
      if (tileQueue.some(function (q) { return q.key === key; })) return;
      tileQueue.push({ key: key, lvl: t.lvl });
    });
    pumpTiles();
  }

  function pumpTiles() {
    while (tileActive < 6 && tileQueue.length) {
      var job = tileQueue.shift();
      if (tileMarkers.has(job.key) || tileLoading.has(job.key)) continue;
      tileActive++;
      fetchTile(job).finally(function () { tileActive--; pumpTiles(); });
    }
  }

  var tileLoading = new Set();
  function fetchTile(job) {
    if (tileLoading.has(job.key)) return Promise.resolve();
    tileLoading.add(job.key);
    return fetchJSON('/data/tiles/' + job.key + '.json').then(function (d) {
      tileLoading.delete(job.key);
      if (state.mode !== 'tiles') return;
      var info = levelInfo();
      if (info.lvl !== job.lvl) return;
      var markers = [];
      (d.cams || []).forEach(function (rec) {
        camById.set(rec.i, rec);
        if (state.live && !rec.v) return;
        markers.push(makeMarker(rec));
      });
      tileMarkers.set(job.key, markers);
      if (markers.length) cluster.addLayers(markers);
    }).catch(function (e) {
      tileLoading.delete(job.key);
      // A missing tile is normal (empty area); a network error is not fatal for the map.
      console.warn('tile', job.key, e.message);
    });
  }

  function clearTileMode() {
    tileQueue = [];
    tileMarkers.forEach(function (markers) { cluster.removeLayers(markers); });
    tileMarkers.clear();
    state.lastTileSig = '';
  }

  // ---------- Filters, search and results --------------------------------
  function hasFilter() {
    return !!(state.q || state.country || state.category || state.view || state.publisher || state.type || state.favsOnly);
  }

  function applyState() {
    updateFilterUI();
    if (hasFilter()) {
      state.mode = 'results';
      if (!allIndex) {
        // Load the index, then re-apply. Panel shows a loading hint meanwhile.
        loadIndex().then(function () { if (hasFilter()) applyState(); }).catch(function () {});
        updateResultBar();
        return;
      }
      runResults();
    } else {
      state.mode = 'tiles';
      clearResultMarkers();
      tileQueue = [];
      $('results').textContent = '';
      updateResultBar();
      showEmptyHint(true);
      loadTilesForView(true);
    }
  }

  function runResults() {
    if (tileMarkers.size) clearTileMode();
    var q = fold(state.q).trim();
    var tokens = q ? q.split(/\s+/).filter(Boolean) : [];
    var out = [];
    var i, rec;
    for (i = 0; i < allIndex.length; i++) {
      rec = allIndex[i];
      if (state.live && !rec.v) continue;
      if (state.favsOnly && !isFav(rec.i)) continue;
      if (state.country && rec.k !== state.country) continue;
      if (state.category && rec.c !== state.category) continue;
      if (state.view && (!rec.z || rec.z.indexOf(state.view) === -1)) continue;
      if (state.publisher && rec.p !== state.publisher) continue;
      if (state.type && rec.t !== state.type) continue;
      if (tokens.length) {
        var hay = rec._s;
        var ok = true;
        for (var t = 0; t < tokens.length; t++) { if (hay.indexOf(tokens[t]) === -1) { ok = false; break; } }
        if (!ok) continue;
      }
      out.push(rec);
    }
    if (tokens.length) {
      out.forEach(function (r) { r._score = scoreRec(r, q, tokens); });
      out.sort(function (a, b) { return (b._score - a._score) || (b.v - a.v) || a.n.localeCompare(b.n); });
    } else {
      out.sort(function (a, b) { return (b.v - a.v) || a.n.localeCompare(b.n); });
    }
    state.results = out;
    updateResultBar();
    renderResultsList(out);
    renderResultMarkers(true);
    var sig = JSON.stringify([state.q, state.country, state.category, state.view, state.publisher, state.type, state.live]);
    if (sig !== state.resultSig) {
      state.resultSig = sig;
      fitToResults(out);
    }
  }

  function scoreRec(r, q, tokens) {
    var name = fold(r.n), city = fold(r.l), pub = fold(r.p || '');
    var s = 0;
    if (name === q) s += 200;
    if (name.indexOf(q) === 0) s += 90;
    else if (name.indexOf(q) !== -1) s += 45;
    if (city === q) s += 80; else if (city.indexOf(q) === 0) s += 40; else if (city.indexOf(q) !== -1) s += 18;
    if (pub === q) s += 35; else if (pub.indexOf(q) !== -1) s += 12;
    if (r.c === 'traffic' || r.c === 'city' || r.c === 'beach' || r.c === 'scenic') s += 2;
    return s;
  }

  function fitToResults(list) {
    if (!list.length) return;
    if (list.length === 1) {
      map.setView([list[0].a, list[0].o], 12, { animate: true });
      return;
    }
    var bounds = L.latLngBounds();
    var cap = Math.min(list.length, 1500);
    for (var i = 0; i < cap; i++) bounds.extend([list[i].a, list[i].o]);
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 11, animate: true });
  }

  function renderResultsList(list) {
    var ul = $('results');
    ul.textContent = '';
    if (!list.length) {
      showEmptyHint(false);
      var d = el('li', 'empty-hint');
      d.appendChild(el('p', null, state.favsOnly && favCount() === 0
        ? 'No favorites yet. Tap the star on a camera to save it here.'
        : 'No cameras match those filters.'));
      var p = el('p');
      var b = el('button', 'link-btn', state.favsOnly ? 'Show all cameras' : 'Clear filters');
      b.type = 'button'; b.addEventListener('click', clearAll);
      p.appendChild(b);
      d.appendChild(p);
      ul.appendChild(d);
      return;
    }
    showEmptyHint(false);
    var frag = document.createDocumentFragment();
    var max = Math.min(list.length, 90);
    for (var i = 0; i < max; i++) {
      frag.appendChild(resultRow(list[i]));
    }
    ul.appendChild(frag);
  }

  function resultRow(rec) {
    var li = document.createElement('li');
    var fav = isFav(rec.i);
    if (fav) li.className = 'fav';
    var b = el('button', 'cam-row');
    b.type = 'button';
    b.appendChild(el('i', 'dot ' + rec.t));
    var mid = el('span');
    mid.appendChild(el('span', 'name', rec.n || 'Public camera'));
    var sub = [];
    if (rec.l) sub.push(rec.l);
    if (rec.k) sub.push(countryName[rec.k] || rec.k);
    if (rec.p) sub.push(rec.p);
    mid.appendChild(el('span', 'sub', sub.join(' · ')));
    b.appendChild(mid);
    b.appendChild(el('span', 'tag', TYPE_LABEL[rec.t] || rec.t));
    b.addEventListener('click', function () {
      closeMobilePanel();
      map.setView([rec.a, rec.o], Math.max(map.getZoom(), 11), { animate: true });
      openPlayer(rec, null);
    });
    li.appendChild(b);
    var star = el('button', 'star-btn' + (fav ? ' on' : ''), fav ? '★' : '☆');
    star.type = 'button';
    star.dataset.favId = rec.i;
    star.setAttribute('aria-pressed', fav ? 'true' : 'false');
    star.setAttribute('aria-label', (fav ? 'Remove from favorites: ' : 'Add to favorites: ') + (rec.n || 'camera'));
    star.title = fav ? 'Remove from favorites' : 'Add to favorites';
    star.addEventListener('click', function (e) {
      e.stopPropagation();
      var on = toggleFav(rec.i);
      toast(on ? 'Saved to favorites.' : 'Removed from favorites.');
    });
    li.appendChild(star);
    return li;
  }

  function renderResultMarkers(refit) {
    if (state.mode !== 'results' || !state.results) return;
    var list = state.results;
    var wanted;
    if (list.length <= 2500) {
      wanted = list;
    } else {
      var b = map.getBounds().pad(0.25);
      wanted = list.filter(function (r) { return b.contains([r.a, r.o]); });
    }
    var wantedIds = new Set();
    wanted.forEach(function (r) { wantedIds.add(r.i); });
    resultMarkers.forEach(function (m, id) {
      if (!wantedIds.has(id)) { cluster.removeLayer(m); resultMarkers.delete(id); }
    });
    var toAdd = [];
    wanted.forEach(function (r) {
      if (resultMarkers.has(r.i)) return;
      var m = makeMarker(r);
      resultMarkers.set(r.i, m);
      toAdd.push(m);
    });
    if (toAdd.length) cluster.addLayers(toAdd);
  }

  function clearResultMarkers() {
    resultMarkers.forEach(function (m) { cluster.removeLayer(m); });
    resultMarkers.clear();
    state.results = null;
    state.resultSig = '';
  }

  function showEmptyHint(on) {
    $('emptyHint').hidden = !on;
    if (on) $('loadingHint').hidden = true;
  }

  function updateResultBar() {
    var rc = $('resultCount');
    var clear = $('clearBtn');
    if (state.mode === 'results') {
      if (!allIndex && hasFilter()) { rc.textContent = 'Loading camera index…'; clear.hidden = false; return; }
      var n = state.results ? state.results.length : 0;
      rc.innerHTML = '';
      rc.appendChild(el('b', null, fmt(n)));
      rc.appendChild(document.createTextNode(' camera' + (n === 1 ? '' : 's') + (state.favsOnly ? ' in your favorites' : ' found')));
      clear.hidden = !hasFilter() && !state.live;
    } else if (meta) {
      rc.innerHTML = '';
      rc.appendChild(el('b', null, fmt(state.live ? meta.live : meta.total)));
      rc.appendChild(document.createTextNode(state.live ? ' live cameras verified now' : ' live-stream cameras'));
      clear.hidden = !hasFilter() && !state.live;
      $('footStats').textContent = fmt(meta.total) + ' live-stream cameras · ' + meta.countries.length + ' countries · ' + meta.publishers.length + ' publishers. Data refreshed ' + (meta.generated || '').slice(0, 10) + '.';
    } else {
      rc.textContent = 'Loading cameras…';
    }
  }

  function updateFilterUI() {
    var badge = $('filtersBadge');
    var n = 0;
    if (state.country) n++; if (state.category) n++; if (state.view) n++; if (state.publisher) n++; if (state.type) n++; if (state.q) n++; if (!state.live) n++; if (state.favsOnly) n++;
    badge.hidden = !n; badge.textContent = n;
    var fb = $('favBtn');
    if (fb) { fb.classList.toggle('on', state.favsOnly); fb.setAttribute('aria-pressed', state.favsOnly ? 'true' : 'false'); }
    var fc = $('favCount');
    if (fc) fc.textContent = favCount();
    $('liveNote').textContent = meta ? '(' + fmt(meta.live) + ' verified)' : '';
    document.querySelectorAll('#typeChips .chip').forEach(function (c) {
      c.classList.toggle('on', c.dataset.type === state.type);
      c.setAttribute('aria-pressed', c.dataset.type === state.type ? 'true' : 'false');
    });
    $('qClear').hidden = !state.q;
  }

  function clearAll() {
    state.q = ''; state.country = ''; state.category = ''; state.view = ''; state.publisher = ''; state.type = '';
    state.live = false; state.favsOnly = false;
    $('q').value = '';
    $('fCountry').value = ''; $('fCategory').value = ''; $('fView').value = ''; $('fPublisher').value = '';
    $('fLive').checked = false;
    applyState();
  }

  // ---------- UI wiring --------------------------------------------------
  var qTimer = null;
  function bindUI() {
    $('q').addEventListener('input', function (e) {
      clearTimeout(qTimer);
      var v = e.target.value;
      qTimer = setTimeout(function () { state.q = v; applyState(); }, 150);
    });
    $('searchForm').addEventListener('submit', function (e) {
      e.preventDefault();
      state.q = $('q').value;
      applyState();
      var openFirst = function () {
        if (state.mode === 'results' && state.results && state.results.length) {
          var rec = state.results[0];
          closeMobilePanel();
          setTimeout(function () { openPlayer(rec, null); }, 30);
        }
      };
      if (!allIndex) loadIndex().then(function () { runResults(); openFirst(); }).catch(function () {});
      else setTimeout(openFirst, 0);
    });
    $('qClear').addEventListener('click', function () {
      $('q').value = ''; state.q = ''; applyState(); $('q').focus();
    });
    $('fCountry').addEventListener('change', function (e) { state.country = e.target.value; applyState(); });
    $('fCategory').addEventListener('change', function (e) { state.category = e.target.value; applyState(); });
    $('fView').addEventListener('change', function (e) { state.view = e.target.value; applyState(); });
    $('fPublisher').addEventListener('change', function (e) { state.publisher = e.target.value; applyState(); });
    $('fLive').addEventListener('change', function (e) {
      state.live = e.target.checked;
      updateFilterUI();
      if (state.mode === 'results') { runResults(); }
      else { clearTileMode(); loadTilesForView(true); updateResultBar(); }
    });

    $('clearBtn').addEventListener('click', clearAll);

    $('favBtn').addEventListener('click', function () {
      state.favsOnly = !state.favsOnly;
      if (state.favsOnly && window.innerWidth <= 820) openMobilePanel();
      applyState();
    });

    $('filtersBtn').addEventListener('click', function () { openMobilePanel(); });
    $('panelBackdrop').addEventListener('click', closeMobilePanel);

    $('nearBtn').addEventListener('click', function () {
      if (!navigator.geolocation) { toast('This browser does not share your location.'); return; }
      toast('Finding your place…');
      navigator.geolocation.getCurrentPosition(function (pos) {
        state.q = ''; state.country = ''; state.category = ''; state.view = ''; state.publisher = ''; state.type = '';
        $('q').value = ''; $('fCountry').value = ''; $('fCategory').value = ''; $('fView').value = ''; $('fPublisher').value = '';
        applyState();
        map.setView([pos.coords.latitude, pos.coords.longitude], 11, { animate: true });
        toast('Showing your area. Select a dot to watch.');
      }, function () { toast('Location was not available. You can still search a place.'); }, { timeout: 8000 });
    });

    // Player
    $('pClose').addEventListener('click', closePlayer);
    $('pFav').addEventListener('click', function () {
      if (!currentRec) return;
      var on = toggleFav(currentRec.i);
      toast(on ? 'Saved to favorites.' : 'Removed from favorites.');
    });
    $('player').addEventListener('click', function (e) { if (e.target.dataset.close) closePlayer(); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { if (!$('player').hidden) closePlayer(); else closeMobilePanel(); }
      if (e.key === '/' && document.activeElement !== $('q')) { e.preventDefault(); $('q').focus(); }
    });
    $('pOpen').addEventListener('click', function () { /* plain link */ });
    $('pShare').addEventListener('click', copyShareLink);
    $('pRetry').addEventListener('click', function () { if (currentRec) mountPlayer(currentRec); });

    // Type chips
    var chips = $('typeChips');
    ['hls', 'mjpeg', 'embed'].forEach(function (t) {
      var c = el('button', 'chip');
      c.type = 'button'; c.dataset.type = t;
      c.appendChild(el('i', 'dot ' + t));
      c.appendChild(document.createTextNode(TYPE_LABEL[t]));
      c.addEventListener('click', function () {
        state.type = (state.type === t) ? '' : t;
        applyState();
      });
      chips.appendChild(c);
    });
  }

  function openMobilePanel() {
    $('panel').classList.add('open');
    $('panelBackdrop').hidden = false;
    $('filtersBtn').setAttribute('aria-expanded', 'true');
  }
  function closeMobilePanel() {
    $('panel').classList.remove('open');
    $('panelBackdrop').hidden = true;
    $('filtersBtn').setAttribute('aria-expanded', 'false');
  }

  function buildFilterOptions() {
    meta.countries.forEach(function (c) { countryName[c.code] = c.name; });
    meta.categories.forEach(function (c) { categoryName[c.id] = c.name; });
    meta.sources.forEach(function (s) { sourceName[s.id] = s.name; });
    (meta.views || []).forEach(function (v) { viewName[v.id] = v.name; });
    var cf = $('fCountry');
    meta.countries.forEach(function (c) {
      var o = el('option', null, c.name + ' (' + fmt(c.count) + ')');
      o.value = c.code; cf.appendChild(o);
    });
    var kf = $('fCategory');
    meta.categories.forEach(function (c) {
      var o = el('option', null, c.name + ' (' + fmt(c.count) + ')');
      o.value = c.id; kf.appendChild(o);
    });
    var vf = $('fView');
    (meta.views || []).forEach(function (v) {
      var o = el('option', null, v.name + ' (' + fmt(v.count) + ')');
      o.value = v.id; vf.appendChild(o);
    });
    var pf = $('fPublisher');
    meta.publishers.forEach(function (p) {
      var o = el('option', null, p.name + ' (' + fmt(p.count) + ')');
      o.value = p.name; pf.appendChild(o);
    });
    updateFilterUI();
  }

  function showMapNote(text) {
    var n = $('mapNote');
    n.textContent = text; n.hidden = false;
    setTimeout(function () { n.hidden = true; }, 4200);
  }

  function toast(text) {
    var t = $('toast');
    t.textContent = text; t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, 2600);
  }

  // ---------- Player -----------------------------------------------------
  function placeText(rec) {
    var parts = [];
    if (rec.l) parts.push(rec.l);
    if (rec.r && rec.r !== rec.l) parts.push(rec.r);
    if (rec.k) parts.push(countryName[rec.k] || rec.k);
    return parts.join(', ');
  }

  function openPlayer(rec, marker) {
    currentRec = rec;
    if (currentMarker && currentMarker.getElement && currentMarker.getElement()) {
      var e = currentMarker.getElement(); if (e) e.classList.remove('cam-pin-active');
    }
    currentMarker = marker;
    if (marker && marker.getElement && marker.getElement()) marker.getElement().classList.add('cam-pin-active');

    var player = $('player');
    player.hidden = false;
    document.body.style.overflow = 'hidden';
    $('pClose').focus({ preventScroll: true });

    $('pTitle').textContent = rec.n || 'Public camera';
    $('pPlace').textContent = placeText(rec) || 'Location not given';
    $('pCredit').textContent = '';
    $('pCredit').appendChild(document.createTextNode('Publisher credit: '));
    var strong = el('strong', null, rec.p || 'Public publisher');
    $('pCredit').appendChild(strong);
    $('pCredit').appendChild(document.createTextNode(' · via ' + (sourceName[rec.s] || rec.s || 'public source')));

    var metaRow = $('pMeta');
    metaRow.textContent = '';
    function chip(label, val) {
      var s = el('span'); s.appendChild(el('b', null, label + ': ')); s.appendChild(document.createTextNode(val)); metaRow.appendChild(s);
    }
    chip('Category', categoryName[rec.c] || rec.c);
    chip('Stream', TYPE_LABEL[rec.t] || rec.t);
    chip('Type', rec.t === 'hls' ? 'HLS live video' : rec.t === 'mjpeg' ? 'MJPEG live image stream' : 'Publisher player embed');
    chip('Position', rec.a.toFixed(3) + ', ' + rec.o.toFixed(3));

    $('pType').textContent = TYPE_LABEL[rec.t] || rec.t;
    $('pOpen').href = rec.g || rec.u;
    $('pNote').textContent = 'The video loads straight from the publisher. WorldCams does not host or re-stream any camera.';

    try {
      var url = new URL(location.href);
      url.searchParams.set('cam', rec.i);
      history.replaceState(null, '', url.pathname + url.search + url.hash);
    } catch (e) { /* ignore */ }

    mountPlayer(rec);
    updatePlayerFav();
    if (window.innerWidth <= 820) openMobilePanelClosed();
  }

  function openMobilePanelClosed() {
    // keep the map visible behind the player sheet; just close any open filter sheet
    closeMobilePanel();
  }

  function closePlayer() {
    playerToken++;
    destroyMedia();
    $('player').hidden = true;
    $('liveBadge').classList.remove('show');
    currentRec = null;
    if (currentMarker && currentMarker.getElement && currentMarker.getElement()) {
      var e = currentMarker.getElement(); if (e) e.classList.remove('cam-pin-active');
    }
    currentMarker = null;
    try {
      var url = new URL(location.href);
      url.searchParams.delete('cam');
      history.replaceState(null, '', url.pathname + url.search + url.hash);
    } catch (e) { /* ignore */ }
  }

  function addTimer(fn, ms) {
    var t = setTimeout(fn, ms);
    playerTimers.push(t);
    return t;
  }
  function clearTimers() {
    playerTimers.forEach(function (t) { clearTimeout(t); });
    playerTimers = [];
  }

  function destroyMedia() {
    clearTimers();
    if (hlsInstance) { try { hlsInstance.destroy(); } catch (e) {} hlsInstance = null; }
    var media = $('stageMedia');
    var v = media.querySelector('video');
    if (v) { try { v.pause(); v.removeAttribute('src'); v.load(); } catch (e) {} }
    var img = media.querySelector('img');
    if (img) { img.onload = null; img.onerror = null; img.src = ''; }
    media.textContent = '';
  }

  function setStatus(html, isDown) {
    var s = $('stageStatus');
    s.textContent = '';
    s.hidden = false;
    s.className = 'stage-status' + (isDown ? ' down' : '');
    if (typeof html === 'string') { s.textContent = html; return; }
    s.appendChild(html);
  }

  function statusLoading(text) {
    var wrap = document.createElement('div');
    wrap.style.display = 'flex'; wrap.style.flexDirection = 'column'; wrap.style.alignItems = 'center'; wrap.style.gap = '12px';
    var sp = el('span', 'spinner'); wrap.appendChild(sp);
    wrap.appendChild(el('span', null, text || 'Connecting to the live stream…'));
    setStatus(wrap, false);
  }

  function statusDown(title, sub) {
    var wrap = document.createElement('div');
    wrap.style.display = 'flex'; wrap.style.flexDirection = 'column'; wrap.style.alignItems = 'center'; wrap.style.gap = '8px';
    wrap.appendChild(el('div', 'msg-title', title));
    wrap.appendChild(el('div', 'msg-sub', sub || 'The publisher is not answering right now. Try again in a moment, or open the publisher page.'));
    setStatus(wrap, true);
  }

  function markPlaying() {
    clearTimers();
    $('stageStatus').hidden = true;
    $('liveBadge').classList.add('show');
    $('pRetry').hidden = true;
  }

  // ---------- Future: recording ------------------------------------------
  // Recording is not built yet. currentRec holds the open camera (i, u, t, n).
  // A recorder can hook into mountPlayer / closePlayer and use rec.u and rec.t.
  function mountPlayer(rec) {
    var token = ++playerToken;
    destroyMedia();
    $('liveBadge').classList.remove('show');
    $('pRetry').hidden = true;
    statusLoading('Connecting to the live stream…');

    var url = rec.u;
    if (rec.t === 'hls') mountHls(rec, url, token);
    else if (rec.t === 'mjpeg') mountMjpeg(rec, url, token);
    else mountEmbed(rec, url, token);
  }

  function failPlayer(token, title, sub) {
    if (token !== playerToken) return;
    destroyMedia();
    statusDown(title, sub);
    $('liveBadge').classList.remove('show');
    $('pRetry').hidden = false;
  }

  function mountHls(rec, url, token) {
    var media = $('stageMedia');
    var video = document.createElement('video');
    video.setAttribute('playsinline', ''); video.setAttribute('webkit-playsinline', '');
    video.setAttribute('muted', ''); video.muted = true;
    video.autoplay = true; video.controls = true; video.preload = 'auto';
    video.setAttribute('aria-label', rec.n + ' live video');
    media.appendChild(video);

    video.addEventListener('playing', function () { if (token === playerToken) markPlaying(); });
    video.addEventListener('loadeddata', function () { if (token === playerToken && video.readyState >= 2) markPlaying(); });

    var settled = false;
    addTimer(function () {
      if (token !== playerToken || settled) return;
      failPlayer(token, 'This stream is not answering right now.', 'It may be offline, or the publisher may limit playback to their own site. Try again, or open the publisher page.');
    }, 16000);

    if (window.Hls && Hls.isSupported()) {
      var hls = new Hls({
        enableWorker: true, lowLatencyMode: false, backBufferLength: 30, maxBufferLength: 20,
        manifestLoadingTimeOut: 10000, levelLoadingTimeOut: 10000, fragLoadingTimeOut: 15000,
        manifestLoadingMaxRetry: 1, levelLoadingMaxRetry: 1, fragLoadingMaxRetry: 1
      });
      hlsInstance = hls;
      hls.on(Hls.Events.MANIFEST_PARSED, function () {
        if (token !== playerToken) return;
        var p = video.play();
        if (p && p.catch) p.catch(function () {});
      });
      var recovered = false;
      hls.on(Hls.Events.ERROR, function (ev, data) {
        if (token !== playerToken || !data || !data.fatal) return;
        if (data.type === Hls.ErrorTypes.MEDIA_ERROR && !recovered) {
          recovered = true; try { hls.recoverMediaError(); } catch (e) {}
          return;
        }
        settled = true;
        failPlayer(token, 'This live stream is not playing.', 'The publisher’s stream did not start. It may be offline or restricted. You can try again or open the publisher page.');
      });
      hls.loadSource(url);
      hls.attachMedia(video);
    } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
      // Safari / iOS native HLS
      video.src = url;
      video.addEventListener('error', function () {
        settled = true;
        failPlayer(token, 'This live stream is not playing.', 'The publisher’s stream did not start. It may be offline or restricted. Try again or open the publisher page.');
      });
      var p = video.play(); if (p && p.catch) p.catch(function () {});
    } else {
      settled = true;
      failPlayer(token, 'HLS video is not supported in this browser.', 'Open the publisher page to watch this camera.');
    }
  }

  function mountMjpeg(rec, url, token) {
    var media = $('stageMedia');
    var img = document.createElement('img');
    img.alt = rec.n + ' live camera stream';
    img.decoding = 'async';
    var loaded = false;
    img.addEventListener('load', function () {
      if (token !== playerToken) return;
      loaded = true;
      markPlaying();
    });
    img.addEventListener('error', function () {
      if (token !== playerToken) return;
      failPlayer(token, 'This stream is not answering right now.', 'The camera’s image stream did not load. It may be offline, or the publisher may allow only their own site to show it. Try again or open the publisher page.');
    });
    media.appendChild(img);
    img.src = url;
    addTimer(function () {
      if (token !== playerToken || loaded) return;
      failPlayer(token, 'This stream is taking too long to answer.', 'The camera’s image stream did not send a picture. It may be offline or busy. Try again, or open the publisher page.');
    }, 15000);
  }

  function embedUrl(url) {
    var low = url.toLowerCase();
    if (low.indexOf('youtube.com/embed') !== -1 || low.indexOf('youtube-nocookie.com/embed') !== -1) {
      var sep = url.indexOf('?') === -1 ? '?' : '&';
      var extra = 'autoplay=1&mute=1&playsinline=1&rel=0';
      return url + sep + extra;
    }
    return url;
  }

  function mountEmbed(rec, url, token) {
    var media = $('stageMedia');
    var frame = document.createElement('iframe');
    frame.src = embedUrl(url);
    frame.title = rec.n + ' live player';
    frame.setAttribute('allow', 'autoplay; fullscreen; encrypted-media; picture-in-picture; clipboard-write');
    frame.setAttribute('allowfullscreen', '');
    frame.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
    var loaded = false;
    frame.addEventListener('load', function () {
      if (token !== playerToken) return;
      loaded = true;
      markPlaying();
      $('pNote').textContent = 'This camera plays in the publisher’s own player. If the picture is blank, the publisher may block embedding or the stream may be offline. Use “Open publisher page” to watch there.';
    });
    media.appendChild(frame);
    addTimer(function () {
      if (token !== playerToken || loaded) return;
      failPlayer(token, 'The publisher’s player did not load here.', 'The publisher may block showing this player on other sites. Open the publisher page to watch this camera.');
    }, 14000);
  }

  function copyShareLink() {
    var text = location.href;
    function done() { toast('Link copied. Share this camera.'); }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { window.prompt('Copy this link:', text); });
    } else {
      window.prompt('Copy this link:', text);
    }
  }

  // ---------- Deep link --------------------------------------------------
  function handleDeepLink() {
    var id = null;
    try { id = new URL(location.href).searchParams.get('cam'); } catch (e) {}
    if (!id) return;
    loadIndex().then(function () {
      var rec = camById.get(id);
      if (!rec) {
        // Search all records by id in case the compact map was not filled.
        rec = allIndex.filter(function (r) { return r.i === id; })[0];
      }
      if (!rec) { toast('Camera not found. It may have gone offline.'); return; }
      state.mode = 'tiles';
      map.setView([rec.a, rec.o], 11, { animate: false });
      openPlayer(rec, null);
    }).catch(function () {});
  }

  // ---------- Service worker --------------------------------------------
  function registerServiceWorker() {
    if (!('serviceWorker' in navigator)) return;
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/sw.js').catch(function () {});
    });
  }

  // Small public hook: lets other pages on the site open a camera by record.
  window.WorldCams = { openPlayer: openPlayer, closePlayer: closePlayer };

  document.addEventListener('DOMContentLoaded', boot);
})();
