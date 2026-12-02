"""Procedurally painted environments. Each returns a background (RGB) plus an
optional foreground layer (RGBA, e.g. a desk in front of characters) and the
y position (fraction of height) where characters' feet/desk line sits."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFilter

from .draw import hex2rgb, mix, radial_glow, shade, vgradient


@dataclass
class Stage:
    bg: Image.Image
    fg: Image.Image | None
    floor_y: float        # fraction of height where characters stand (feet)
    desk_y: float | None  # fraction of height of a desk top (characters appear seated behind it)
    dark: bool            # whether the scene is dark (for contrasting text)


def _skyline(d, W, base_y, rnd, color, window=None, n=14, hmin=0.08, hmax=0.3, H=1):
    x = -20
    while x < W:
        bw = rnd.randint(int(W * 0.06), int(W * 0.14))
        bh = int(H * rnd.uniform(hmin, hmax))
        d.rectangle([x, base_y - bh, x + bw, base_y], fill=color)
        if rnd.random() < 0.3:
            d.rectangle([x + bw * 0.4, base_y - bh - H * 0.03, x + bw * 0.5, base_y - bh], fill=color)
        if window:
            ws = max(6, int(W * 0.012))
            for wy in range(int(base_y - bh + ws * 2), int(base_y - ws), ws * 3):
                for wx in range(int(x + ws), int(x + bw - ws), ws * 2 + ws // 2):
                    if rnd.random() < 0.45:
                        d.rectangle([wx, wy, wx + ws, wy + ws * 1.4], fill=window)
        x += bw + rnd.randint(2, int(W * 0.02))


def _hills(d, W, H, y0, amp, color, phase, freq=1.0):
    pts = [(0, H)]
    for i in range(0, W + 20, 20):
        y = y0 + math.sin(i / W * math.pi * 2 * freq + phase) * amp + math.sin(i / W * 9 + phase * 2) * amp * 0.25
        pts.append((i, y))
    pts.append((W, H))
    d.polygon(pts, fill=color)


def _mountains(d, W, H, base, peak_h, color, snow, rnd, n=5):
    xs = sorted(rnd.uniform(-0.1, 1.1) * W for _ in range(n))
    for x in xs:
        h = peak_h * rnd.uniform(0.6, 1.0)
        w = W * rnd.uniform(0.35, 0.6)
        top = (x, base - h)
        d.polygon([(x - w / 2, base), top, (x + w / 2, base)], fill=color)
        if snow:
            s = 0.28
            d.polygon([(x - w / 2 * s, base - h * (1 - s)), top, (x + w / 2 * s, base - h * (1 - s)),
                       (x + w * 0.05, base - h * (1 - s * 0.7)), (x - w * 0.06, base - h * (1 - s * 0.85))],
                      fill=snow)


def _cloud(d, cx, cy, r, color):
    for dx, dy, rr in ((-1.1, 0.2, 0.8), (0, 0, 1.0), (1.1, 0.2, 0.75), (0.5, -0.5, 0.75), (-0.5, -0.4, 0.7)):
        d.ellipse([cx + dx * r - rr * r, cy + dy * r - rr * r, cx + dx * r + rr * r, cy + dy * r + rr * r], fill=color)


def _plant(d, x, y, s, pot=(196, 98, 60), leaf=(52, 168, 83)):
    d.polygon([(x - s * 0.5, y - s * 0.7), (x + s * 0.5, y - s * 0.7), (x + s * 0.38, y), (x - s * 0.38, y)], fill=pot)
    for ang in (-60, -30, 0, 30, 60, -45, 45):
        a = math.radians(ang - 90)
        lx, ly = x + math.cos(a) * s * 0.9, y - s * 0.7 + math.sin(a) * s * 1.1
        d.ellipse([lx - s * 0.22, ly - s * 0.35, lx + s * 0.22, ly + s * 0.35], fill=leaf)


def _desk(W, H, top_y, color, front, accent=None) -> Image.Image:
    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(fg)
    d.rectangle([0, top_y, W, top_y + H * 0.018], fill=shade(color, 0.15))
    d.rectangle([0, top_y + H * 0.018, W, H], fill=front)
    d.rectangle([0, top_y + H * 0.018, W, top_y + H * 0.03], fill=shade(front, -0.25))
    if accent:
        d.rectangle([0, top_y + H * 0.07, W, top_y + H * 0.085], fill=accent)
    return fg


def paint(setting: str, size: tuple[int, int], palette: list[str], seed: int) -> Stage:
    W, H = size
    rnd = random.Random(seed)
    P = palette or ["#1A1A2E", "#FF6B6B", "#4ECDC4", "#FFD23F", "#FFFFFF"]
    accent = hex2rgb(P[1])
    portrait = H > W
    fg = None
    desk_y = None
    floor_y = 0.86 if portrait else 0.92
    dark = False

    if setting == "office":
        wall = mix("#E9EEF5", accent, 0.08)
        img = vgradient(size, shade(wall, 0.1), shade(wall, -0.08))
        d = ImageDraw.Draw(img)
        # window with skyline
        wx0, wy0, wx1, wy1 = W * 0.08, H * (0.12 if portrait else 0.1), W * (0.62 if portrait else 0.45), H * (0.42 if portrait else 0.55)
        sky = vgradient((int(wx1 - wx0), int(wy1 - wy0)), "#8EC5FF", "#E0F0FF")
        _skyline(ImageDraw.Draw(sky), sky.width, sky.height, rnd, (150, 170, 196), (205, 220, 240),
                 hmin=0.25, hmax=0.6, H=sky.height)
        img.paste(sky, (int(wx0), int(wy0)))
        d.rectangle([wx0, wy0, wx1, wy1], outline=(255, 255, 255), width=int(W * 0.012))
        d.line([((wx0 + wx1) / 2, wy0), ((wx0 + wx1) / 2, wy1)], fill=(255, 255, 255), width=int(W * 0.008))
        # wall clock + shelf + plant
        cx, cy, r = W * 0.82, H * (0.18 if portrait else 0.2), W * (0.07 if portrait else 0.04)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255), outline=(60, 60, 70), width=int(r * 0.12))
        d.line([(cx, cy), (cx, cy - r * 0.6)], fill=(40, 40, 50), width=int(r * 0.1))
        d.line([(cx, cy), (cx + r * 0.45, cy + r * 0.1)], fill=(40, 40, 50), width=int(r * 0.1))
        sy = H * (0.36 if portrait else 0.42)
        d.rectangle([W * 0.7, sy, W * 0.96, sy + H * 0.008], fill=(140, 100, 70))
        for i, c in enumerate([(231, 76, 60), (52, 152, 219), (241, 196, 15), (46, 204, 113)]):
            d.rectangle([W * (0.72 + i * 0.045), sy - H * 0.05, W * (0.755 + i * 0.045), sy], fill=c)
        _plant(d, W * 0.1, H * (0.66 if portrait else 0.72), W * (0.06 if portrait else 0.035))
        desk_y = 0.7 if portrait else 0.72
        fg = _desk(W, H, H * desk_y, (178, 130, 92), (139, 98, 66))
    elif setting in ("city", "night"):
        night = setting == "night"
        img = vgradient(size, "#0B1026" if night else "#4FA3E0", "#3B2C5A" if night else "#FFD6A5",
                        mid="#1B1F4B" if night else "#9BD0F5")
        d = ImageDraw.Draw(img)
        if night:
            for _ in range(160):
                x, y = rnd.uniform(0, W), rnd.uniform(0, H * 0.55)
                r = rnd.uniform(1, 3.2) * W / 1080
                d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 240))
            mx, my, mr = W * 0.75, H * 0.14, W * 0.08
            g = radial_glow(size, (mx, my), mr * 4, "#FFF3C4", 90)
            img = Image.alpha_composite(img.convert("RGBA"), g).convert("RGB")
            d = ImageDraw.Draw(img)
            d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(255, 246, 214))
        else:
            sx, sy = W * 0.78, H * 0.16
            g = radial_glow(size, (sx, sy), W * 0.5, "#FFF6C8", 140)
            img = Image.alpha_composite(img.convert("RGBA"), g).convert("RGB")
            d = ImageDraw.Draw(img)
            d.ellipse([sx - W * 0.07, sy - W * 0.07, sx + W * 0.07, sy + W * 0.07], fill=(255, 240, 170))
            for _ in range(3):
                _cloud(d, rnd.uniform(0, W), rnd.uniform(H * 0.05, H * 0.3), W * rnd.uniform(0.04, 0.07),
                       (255, 255, 255))
        base = H * (0.78 if portrait else 0.85)
        _skyline(d, W, base, rnd, (72, 66, 120) if night else (120, 140, 180), None, hmin=0.15, hmax=0.38, H=H)
        _skyline(d, W, base, rnd, (30, 28, 60) if night else (70, 86, 120),
                 (255, 214, 102) if night else (180, 210, 240), hmin=0.08, hmax=0.25, H=H)
        d.rectangle([0, base, W, H], fill=(40, 40, 52) if night else (90, 96, 110))
        for x in range(0, W, int(W * 0.12)):
            d.rectangle([x, base + (H - base) * 0.45, x + W * 0.06, base + (H - base) * 0.5], fill=(230, 220, 120))
        floor_y = (base / H) + 0.08
        dark = night
    elif setting == "space":
        img = vgradient(size, "#05010F", "#1A0B3B", mid="#0B0623")
        img = img.convert("RGBA")
        for _ in range(4):
            img = Image.alpha_composite(img, radial_glow(size, (rnd.uniform(0, W), rnd.uniform(0, H)),
                                                         W * rnd.uniform(0.3, 0.6),
                                                         rnd.choice(["#7C3AED", "#EC4899", "#06B6D4", P[1]]), 70))
        img = img.convert("RGB")
        d = ImageDraw.Draw(img)
        for _ in range(300):
            x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.6, 2.6) * W / 1080
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255))
        px, py, pr = W * 0.22, H * 0.2, W * 0.16
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(240, 140, 80))
        d.ellipse([px - pr * 0.7, py - pr * 0.5, px + pr * 0.1, py - pr * 0.3], fill=(250, 170, 110))
        d.ellipse([px - pr * 1.8, py - pr * 0.25, px + pr * 1.8, py + pr * 0.25], outline=(255, 210, 160), width=int(pr * 0.08))
        floor_y = 0.84 if portrait else 0.9
        d.ellipse([-W * 0.3, H * floor_y - H * 0.03, W * 1.3, H * 1.4], fill=(70, 66, 92))
        for _ in range(9):
            cx, cy, r = rnd.uniform(0, W), rnd.uniform(H * floor_y + H * 0.02, H), W * rnd.uniform(0.02, 0.05)
            d.ellipse([cx - r, cy - r * 0.5, cx + r, cy + r * 0.5], fill=(52, 48, 72))
        dark = True
    elif setting in ("nature", "mountains", "beach"):
        if setting == "mountains":
            img = vgradient(size, "#FF9A62", "#FFE3B3", mid="#FFC48C")
        else:
            img = vgradient(size, "#5DADE2", "#D6EAF8")
        d = ImageDraw.Draw(img)
        sx, sy = W * 0.7, H * (0.22 if setting != "mountains" else 0.3)
        g = radial_glow(size, (sx, sy), W * 0.6, "#FFF4C2", 150)
        img = Image.alpha_composite(img.convert("RGBA"), g).convert("RGB")
        d = ImageDraw.Draw(img)
        d.ellipse([sx - W * 0.08, sy - W * 0.08, sx + W * 0.08, sy + W * 0.08], fill=(255, 236, 160))
        for _ in range(3):
            _cloud(d, rnd.uniform(0, W), rnd.uniform(H * 0.05, H * 0.25), W * rnd.uniform(0.035, 0.06), (255, 255, 255))
        if setting == "mountains":
            _mountains(d, W, H, H * 0.62, H * 0.38, (120, 110, 150), (255, 255, 255), rnd, 5)
            _mountains(d, W, H, H * 0.8, H * 0.3, (84, 76, 116), (235, 235, 245), rnd, 6)
            mist = Image.new("RGBA", size, (0, 0, 0, 0))
            ImageDraw.Draw(mist).rectangle([0, H * 0.6, W, H * 0.75], fill=(255, 230, 210, 70))
            img = Image.alpha_composite(img.convert("RGBA"), mist.filter(ImageFilter.GaussianBlur(W * 0.03))).convert("RGB")
            d = ImageDraw.Draw(img)
            _hills(d, W, H, H * 0.78, H * 0.03, (58, 90, 64), 1.3)
            _hills(d, W, H, H * 0.86, H * 0.02, (40, 66, 48), 2.1, 1.5)
        elif setting == "beach":
            sea_y = H * 0.55
            img.paste(vgradient((W, int(H * 0.2)), "#1E88E5", "#4FC3F7"), (0, int(sea_y)))
            d = ImageDraw.Draw(img)
            for i in range(8):
                y = sea_y + H * 0.02 * i
                d.line([(sx - W * 0.1 * (1 - i / 10), y), (sx + W * 0.1 * (1 - i / 10), y)], fill=(255, 245, 200), width=4)
            _hills(d, W, H, H * 0.76, H * 0.015, (244, 215, 160), 0.5, 0.6)
            tx, ty = W * 0.12, H * 0.8
            d.line([(tx, ty), (tx + W * 0.05, H * 0.45)], fill=(120, 80, 50), width=int(W * 0.025))
            for ang in range(0, 360, 60):
                a = math.radians(ang)
                d.ellipse([tx + W * 0.05 + math.cos(a) * W * 0.09 - W * 0.09, H * 0.45 + math.sin(a) * W * 0.03 - W * 0.025,
                           tx + W * 0.05 + math.cos(a) * W * 0.09 + W * 0.09, H * 0.45 + math.sin(a) * W * 0.03 + W * 0.025],
                          fill=(46, 160, 67))
        else:
            _hills(d, W, H, H * 0.62, H * 0.04, (126, 200, 120), 0.4)
            _hills(d, W, H, H * 0.72, H * 0.035, (88, 170, 90), 2.0, 1.3)
            for _ in range(7):
                tx, ty = rnd.uniform(0, W), H * rnd.uniform(0.64, 0.72)
                s = W * rnd.uniform(0.03, 0.05)
                d.rectangle([tx - s * 0.15, ty, tx + s * 0.15, ty + s * 1.2], fill=(110, 76, 50))
                d.ellipse([tx - s, ty - s * 1.4, tx + s, ty + s * 0.4], fill=(46, 125, 50))
            _hills(d, W, H, H * 0.84, H * 0.02, (72, 150, 72), 4.0, 1.7)
    elif setting in ("home",):
        wall = mix("#F6E7D8", accent, 0.1)
        img = vgradient(size, shade(wall, 0.05), shade(wall, -0.1))
        d = ImageDraw.Draw(img)
        for x in range(0, W, int(W * 0.08)):
            d.rectangle([x, 0, x + W * 0.035, H * 0.7], fill=shade(wall, -0.03))
        d.rectangle([0, H * 0.7, W, H], fill=(166, 124, 90))
        for y in range(int(H * 0.72), H, int(H * 0.04)):
            d.line([(0, y), (W, y)], fill=(146, 106, 76), width=3)
        fx0, fy0 = W * 0.6, H * 0.14
        d.rectangle([fx0, fy0, fx0 + W * 0.28, fy0 + H * 0.12], fill=(110, 80, 60))
        img.paste(vgradient((int(W * 0.25), int(H * 0.1)), "#FFB27A", "#7FC8F8"), (int(fx0 + W * 0.015), int(fy0 + H * 0.01)))
        lx = W * 0.12
        d.rectangle([lx - 3, H * 0.4, lx + 3, H * 0.7], fill=(70, 70, 70))
        d.polygon([(lx - W * 0.06, H * 0.4), (lx + W * 0.06, H * 0.4), (lx + W * 0.04, H * 0.33), (lx - W * 0.04, H * 0.33)],
                  fill=(255, 214, 120))
        _plant(d, W * 0.9, H * 0.7, W * 0.05)
        desk_y = 0.72 if portrait else 0.76
        fg = _desk(W, H, H * desk_y, (214, 96, 86), (186, 70, 64))  # sofa back
        floor_y = 0.9
    elif setting == "newsroom":
        img = vgradient(size, "#06122B", "#0E2A5C")
        img = Image.alpha_composite(img.convert("RGBA"), radial_glow(size, (W * 0.5, H * 0.35), W * 0.8, P[1], 70)).convert("RGB")
        d = ImageDraw.Draw(img)
        for i in range(0, W, int(W * 0.05)):
            d.line([(i, 0), (i, H * 0.7)], fill=(30, 60, 110), width=2)
        for j in range(0, int(H * 0.7), int(W * 0.05)):
            d.line([(0, j), (W, j)], fill=(30, 60, 110), width=2)
        for _ in range(240):  # dotted world-map impression
            x, y = rnd.gauss(W * 0.5, W * 0.25), rnd.gauss(H * 0.3, H * 0.08)
            r = W * 0.004
            d.ellipse([x - r, y - r, x + r, y + r], fill=(90, 150, 230))
        for k, xx in enumerate((0.04, 0.7)):
            d.rounded_rectangle([W * xx, H * 0.08, W * (xx + 0.26), H * 0.2], radius=W * 0.01, fill=(20, 50, 100),
                                outline=(80, 140, 230), width=3)
        desk_y = 0.7 if portrait else 0.74
        fg = _desk(W, H, H * desk_y, (30, 50, 90), (14, 30, 62), accent=hex2rgb(P[1]))
        dark = True
    elif setting == "classroom":
        img = vgradient(size, "#F3E9D2", "#E4D4B0")
        d = ImageDraw.Draw(img)
        bx0, by0, bx1, by1 = W * 0.06, H * 0.08, W * 0.94, H * (0.42 if portrait else 0.55)
        d.rectangle([bx0 - W * 0.015, by0 - W * 0.015, bx1 + W * 0.015, by1 + W * 0.015], fill=(140, 96, 60))
        d.rectangle([bx0, by0, bx1, by1], fill=(36, 82, 60))
        for _ in range(6):
            x, y = rnd.uniform(bx0 + W * 0.05, bx1 - W * 0.15), rnd.uniform(by0 + H * 0.03, by1 - H * 0.05)
            kind = rnd.random()
            if kind < 0.33:
                d.ellipse([x, y, x + W * 0.08, y + W * 0.08], outline=(230, 230, 220), width=4)
            elif kind < 0.66:
                d.line([(x, y + W * 0.06), (x + W * 0.04, y), (x + W * 0.08, y + W * 0.06)], fill=(230, 230, 220), width=4)
            else:
                d.text((x, y), rnd.choice(["E=mc²", "a²+b²", "1+1=2", "?!", "→"]), fill=(240, 240, 230))
        desk_y = 0.7 if portrait else 0.76
        fg = _desk(W, H, H * desk_y, (196, 150, 100), (160, 116, 76))
    elif setting == "market":
        img = vgradient(size, "#071324", "#0B2341")
        d = ImageDraw.Draw(img)
        for i in range(0, W, int(W * 0.06)):
            d.line([(i, 0), (i, H)], fill=(18, 40, 70), width=2)
        for j in range(0, H, int(W * 0.06)):
            d.line([(0, j), (W, j)], fill=(18, 40, 70), width=2)
        y = H * 0.45
        cw = W / 26
        for i in range(26):  # candlesticks
            o = y
            y += rnd.gauss(-H * 0.008, H * 0.02)
            c = y
            col = (16, 185, 129) if c < o else (239, 68, 68)
            x = i * cw + cw * 0.5
            d.line([(x, min(o, c) - H * 0.015), (x, max(o, c) + H * 0.015)], fill=col, width=3)
            d.rectangle([x - cw * 0.3, min(o, c), x + cw * 0.3, max(o, c) + 2], fill=col)
        dark = True
        floor_y = 0.9
    elif setting == "lab":
        img = vgradient(size, "#030B1C", "#0A1F3D")
        img = Image.alpha_composite(img.convert("RGBA"), radial_glow(size, (W * 0.5, H * 0.4), W * 0.7, "#00E5FF", 50)).convert("RGB")
        d = ImageDraw.Draw(img)
        for _ in range(26):  # circuit traces
            x, y = rnd.uniform(0, W), rnd.uniform(0, H)
            pts = [(x, y)]
            for _ in range(4):
                if rnd.random() < 0.5:
                    x += rnd.choice([-1, 1]) * W * rnd.uniform(0.05, 0.15)
                else:
                    y += rnd.choice([-1, 1]) * H * rnd.uniform(0.03, 0.08)
                pts.append((x, y))
            d.line(pts, fill=(0, 120, 160), width=3)
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(0, 229, 255))
        for k in range(3):
            sx0 = W * (0.06 + k * 0.32)
            d.rounded_rectangle([sx0, H * 0.1, sx0 + W * 0.26, H * 0.22], radius=12, fill=(6, 30, 60), outline=(0, 229, 255), width=3)
            for li in range(4):
                d.line([(sx0 + W * 0.02, H * (0.125 + li * 0.022)), (sx0 + W * rnd.uniform(0.08, 0.24), H * (0.125 + li * 0.022))],
                       fill=(0, 255, 156), width=4)
        desk_y = 0.7 if portrait else 0.76
        fg = _desk(W, H, H * desk_y, (40, 60, 90), (20, 32, 54), accent=(0, 229, 255))
        dark = True
    elif setting == "museum":
        img = vgradient(size, "#5B3A29", "#2B1B12")
        d = ImageDraw.Draw(img)
        for k, fx in enumerate((0.1, 0.62)):
            fy = H * 0.14
            d.rectangle([W * fx, fy, W * (fx + 0.28), fy + H * 0.16], fill=(201, 162, 39))
            img.paste(vgradient((int(W * 0.24), int(H * 0.14)), rnd.choice(["#3E5C76", "#7F5539", "#4A4E69"]),
                                rnd.choice(["#C9ADA7", "#E8DCC2", "#9A8C98"])), (int(W * (fx + 0.02)), int(fy + H * 0.01)))
            d = ImageDraw.Draw(img)
        img = img.convert("RGBA")
        for fx in (0.24, 0.76):
            cone = Image.new("RGBA", size, (0, 0, 0, 0))
            ImageDraw.Draw(cone).polygon([(W * fx - W * 0.03, 0), (W * fx + W * 0.03, 0), (W * fx + W * 0.25, H),
                                          (W * fx - W * 0.25, H)], fill=(255, 230, 170, 40))
            img = Image.alpha_composite(img, cone.filter(ImageFilter.GaussianBlur(W * 0.02)))
        img = img.convert("RGB")
        d = ImageDraw.Draw(img)
        d.rectangle([0, H * 0.8, W, H], fill=(70, 50, 38))
        dark = True
    else:  # studio / abstract
        c1, c2 = hex2rgb(P[0]), hex2rgb(P[2] if len(P) > 2 else P[1])
        img = vgradient(size, shade(c1, 0.05), shade(c2, -0.35))
        img = img.convert("RGBA")
        for _ in range(7):
            img = Image.alpha_composite(img, radial_glow(size, (rnd.uniform(0, W), rnd.uniform(0, H)),
                                                         W * rnd.uniform(0.15, 0.4), rnd.choice(P[1:4]), 80))
        img = img.convert("RGB")
        d = ImageDraw.Draw(img)
        for _ in range(6):
            x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), W * rnd.uniform(0.02, 0.06)
            d.ellipse([x - r, y - r, x + r, y + r], outline=hex2rgb(rnd.choice(P[1:4])), width=int(W * 0.006))
        dark = (sum(c1) / 3) < 128
    return Stage(bg=img.convert("RGB"), fg=fg, floor_y=floor_y, desk_y=desk_y, dark=dark)
