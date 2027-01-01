"""Reachability checks for every camera stream.

Each camera gets one of three outcomes:
  ok        -> the stream answered and looks like live media (kept, live=true)
  unverified-> the publisher blocked or timed out our checker (kept, live=false)
  dead      -> clearly gone: 404/DNS/refused, not a stream, embed blocked, video missing (dropped)

Results are cached in pipeline/cache/probe.json keyed by URL, so a re-run only
re-checks URLs whose result is older than --max-age hours (default 24).
"""
import argparse
import concurrent.futures
import json
import os
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse, quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, DATA, UA, load_json, save_json

CACHE_FILE = os.path.join(CACHE, "probe.json")
YT_ID = re.compile(r"youtube(?:-nocookie)?\.com/embed/([A-Za-z0-9_-]{11})(?:[?#]|$)")
YT_PLAYLIST = re.compile(r"youtube(?:-nocookie)?\.com/embed/(videoseries|live_stream|playlist)", re.I)

DEAD_STATUS = {400, 401, 404, 405, 410, 414, 451}
UNVERIFIED_STATUS = {401, 403, 406, 408, 409, 425, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524}


def _get(url, timeout, headers=None, read_bytes=0):
    h = {
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    ctx = ssl.create_default_context()
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    body = b""
    if read_bytes:
        try:
            body = r.read(read_bytes)
        except (socket.timeout, TimeoutError, ssl.SSLError):
            body = b""
    return r, body


def _frameable(headers):
    xf = (headers.get("X-Frame-Options") or "").upper()
    if "DENY" in xf or "SAMEORIGIN" in xf:
        return False
    csp = headers.get("Content-Security-Policy") or ""
    m = re.search(r"frame-ancestors([^;]*)", csp, re.I)
    if m:
        val = m.group(1).strip().lower()
        if "*" not in val:
            return False
    return True


def m3u8_meta(text):
    """Facts an HLS playlist states about the stream: height, width and audio track."""
    meta = {}
    sizes = [(int(w), int(h)) for w, h in re.findall(r"RESOLUTION=(\d+)x(\d+)", text)]
    if sizes:
        w, h = max(sizes, key=lambda s: s[1])
        meta["w"], meta["h"] = w, h
    if re.search(r"#EXT-X-MEDIA:[^\n]*TYPE=AUDIO", text, re.I) or re.search(
            r'CODECS="[^"]*(?:mp4a|ac-3|ec-3|opus)[^"]*"', text, re.I):
        meta["audio"] = True
    return meta


def probe_m3u8(url):
    try:
        r, body = _get(url, 8, {"Accept": "application/vnd.apple.mpegurl, application/x-mpegURL, */*"}, 32768)
        ctype = (r.headers.get("Content-Type") or "").lower()
        text = body.decode("utf-8", "replace")
        if "#EXTM3U" in text:
            return "ok", "hls playlist", m3u8_meta(text)
        if "html" in ctype or "<html" in text.lower():
            return "dead", f"not a playlist ({ctype or 'html'})", None
        return "dead", f"no #EXTM3U ({ctype})", None
    except urllib.error.HTTPError as e:
        return ("dead" if e.code in DEAD_STATUS else "unverified"), f"http {e.code}", None
    except (socket.timeout, TimeoutError):
        return "unverified", "timeout", None
    except Exception as e:  # noqa: BLE001
        st, detail = _exc(e)
        return st, detail, None


def probe_mjpeg(url):
    try:
        # MJPEG servers often send headers only after they render the first frame,
        # so allow more time than for a static manifest.
        r, body = _get(url, 20, {"Accept": "multipart/x-mixed-replace, image/jpeg, */*"}, 64)
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "image" in ctype or "multipart" in ctype or "mpeg" in ctype or body[:2] == b"\xff\xd8":
            return "ok", f"mjpeg ({ctype.split(';')[0] or 'jpeg'})"
        if body[:2] == b"\xff\xd8":
            return "ok", "mjpeg frame"
        if "html" in ctype or "json" in ctype or "text/plain" in ctype:
            return "dead", f"not an image ({ctype.split(';')[0]})"
        return "unverified", f"unexpected content ({ctype.split(';')[0] or 'empty'})"
    except urllib.error.HTTPError as e:
        return ("dead" if e.code in DEAD_STATUS else "unverified"), f"http {e.code}"
    except (socket.timeout, TimeoutError):
        return "unverified", "timeout"
    except Exception as e:  # noqa: BLE001
        return _exc(e)


def probe_embed(url):
    low = url.lower()
    if YT_PLAYLIST.search(url):
        # Channel / playlist live embeds cannot be checked by id; trust a reachable embed page.
        try:
            r, body = _get(url, 8, None, 4096)
            return "ok", "youtube live embed"
        except urllib.error.HTTPError as e:
            return ("dead" if e.code in DEAD_STATUS else "unverified"), f"http {e.code}"
        except Exception as e:  # noqa: BLE001
            return _exc(e)
    m = YT_ID.search(url)
    if m:
        vid = m.group(1)
        try:
            r, body = _get(
                "https://www.youtube.com/oembed?format=json&url=" + quote(f"https://www.youtube.com/watch?v={vid}", safe=""),
                8, {"Accept": "application/json"}, 1024)
            return "ok", "youtube video"
        except urllib.error.HTTPError as e:
            if e.code in (404, 401, 410):
                return "dead", "youtube video missing"
            return "unverified", f"youtube http {e.code}"
        except Exception as e:  # noqa: BLE001
            return _exc(e)
    try:
        r, body = _get(url, 9, {"Accept": "text/html,application/xhtml+xml,*/*"}, 65536)
        if not _frameable(r.headers):
            return "dead", "publisher blocks embedding"
        return "ok", "embed page"
    except urllib.error.HTTPError as e:
        return ("dead" if e.code in DEAD_STATUS else "unverified"), f"http {e.code}"
    except (socket.timeout, TimeoutError):
        return "unverified", "timeout"
    except Exception as e:  # noqa: BLE001
        return _exc(e)


def _exc(e):
    s = str(e)
    if "CERTIFICATE_VERIFY_FAILED" in s or "certificate verify failed" in s.lower():
        return "dead", "bad certificate"
    if isinstance(e, urllib.error.URLError):
        reason = e.reason
        rs = str(reason)
        if isinstance(reason, socket.gaierror) or "Name or service not known" in rs or "nodename nor servname" in rs:
            return "dead", "host not found"
        if isinstance(reason, ConnectionRefusedError) or "Connection refused" in rs:
            return "dead", "connection refused"
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in rs.lower():
            return "unverified", "timeout"
        if "certificate" in rs.lower():
            return "dead", "bad certificate"
    if "Remote end closed" in s or "Connection reset" in s:
        return "unverified", "connection reset"
    return "unverified", s[:120] or "network error"


PROBES = {"hls": probe_m3u8, "mjpeg": probe_mjpeg, "embed": probe_embed}


def probe_one(cam):
    fn = PROBES.get(cam["type"])
    if not fn:
        return "dead", "unsupported type", None
    res = fn(cam["url"])
    if len(res) == 3:
        return res
    return res[0], res[1], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=96)
    ap.add_argument("--max-age", type=float, default=24, help="hours before a cached result is stale")
    ap.add_argument("--only-failed", action="store_true", help="re-check only URLs that are not ok in the cache")
    ap.add_argument("--types", default="", help="comma-separated stream types to probe (hls,mjpeg,embed)")
    args = ap.parse_args()
    only_types = set(t.strip() for t in args.types.split(",") if t.strip())

    os.makedirs(CACHE, exist_ok=True)
    cams = load_json(os.path.join(DATA, "unprobed.json"), [])
    cache = load_json(CACHE_FILE, {})
    now = time.time()
    todo = []
    seen = set()
    for c in cams:
        u = c["url"]
        if u in seen:
            continue
        seen.add(u)
        ent = cache.get(u)
        fresh = ent and (now - ent.get("ts", 0)) < args.max_age * 3600
        prev_meta_only = None
        if fresh and not (args.only_failed and ent.get("status") != "ok"):
            # Fresh HLS entries from older builds have no height/audio facts yet:
            # fetch the playlist again for the facts only, and keep the live status.
            if c["type"] == "hls" and ent.get("status") != "dead" and not ent.get("meta_checked"):
                prev_meta_only = ent
            else:
                continue
        if only_types and c["type"] not in only_types:
            continue
        todo.append((u, c["type"], prev_meta_only))
    print(f"Probing {len(todo)} streams ({len(seen)} unique; {len(seen) - len(todo)} cached)", flush=True)

    done = 0
    t0 = time.time()
    lock = __import__("threading").Lock()

    def work(item):
        u, typ, prev = item
        st, detail, meta = probe_one({"url": u, "type": typ})
        if prev is not None:
            ent = dict(prev)
            ent["meta_checked"] = 1
            if meta:
                for k in ("w", "h", "audio"):
                    if meta.get(k) is not None:
                        ent[k] = meta[k]
            return u, ent
        ent = {"status": st, "detail": detail, "ts": time.time(), "type": typ}
        if typ == "hls":
            ent["meta_checked"] = 1
            if meta:
                for k in ("w", "h", "audio"):
                    if meta.get(k) is not None:
                        ent[k] = meta[k]
        return u, ent

    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        futs = [ex.submit(work, it) for it in todo]
        for fut in concurrent.futures.as_completed(futs):
            u, ent = fut.result()
            with lock:
                cache[u] = ent
                done += 1
                if done % 250 == 0 or done == len(todo):
                    save_json(CACHE_FILE, cache)
                    rate = done / max(0.1, time.time() - t0)
                    print(f"  {done}/{len(todo)} probed ({rate:.1f}/s, {time.time() - t0:.0f}s)", flush=True)
    save_json(CACHE_FILE, cache)

    from collections import Counter
    cnt = Counter(v.get("status") for v in cache.values())
    print("Probe cache status totals:", dict(cnt), flush=True)


if __name__ == "__main__":
    main()
