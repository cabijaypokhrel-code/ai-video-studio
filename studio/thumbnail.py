"""Thumbnail generator: renders the most expressive scene in 16:9 (YouTube) and,
for vertical videos, a 9:16 cover, then adds bold title text."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageEnhance

from .models import VideoPlan
from .visuals.draw import hex2rgb, luminance, text_block

EXPRESSIVE = {"surprised": 5, "scared": 5, "smug": 4, "angry": 4, "happy": 3, "thinking": 2}


def best_scene(plan: VideoPlan) -> int:
    best, score = 0, -1
    for s in plan.scenes:
        sc = EXPRESSIVE.get(s.visual.expression, 0) + (3 if s.visual.kind in ("character", "news") and s.visual.characters else 0)
        sc += 1 if s.index < 3 else 0
        if sc > score:
            best, score = s.index, sc
    return best


def decorate(img: Image.Image, text: str, accent: str, portrait: bool) -> Image.Image:
    img = ImageEnhance.Contrast(ImageEnhance.Color(img.convert("RGB")).enhance(1.25)).enhance(1.08).convert("RGBA")
    W, H = img.size
    text = (text or "").upper().strip()
    if not text:
        return img.convert("RGB")
    acc = hex2rgb(accent)
    fill = (255, 230, 0) if luminance(acc) < 0.75 else acc
    tb = text_block(text, "black", int(H * (0.085 if portrait else 0.16)), int(W * (0.88 if portrait else 0.6)),
                    int(H * (0.25 if portrait else 0.55)), fill=fill, stroke=max(6, H // 90), stroke_fill=(0, 0, 0),
                    align="center" if portrait else "left", line_spacing=1.02)
    if portrait:
        x, y = (W - tb.width) // 2, int(H * 0.08)
    else:
        x, y = int(W * 0.03), (H - tb.height) // 2
        band = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(band)
        for i in range(int(W * 0.62)):
            a = int(170 * (1 - i / (W * 0.62)) ** 1.3)
            d.line([(i, 0), (i, H)], fill=(0, 0, 0, a))
        img.alpha_composite(band)
    img.alpha_composite(tb, (x, y))
    d = ImageDraw.Draw(img)
    bw = max(8, H // 70)
    d.rectangle([0, 0, W - 1, H - 1], outline=acc, width=bw)
    return img.convert("RGB")
