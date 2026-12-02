"""Caption chunking, SRT/VTT export and burned-in caption rendering.

Word timings come from sentence-level TTS (exact sentence boundaries) with
syllable-weighted distribution inside each sentence."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw

from .visuals.draw import ease_out_back, font, hex2rgb, paste_center, shadow_of

STYLE_WORDS = {"pop": 3, "bold": 4, "clean": 8, "news": 7, "cinematic": 7}


@dataclass
class Cue:
    start: float
    end: float
    words: list[dict]

    @property
    def text(self) -> str:
        return " ".join(w["w"] for w in self.words)


def build_cues(words: list[dict], style: str) -> list[Cue]:
    maxw = STYLE_WORDS.get(style, 5)
    cues: list[Cue] = []
    cur: list[dict] = []
    for i, w in enumerate(words):
        cur.append(w)
        end_sent = w["w"].endswith((".", "!", "?"))
        soft = w["w"].endswith((",", ";", ":"))
        nxt_gap = (words[i + 1]["start"] - w["end"]) if i + 1 < len(words) else 1
        if len(cur) >= maxw or end_sent or (soft and len(cur) >= maxw // 2) or nxt_gap > 0.35:
            cues.append(Cue(cur[0]["start"], cur[-1]["end"], cur))
            cur = []
    if cur:
        cues.append(Cue(cur[0]["start"], cur[-1]["end"], cur))
    # hold each cue until the next one starts (no flicker), but max +0.6s
    for a, b in zip(cues, cues[1:]):
        a.end = min(b.start, a.end + 0.6)
        if a.end <= a.start:
            a.end = a.start + 0.05
    if cues:
        cues[-1].end += 0.4
    return cues


def _ts(t: float, sep=",") -> str:
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    s = t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d}{sep}{int(round((s - int(s)) * 1000)) % 1000:03d}"


def to_srt(cues: list[Cue]) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        out.append(f"{i}\n{_ts(c.start)} --> {_ts(c.end)}\n{c.text.strip()}\n")
    return "\n".join(out)


def to_vtt(cues: list[Cue]) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{_ts(c.start, '.')} --> {_ts(c.end, '.')}\n{c.text.strip()}\n" for c in cues)


class CaptionRenderer:
    def __init__(self, cues: list[Cue], style: str, size: tuple[int, int], accent: str):
        self.cues, self.style, self.W, self.H = cues, style, size[0], size[1]
        self.accent = hex2rgb(accent)
        self.portrait = self.H > self.W
        self._i = 0

    def _find(self, t):
        # cues are sorted; keep a moving cursor for speed
        while self._i > 0 and self.cues[self._i].start > t:
            self._i -= 1
        while self._i < len(self.cues) - 1 and self.cues[self._i].end <= t:
            self._i += 1
        c = self.cues[self._i] if self.cues else None
        return (self._i, c) if c and c.start <= t < c.end else (None, None)

    @lru_cache(maxsize=512)
    def _img(self, idx: int, active: int) -> Image.Image:
        c = self.cues[idx]
        st = self.style
        upper = st in ("pop", "bold")
        words = [w["w"].upper() if upper else w["w"] for w in c.words]
        W = self.W
        if self.portrait:  # fraction of width
            size = int(W * {"pop": 0.085, "bold": 0.08, "clean": 0.06, "news": 0.056, "cinematic": 0.06}[st])
        else:              # fraction of height
            size = int(self.H * {"pop": 0.075, "bold": 0.07, "clean": 0.056, "news": 0.054, "cinematic": 0.056}[st])
        weight = {"pop": "black", "bold": "black", "clean": "bold", "news": "bold", "cinematic": "semibold"}[st]
        f = font(weight, size)
        maxw = W * (0.86 if self.portrait else 0.7)
        lines, cur = [], []
        for i, w in enumerate(words):
            test = " ".join([x for _, x in cur] + [w])
            if cur and f.getlength(test) > maxw:
                lines.append(cur)
                cur = []
            cur.append((i, w))
        if cur:
            lines.append(cur)
        lh = int(size * 1.18)
        stroke = max(3, size // 9) if st in ("pop", "bold") else max(2, size // 14)
        widths = [f.getlength(" ".join(w for _, w in ln)) for ln in lines]
        iw, ih = int(max(widths) + stroke * 2 + size), int(lh * len(lines) + stroke * 2 + size * 0.5)
        img = Image.new("RGBA", (iw, ih), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        if st in ("clean", "news", "cinematic"):
            box_a = {"clean": 150, "news": 200, "cinematic": 0}[st]
            if box_a:
                d.rounded_rectangle([size * 0.15, 0, iw - size * 0.15, ih - 1], radius=size * 0.3,
                                    fill=(10, 12, 22, box_a))
        y = stroke + size * 0.2
        for ln, lw in zip(lines, widths):
            x = (iw - lw) / 2
            for i, w in ln:
                is_active = i == active
                if st == "pop":
                    fill = (255, 230, 0) if is_active else (255, 255, 255)
                elif st == "bold":
                    fill = self.accent if is_active else (255, 255, 255)
                else:
                    fill = (255, 255, 255) if (is_active or st != "clean") else (235, 235, 240)
                if st == "pop" and is_active:
                    pw = f.getlength(w)
                    d.rounded_rectangle([x - size * 0.12, y - size * 0.05, x + pw + size * 0.12, y + size * 1.12],
                                        radius=size * 0.18, fill=(20, 20, 30, 230))
                d.text((x, y), w, font=f, fill=fill, stroke_width=stroke if st in ("pop", "bold", "cinematic") else 0,
                       stroke_fill=(0, 0, 0))
                x += f.getlength(w + " ")
            y += lh
        if st in ("pop", "bold", "cinematic"):
            sh, pad = shadow_of(img, blur=max(4, size // 10), offset=(0, size // 14), opacity=140)
            out = Image.new("RGBA", sh.size, (0, 0, 0, 0))
            out.alpha_composite(sh)
            out.alpha_composite(img, (pad, pad))
            return out
        return img

    def draw(self, frame: Image.Image, t: float, y_frac: float | None = None):
        idx, c = self._find(t)
        if c is None:
            return
        active = 0
        for i, w in enumerate(c.words):
            if w["start"] <= t:
                active = i
        im = self._img(idx, active)
        if self.style == "pop":  # pop-in at the start of each cue
            k = ease_out_back((t - c.start) / 0.18) * 0.15 + 0.85 if t - c.start < 0.18 else 1.0
            if k != 1.0:
                im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.BILINEAR)
        if y_frac is None:
            y_frac = {"news": 0.63, "cinematic": 0.8}.get(self.style, 0.775) if self.portrait else \
                {"news": 0.6}.get(self.style, 0.87)
        paste_center(frame, im, self.W / 2, self.H * y_frac)
