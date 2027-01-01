# WorldCams — worldcams.bochek.com

A free live webcam map of the world (HLS, MJPEG and publisher embeds only; no
stills). Static site (plain HTML/CSS/JS) plus a Python data pipeline. No accounts,
no ads, no paywall.

* **Live map:** `dist/index.html` (upload the contents of `dist/` to the host)
* **Sources, licences and refresh notes:** [SOURCES.md](SOURCES.md)
* **Pipeline:** `pipeline/run.py`
* **Site source:** `site/` (copied into `dist/` by `pipeline/build.py`)

Quick start:

```bash
python3 pipeline/run.py --refresh   # fetch sources, probe streams, build dist/
cd dist && python3 -m http.server 8080
```

Then open http://localhost:8080/.

## Deploy

* Repo: `https://github.com/greenshield1970/worldcams` (public)
* Actions:
  * `refresh-data.yml` — daily at 03:17 UTC and manual: rebuild `dist/`, commit it,
    zip `dist/` and POST it to the host.
  * `deploy.yml` — on push to `site/**` or the deploy script, and manual: same flow.
* **Host files (site root of worldcams.bochek.com):**
  1. `deploy-worldcams-4c7a91.php` (in this repo root)
  2. `deploy-worldcams-token.txt` — one line, the shared token
* **GitHub secret:** `DEPLOY_TOKEN` (same value as `deploy-worldcams-token.txt`) in
  Settings → Secrets and variables → Actions. Without it the Action warns and skips
  the upload.
* Endpoint: `POST https://worldcams.bochek.com/deploy-worldcams-4c7a91.php`,
  header `X-Deploy-Token`, raw zip of `dist/` as body. The script writes static
  files into the site root, skips `.php` and `.md`, and never deletes.
