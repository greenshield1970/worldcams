"""One command to run the whole pipeline.

  python3 pipeline/run.py                 # fetch (cached raw) -> probe stale URLs -> build dist
  python3 pipeline/run.py --refresh       # re-download the publisher sources too
  python3 pipeline/run.py --recheck       # only re-probe URLs whose result is not "ok"
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(script, *args):
    cmd = [sys.executable, os.path.join(HERE, script), *args]
    print("$", " ".join(cmd), flush=True)
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(r.returncode)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--recheck", action="store_true")
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--skip-probe", action="store_true")
    ap.add_argument("--workers", default="96")
    args = ap.parse_args()
    if not args.skip_fetch:
        run("fetch.py", *(["--refresh"] if args.refresh else []))
    if not args.skip_probe:
        run("probe.py", "--workers", args.workers, *(["--only-failed", "--max-age", "0"] if args.recheck else []))
    run("build.py")


if __name__ == "__main__":
    main()
