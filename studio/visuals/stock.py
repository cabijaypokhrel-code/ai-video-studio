"""Real stock video clips from Pixabay or Pexels (both free; each needs a free API key:
https://pixabay.com/api/docs/  or  https://www.pexels.com/api/). Each scene gets a matching clip, which is cropped to
the video format, looped/trimmed to the scene length and decoded frame by frame
under the captions and graphics."""
from __future__ import annotations

import json
import logging
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

from .. import keys

log = logging.getLogger(__name__)


def ffmpeg_bin() -> str:  # imported lazily: compositor imports the scene renderer, which imports this module
    from ..render.compositor import ffmpeg_bin as f
    return f()

API = "https://api.pexels.com/videos/search"

VISUAL_NOUNS = [
    "stock market", "wall street", "first date", "coffee shop", "city lights", "rainy window",
    "coffee", "cafe", "rain", "beach", "sunset", "sunrise", "city", "night", "office", "laptop", "computer",
    "money", "cash", "bitcoin", "crypto", "phone", "book", "car", "road", "mountain", "mountains", "ocean",
    "sea", "forest", "crowd", "dog", "cat", "robot", "food", "pizza", "restaurant", "kitchen", "street",
    "skyline", "chart", "trading", "bank", "school", "classroom", "students", "teacher", "doctor", "hospital",
    "airplane", "airport", "train", "hiking", "running", "gym", "workout", "celebration", "party", "wedding",
    "flowers", "rose", "hug", "kiss", "dancing", "music", "guitar", "space", "earth", "planet", "stars",
    "galaxy", "technology", "server", "code", "factory", "farm", "village", "temple", "river", "lake", "snow",
    "desert", "fire", "storm", "lightning", "clock", "gold", "coins", "newspaper", "news", "microphone",
    "camera", "door", "window", "accountant", "spreadsheet", "meeting", "boss", "typing", "keyboard",
    "nepal", "himalaya", "kathmandu", "taxes", "invoice", "graph", "network", "blockchain", "data",
]
PLACE = {"office": "office", "city": "city street", "space": "space stars", "nature": "nature", "mountains":
         "mountains", "home": "cozy home", "newsroom": "news studio", "classroom": "classroom", "studio": "abstract",
         "market": "stock market", "lab": "technology", "night": "city night", "beach": "beach", "museum": "museum"}
MOOD = {"happy": "happy", "sad": "sad", "surprised": "surprised", "angry": "angry", "smug": "confident",
        "sleepy": "tired", "thinking": "thinking", "scared": "worried", "neutral": ""}
CATEGORY_FALLBACK = {"romance": "romantic couple", "comedy": "funny people", "finance": "business money",
                     "news": "news city", "motivation": "success sunrise", "history": "old city",
                     "tech": "technology", "travel": "travel landscape", "story": "cinematic city",
                     "cinematic": "cinematic landscape", "facts": "science", "explainer": "abstract background",
                     "cartoon": "colorful"}


PIXABAY = "https://pixabay.com/api/videos/"


def api_key() -> str:
    return keys.get("PEXELS_API_KEY")


def pixabay_key() -> str:
    return keys.get("PIXABAY_API_KEY")


def available() -> bool:
    return bool(api_key() or pixabay_key())


def _search_pixabay(query: str) -> list[dict]:
    """Pixabay results converted to the Pexels-like shape used below."""
    url = PIXABAY + "?" + urllib.parse.urlencode({"key": pixabay_key(), "q": query[:100], "per_page": 20,
                                                  "safesearch": "true"})
    req = urllib.request.Request(url, headers={"User-Agent": "ai-video-studio/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        hits = json.loads(r.read().decode("utf-8")).get("hits", [])
    out = []
    for h in hits:
        files = [{"file_type": "video/mp4", "link": f.get("url"), "width": f.get("width") or 0,
                  "height": f.get("height") or 0} for f in (h.get("videos") or {}).values() if f.get("url")]
        out.append({"id": f"pixabay-{h.get('id')}", "duration": h.get("duration") or 0, "video_files": files,
                    "user": {"name": h.get("user", "")}, "source": "Pixabay"})
    return out


def scene_queries(plan, scene) -> list[str]:
    """Search phrases from most to least specific."""
    v = scene.visual
    chars = [c for c in plan.characters if c.id in v.characters]
    humans = [c for c in chars if c.kind == "human"]
    animal = next((c.kind for c in chars if c.kind in ("cat", "dog", "robot")), "")
    if plan.category == "romance" and len(humans) >= 2:
        who = "couple"
    elif len(humans) >= 2:
        who = "people"
    elif humans:
        who = "person"
    else:
        who = animal
    text = f"{v.image_prompt} {scene.narration} {v.text} {' '.join(v.props)}".lower()
    nouns = []
    for n in VISUAL_NOUNS:
        if re.search(rf"\b{re.escape(n)}\b", text) and not any(n in x for x in nouns):
            nouns.append(n)
    place = PLACE.get(v.setting, "")
    mood = MOOD.get(v.expression, "") if who else ""
    q = []
    if who and nouns:
        q.append(f"{who} {nouns[0]}")
    if nouns:
        q.append(" ".join(nouns[:2]))
    if who and place:
        q.append(f"{mood} {who} {place}".strip())
    if place:
        q.append(place)
    q.append(CATEGORY_FALLBACK.get(plan.category, "cinematic"))
    out = []
    for x in q:
        x = " ".join(x.split())
        if x and x not in out:
            out.append(x)
    return out


def _search(query: str, orientation: str) -> list[dict]:
    if not api_key():
        return _search_pixabay(query)
    url = API + "?" + urllib.parse.urlencode({"query": query, "orientation": orientation, "per_page": 15,
                                              "size": "medium"})
    req = urllib.request.Request(url, headers={"Authorization": api_key(), "User-Agent": "ai-video-studio/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8")).get("videos", [])


def _best_file(video: dict, portrait: bool) -> dict | None:
    files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("link")]
    if not files:
        return None
    target = 1920 if portrait else 1080  # long edge for portrait, height for landscape

    def score(f):
        h = f.get("height") or 0
        w = f.get("width") or 0
        edge = max(w, h) if portrait else h  # portrait output is cropped from the long edge
        too_small = edge < target * 0.6
        return (too_small, abs(edge - target), w * h)
    return sorted(files, key=score)[0]


def find_clip(plan, scene, portrait: bool, used: set[int], out: Path) -> str:
    """Search, pick an unused clip and download it. Returns a description of the clip."""
    orientation = "portrait" if portrait else "landscape"
    for q in scene_queries(plan, scene):
        try:
            videos = _search(q, orientation)
        except Exception as e:
            raise RuntimeError(f"Pexels search failed: {e}") from e
        for v in videos:
            if v.get("id") in used or (v.get("duration") or 0) < 3:
                continue
            f = _best_file(v, portrait)
            if not f:
                continue
            req = urllib.request.Request(f["link"], headers={"User-Agent": "ai-video-studio/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r, open(out, "wb") as fh:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
            used.add(v["id"])
            return f"{q} ({v.get('source', 'Pexels')} #{v['id']} by {v.get('user', {}).get('name', '')})"
    raise RuntimeError("no matching clip")


def normalize(src: str, dst: str, size: tuple[int, int], fps: int, seconds: float) -> str:
    """Crop to the frame size, set fps, loop if too short, trim to the scene length."""
    w, h = size
    cmd = [ffmpeg_bin(), "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", src, "-t", f"{seconds + 0.6:.2f}",
           "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},setsar=1",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-g", str(fps), "-pix_fmt", "yuv420p", dst]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"clip normalise failed: {r.stderr[-300:]}")
    return dst


class ClipReader:
    """Sequential frame reader for a normalised clip; reopens (seeks) when frames are requested out of order."""

    def __init__(self, path: str, size: tuple[int, int], fps: int):
        self.path, self.size, self.fps = path, size, fps
        self.proc = None
        self.next = -1
        self.last: Image.Image | None = None

    def _open(self, idx: int):
        self.close()
        w, h = self.size
        self.proc = subprocess.Popen([ffmpeg_bin(), "-loglevel", "error", "-ss", f"{idx / self.fps:.3f}", "-i",
                                      self.path, "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,"
                                      f"crop={w}:{h},fps={self.fps}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.next = idx

    def frame(self, t: float) -> Image.Image:
        idx = max(0, int(round(t * self.fps)))
        if self.proc is None or idx != self.next:
            if self.last is not None and idx == self.next - 1:
                return self.last
            self._open(idx)
        n = self.size[0] * self.size[1] * 3
        data = self.proc.stdout.read(n) if self.proc else b""
        if len(data) < n:  # past the end: hold the last frame
            return self.last if self.last is not None else Image.new("RGB", self.size)
        self.next = idx + 1
        self.last = Image.frombytes("RGB", self.size, data)
        return self.last

    def close(self):
        if self.proc:
            try:
                self.proc.kill()
            except Exception:
                pass
            self.proc = None

    def __del__(self):
        self.close()
