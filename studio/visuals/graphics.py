"""Animated motion-graphics cards: title, quote, stat, list item, chart, timeline,
news lower-third. Each function draws onto an RGBA frame for local time t
(seconds into the scene) so the elements animate in."""
from __future__ import annotations

import re
from functools import lru_cache

from PIL import Image, ImageDraw

from .draw import (composite_at, ease_out, ease_out_back, font, hex2rgb, luminance, paste_center,
                   shade, text_block)


def _card(w, h, fill, radius, outline=None, alpha=235):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=fill + (alpha,),
                        outline=outline, width=max(2, w // 200) if outline else 0)
    return im


def _scaled(im: Image.Image, k: float) -> Image.Image:
    if abs(k - 1) < 0.01:
        return im
    k = max(0.02, k)
    return im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.BILINEAR)


@lru_cache(maxsize=64)
def _title_img(text, sub, W, H, accent, dark):
    fg = (255, 255, 255)
    t = text_block(text, "black", int(W * 0.11), int(W * 0.84), int(H * 0.3), fill=fg, stroke=max(3, W // 180),
                   stroke_fill=(15, 15, 25))
    s = None
    if sub:
        f = font("xbold", int(W * 0.038))
        tw = int(f.getlength(sub.upper())) + int(W * 0.06)
        s = Image.new("RGBA", (tw, int(W * 0.075)), (0, 0, 0, 0))
        d = ImageDraw.Draw(s)
        d.rounded_rectangle([0, 0, tw - 1, s.height - 1], radius=s.height // 2, fill=hex2rgb(accent) + (255,))
        tc = (15, 15, 25) if luminance(accent) > 0.6 else (255, 255, 255)
        d.text((tw / 2, s.height / 2), sub.upper(), font=f, fill=tc, anchor="mm")
    return t, s


def title(frame, t, text, sub, accent, dark):
    W, H = frame.size
    ti, si = _title_img(text, sub, W, H, accent, dark)
    k = 0.7 + 0.3 * ease_out_back(t / 0.4)  # visible from frame 0 (platform previews)
    cy = H * (0.4 if H > W else 0.45)
    # accent bar behind
    d = ImageDraw.Draw(frame)
    bw = int(W * 0.5 * ease_out((t - 0.2) / 0.5))
    if bw > 2:
        d.rounded_rectangle([W / 2 - bw / 2, cy + ti.height / 2 + W * 0.01, W / 2 + bw / 2, cy + ti.height / 2 + W * 0.025],
                            radius=W * 0.01, fill=hex2rgb(accent))
    paste_center(frame, _scaled(ti, k), W / 2, cy, opacity=min(1, 0.65 + t / 0.25))
    if si:
        ks = ease_out_back((t - 0.35) / 0.4)
        if ks > 0.02:
            paste_center(frame, _scaled(si, ks), W / 2, cy - ti.height / 2 - si.height * 0.8)


@lru_cache(maxsize=64)
def _quote_img(text, W, H, accent):
    q = text_block(text, "xbold", int(W * 0.085), int(W * 0.8), int(H * 0.36), fill=(255, 255, 255), line_spacing=1.15)
    return q


def quote(frame, t, text, accent):
    W, H = frame.size
    q = _quote_img(text, W, H, accent)
    cy = H * 0.42
    d = ImageDraw.Draw(frame)
    f = font("black", int(W * 0.3))
    a = int(255 * min(1, t / 0.4))
    d.text((W * 0.12, cy - q.height / 2 - W * 0.05), "“", font=f, fill=hex2rgb(accent) + (a,), anchor="lm")
    # reveal line by line via a vertical wipe
    p = ease_out(t / 1.2)
    h = int(q.height * p)
    if h > 2:
        composite_at(frame, q.crop((0, 0, q.width, h)), W / 2 - q.width / 2, cy - q.height / 2)


def _num(text):
    m = re.search(r"(-?\d[\d,]*\.?\d*)", text)
    return m


def stat(frame, t, text, sub, accent):
    W, H = frame.size
    m = _num(text)
    shown = text
    is_year = bool(m and re.fullmatch(r"(1[5-9]|20)\d\d", m.group(1)))
    if m and not is_year:  # count-up animation for numbers (years stay as they are)
        raw = m.group(1).replace(",", "")
        try:
            v = float(raw)
            p = ease_out(t / 1.0)
            cur = v * p
            dec = len(raw.split(".")[1]) if "." in raw else 0
            s = f"{cur:,.{dec}f}" if "," in m.group(1) or abs(v) >= 10000 else f"{cur:.{dec}f}"
            shown = text[:m.start(1)] + s + text[m.end(1):]
        except ValueError:
            pass
    big = text_block(shown, "black", int(W * 0.24), int(W * 0.9), int(H * 0.22), fill=hex2rgb(accent),
                     stroke=max(4, W // 140), stroke_fill=(15, 15, 25))
    k = ease_out_back(t / 0.45)
    cy = H * 0.38
    paste_center(frame, _scaled(big, k), W / 2, cy)
    if sub:
        s = text_block(sub, "xbold", int(W * 0.06), int(W * 0.8), int(H * 0.12), fill=(255, 255, 255),
                       stroke=max(2, W // 300), stroke_fill=(15, 15, 25))
        paste_center(frame, s, W / 2, cy + big.height / 2 + s.height * 0.4, opacity=min(1, max(0, (t - 0.3) / 0.3)))


@lru_cache(maxsize=64)
def _list_img(text, badge, W, H, accent, card):
    cw = int(W * 0.86)
    tb = text_block(text, "black", int(W * 0.075), int(cw * 0.72), int(H * 0.2), fill=(20, 20, 30), shadow=False)
    ch = max(tb.height + int(W * 0.08), int(W * 0.22))
    c = _card(cw, ch, card, int(W * 0.04))
    bd = int(ch * 0.72)
    b = Image.new("RGBA", (bd, bd), (0, 0, 0, 0))
    db = ImageDraw.Draw(b)
    db.ellipse([0, 0, bd - 1, bd - 1], fill=hex2rgb(accent))
    tc = (15, 15, 25) if luminance(accent) > 0.6 else (255, 255, 255)
    db.text((bd / 2, bd / 2), badge, font=font("black", int(bd * (0.42 if len(badge) < 3 else 0.32))), fill=tc, anchor="mm")
    c.alpha_composite(b, (int(W * 0.03), (ch - bd) // 2))
    c.alpha_composite(tb, (int(W * 0.03) + bd + int(W * 0.03), (ch - tb.height) // 2))
    return c


def list_item(frame, t, text, badge, accent):
    W, H = frame.size
    badge = (badge or "").replace("Engine ", "").replace("Idea ", "").replace("Tip ", "") or "•"
    im = _list_img(text, badge[:4], W, H, accent, (255, 255, 255))
    p = ease_out(t / 0.45)
    x = W / 2 + (1 - p) * W
    paste_center(frame, im, x, H * (0.36 if H > W else 0.42))


def chart(frame, t, title_text, sub, data, accent, dark):
    W, H = frame.size
    portrait = H > W
    cw, ch = int(W * 0.88), int(H * (0.42 if portrait else 0.62))
    x0, y0 = (W - cw) / 2, H * (0.16 if portrait else 0.17)
    card = _card(cw, ch, (255, 255, 255), int(W * 0.03), alpha=240)
    frame.alpha_composite(card, (int(x0), int(y0)))
    d = ImageDraw.Draw(frame)
    pad = cw * 0.07
    d.text((x0 + pad, y0 + pad * 0.6), title_text, font=font("black", int(W * (0.05 if portrait else 0.032))), fill=(20, 20, 30))
    if sub:
        d.text((x0 + pad, y0 + pad * 0.6 + W * (0.065 if portrait else 0.04)), sub,
               font=font("semibold", int(W * (0.032 if portrait else 0.02))), fill=(110, 116, 130))
    vals = [d_.get("value", 0) for d_ in data] or [1]
    vmax = max(max(vals), 1e-9)
    gx0, gx1 = x0 + pad, x0 + cw - pad
    gy0, gy1 = y0 + ch * 0.3, y0 + ch - pad * 1.1
    for i in range(5):
        y = gy1 - (gy1 - gy0) * i / 4
        d.line([(gx0, y), (gx1, y)], fill=(225, 228, 235), width=2)
    n = len(vals)
    slot = (gx1 - gx0) / n
    acc = hex2rgb(accent)
    lf = font("bold", int(W * (0.03 if portrait else 0.018)))
    vf = font("black", int(W * (0.032 if portrait else 0.02)))
    for i, (v, item) in enumerate(zip(vals, data)):
        p = ease_out((t - 0.15 - i * 0.12) / 0.6)
        bh = (gy1 - gy0) * (v / vmax) * max(0, p)
        bx = gx0 + slot * i + slot * 0.18
        col = acc if i == n - 1 else shade(acc, 0.35)
        if bh > 1:
            d.rounded_rectangle([bx, gy1 - bh, bx + slot * 0.64, gy1], radius=slot * 0.08, fill=col)
        d.text((bx + slot * 0.32, gy1 + W * 0.012), str(item.get("label", ""))[:10], font=lf, fill=(80, 86, 100), anchor="mt")
        if p > 0.6:
            lab = f"{v:,.0f}" if abs(v) >= 100 else f"{v:g}"
            d.text((bx + slot * 0.32, gy1 - bh - W * 0.01), lab, font=vf, fill=(20, 20, 30), anchor="mb")


def timeline(frame, t, title_text, data, accent):
    W, H = frame.size
    d = ImageDraw.Draw(frame)
    items = data or [{"label": "Then"}, {"label": "Now"}]
    n = len(items)
    portrait = H > W
    acc = hex2rgb(accent)
    tb = text_block(title_text, "black", int(W * 0.08), int(W * 0.85), int(H * 0.12))
    paste_center(frame, tb, W / 2, H * 0.14)
    if portrait:
        x, ya, yb = W * 0.22, H * 0.25, H * 0.62
        p = ease_out(t / 1.2)
        d.line([(x, ya), (x, ya + (yb - ya) * p)], fill=(255, 255, 255), width=int(W * 0.012))
        for i, it in enumerate(items):
            y = ya + (yb - ya) * (i / max(1, n - 1))
            k = ease_out_back((t - 0.2 - i * 0.3) / 0.4)
            if k <= 0.02:
                continue
            r = W * 0.035 * k
            d.ellipse([x - r, y - r, x + r, y + r], fill=acc, outline=(255, 255, 255), width=int(W * 0.006))
            d.text((x + W * 0.07, y - W * 0.03), str(it.get("label", "")), font=font("black", int(W * 0.055)), fill=(255, 255, 255),
                   stroke_width=3, stroke_fill=(15, 15, 25))
            if it.get("text"):
                d.text((x + W * 0.07, y + W * 0.035), str(it["text"]), font=font("semibold", int(W * 0.04)), fill=(230, 230, 240),
                       stroke_width=2, stroke_fill=(15, 15, 25))
    else:
        y, xa, xb = H * 0.48, W * 0.1, W * 0.9
        p = ease_out(t / 1.2)
        d.line([(xa, y), (xa + (xb - xa) * p, y)], fill=(255, 255, 255), width=int(H * 0.012))
        for i, it in enumerate(items):
            x = xa + (xb - xa) * (i / max(1, n - 1))
            k = ease_out_back((t - 0.2 - i * 0.3) / 0.4)
            if k <= 0.02:
                continue
            r = H * 0.03 * k
            d.ellipse([x - r, y - r, x + r, y + r], fill=acc, outline=(255, 255, 255), width=4)
            d.text((x, y - H * 0.06), str(it.get("label", "")), font=font("black", int(H * 0.045)), fill=(255, 255, 255),
                   anchor="mb", stroke_width=3, stroke_fill=(15, 15, 25))
            if it.get("text"):
                d.text((x, y + H * 0.06), str(it["text"]), font=font("semibold", int(H * 0.032)), fill=(230, 230, 240),
                       anchor="mt", stroke_width=2, stroke_fill=(15, 15, 25))


def news_lower_third(frame, t, headline, tag, accent, live=True):
    W, H = frame.size
    portrait = H > W
    p = ease_out(t / 0.4)
    bar_h = int(H * (0.085 if portrait else 0.12))
    y = int(H * (0.72 if portrait else 0.7))
    x_off = int((1 - p) * -W)
    d = ImageDraw.Draw(frame)
    red = hex2rgb(accent)
    tag_txt = (tag or "BREAKING").upper()[:22]
    tf = font("black", int(bar_h * 0.3))
    tagw = int(tf.getlength(tag_txt) + W * 0.05)
    d.rectangle([x_off, y - bar_h * 0.45, x_off + tagw, y], fill=red)
    d.text((x_off + W * 0.025, y - bar_h * 0.225), tag_txt, font=tf, fill=(255, 255, 255), anchor="lm")
    d.rectangle([x_off, y, x_off + W, y + bar_h], fill=(255, 255, 255))
    f = font("black", int(bar_h * (0.36 if portrait else 0.42)))
    txt = headline.upper()
    while f.getlength(txt) > W * 0.92 and f.size > 18:
        f = font("black", int(f.size * 0.92))
    d.text((x_off + W * 0.03, y + bar_h / 2), txt, font=f, fill=(15, 20, 40), anchor="lm")
    if live:
        lw_ = int(W * (0.16 if portrait else 0.08))
        lx, ly = W - lw_ - W * 0.04, H * (0.14 if portrait else 0.06)
        d.rounded_rectangle([lx, ly, lx + lw_, ly + lw_ * 0.4], radius=lw_ * 0.08, fill=red)
        if int(t * 2) % 2 == 0:
            d.ellipse([lx + lw_ * 0.1, ly + lw_ * 0.13, lx + lw_ * 0.24, ly + lw_ * 0.27], fill=(255, 255, 255))
        d.text((lx + lw_ * 0.62, ly + lw_ * 0.2), "LIVE", font=font("black", int(lw_ * 0.22)), fill=(255, 255, 255), anchor="mm")


def sticker(text: str, W: int, accent: str, tilt: float = -4) -> Image.Image:
    """A punchy on-screen text sticker (e.g. 'PLOT TWIST')."""
    size = int(W * 0.075)
    f = font("black", size)
    while f.getlength(text) > W * 0.82 and size > W * 0.035:  # shrink long texts to fit the frame
        size = int(size * 0.92)
        f = font("black", size)
    tw = int(f.getlength(text)) + int(W * 0.07)
    th = int(size * 1.6)
    im = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    acc = hex2rgb(accent)
    d.rounded_rectangle([0, 0, tw - 1, th - 1], radius=int(th * 0.22), fill=acc + (255,), outline=(15, 15, 25), width=max(3, W // 220))
    tc = (15, 15, 25) if luminance(accent) > 0.6 else (255, 255, 255)
    d.text((tw / 2, th / 2), text, font=f, fill=tc, anchor="mm")
    return im.rotate(tilt, resample=Image.BICUBIC, expand=True)
