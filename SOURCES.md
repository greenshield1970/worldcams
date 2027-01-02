# WorldCams — sources, data and refresh notes

WorldCams (worldcams.bochek.com) is a static site. Every camera is a **live stream**
published by a public publisher. The player loads the publisher's own stream URL.
We do not proxy, record or re-host video, and the catalogue holds no personal data
or secrets.

Current catalogue (last build, 1 Jan 2027): **26,954 cameras**, **23,294 verified
live now**, 115 countries, 3 stream types:

| Type | Cameras | Live now |
| --- | --- | --- |
| HLS (`.m3u8`) | 17,336 | 14,150 |
| MJPEG | 2,532 | 2,121 |
| Publisher embed (YouTube live, player widgets) | 7,086 | 7,023 |

## 1. Sources in the catalogue

| Source id | Source | Licence / terms | Cams kept | Live now | What we take |
| --- | --- | --- | --- | --- | --- |
| `opencctv` | OpenCCTV public camera catalogue (opencctv.org) | Public JSON API, no separate dataset licence; each camera keeps its publisher credit | 23,557 | 21,257 | `https://opencctv.org/api/cameras/list?feedType=m3u8\|mjpeg\|iframe` (needs the site's own `Referer` header). Name, place, coordinates, category, publisher, stream URL. Publishers include NJTA, Seoul TOPIS, New York 511 (NYSDOT), THB Taiwan, COtrip, SCDOT, Castlerock, ArcGIS public layers, YouTube live channels and others. |
| `les` | [Live Environment Streams](https://github.com/william-ricchiuti/Live-Environment-Streams) by william-ricchiuti (`streams.geojson`) | **CC BY 4.0** (dataset); per-source licence review in that repo | 2,392 | 1,887 | Only HLS and MJPEG features (6,611 of 6,619; the 8 MP4 files are left out). Name, coordinates, country, source family, attribution. Every record credits the operator and the dataset (`credit` field). |
| `caltrans` | Caltrans CWWP2 highway CCTV (California DOT) | Public government data feed | 970 | 115 | `https://cwwp2.dot.ca.gov/data/d{1..12}/cctv/cctvStatusD{DD}.json`, HLS `streamingVideoURL` from `wzmedia.dot.ca.gov`. |
| `house` | Public house cams (curated list in `pipeline/house_cams.json`) | Owner-published public live streams only; no dataset licence, each stream stays the owner's | 21 | 21 | Hand-checked public home streams: bird feeders, garden, kitchen, window, pet rooms, holiday lodge and home weather cameras. The owner's own YouTube live channel or public Nest embed is the stream URL; the owner's page is linked from the player. |
| `bar` | Public bar & nightlife cams (curated list in `pipeline/bar_cams.json`) | Owner/venue-published public live streams only; no dataset licence, each stream stays the venue's | 14 | 14 | Hand-checked bar, brewery, taproom, music-venue and nightlife-street streams. Wisconsin and nearby states first, then other countries. The venue's own website, public YouTube live channel or public player embed is the stream URL; the venue's page is linked from the player. |

### What the Live Environment Streams dataset added (kept cams by operator)

| Operator (LES source family) | Cams kept |
| --- | --- |
| Virginia 511 (VDOT) | 1,061 |
| Seattle DOT | 322 |
| LADOT (Los Angeles) | 320 |
| Denpasar ATCS (Indonesia) | 153 |
| TrafficVision | 150 |
| Statens vegvesen (Norway) | 104 |
| Pekanbaru ATCS | 75 |
| Keelung City (TDX, Taiwan) | 63 |
| Wonosobo CCTV | 41 |
| Magelang CCTV | 35 |
| Cirebon CCTV | 18 |
| Palembang ATCS | 15 |
| Maryland CHART (MDOT SHA) | 14 |
| Minnesota DOT (MnDOT) | 9 |
| Delaware DOT | 6 |
| Caltrans | 4 |
| Tasikmalaya ATCS | 1 |
| Jogjakarta CCTV | 1 |
| **Total `les`** | **2,392** |

Notes: 6,611 LES streams passed the live-only filter. 3,335 of them had the same
stream URL as an OpenCCTV or Caltrans camera and were merged (not counted twice).
Of the remaining 3,276 new streams, 1,887 answered the live check (`ok`), 505
answered but were not confirmed (kept as "unverified"), and 884 failed the live
check (connection refused, 404, bad certificate, not a playlist) and were dropped.

### What the `house` source added (owner-published home cams)

The house cams are a new **House** category (filterable with search, country and
publisher like the other categories). Each entry was verified live at build time
before it was kept:

| Kind | Cams | Owners |
| --- | --- | --- |
| Bird feeder / backyard | 10 | Nashville Bird Cam, Gettysburg LiveCam, Mustang Run Feeder, FL Birds Live Cam, Bird Watching HQ, Flocking Around, Brian's Birds Unlimited, Critter Cam TV, Liz Stanley (Overlook Circle), Alyssa's Nature Sanctuary |
| Home weather / garden | 4 | CNYWeather (Westmoreland, NY), RVA Weather Network (Chester, VA), Jimwest1980 (Arizona), 4994 Land (Lake Suwa, Japan) |
| Window / cabin / holiday house | 2 | Auckland Viaduct (New Zealand), Tullochwood Lodges (Moray, Scotland) |
| Kitchen | 1 | CasaMonika Live (Italy) |
| Pet / dog room | 3 | Topdog French Bulldogs (Huron, Tennessee; public Nest cams) |
| **Total `house`** | **21** | 18 owner channels/pages |

Policy for this source:

* **Only what the owner publishes for the public.** Every stream is the owner's own
  public YouTube live channel or public Nest embed (or HLS/MJPEG on the owner's own
  page). The player links the owner's page. We do not scrape unsecured camera lists
  such as Insecam, and we do not list private or re-streamed cameras.
* **Live streams only.** No still-image webcams. The pipeline probes every entry; a
  `house` camera with a dead stream is dropped on the next build and comes back
  when the stream answers again.
* **Deduplicated** against OpenCCTV, Caltrans and LES by stream URL and id in
  `pipeline/build.py` (all 21 entries were new).
* **Coordinates are approximate** to the owner-stated town or area; the owner's page
  is the source of truth. Each camera keeps the owner credit and the standard JSON
  fields (`id`, `name`, `city`, `region`, `country`, `lat`, `lon`, `category`,
  `type`, `url`, `publisher`, `publisher_name`, `source`, `credit`, `page`) so the
  desktop app needs no change.
* **Add/remove a house cam** by editing `pipeline/house_cams.json`. If an owner
  asks to be removed, delete the entry and rebuild.

### What the `bar` source added (owner-published bar & nightlife cams)

The bar and nightlife cams are a new **Bar & Nightlife** category (filterable with
search, country, view type and publisher like the other categories). Each entry is
in `pipeline/bar_cams.json` and points to a stream the venue itself publishes. All
14 entries were live at build time; two Key West entries replace older OpenCCTV
records for the same stream URL (so the venue name, place and Bar category win):

| Venue | Place | Stream |
| --- | --- | --- |
| Gilligan's Bar & Grill | Chetek, Wisconsin, US | Owner's IPCamlive player (`webcam` page) |
| The Bait House River Bar | Port Clinton, Ohio, US | Owner's IPCamlive player (`thebaithousebar.com`) |
| The Tipper Room (Les Cheneaux Distillers) | Cedarville, Michigan, US | Owner's public camera page |
| Hogs Breath Saloon Outside Cam | Key West, Florida, US | Owner's public YouTube live stream |
| Hogs Breath Stage Cam | Key West, Florida, US | Owner's public YouTube live stream |
| Hogs Breath Little Bar Cam | Key West, Florida, US | Owner's public YouTube live stream |
| Irish Kevin's Bar | Key West, Florida, US | Owner's public webcam page (camstreamer embed of the Duval Street live stream) |
| Sloppy Joe's Stage Cam | Key West, Florida, US | Owner's public YouTube live channel |
| Nudie's Honky Tonk Stage | Nashville, Tennessee, US | Owner's public YouTube live channel |
| Lower Broadway Nightlife Cam (On Broadway) | Nashville, Tennessee, US | Owner's public YouTube live channel |
| RipTydz Bar Cam | Myrtle Beach, South Carolina, US | Venue's public HLS stream (`streamlock.net/Riptydz`) |
| Stamps Bar | Crosby, Merseyside, England, GB | Owner's public webcam player (`stampsbar.co.uk`) |
| MAJU Bar | Pattaya, Chon Buri, TH | Owner's public YouTube live channel |
| Pattaya Oh Bar | Pattaya, Chon Buri, TH | Owner's public YouTube live channel |
| **Total `bar`** | **6 US states, GB, TH** | **14 owner-published streams** |

Policy for this source:

* **Only what the venue publishes for the public.** Every stream is the venue's own
  website, public YouTube live channel or public player embed; the player links the
  venue's page. We do not scrape unsecured camera lists such as Insecam, and we do
  not include private or re-streamed cameras.
* **Deduplicated** against OpenCCTV, Caltrans, LES and house by stream URL and id in
  `pipeline/build.py`. Curated list entries are processed first, so an owner-published
  entry wins over the same stream URL from OpenCCTV (with the venue's own name, place
  and Bar category). Bars already present in OpenCCTV with different streams (for
  example Elbo Room, Sloppy Joe's and Soggy Dollar video embeds, and Barley Creek)
  were left out; only new views and new venues were added.
* **Screenshot bars checked on 1 Jan 2027:** Hog's Breath Saloon (added Stage and
  Little Bar cams), Sloppy Joe's Bar (already added; its own bar/crowd player answered
  HTTP 403 offline), Irish Kevin's Bar (added, owner webcam embed), RipTydz (added its
  bar HLS stream), Tropical Murphy's Bar and Sweet Soul Cafe (already in OpenCCTV from
  webcamtaxi; the streams belong to The Real Samui Webcam, not the venues, and their
  own sites do not publish a webcam, so they were not added to the bar list).
* **Live streams only.** No still-image webcams. The pipeline probes every entry; a
  `bar` camera with a dead stream is dropped on the next build. Some nightlife
  channels go live in local evening hours, so the player links the venue's page and
  channel for the current live video.
* **Coordinates are approximate** to the venue address; the venue's page is the
  source of truth. Each camera keeps the venue credit and the standard JSON fields
  (`id`, `name`, `city`, `region`, `country`, `lat`, `lon`, `category`, `type`,
  `url`, `publisher`, `publisher_name`, `source`, `credit`, `page`) so the desktop
  app needs no change.
* **Add/remove a bar cam** by editing `pipeline/bar_cams.json`. If a venue asks to
  be removed, delete the entry and rebuild.

### View type tags

Each camera has a `tags` list (compact record key `z`), built in `pipeline/build.py`
from the data the camera already carries: its category, its source group and the
place words in its name (for example Bird Feeder, Brewery, Beach, Street, Airport).
A camera can have more than one view type. The catalogue meta lists 16 view types
with counts:

| View type | Cams | View type | Cams |
| --- | --- | --- | --- |
| Animal | 283 | Nature | 2,084 |
| Wildlife | 459 | Mountain | 928 |
| Beach | 1,084 | Harbour | 747 |
| Bar | 47 | House | 21 |
| Nightlife | 97 | Ski | 558 |
| Street | 442 | River & water | 1,700 |
| Traffic | 19,874 | Weather | 109 |
| City | 2,810 | Airport | 591 |

The **View type** drop-down on the map uses these tags and combines with search,
country, category, publisher, live-only and favorites.

### Advanced search fields

The **Advanced search** panel opens from the filter panel and uses the same shared
filters, so it combines with search, View type, category, country, publisher,
live-only and favorites.

| Field | Data / source | Notes |
| --- | --- | --- |
| Query | Existing search text | Same value as the top search box. |
| View / Category | `meta.views` and `meta.categories` | One select with two groups; sets the View type or Category filter. |
| Country, State, City | Camera `k`, `r`, `l` fields | State and City lists are built in the browser from the index for the chosen country and state. |
| Quality | `h` (stream height), from the HLS master playlist `RESOLUTION` in `probe.py` or the LES dataset `resolution` | Options: Full HD (1080p+), HD (720p+), SD (under 720p). Cameras without a reported height are left out when a quality is chosen. The control is hidden when no camera has height data. |
| For Mobile | `h` | Keeps cameras with a known height of 480p or less. Hidden when there is no height data. |
| Daylight Now | Browser calculation | Sun elevation from each camera's latitude, longitude and the current UTC clock; keeps cameras where the sun is above -0.833 degrees (standard sunrise/sunset threshold). |
| With Sound | `au` (1 = audio track listed), from HLS master playlist audio declarations (`EXT-X-MEDIA TYPE=AUDIO` or an audio codec in `CODECS`) or OpenCCTV's measured audio check (`has_audio: 2`) | Shown only when at least one camera has audio data; the checkbox text says it uses listed audio tracks only. |
| Sort by | `v` (live verified), local favorites, name | Options: Default, Online, My favorites first, Name (A–Z). Favorites Count (no global favorites data; favorites are browser-only) and Last Added (no first-added date in the catalogue) are left out rather than faked. |

Stream facts are added to the compact record as `h` (height in pixels) and `au: 1`
when the stream lists an audio track. They are new fields only; existing JSON fields
for the desktop app do not change.

### What is kept and what is dropped

* **Kept:** HLS (`.m3u8`), MJPEG, and publisher player embeds (YouTube live,
  Feratel, Roundshot, webcam widgets, and similar) that are reachable.
* **Dropped:** snapshot/still-image cameras (refreshing JPEG, image URLs, Isuzu/archive
  pages, FAA weather snapshot pages), duplicate stream URLs, cameras without valid
  coordinates, and streams that are clearly dead (404, DNS failure, connection
  refused, bad certificate, not a playlist/image, missing YouTube video, pages that
  block embedding).
* **Marked "unverified" (kept; hidden when the "Live now only" filter is on):** streams
  that timed out, returned 403/429/5xx to our checker, or reset the connection.
  These may work for a normal visitor and are promoted automatically on the next
  re-check if they answer.

## 2. Open-source projects and datasets we reviewed

Rudy asked us to reuse ready-made open-source work before writing our own. This is
what each project gave us, with licence and result.

| Project | Licence | Size at review | Result | Cams added |
| --- | --- | --- | --- | --- |
| [william-ricchiuti/Live-Environment-Streams](https://github.com/william-ricchiuti/Live-Environment-Streams) | CC BY 4.0 (dataset), per-source review in repo | 6,619 features (HLS 6,548, MJPEG 63, MP4 8) | **Used as a data source.** Adapter `fetch_les` / `normalize_les` in `pipeline/fetch.py`. HLS + MJPEG only. | **2,392** |
| [thevibegarage/globescope](https://github.com/thevibegarage/globescope) | MIT (code); no dataset committed | 13 adapters, live map built at runtime | **Code/reference only, no data.** Its 511 adapters (fl511, ga511, on511, id511, ab511) build JPEG-refresh camera URLs (`/map/Cctv/{id}`) and those hosts return CloudFront 403 to the build server. Its digitraffic/nzta/singapore/hongkong/iowa adapters are snapshot or image URLs; TfL is a looping MP4; Windy needs an API key and returns preview stills plus player pages. Our pipeline covers the same agencies through OpenCCTV and LES with a live-stream check. | 0 |
| [ModdySwag/world-feed-db](https://github.com/ModdySwag/world-feed-db) | MIT (code) | Registry/ingest code only; "data stays local", no registry database published (only source zip v0.1.0-beta) | **Reference only.** Its ingesters cover Live Environment Streams, Caltrans, DelDOT, NSW/QLD and several commercial webcam directories that are already in OpenCCTV. Nothing runnable to import. | 0 |
| [caffeinatedrepo/global-cam-network](https://github.com/caffeinatedrepo/global-cam-network) | **No licence** | 17,692 records | **Rejected.** All records are `type: image`; 17,477 are category `security` (exposed private cameras, Insecam-style). Not live video and not public publisher streams. | 0 |
| [EthanSkis/cams](https://github.com/EthanSkis/cams) | **No licence** | 12,301 cams | **Not used.** 9,912 are still images, 2,204 HLS are all Caltrans duplicates, 185 are NPS page links. No new live streams, and no licence to copy the code. Our GitHub Actions pattern is already the same (static site + scheduled refresh). | 0 |
| [Shadojus/open-world-cams](https://github.com/Shadojus/open-world-cams) | No licence file | 106 cams (`docs/cams.json`) | **Not used.** 96 snapshot JPEGs + 10 page links, 0 live video streams. | 0 |
| [mrgeetv/live-webcam-aggregator](https://github.com/mrgeetv/live-webcam-aggregator) | **No licence** | No committed dataset; catalogue built at runtime with a YouTube API key (Docker service) | **Not used.** No data to reuse and no licence; its YouTube live finds are already covered by OpenCCTV `iframe` (YouTube live channels, 1,098 cams). | 0 |
| [AidanWelch/OpenTrafficCamMap](https://github.com/AidanWelch/OpenTrafficCamMap) (extra check) | MIT | 9,580 US cameras | **Not used.** 5,906 are JPEG image streams (excluded by the live-only rule); 3,674 M3U8 are 2,313 Caltrans `wzmedia` streams (already in our catalogue, and `wzmedia` returns 403 to the build server) plus a few Caltrans duplicates. | 0 |

## 3. Agency feeds that still fail

These are the feeds worldcam.io has that we could not pull. Each was tried from the
build server.

| Feed | What happened |
| --- | --- |
| Florida 511 (`fl511.com`), Georgia 511 (`511ga.org`), Ontario 511 (`511on.ca`), Idaho 511 (`511.idaho.gov`), Alberta 511 (`511.alberta.ca`) | The camera list endpoint (`POST https://{host}/List/GetData/Cameras`) returns **CloudFront 403** to the build server, with or without browser headers. Globescope's adapter also shows these cameras are JPEG-refresh images (`/map/Cctv/{id}`), which the live-only rule excludes. |
| DriveTexas (`drivetexas.org`) | JavaScript single-page app; no public camera API found and guessed API paths return HTTP 500. Not solved. |
| Taiwan Freeway (`1968.freeway.gov.tw`) | Host does not answer from the build server (connection timeout). Taiwan coverage comes from OpenCCTV (THB, 2,054 cams). |
| Worldcam.eu | JavaScript-only page, no stream URLs in the HTML, sitemap 404. Not solved. |
| Windy | Free API key required (`WINDY_API_KEY`); the webcam API returns metadata, preview stills and player pages, not video-only stream URLs. Per the live-only rule Windy is not included. |
| New York 511 direct | Already covered through OpenCCTV: 1,559 cams under publisher "New York 511 (NYSDOT)". |
| Caltrans direct media (`wzmedia.dot.ca.gov`) | Returns 403 to the build server after probing, so most Caltrans streams stay "unverified" (115 live of 970 kept). The browsers of visitors may still play them. |

**Gap to worldcam.io:** worldcam.io lists about 53,000 live cams, mostly because it
counts many JPEG-refresh / snapshot feeds (Florida, Georgia, Texas, DriveBC, Windy
stills) that our rule excludes. We have 26,954 cameras and all of them are HLS,
MJPEG or publisher embeds.

**Known limitation:** an embedded YouTube live camera is checked by video id and
oEmbed only; our checker cannot tell a live stream from a replayed or ended one
beyond what the embed reports.

## 4. Pipeline (Python 3.11+, standard library only)

```
pipeline/
  fetch.py      download public sources -> data/unprobed.json
  probe.py      reachability check per stream -> pipeline/cache/probe.json; also records HLS height and audio-track facts
  build.py      dedupe, tile, write dist/data/* and copy site/ -> dist/
  run.py        runs fetch -> probe -> build
  make_icons.py regenerate the PWA icons
  common.py     publisher names, category mapping, URL normalisation helpers
  house_cams.json  curated owner-published public house cams (source id `house`)
  bar_cams.json    curated owner-published public bar & nightlife cams (source id `bar`)
  raw/          downloaded source snapshots (opencctv_live.jsonl, caltrans.json, les.geojson)
  cache/        probe results (URL -> status, detail, timestamp)
```

Run everything from the project root:

```bash
python3 pipeline/run.py                 # cached raw data -> probe stale URLs (>24h) -> build dist/
python3 pipeline/run.py --refresh       # re-download the publisher sources first
python3 pipeline/run.py --recheck       # only re-probe URLs whose last result was not "ok"
python3 pipeline/run.py --skip-fetch    # re-probe + rebuild only
```

`--recheck` is the re-check job for dead or temporarily down streams: it ignores
the cache age, re-probes every URL that is not `ok`, and the build step drops what
is dead and restores what answers again.

## 5. Deploy route (GitHub Actions -> PHP receiver on the host)

* **Public repo:** `https://github.com/greenshield1970/worldcams`
* **Actions:**
  * `.github/workflows/refresh-data.yml` — every day at 03:17 UTC and on manual
    run: fetch, re-probe, rebuild `dist/`, commit the refreshed `dist/`, zip
    `dist/`, POST the zip to the host.
  * `.github/workflows/deploy.yml` — on every push that changes `site/**` or the
    deploy script (and on manual run): same build, commit and upload.
* **Upload request:** `POST https://worldcams.bochek.com/deploy-worldcams-4c7a91.php`
  with header `X-Deploy-Token: <token>` and the zip of `dist/` as the raw body.
  The GitHub repository secret is named `DEPLOY_TOKEN`. If the secret is missing,
  the Action prints a warning and skips the upload (the build and the `dist/`
  commit still happen).
* **Host files to place in the `worldcams.bochek.com` folder:**
  1. `deploy-worldcams-4c7a91.php` (repo root) — the receiver. It checks the token
     (`hash_equals`), opens the zip with `ZipArchive`, writes each static file into
     the folder where the script sits (`__DIR__`), makes missing folders, skips
     `.php`, `.phtml`, `.phar`, `.md`, hidden files (except `.htaccess`), `.git/`,
     `__MACOSX/`, path traversal entries, its own file name and the token file.
     It **never deletes** anything. If the zip has a top-level `dist/` folder, only
     files under `dist/` are written (prefix stripped); anything else is ignored.
     The script is safe to leave in place: it is not in the zip and the zip's
     `.php` entries are skipped.
  2. `deploy-worldcams-token.txt` — a text file with the token, one line, nothing
     else. Same value as the `DEPLOY_TOKEN` secret in GitHub. (The script also
     accepts `deploy-token.txt` / `token.txt`, or an environment variable
     `WORLDCAMS_DEPLOY_TOKEN` if the host sets one. It does not need editing.)
* **Response:** JSON, e.g. `{"ok":true,"written":812,"skipped":3,"errors":0,...}`.
  403 = bad/missing token, 503 = token file missing on host, 405 = not a POST.
* **No PHP or build step is needed for the site itself** — the `.php` file is only
  the upload receiver; every public page is static. Uploading `dist/` by hand (FTP)
  still works at any time.

## 6. Output layout (static, no build step at the host)

```
dist/
  index.html, about.html, manifest.webmanifest, sw.js, icons/, assets/, vendor/
  data/cams-meta.json        counts by country, category, publisher, source, type
  data/index.json            compact records for search and filters (loaded lazily)
  data/manifest.json         list of tile files that exist
  data/tiles/c_{x}_{y}.json  coarse tiles, 30 degree cells, zoom <= 5
  data/tiles/f_{x}_{y}.json  fine tiles, 5 degree cells, zoom >= 6
```

Each tile record uses short keys: `i` id, `n` name, `a` lat, `o` lon, `c` category,
`t` type (`hls`/`mjpeg`/`embed`), `k` country code, `l` city, `r` region,
`p` publisher name, `s` source id, `u` stream URL, `g` publisher page, `v` 1 = live
verified / 0 = unverified, `z` view-type tags (array of view ids), `h` stream height
in pixels when known, `au` 1 when the stream lists an audio track. `cams-meta.json`
also has `views` (id, name, count), `features` (height/audio camera counts) for the
Advanced search controls. Adding `z`, `views`, `h`, `au` and `features` does not
change any existing field.

The map loads only the tiles in view, so it never downloads one giant file for the
whole world. The search index is fetched after the first map view and is reused for
search, filters and country/category/source lists.

## 7. Adding a source

1. Add a `fetch_<name>()` and `normalize_<name>()` in `pipeline/fetch.py` that emit
   records with: `id`, `name`, `city`, `region`, `country`, `lat`, `lon`, `category`,
   `type` (`hls`/`mjpeg`/`embed`), `url` (the publisher's own stream URL), `publisher`,
   `publisher_name`, `source`, `credit`, `page` (publisher page URL). Add the source
   label in `pipeline/build.py` and `site/assets/app.js` (`SOURCE_LABEL`).
2. Add the publisher display name in `pipeline/common.py` if needed.
3. Run `python3 pipeline/run.py` so the new streams are probed before they appear.
4. Only use streams a publisher shares publicly for viewing. Do not add private
   cameras or unauthorised re-streams, keep the publisher credit, and record the
   licence and count in this file.

## 8. Site notes

* Map: Leaflet 1.9.4 + Leaflet.markercluster 1.5.3 (vendored in `site/vendor/`),
  OpenStreetMap tiles (no key).
* Player: hls.js 1.5.20 for HLS, an `<img>` for MJPEG, an `<iframe>` for publisher
  embeds. Native HLS is used on Safari/iOS. A stream that does not answer shows a
  plain message with Retry and "Open publisher page".
* View type drop-down: `#fView` in `site/index.html`, filled from `meta.views` in
  `site/assets/app.js`; it filters on each record's `z` tags.
* PWA: `manifest.webmanifest`, `sw.js` (caches the app shell and recently viewed
  tiles/index; never caches or touches publisher video), icons in `site/icons/`.
* No accounts, login, ads, paywall or viewing limit.
