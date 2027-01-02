"""Build the static catalogue and copy the site into dist/.

Reads data/unprobed.json + pipeline/cache/probe.json and writes:
  dist/data/cams-meta.json     counts, filter lists, tile manifest
  dist/data/index.json         compact records for search and filters
  dist/data/tiles/c_x_y.json   coarse 30 degree tiles (zoom < 6)
  dist/data/tiles/f_x_y.json   fine 5 degree tiles (zoom >= 6)
"""
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (CACHE, DATA, DIST, SITE, CATEGORY_LABELS, load_json, save_json,
                    publisher_name, norm_url)

COARSE = 30.0
FINE = 5.0
COARSE_MAX_ZOOM = 5  # use coarse tiles for zoom <= 5, fine tiles for zoom >= 6

TYPE_LABELS = {"hls": "HLS live video", "mjpeg": "MJPEG live image stream", "embed": "Publisher player embed"}

# View types are built from the tags each camera carries: its category, source group
# and the place words already in its name (for example Bird Feeder, Brewery, Beach,
# Street, Airport). A camera can have more than one view type.
VIEW_ORDER = [
    ("animal", "Animal"),
    ("wildlife", "Wildlife"),
    ("beach", "Beach"),
    ("bar", "Bar"),
    ("nightlife", "Nightlife"),
    ("street", "Street"),
    ("traffic", "Traffic"),
    ("city", "City"),
    ("nature", "Nature"),
    ("mountain", "Mountain"),
    ("harbour", "Harbour"),
    ("house", "House"),
    ("ski", "Ski"),
    ("river", "River & water"),
    ("weather", "Weather"),
    ("airport", "Airport"),
]
VIEW_RE = {
    "animal": re.compile(r"\b(zoo|aquarium|panda|penguin|elephant|giraffe|lion|tiger|monkey|puppy|puppies|kitten|dog|dogs|cat cam|cat feeder|cat room|pet|pets|animal|animals|goat|goats|alpaca|sheep|horse|horses|farm|bear|bears|koala|meerkat|otter|reptile|aviary|flamingo|parrot|bison|buffalo)\b", re.I),
    "wildlife": re.compile(r"\b(wildlife|bird|birds|feeder|nest|osprey|eagle|falcon|stork|heron|owl|hawk|hummingbird|squirrel|deer|elk|fox|raccoon|kookaburra|safari|seal|seals|whale|dolphin|butterfly|nature reserve)\b", re.I),
    "beach": re.compile(r"\b(beach|surf|coast|coastal|shore|shoreline|boardwalk|seaside)\b", re.I),
    "bar": re.compile(r"\b(pub|brewery|breweries|brewing|taproom|tap room|saloon|tavern|cocktail|honky[ -]?tonk|night ?club|beer garden|cantina|winery|distillery|lounge|irish bar|sports bar|beach bar|wine bar|music bar|bar & grill|bar and grill|bar cam|bar live|oyster bar|tiki bar|rooftop bar|pool bar)\b", re.I),
    "nightlife": re.compile(r"\b(nightlife|night life|party|honky|broadway|bourbon street|duval street|soi buakhao|walking street|nightclub|night club|strip club|music venue|live music|entertainment district|red light)\b", re.I),
    "street": re.compile(r"\b(street|avenue|boulevard|broadway|strip|square|plaza|promenade|pedestrian|market|soi|downtown|crossing|intersection|las olas|duval|main st|high st|market st)\b", re.I),
    "city": re.compile(r"\b(skyline|city|cityscape|downtown|panorama|city view)\b", re.I),
    "nature": re.compile(r"\b(nature|forest|woodland|garden|park|waterfall|lake|glacier|valley|wetland|marsh|island|rainforest)\b", re.I),
    "mountain": re.compile(r"\b(mountain|mount|mt\.?|alps|alpine|peak|summit|ridge|volcano|everest|kilimanjaro|rocky|sierra|cascade|dolomites|pyrenees|himalaya)\b", re.I),
    "harbour": re.compile(r"\b(harbour|harbor|marina|pier|dock|quay|wharf|jetty|anchorage|boatyard|shipyard|port)\b", re.I),
    "ski": re.compile(r"\b(ski|slope|piste|gondola|chairlift|snow)\b", re.I),
    "river": re.compile(r"\b(river|waterfall|creek|stream|lake|canal|dam|rapids|weir|fjord|reservoir)\b", re.I),
    "weather": re.compile(r"\b(weather|sky ?cam|forecast|meteo|temperature|storm)\b", re.I),
    "airport": re.compile(r"\b(airport|runway|airfield|airstrip|aviation|plane spot|aircraft)\b", re.I),
}

def view_tags(c):
    """Derive view-type tags from fields the camera already has: category, source, name."""
    cat = c.get("category") or ""
    src = c.get("source") or ""
    name = c.get("name") or ""
    tags = set()
    if cat == "traffic":
        tags.add("traffic")
    if cat == "city":
        tags.add("city")
    if cat == "beach":
        tags.add("beach")
    if cat == "river":
        tags.add("river")
    if cat == "port":
        tags.add("harbour")
    if cat == "airport":
        tags.add("airport")
    if cat == "ski":
        tags.add("ski")
        tags.add("mountain")
    if cat == "weather":
        tags.add("weather")
    if cat == "scenic":
        tags.add("nature")
    if cat == "house" or src == "house":
        tags.add("house")
    if cat == "bar":
        tags.add("bar")
        tags.add("nightlife")
    for key, rx in VIEW_RE.items():
        if key in ("animal", "wildlife") and cat == "bar":
            continue  # bar names (for example a bird-named pub) are not animal views
        if key == "street" and cat == "traffic":
            continue  # highway cameras belong to Traffic, not Street
        if rx.search(name):
            tags.add(key)
    if "bar" in tags:
        tags.add("nightlife")
    return [k for k, _ in VIEW_ORDER if k in tags]


def tile_key(lat, lon, size):
    x = int((lon + 180.0) // size)
    y = int((lat + 90.0) // size)
    xmax = int(360 // size) - 1
    ymax = int(180 // size) - 1
    return max(0, min(xmax, x)), max(0, min(ymax, y))


def compact(c):
    rec = {
        "i": c["id"], "n": c["name"], "a": c["lat"], "o": c["lon"],
        "c": c["category"], "t": c["type"], "k": c["country"],
        "l": c["city"], "r": c["region"], "p": c["publisher_name"],
        "s": c["source"], "u": c["url"], "g": c["page"], "v": 1 if c["live"] else 0,
        "z": c.get("tags", []),
    }
    # Added fields only (desktop app stays compatible): stream height for Quality and
    # Mobile filters, and au=1 when the stream states an audio track (With Sound).
    if c.get("height"):
        rec["h"] = int(c["height"])
    if c.get("audio"):
        rec["au"] = 1
    return rec


# Third-party browser libraries, vendored into site/vendor/ so the site never calls a CDN.
# The repo keeps them out of git; build.py downloads any that are missing and checks the hash.
VENDOR = {
    "hls.min.js": ("https://cdn.jsdelivr.net/npm/hls.js@1.5.20/dist/hls.min.js", "d016c1230496ee59f3f5b01c16cce4cc01b5a1d3d357adec200c908b131ebe49"),
    "leaflet.css": ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css", "a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6"),
    "leaflet.js": ("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js", "db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a"),
    "markercluster.css": ("https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.css", "614dea0a98ff3f4ead74f04918f6b1d1b9ba435c25b5fc23b21a394d1e3e4d87"),
    "markercluster.default.css": ("https://unpkg.com/leaflet.markercluster@1.5.3/dist/MarkerCluster.Default.css", "61258232d98d64dc2a7b1e02130d67421bc5b9bda5994eef70228ff97570c170"),
    "markercluster.js": ("https://unpkg.com/leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js", "1e4e1d22972a3926f48598e0caf14e3fe7049835d428a344fed4f9e3665b3508"),
}


def ensure_vendor():
    import hashlib
    import urllib.request
    vdir = os.path.join(SITE, "vendor")
    os.makedirs(vdir, exist_ok=True)
    for name, (url, sha) in VENDOR.items():
        p = os.path.join(vdir, name)
        if os.path.exists(p) and hashlib.sha256(open(p, "rb").read()).hexdigest() == sha:
            continue
        print(f"  vendor: downloading {name}", flush=True)
        req = urllib.request.Request(url, headers={"User-Agent": "worldcams-build"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        got = hashlib.sha256(data).hexdigest()
        if got != sha:
            raise SystemExit(f"vendor hash mismatch for {name}: {got} != {sha}")
        with open(p, "wb") as f:
            f.write(data)


ICONS = ("icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png", "favicon-32.png", "favicon.svg")


def ensure_icons():
    """Regenerate the PWA icons when the repo has no PNG icons checked in."""
    idir = os.path.join(SITE, "icons")
    if all(os.path.exists(os.path.join(idir, n)) for n in ICONS):
        return
    import subprocess
    print("  icons: regenerating with make_icons.py", flush=True)
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_icons.py")], check=True)


def main():
    countries = load_json(os.path.join(os.path.dirname(os.path.abspath(__file__)), "countries.json"), {})
    unprobed = load_json(os.path.join(DATA, "unprobed.json"), [])
    cache = load_json(os.path.join(CACHE, "probe.json"), {})
    if not unprobed:
        print("No unprobed candidates. Run pipeline/fetch.py first.", file=sys.stderr)
        return 1

    kept = []
    dropped = Counter()
    seen_urls = set()
    seen_ids = set()
    for c in unprobed:
        key = norm_url(c["url"])
        if key in seen_urls:
            dropped["duplicate url"] += 1
            continue
        if c["id"] in seen_ids:
            dropped["duplicate id"] += 1
            continue
        ent = cache.get(c["url"])
        if not ent:
            dropped["not probed"] += 1
            continue
        st = ent.get("status")
        if st == "dead":
            dropped["dead: " + (ent.get("detail") or "unknown")] += 1
            continue
        c = dict(c)
        c["live"] = (st == "ok")
        c["probe"] = ent.get("detail") or st
        c["checked_at"] = datetime.fromtimestamp(ent.get("ts", 0), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        # Stream facts from the probe playlist or the source dataset.
        height = c.get("height") or ent.get("h")
        width = c.get("width") or ent.get("w")
        if height:
            c["height"] = int(height)
            if width:
                c["width"] = int(width)
        else:
            c.pop("height", None)
            c.pop("width", None)
        if ent.get("audio") is True or c.get("audio") is True:
            c["audio"] = True
        else:
            c.pop("audio", None)
        seen_urls.add(key)
        seen_ids.add(c["id"])
        kept.append(c)

    kept.sort(key=lambda c: (c["country"], c["region"], c["name"].lower()))
    print(f"Kept {len(kept)} cameras (live now: {sum(1 for c in kept if c['live'])}); dropped {sum(dropped.values())}")

    # ---- dist/data -------------------------------------------------------
    data_out = os.path.join(DIST, "data")
    if os.path.isdir(data_out):
        shutil.rmtree(data_out)
    os.makedirs(os.path.join(data_out, "tiles"), exist_ok=True)

    tiles = {"c": defaultdict(list), "f": defaultdict(list)}
    index = []
    view_counts = Counter()
    for c in kept:
        c["tags"] = view_tags(c)
        view_counts.update(c["tags"])
        rec = compact(c)
        index.append(rec)
        x, y = tile_key(c["lat"], c["lon"], COARSE)
        tiles["c"][f"c_{x}_{y}"].append(rec)
        x, y = tile_key(c["lat"], c["lon"], FINE)
        tiles["f"][f"f_{x}_{y}"].append(rec)

    manifest = {"coarseSize": COARSE, "fineSize": FINE, "coarseMaxZoom": COARSE_MAX_ZOOM, "tiles": {"c": [], "f": []}}
    for lvl in ("c", "f"):
        for key, recs in tiles[lvl].items():
            save_json(os.path.join(data_out, "tiles", key + ".json"), {"cams": recs})
            manifest["tiles"][lvl].append(key)
        manifest["tiles"][lvl].sort()
    save_json(os.path.join(data_out, "index.json"), {"cams": index})
    save_json(os.path.join(data_out, "manifest.json"), manifest)

    country_counts = Counter(c["country"] for c in kept)
    live_by_country = Counter(c["country"] for c in kept if c["live"])
    cat_counts = Counter(c["category"] for c in kept)
    type_counts = Counter(c["type"] for c in kept)
    src_counts = Counter(c["source"] for c in kept)
    pub_names = {}
    for c in kept:
        if c["publisher"]:
            pub_names.setdefault(c["publisher"], c["publisher_name"])
    # Group publishers by display name so the same operator from two sources
    # (for example VDOT via OpenCCTV and via Live Environment Streams) is one entry.
    pub_counts = Counter(
        c["publisher_name"] or pub_names.get(c["publisher"], publisher_name(c["publisher"]))
        for c in kept if c["publisher"]
    )

    meta = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total": len(kept),
        "live": sum(1 for c in kept if c["live"]),
        "unverified": sum(1 for c in kept if not c["live"]),
        "countries": [
            {"code": k, "name": countries.get(k, k or "Unknown"), "count": n, "live": live_by_country.get(k, 0)}
            for k, n in sorted(country_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "categories": [
            {"id": k, "name": CATEGORY_LABELS.get(k, k.title()), "count": n}
            for k, n in sorted(cat_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "sources": [
            {"id": k, "name": {"opencctv": "OpenCCTV public catalogue", "caltrans": "Caltrans CWWP2", "les": "Live Environment Streams (CC BY 4.0)", "house": "Public house cams (owner-published)", "bar": "Public bar & nightlife cams (owner-published)"}.get(k, k), "count": n}
            for k, n in sorted(src_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "views": [
            {"id": k, "name": name, "count": view_counts.get(k, 0)}
            for k, name in VIEW_ORDER if view_counts.get(k, 0) > 0
        ],
        "publishers": [
            {"id": k, "name": k, "count": n}
            for k, n in sorted(pub_counts.items(), key=lambda kv: (-kv[1], kv[0])) if k
        ],
        "types": [{"id": k, "name": TYPE_LABELS.get(k, k), "count": n} for k, n in type_counts.most_common()],
        "features": {
            "height": sum(1 for c in kept if c.get("height")),
            "audio": sum(1 for c in kept if c.get("audio")),
        },
        "dropped": dict(dropped.most_common()),
    }
    save_json(os.path.join(data_out, "cams-meta.json"), meta, indent=1)

    # Save the kept catalogue for reference / the daily re-check job.
    save_json(os.path.join(DATA, "cameras.json"), kept)

    # ---- copy the site shell into dist/ ---------------------------------
    ensure_vendor()
    ensure_icons()
    for name in os.listdir(SITE):
        s = os.path.join(SITE, name)
        d = os.path.join(DIST, name)
        if os.path.isdir(s):
            if os.path.isdir(d):
                shutil.rmtree(d)
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
    # Stamp the service worker cache version so browsers pick up new app files.
    sw_path = os.path.join(DIST, "sw.js")
    if os.path.exists(sw_path):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
        sw = open(sw_path, "r", encoding="utf-8").read()
        import re as _re
        sw = _re.sub(r"var VERSION = '[^']+';", f"var VERSION = 'worldcams-{stamp}';", sw, count=1)
        with open(sw_path, "w", encoding="utf-8") as f:
            f.write(sw)
    for extra in ("robots.txt", "sitemap.xml", "about.html", "_headers", ".htaccess"):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extra", extra)
        if os.path.exists(p):
            shutil.copy2(p, os.path.join(DIST, extra))
    print("Wrote dist/ (site + data).")
    print("By source:", dict(src_counts))
    print("By type:", dict(type_counts))
    print("View types:", {name: view_counts.get(k, 0) for k, name in VIEW_ORDER})
    print("Stream facts:", meta["features"])
    print("Top countries:", country_counts.most_common(10))
    return 0


if __name__ == "__main__":
    sys.exit(main())
