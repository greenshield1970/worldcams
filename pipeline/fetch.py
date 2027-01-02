"""Fetch public camera sources and write a normalised, un-probed catalogue.

Usage:
    python3 pipeline/fetch.py            # reuse cached raw downloads
    python3 pipeline/fetch.py --refresh  # download fresh copies from publishers
"""
import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
import urllib.request
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (RAW, DATA, UA, load_json, save_json, norm_url, norm_category,
                    publisher_name)

OPENCCTV_API = "https://opencctv.org/api/cameras/list"
CALTRANS_JSON = "https://cwwp2.dot.ca.gov/data/d{d}/cctv/cctvStatusD{d:02d}.json"

# Iframe URLs that are known to be refreshed still images or archive pages, not live video.
SNAPSHOT_PATTERNS = (
    "weathercams.faa.gov",
    "trafficcamarchive.com",
    "getcamerathumbnail",
    "/snapshot/",
    "www.yr.no/webcams",
    "cameraftpapi.drivehq.com",
)


def http_json(url, headers=None, timeout=40, tries=3):
    h = {"User-Agent": UA, "Accept": "application/json"}
    if headers:
        h.update(headers)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def fetch_opencctv(refresh=False):
    """Download every live-listed OpenCCTV camera (m3u8, mjpeg, iframe)."""
    out = os.path.join(RAW, "opencctv_live.jsonl")
    if os.path.exists(out) and not refresh:
        print(f"  opencctv: using cached {out} ({sum(1 for _ in open(out))} rows)")
        return out
    hdr = {"Referer": "https://opencctv.org/cameras"}
    totals = {}
    for ft in ("m3u8", "mjpeg", "iframe"):
        d = http_json(f"{OPENCCTV_API}?page=1&limit=100&feedType={ft}&sortBy=name&sortDir=asc&status=active", hdr)
        totals[ft] = d.get("total", 0)
    print("  opencctv live-listed totals:", totals, flush=True)
    jobs = [(ft, pg) for ft, n in totals.items() for pg in range(1, (n + 99) // 100 + 1)]

    def page(job):
        ft, pg = job
        try:
            d = http_json(f"{OPENCCTV_API}?page={pg}&limit=100&feedType={ft}&sortBy=name&sortDir=asc&status=active", hdr, tries=4)
            cams = d.get("cameras", [])
            for c in cams:
                c["_ft"] = ft
            return ft, pg, cams
        except Exception as e:  # noqa: BLE001
            print("  opencctv page failed", ft, pg, e, flush=True)
            return ft, pg, None

    os.makedirs(RAW, exist_ok=True)
    rows = 0
    missing = 0
    with open(out + ".tmp", "w", encoding="utf-8") as f, concurrent.futures.ThreadPoolExecutor(8) as ex:
        for ft, pg, cams in ex.map(page, jobs):
            if cams is None:
                missing += 1
                continue
            for c in cams:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
                rows += 1
    os.replace(out + ".tmp", out)
    print(f"  opencctv: wrote {rows} rows ({missing} pages failed)", flush=True)
    return out


def fetch_caltrans(refresh=False):
    """Download the Caltrans CWWP2 CCTV inventory for all 12 districts."""
    out = os.path.join(RAW, "caltrans.json")
    if os.path.exists(out) and not refresh:
        print(f"  caltrans: using cached {out} ({len(load_json(out, []))} rows)")
        return out

    def dist(d):
        try:
            j = http_json(CALTRANS_JSON.format(d=d), tries=3)
        except Exception as e:  # noqa: BLE001
            print("  caltrans district failed", d, e, flush=True)
            return []
        items = j.get("data", []) if isinstance(j, dict) else j
        rows = []
        for it in items:
            c = it.get("cctv", {})
            loc = c.get("location", {})
            img = c.get("imageData", {})
            url = (img.get("streamingVideoURL") or "").strip()
            if not url:
                continue
            rows.append({
                "district": d,
                "index": c.get("index"),
                "name": loc.get("locationName") or "",
                "place": loc.get("nearbyPlace") or "",
                "lat": loc.get("latitude"),
                "lon": loc.get("longitude"),
                "county": loc.get("county") or "",
                "route": loc.get("route") or "",
                "dir": loc.get("direction") or "",
                "url": url,
                "inService": c.get("inService"),
            })
        return rows

    allc = []
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        for rows in ex.map(dist, range(1, 13)):
            allc.extend(rows)
    save_json(out, allc)
    print(f"  caltrans: wrote {len(allc)} rows", flush=True)
    return out


LES_URL = "https://raw.githubusercontent.com/william-ricchiuti/Live-Environment-Streams/main/streams.geojson"

# Operator credit and publisher page for each source family in the
# Live Environment Streams dataset (CC BY 4.0, github.com/william-ricchiuti/Live-Environment-Streams).
LES_PUBLISHERS = {
    "caltrans": ("Caltrans", "https://cwwp2.dot.ca.gov/vm/streamlist.htm"),
    "vdot": ("Virginia 511 (VDOT)", "https://511virginia.org/"),
    "mndot": ("Minnesota DOT (MnDOT)", "https://511mn.org/"),
    "iowa_dot": ("Iowa DOT", "https://511ia.org/"),
    "mdsha": ("Maryland CHART (MDOT SHA)", "https://chart.maryland.gov/"),
    "seattle_sdot": ("Seattle DOT", "https://www.seattle.gov/transportation/"),
    "ladotd_511": ("LADOT (Los Angeles)", "https://ladot.lacity.org/"),
    "deldot": ("Delaware DOT", "https://www.deldot.gov/"),
    "trafficvision": ("TrafficVision", "https://www.trafficvision.com/"),
    "vegvesen_video": ("Statens vegvesen (Norway)", "https://www.vegvesen.no/trafikk/kamera/"),
    "tdx_city_cctv": ("Keelung City Government (TDX)", "https://tdx.transportdata.tw/"),
    "cctv-jogjakota": ("Jogjakarta CCTV", "https://cctv.jogjakota.go.id/"),
    "atcs-denpasar": ("Denpasar ATCS", "https://atcs.denpasarkota.go.id/"),
    "atcs-pekanbaru": ("Pekanbaru ATCS", "https://atcs.pekanbaru.go.id/"),
    "atcs-cianjur": ("Cianjur ATCS", "https://atcs.cianjurkab.go.id/"),
    "atcs-bandung": ("Bandung ATCS (Dishub)", "https://atcs-dishub.bandung.go.id/"),
    "atcs-palembang": ("Palembang ATCS", "https://atcs.palembang.go.id/"),
    "atcs-tasikmalaya": ("Tasikmalaya ATCS", "https://atcs.tasikmalaya.go.id/"),
    "cctv-magelang": ("Magelang CCTV", "https://cctv.magelangkota.go.id/"),
    "cctv-wonosobo": ("Wonosobo CCTV", "https://cctv.wonosobokab.go.id/"),
    "cctv-kebumen": ("Kebumen CCTV", "https://cctv.kebumenkab.go.id/"),
    "cctv-cirebon": ("Cirebon CCTV", "https://cctv.cirebonkota.go.id/"),
    "cctv-padang": ("Padang CCTV", "https://cctv.padang.go.id/"),
    "hessen_mobil": ("Hessen Mobil", "https://verkehrsservice.hessen.de/"),
}
LES_CREDIT = "Live Environment Streams (CC BY 4.0) v4.1.0"


def fetch_les(refresh=False):
    """Download the Live Environment Streams GeoJSON (CC BY 4.0 dataset)."""
    out = os.path.join(RAW, "les.geojson")
    if os.path.exists(out) and not refresh:
        print(f"  les: using cached {out}")
        return out
    os.makedirs(RAW, exist_ok=True)
    req = urllib.request.Request(LES_URL, headers={"User-Agent": UA, "Accept": "application/geo+json, application/json"})
    with urllib.request.urlopen(req, timeout=90) as r, open(out + ".tmp", "wb") as f:
        f.write(r.read())
    os.replace(out + ".tmp", out)
    print(f"  les: downloaded {os.path.getsize(out)} bytes", flush=True)
    return out


def normalize_les(path):
    """Keep only HLS and MJPEG streams from the Live Environment Streams dataset."""
    import hashlib
    d = load_json(path, {})
    out = []
    for feat in d.get("features", []):
        p = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates") or []
        if len(coords) < 2:
            continue
        url = (p.get("url") or "").strip()
        ut = (p.get("url_type") or "").lower()
        # Only real video streams: HLS and MJPEG. Progressive MP4 files are left out.
        if ut == "hls":
            typ = "hls"
        elif ut == "mjpeg":
            typ = "mjpeg"
        else:
            continue
        if not url.startswith(("http://", "https://")):
            continue
        if typ == "hls" and ".m3u8" not in url.lower():
            continue
        try:
            lon = float(coords[0])
            lat = float(coords[1])
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        fam = (p.get("source_family") or "les").strip()
        pub_name, pub_page = LES_PUBLISHERS.get(fam, (publisher_name(fam), "https://github.com/william-ricchiuti/Live-Environment-Streams"))
        attribution = (p.get("attribution") or pub_name).strip()
        country = (p.get("country_code") or "").strip().upper()
        env = (p.get("environment") or "").lower()
        scene = (p.get("scene_type") or "").lower()
        category = "traffic" if scene in ("traffic", "highway", "road") or env == "traffic" else ("city" if env == "urban" else "scenic")
        hid = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
        width = height = None
        m = re.match(r"\s*(\d+)\s*x\s*(\d+)\s*$", str(p.get("resolution") or ""))
        if m:
            width, height = int(m.group(1)), int(m.group(2))
        out.append({
            "id": f"les:{fam}-{hid}",
            "name": (p.get("name") or "Public camera").strip(),
            "city": "",
            "region": (p.get("display_name") or "").strip(),
            "country": country,
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "category": category,
            "type": typ,
            "url": url,
            "publisher": fam,
            "publisher_name": pub_name,
            "source": "les",
            "credit": f"{attribution} · via {LES_CREDIT}",
            "page": pub_page,
            "width": width,
            "height": height,
        })
    return out


def normalize_opencctv(path):
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            url = (r.get("feed_url") or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            ft = r.get("_ft") or r.get("feed_type")
            if ft == "iframe":
                low = url.lower()
                if any(p in low for p in SNAPSHOT_PATTERNS) or low.split("?")[0].endswith((".jpg", ".jpeg", ".png", ".gif", ".bmp")):
                    continue
            try:
                lat = float(r.get("lat"))
                lon = float(r.get("lng"))
            except (TypeError, ValueError):
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
                continue
            typ = {"m3u8": "hls", "mjpeg": "mjpeg", "iframe": "embed"}.get(ft)
            if not typ:
                continue
            slug = (r.get("source") or "").strip()
            native = r.get("id") or ""
            name = (r.get("name") or "").strip() or "Public camera"
            # OpenCCTV's own audio check: has_audio 2 means a measured audio track with sound.
            audio = True if r.get("has_audio") == 2 else None
            out.append({
                "id": "opencctv:" + native,
                "name": name,
                "city": (r.get("city") or "").strip(),
                "region": (r.get("state") or "").strip(),
                "country": (r.get("country") or "").strip().upper(),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "category": norm_category(r.get("category")),
                "type": typ,
                "url": url,
                "publisher": slug,
                "publisher_name": publisher_name(slug),
                "source": "opencctv",
                "credit": f"{publisher_name(slug)} · listed by OpenCCTV",
                "page": f"https://opencctv.org/cameras/{native}",
                "audio": audio,
            })
    return out


HOUSE_CAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "house_cams.json")
BAR_CAMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bar_cams.json")


def fetch_house(refresh=False):
    """Curated public house cams: live streams each owner publishes on their own channel or page.

    The list lives in pipeline/house_cams.json. Only owner-published public live streams
    (YouTube live channels and public Nest embeds) are included; no unsecured or
    re-streamed private cameras are ever added.
    """
    if not os.path.exists(HOUSE_CAMS):
        raise RuntimeError(f"missing curated list: {HOUSE_CAMS}")
    rows = load_json(HOUSE_CAMS, [])
    print(f"  house: {len(rows)} curated owner-published live streams from pipeline/house_cams.json")
    return HOUSE_CAMS


def normalize_house(path):
    """Turn the curated house-cam list into normalised camera records."""
    out = []
    for r in load_json(path, []):
        url = (r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        typ = (r.get("type") or "").strip()
        if typ not in ("hls", "mjpeg", "embed"):
            continue
        try:
            lat = float(r.get("lat"))
            lon = float(r.get("lon"))
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        slug = (r.get("slug") or "").strip()
        if not slug:
            continue
        pub = (r.get("publisher") or "").strip()
        pub_name = (r.get("publisher_name") or publisher_name(pub)).strip()
        out.append({
            "id": f"house:{slug}",
            "name": (r.get("name") or "House camera").strip(),
            "city": (r.get("city") or "").strip(),
            "region": (r.get("region") or "").strip(),
            "country": (r.get("country") or "").strip().upper(),
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "category": "house",
            "type": typ,
            "url": url,
            "publisher": pub,
            "publisher_name": pub_name,
            "source": "house",
            "credit": (r.get("credit") or f"{pub_name} (owner's public live stream)").strip(),
            "page": (r.get("page") or url).strip(),
        })
    return out


def fetch_bar(refresh=False):
    """Curated public bar and nightlife cams: streams each venue openly publishes.

    The list lives in pipeline/bar_cams.json. Only owner-published public live streams
    (the venue's own website, YouTube live channel or public player embed) are included;
    no unsecured or re-streamed private cameras are ever added.
    """
    if not os.path.exists(BAR_CAMS):
        raise RuntimeError(f"missing curated list: {BAR_CAMS}")
    rows = load_json(BAR_CAMS, [])
    print(f"  bar: {len(rows)} curated owner-published live streams from pipeline/bar_cams.json")
    return BAR_CAMS


def normalize_bar(path):
    """Turn the curated bar/nightlife list into normalised camera records."""
    out = []
    for r in load_json(path, []):
        url = (r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        typ = (r.get("type") or "").strip()
        if typ not in ("hls", "mjpeg", "embed"):
            continue
        try:
            lat = float(r.get("lat"))
            lon = float(r.get("lon"))
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        slug = (r.get("slug") or "").strip()
        if not slug:
            continue
        pub = (r.get("publisher") or "").strip()
        pub_name = (r.get("publisher_name") or publisher_name(pub)).strip()
        out.append({
            "id": f"bar:{slug}",
            "name": (r.get("name") or "Bar camera").strip(),
            "city": (r.get("city") or "").strip(),
            "region": (r.get("region") or "").strip(),
            "country": (r.get("country") or "").strip().upper(),
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "category": "bar",
            "type": typ,
            "url": url,
            "publisher": pub,
            "publisher_name": pub_name,
            "source": "bar",
            "kind": (r.get("kind") or "").strip(),
            "credit": (r.get("credit") or f"{pub_name} (owner's public live stream)").strip(),
            "page": (r.get("page") or url).strip(),
        })
    return out


def normalize_caltrans(path):
    out = []
    for r in load_json(path, []):
        url = (r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")) or ".m3u8" not in url:
            continue
        url = url.replace(":443/", "/")
        try:
            lat = float(r.get("lat"))
            lon = float(r.get("lon"))
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        d = int(r.get("district") or 0)
        idx = str(r.get("index") or "").strip()
        name = (r.get("name") or "").strip() or "Caltrans camera"
        out.append({
            "id": f"caltrans:d{d}-{idx}",
            "name": name,
            "city": (r.get("place") or "").strip(),
            "region": f"California · District {d}",
            "country": "US",
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "category": "traffic",
            "type": "hls",
            "url": url,
            "publisher": "caltrans",
            "publisher_name": "Caltrans",
            "source": "caltrans",
            "credit": "Caltrans (California Department of Transportation)",
            "page": "https://cwwp2.dot.ca.gov/vm/streamlist.htm",
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="re-download raw source data")
    args = ap.parse_args()
    os.makedirs(RAW, exist_ok=True)
    print("Fetching sources...", flush=True)
    oc = fetch_opencctv(args.refresh)
    ct = fetch_caltrans(args.refresh)
    les = fetch_les(args.refresh)
    house = fetch_house(args.refresh)
    bar = fetch_bar(args.refresh)
    # Curated owner-published lists come first so they win the URL dedupe against
    # the same stream found in OpenCCTV or LES (with the venue's own name and place).
    cams = (normalize_house(house) + normalize_bar(bar)
            + normalize_opencctv(oc) + normalize_caltrans(ct) + normalize_les(les))
    save_json(os.path.join(DATA, "unprobed.json"), cams)
    print(f"Normalised {len(cams)} live-stream candidates -> data/unprobed.json", flush=True)


if __name__ == "__main__":
    main()
