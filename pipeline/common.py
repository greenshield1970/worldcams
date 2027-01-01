"""Shared helpers for the WorldCams data pipeline."""
import json
import os
import re
from urllib.parse import urlparse, urlunparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPELINE = os.path.join(ROOT, "pipeline")
RAW = os.path.join(PIPELINE, "raw")
CACHE = os.path.join(PIPELINE, "cache")
DATA = os.path.join(ROOT, "data")
SITE = os.path.join(ROOT, "site")
DIST = os.path.join(ROOT, "dist")

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36 WorldCamsCatalogue/1.0 (+https://worldcams.bochek.com)"

# Display names for OpenCCTV publisher slugs (the "source" field on their records).
PUBLISHER_NAMES = {
    "twipcam": "Highway Bureau, Taiwan (THB)",
    "castlerock": "Castlerock",
    "arcgis_cams": "ArcGIS public camera layers",
    "virginia": "Virginia 511 (VDOT)",
    "ny511": "New York 511 (NYSDOT)",
    "camstreamer": "CamStreamer",
    "caltrans": "Caltrans",
    "youtube-curated": "YouTube live channels",
    "cotrip": "COtrip (Colorado DOT)",
    "webcamtaxi": "WebcamTaxi",
    "webcamera24": "Webcamera24",
    "airportwebcams": "AirportWebcams",
    "scdot": "South Carolina DOT",
    "osm-webcams": "OpenStreetMap webcam list",
    "openwebcamdb": "OpenWebcamDB",
    "mdchart": "Maryland CHART (MDOT SHA)",
    "topis-seoul": "Seoul TOPIS",
    "oktraffic": "Oklahoma 511 (ODOT)",
    "taiwan-freeway": "Freeway Bureau, Taiwan",
    "busan": "Busan ITS",
    "ipcamlive-global": "IpcamLive",
    "ulsan": "Ulsan ITS",
    "earthcam": "EarthCam",
    "incheon": "Incheon ITS",
    "camsecure": "Camsecure",
    "windy-providers": "Windy.com provider network",
    "goyang": "Goyang City",
    "forecastweather": "ForecastWeather",
    "daegu": "Daegu ITS",
    "thailand-doh": "Thailand Department of Highways",
    "njta": "New Jersey Turnpike Authority",
    "iowadot": "Iowa DOT",
    "delaware": "Delaware DOT",
    "deldot": "Delaware DOT",
    "mn511": "Minnesota 511 (MnDOT)",
    "mndot": "MnDOT",
    "fl511": "Florida 511 (FDOT)",
    "ga511": "Georgia 511 (GDOT)",
    "pa511": "Pennsylvania 511 (PennDOT)",
    "nv511": "Nevada 511 (NDOT)",
    "la511": "Louisiana 511 (DOTD)",
    "wi511": "Wisconsin 511 (WisDOT)",
    "txdot": "Texas DOT",
    "drivetexas": "DriveTexas (TxDOT)",
    "asfinag": "ASFINAG",
    "balticlivecam": "Baltic Live Cam",
    "feratel": "Feratel",
    "roundshot": "Roundshot",
    "skaping": "Skaping",
    "webcam-hd": "Webcam-HD",
    "foto-webcam": "Foto-Webcam.eu",
    "viewsurf": "Viewsurf",
    "nadmorski24": "Nadmorski24",
    "tvkur": "TVKUR",
    "brownrice": "BrownRice",
    "wetmet": "WetMet",
    "coastalcoms": "Coastalcoms",
    "windy": "Windy.com",
    "worldcam_eu": "Worldcam.eu",
}

CATEGORY_LABELS = {
    "traffic": "Traffic",
    "city": "City",
    "water": "River & water",
    "river": "River & water",
    "nature": "Nature",
    "beach": "Beach",
    "airport": "Airport",
    "ski": "Ski",
    "port": "Port",
    "railway": "Railway",
    "weather": "Weather",
    "wildlife": "Wildlife",
    "volcano": "Volcano",
    "pet": "Pet",
    "observatory": "Observatory",
    "landmark": "Landmark",
    "aviation": "Aviation",
    "science": "Science",
    "space": "Space",
    "house": "House",
    "bar": "Bar & Nightlife",
    "scenic": "Scenic",
    "other": "Other",
}

CATEGORY_MAP = {
    "water": "river",
    "nature": "scenic",
    "wildlife": "scenic",
    "volcano": "scenic",
    "unknown": "other",
    "aviation": "airport",
    "railway": "traffic",
    "landmark": "city",
    "pet": "city",
    "science": "other",
    "space": "other",
    "observatory": "weather",
}


def publisher_name(slug: str) -> str:
    if not slug:
        return "Public publisher"
    s = PUBLISHER_NAMES.get(slug)
    if s:
        return s
    # Prettify a slug such as "some_city_cams" -> "Some City Cams"
    t = re.sub(r"[-_]+", " ", slug).strip()
    return " ".join(w.capitalize() if w.islower() else w for w in t.split()) or slug


def norm_category(c: str) -> str:
    c = (c or "").strip().lower()
    c = CATEGORY_MAP.get(c, c)
    if c not in CATEGORY_LABELS:
        c = "other"
    return c


def norm_url(u: str) -> str:
    """Normalise a stream URL for dedupe (keep it playable)."""
    u = (u or "").strip()
    if not u:
        return ""
    try:
        p = urlparse(u)
    except ValueError:
        return u
    scheme = (p.scheme or "https").lower()
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = p.port
    if port in (80, 443):
        port = None
    netloc = host + (f":{port}" if port else "")
    path = p.path or "/"
    return urlunparse((scheme, netloc, path, "", p.query, ""))


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
    os.replace(tmp, path)
