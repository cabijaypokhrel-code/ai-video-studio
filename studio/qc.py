"""Quality control on the exported file (ffprobe/ffmpeg based)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess

from .render.compositor import ffmpeg_bin
from .subtitles import Cue


def _ffprobe() -> str:
    exe = shutil.which("ffprobe")
    if exe:
        return exe
    ff = ffmpeg_bin()
    cand = ff.replace("ffmpeg", "ffprobe")
    return cand if shutil.which(cand) or cand != ff else "ffprobe"


def probe(path: str) -> dict:
    r = subprocess.run([_ffprobe(), "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


def check(path: str, size: tuple[int, int], fps: int, target: float, expected: float, cues: list[Cue]) -> dict:
    checks: list[dict] = []

    def add(name, ok, detail, severity="error"):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "severity": severity})

    try:
        info = probe(path)
    except Exception as e:
        add("file readable", False, str(e))
        return {"passed": False, "checks": checks}
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    add("video stream", v is not None, v["codec_name"] if v else "missing")
    add("audio stream", a is not None, a["codec_name"] if a else "missing")
    if v:
        add("resolution", (int(v["width"]), int(v["height"])) == tuple(size), f"{v['width']}x{v['height']}")
        ar = int(v["width"]) / int(v["height"])
        add("aspect ratio", abs(ar - size[0] / size[1]) < 0.01, f"{ar:.4f}")
        num, den = (int(x) for x in v.get("r_frame_rate", "0/1").split("/"))
        add("frame rate", abs(num / max(den, 1) - fps) < 0.1, f"{num / max(den, 1):.2f} fps")
        add("pixel format", v.get("pix_fmt") == "yuv420p", v.get("pix_fmt"), "warning")
    dur = float(info["format"].get("duration", 0))
    add("duration matches render", abs(dur - expected) < 0.25, f"{dur:.2f}s vs {expected:.2f}s")
    add("duration near target", abs(dur - target) <= max(4.0, target * 0.2), f"{dur:.1f}s vs target {target:.0f}s",
        "warning")
    if v and a:
        vd, ad = float(v.get("duration", dur)), float(a.get("duration", dur))
        add("audio/video sync (stream lengths)", abs(vd - ad) < 0.15, f"video {vd:.2f}s / audio {ad:.2f}s")
    # full decode (detects corruption) + black frames + long silences in one pass
    r2 = subprocess.run([ffmpeg_bin(), "-v", "info", "-nostats", "-i", path, "-vf", "blackdetect=d=0.4:pix_th=0.06",
                         "-af", "silencedetect=n=-45dB:d=1.6", "-f", "null", "-"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    errors = [l for l in r2.stderr.splitlines()
              if re.search(r"error|corrupt|invalid data", l, re.I) and "detect" not in l]
    add("decodes without errors", r2.returncode == 0 and not errors, "; ".join(errors[:3]) or "clean")
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r2.stderr)
    add("no black screens", not blacks, ", ".join(f"{float(s):.1f}-{float(e):.1f}s" for s, e in blacks) or "none")
    sil = re.findall(r"silence_start: ([\d.]+)", r2.stderr)
    sil = [float(s) for s in sil if 0.5 < float(s) < dur - 2.5]
    add("no awkward silences", not sil, ", ".join(f"{s:.1f}s" for s in sil) or "none", "warning")
    # subtitles
    bad = []
    for i, c in enumerate(cues):
        if c.end <= c.start:
            bad.append(f"#{i + 1} non-positive")
        if i and c.start < cues[i - 1].end - 1e-3:
            bad.append(f"#{i + 1} overlaps")
        if c.end > dur + 0.5:
            bad.append(f"#{i + 1} after end")
    add("subtitle timing", not bad and len(cues) > 0, ", ".join(bad[:5]) or f"{len(cues)} cues ok")
    passed = all(c["ok"] for c in checks if c["severity"] == "error")
    return {"passed": passed, "duration": dur, "checks": checks}
