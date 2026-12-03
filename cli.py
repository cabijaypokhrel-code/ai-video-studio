"""Command-line entry point.

    python cli.py "A funny cat working in an office"
    python cli.py "The history of Bitcoin" --duration 60 --format youtube
"""
import argparse
import json
import logging
import sys

from studio.pipeline import generate


def main():
    ap = argparse.ArgumentParser(description="Universal AI Video Generator")
    ap.add_argument("topic", nargs="+")
    ap.add_argument("--duration", type=float, default=None, help="seconds (default: automatic)")
    ap.add_argument("--format", choices=["auto", "shorts", "youtube"], default="auto")
    ap.add_argument("--category", default="auto")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--visuals", choices=["auto", "procedural"], default="auto",
                    help="auto = free AI images (internet) with cartoon fallback; procedural = cartoon only")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    r = generate(" ".join(a.topic), a.duration, None if a.format == "auto" else a.format,
                 None if a.category == "auto" else a.category, workers=a.workers, visuals=a.visuals)
    print(json.dumps({"ok": r.ok, "video": r.video, "folder": r.folder, "seconds": round(r.seconds, 1),
                      "title": r.metadata.get("title"), "error": r.error,
                      "failed_checks": [c for c in r.qc.get("checks", []) if not c["ok"]]}, indent=1))
    sys.exit(0 if r.ok else 1)


if __name__ == "__main__":
    main()
