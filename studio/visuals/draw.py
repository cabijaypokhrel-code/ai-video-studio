"""Drawing helpers: fonts, colours, gradients, text layout."""
from __future__ import annotations

import functools
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..config import FONTS

_FONT_FILES = {
    "black": "Inter-Black.otf", "xbold": "Inter-ExtraBold.otf", "bold": "Inter-Bold.otf",
    "semibold": "Inter-SemiBold.otf", "medium": "Inter-Medium.otf",
}
_FALLBACKS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf"]


@functools.lru_cache(maxsize=256)
def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    p = FONTS / _FONT_FILES.get(weight, "Inter-Bold.otf")
    for cand in [p, *map(Path, _FALLBACKS)]:
        try:
            return ImageFont.truetype(str(cand), max(8, int(size)))
        except OSError:
            continue
    return ImageFont.load_default(size=max(8, int(size)))


def hex2rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore


def mix(a, b, t: float):
    a, b = (hex2rgb(a) if isinstance(a, str) else a), (hex2rgb(b) if isinstance(b, str) else b)
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(c, f: float):
    """f<0 darker, f>0 lighter."""
    c = hex2rgb(c) if isinstance(c, str) else c
    return mix(c, (0, 0, 0), -f) if f < 0 else mix(c, (255, 255, 255), f)


def luminance(c) -> float:
    c = hex2rgb(c) if isinstance(c, str) else c
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255


def vgradient(size, top, bottom, mid=None) -> Image.Image:
    w, h = size
    t = np.linspace(0, 1, h)[:, None]
    top, bottom = np.array(hex2rgb(top) if isinstance(top, str) else top, float), \
        np.array(hex2rgb(bottom) if isinstance(bottom, str) else bottom, float)
    if mid is not None:
        mid = np.array(hex2rgb(mid) if isinstance(mid, str) else mid, float)
        col = np.where(t < 0.5, top + (mid - top) * (t * 2), mid + (bottom - mid) * ((t - 0.5) * 2))
    else:
        col = top + (bottom - top) * t
    arr = np.repeat(col[:, None, :], w, axis=1).reshape(h, w, 3)
    return Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGB")


def radial_glow(size, center, radius, color, alpha=160) -> Image.Image:
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt((xx - center[0]) ** 2 + (yy - center[1]) ** 2) / max(1, radius)
    a = (np.clip(1 - d, 0, 1) ** 2 * alpha).astype(np.uint8)
    c = hex2rgb(color) if isinstance(color, str) else color
    img = Image.new("RGBA", size, c + (0,))
    img.putalpha(Image.fromarray(a, "L"))
    return img


def vignette(size, strength=0.55) -> Image.Image:
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 1.414
    a = (np.clip(d - 0.35, 0, 1) / 0.65) ** 1.6 * 255 * strength
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    img.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
    return img


def shadow_of(rgba: Image.Image, blur=18, offset=(0, 14), opacity=110) -> Image.Image:
    a = rgba.split()[-1].point(lambda v: v * opacity // 255)
    pad = blur * 3
    sh = Image.new("RGBA", (rgba.width + pad * 2, rgba.height + pad * 2), (0, 0, 0, 0))
    black = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
    black.putalpha(a)
    sh.paste(black, (pad + offset[0], pad + offset[1]), black)
    return sh.filter(ImageFilter.GaussianBlur(blur)), pad


def wrap(text: str, fnt, max_w: int, draw: ImageDraw.ImageDraw | None = None) -> list[str]:
    draw = draw or ImageDraw.Draw(Image.new("RGB", (8, 8)))
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            test = (cur + " " + word).strip()
            if draw.textlength(test, font=fnt) <= max_w or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return [l for l in lines if l is not None]


def fit_text(text: str, weight: str, max_w: int, max_h: int, start: int, min_size: int = 28,
             line_spacing: float = 1.08):
    size = start
    while size >= min_size:
        f = font(weight, size)
        lines = wrap(text, f, max_w)
        h = len(lines) * size * line_spacing
        widest = max((f.getlength(l) for l in lines), default=0)
        if h <= max_h and widest <= max_w:
            return f, lines, size
        size = int(size * 0.92)
    f = font(weight, min_size)
    return f, wrap(text, f, max_w), min_size


def text_block(text: str, weight: str, size_hint: int, max_w: int, max_h: int, fill=(255, 255, 255),
               stroke=0, stroke_fill=(0, 0, 0), align="center", line_spacing=1.08, shadow=True,
               highlight: dict[int, tuple] | None = None) -> Image.Image:
    """Render (wrapped, auto-fitted) text to a tight RGBA image."""
    f, lines, size = fit_text(text, weight, max_w, max_h, size_hint, line_spacing=line_spacing)
    lh = int(size * line_spacing)
    widths = [int(f.getlength(l)) for l in lines]
    W = max(widths, default=1) + stroke * 2 + 24
    H = lh * len(lines) + stroke * 2 + int(size * 0.35) + 12
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = stroke + 6
    for line, lw in zip(lines, widths):
        x = {"center": (W - lw) // 2, "left": stroke + 12, "right": W - lw - stroke - 12}[align]
        d.text((x, y), line, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        y += lh
    if shadow:
        sh, pad = shadow_of(img, blur=max(4, size // 14), offset=(0, max(2, size // 18)), opacity=150)
        out = Image.new("RGBA", sh.size, (0, 0, 0, 0))
        out.alpha_composite(sh)
        out.alpha_composite(img, (pad, pad))
        return out
    return img


def supersample(draw_fn, size, scale=2, mode="RGBA") -> Image.Image:
    """Run draw_fn(draw, img, s) on a canvas `scale` times larger then downsample (anti-aliasing)."""
    big = Image.new(mode, (size[0] * scale, size[1] * scale), (0, 0, 0, 0) if mode == "RGBA" else (0, 0, 0))
    draw_fn(ImageDraw.Draw(big), big, scale)
    return big.resize(size, Image.LANCZOS)


def paste_center(base: Image.Image, im: Image.Image, cx: float, cy: float, opacity: float = 1.0):
    if opacity <= 0.01:
        return
    if opacity < 0.99:
        im = im.copy()
        im.putalpha(im.split()[-1].point(lambda v: int(v * opacity)))
    _safe_composite(base, im, int(cx - im.width / 2), int(cy - im.height / 2))


def _safe_composite(base: Image.Image, im: Image.Image, x: int, y: int):
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(base.width, x + im.width), min(base.height, y + im.height)
    if x1 <= x0 or y1 <= y0:
        return
    crop = im.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    base.alpha_composite(crop, (x0, y0))


def composite_at(base: Image.Image, im: Image.Image, x: int, y: int):
    _safe_composite(base, im, int(x), int(y))


def ease_out_back(t: float, s: float = 1.70158) -> float:
    t = min(1.0, max(0.0, t)) - 1
    return t * t * ((s + 1) * t + s) + 1


def ease_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 3 * t * t - 2 * t * t * t
