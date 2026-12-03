"""Vector cartoon characters. A character's look (skin, hair, outfit, fur, colours,
accessories) is derived deterministically from its id+name, so it stays identical
in every scene of a video. Sprites are rendered per (expression, mouth, blink,
pose) and cached; the scene renderer animates them (bobbing, lip-sync, gestures)."""
from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw

from ..models import Character
from .draw import hex2rgb, shade

SKIN = ["#F5D0B5", "#E8B894", "#C98E6B", "#A86E4E", "#7A4B33", "#FFE0C7"]
HAIR = ["#2B1B12", "#4A2C1A", "#8B5A2B", "#D9A441", "#1C1C1C", "#B5462E", "#6D6D6D"]
SHIRT = ["#3B82F6", "#EF4444", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899", "#14B8A6", "#F97316"]
FUR = [("#F4A259", "#FFE5C2"), ("#8D99AE", "#EDF2F4"), ("#2B2D42", "#8D99AE"), ("#FFFFFF", "#FFD6E0"),
       ("#C8875A", "#F3D9B1")]
DOGFUR = [("#C8875A", "#F3D9B1"), ("#F2E2C4", "#FFFFFF"), ("#4A3B2C", "#C8A27C"), ("#E0B36A", "#FFF1D6")]
ROBO = [("#B8C4D6", "#00E5FF"), ("#F5F5F5", "#FF4D6D"), ("#FFD166", "#06D6A0"), ("#9AA5B1", "#7C4DFF")]
OUTLINE = (34, 30, 46)


class Look:
    def __init__(self, ch: Character):
        r = random.Random(f"{ch.id}:{ch.name}:{ch.kind}")
        self.kind = ch.kind
        self.skin = hex2rgb(ch.palette.get("skin") or r.choice(SKIN))
        self.hair = hex2rgb(ch.palette.get("hair") or r.choice(HAIR))
        self.shirt = hex2rgb(ch.palette.get("shirt") or r.choice(SHIRT))
        self.pants = shade(r.choice(["#1F2937", "#334155", "#3F3F46", "#1E3A8A"]), 0)
        self.hair_style = ch.palette.get("hair_style") or r.choice(["short", "long", "bun", "spiky", "curly", "side"])
        role = (ch.role or "").lower()
        self.suit = any(k in role for k in ("boss", "ceo", "manager", "anchor", "lawyer", "banker", "president"))
        self.jacket = shade(r.choice(["#1F2937", "#111827", "#374151", "#1E3A5F"]), 0)
        self.acc = list(ch.accessories)
        if self.suit and "tie" not in self.acc and "bowtie" not in self.acc:
            self.acc.append("tie")
        if not ch.palette.get("hair_style") and ("bald" in role or ("boss" in role and r.random() < 0.5)):
            self.hair_style = "bald"
        self.fur, self.fur2 = (hex2rgb(c) for c in r.choice(FUR if ch.kind == "cat" else DOGFUR))
        self.metal, self.led = (hex2rgb(c) for c in r.choice(ROBO))
        self.blob = hex2rgb(r.choice(SHIRT))


def _eyes(d, cx, cy, u, expr, blink, iris=(40, 30, 30), white=(255, 255, 255), gap=0.11, cat=False):
    for side in (-1, 1):
        ex = cx + side * gap * u
        rw, rh = 0.06 * u, 0.072 * u
        if expr == "surprised" or expr == "scared":
            rw, rh = rw * 1.15, rh * 1.25
        if blink or expr == "sleepy":
            d.arc([ex - rw, cy - rh * 0.6, ex + rw, cy + rh * 0.6], 10, 170, fill=OUTLINE, width=int(0.018 * u))
            continue
        if expr == "happy":
            d.arc([ex - rw, cy - rh * 0.3, ex + rw, cy + rh * 1.2], 200, 340, fill=OUTLINE, width=int(0.02 * u))
            continue
        d.ellipse([ex - rw, cy - rh, ex + rw, cy + rh], fill=white, outline=OUTLINE, width=int(0.012 * u))
        px, py = ex, cy
        if expr == "thinking":
            px, py = ex + 0.02 * u, cy - 0.03 * u
        elif expr == "smug":
            px = ex + side * 0.0 + 0.015 * u
        pr = 0.032 * u if expr != "scared" else 0.018 * u
        if cat:
            d.ellipse([px - pr * 0.45, py - pr * 1.5, px + pr * 0.45, py + pr * 1.5], fill=iris)
        else:
            d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=iris)
            d.ellipse([px - pr * 0.2, py - pr * 0.7, px + pr * 0.35, py - pr * 0.15], fill=(255, 255, 255))
        if expr == "smug":  # half-lidded
            d.chord([ex - rw * 1.05, cy - rh * 1.05, ex + rw * 1.05, cy + rh * 1.05], 180, 360, fill=OUTLINE if cat else None)


def _brows(d, cx, cy, u, expr, color, gap=0.11, off=0.12):
    w = int(0.022 * u)
    for side in (-1, 1):
        x0, x1 = cx + side * (gap - 0.06) * u, cx + side * (gap + 0.06) * u
        y = cy - off * u
        inner, outer = y, y
        if expr in ("angry",):
            inner, outer = y + 0.04 * u, y - 0.01 * u
        elif expr in ("sad", "scared"):
            inner, outer = y - 0.03 * u, y + 0.02 * u
        elif expr == "surprised":
            inner = outer = y - 0.04 * u
        elif expr == "smug":
            inner, outer = (y, y - 0.035 * u) if side == 1 else (y + 0.01 * u, y + 0.01 * u)
        elif expr == "thinking":
            inner, outer = (y - 0.03 * u, y - 0.04 * u) if side == 1 else (y, y)
        d.line([(x0, inner), (x1, outer)], fill=color, width=w)


def _mouth(d, cx, cy, u, expr, mouth, inner=(120, 30, 40), tongue=(240, 110, 120)):
    w = int(0.02 * u)
    if mouth > 0 or expr in ("surprised", "scared"):
        mw = 0.07 * u * (1.2 if expr in ("happy", "smug") else 1.0)
        mh = (0.03 + 0.035 * mouth) * u if expr not in ("surprised", "scared") else 0.075 * u
        top = cy - mh * (0.3 if expr in ("happy",) else 0.5)
        d.ellipse([cx - mw, top, cx + mw, top + mh * 1.6], fill=inner, outline=OUTLINE, width=w)
        if mh > 0.05 * u:
            d.chord([cx - mw * 0.6, top + mh * 0.9, cx + mw * 0.6, top + mh * 1.9], 180, 360, fill=tongue)
        return
    if expr == "happy":
        d.chord([cx - 0.085 * u, cy - 0.05 * u, cx + 0.085 * u, cy + 0.06 * u], 0, 180, fill=inner, outline=OUTLINE, width=w)
    elif expr in ("sad", "angry"):
        d.arc([cx - 0.07 * u, cy, cx + 0.07 * u, cy + 0.08 * u], 200, 340, fill=OUTLINE, width=w)
    elif expr == "smug":
        d.arc([cx - 0.07 * u, cy - 0.06 * u, cx + 0.09 * u, cy + 0.03 * u], 20, 140, fill=OUTLINE, width=w)
    elif expr == "sleepy":
        d.ellipse([cx - 0.02 * u, cy, cx + 0.02 * u, cy + 0.035 * u], fill=inner)
    elif expr == "thinking":
        d.line([(cx - 0.03 * u, cy + 0.02 * u), (cx + 0.06 * u, cy + 0.005 * u)], fill=OUTLINE, width=w)
    else:
        d.arc([cx - 0.06 * u, cy - 0.04 * u, cx + 0.06 * u, cy + 0.035 * u], 25, 155, fill=OUTLINE, width=w)


def _arm(d, sx, sy, hx, hy, u, sleeve, skin, ex=None):
    w = int(0.075 * u)
    if ex:
        d.line([(sx, sy), ex, (hx, hy)], fill=sleeve, width=w, joint="curve")
        for p in (ex,):
            d.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=sleeve)
    else:
        d.line([(sx, sy), (hx, hy)], fill=sleeve, width=w)
    d.ellipse([sx - w / 2, sy - w / 2, sx + w / 2, sy + w / 2], fill=sleeve)
    r = 0.045 * u
    d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=skin, outline=OUTLINE, width=int(0.01 * u))


def _pose_hands(pose, cx, top, u, side):
    """Return hand position (and optional elbow) for a pose."""
    if pose == "up":
        return (cx + side * 0.36 * u, top - 0.05 * u), (cx + side * 0.3 * u, top + 0.12 * u)
    if pose == "type":
        return (cx + side * 0.12 * u, top + 0.38 * u), (cx + side * 0.28 * u, top + 0.3 * u)
    if pose == "chin" and side == 1:
        return (cx + 0.03 * u, top - 0.1 * u), (cx + 0.26 * u, top + 0.22 * u)
    if pose == "wave" and side == 1:
        return (cx + 0.38 * u, top - 0.12 * u), (cx + 0.34 * u, top + 0.08 * u)
    return (cx + side * 0.25 * u, top + 0.42 * u), None


def _draw_human(d, L: Look, w, h, expr, mouth, blink, pose):
    u = h * 0.5  # unit
    cx = w / 2
    head_y, hr = h * 0.2, 0.27 * u
    fu = u * 1.42  # face unit: features scale with the (big cartoon) head
    torso_top = head_y + hr + 0.02 * u
    # legs
    for side in (-1, 1):
        d.rounded_rectangle([cx + side * 0.06 * u - 0.07 * u, h * 0.7, cx + side * 0.06 * u + 0.07 * u, h * 0.96],
                            radius=0.03 * u, fill=L.pants)
        d.ellipse([cx + side * 0.08 * u - 0.1 * u, h * 0.94, cx + side * 0.08 * u + 0.1 * u, h * 0.995], fill=OUTLINE)
    body = L.jacket if L.suit else L.shirt
    # back hair (long)
    if L.hair_style in ("long",):
        d.rounded_rectangle([cx - hr * 1.12, head_y - hr * 0.6, cx + hr * 1.12, head_y + hr * 1.5], radius=hr * 0.5, fill=L.hair)
    # arms behind for "type"
    arms_back = pose in ("down", "type", "chin", "wave")
    if arms_back:
        for side in (-1, 1):
            hand, elbow = _pose_hands(pose, cx, torso_top, u, side)
            _arm(d, cx + side * 0.17 * u, torso_top + 0.06 * u, *hand, u, shade(body, -0.08), L.skin, elbow)
    # torso
    d.rounded_rectangle([cx - 0.2 * u, torso_top, cx + 0.2 * u, h * 0.73], radius=0.09 * u, fill=body,
                        outline=OUTLINE, width=int(0.012 * u))
    if L.suit:
        d.polygon([(cx - 0.08 * u, torso_top), (cx + 0.08 * u, torso_top), (cx, torso_top + 0.25 * u)], fill=(250, 250, 250))
    else:
        d.polygon([(cx - 0.07 * u, torso_top), (cx + 0.07 * u, torso_top), (cx, torso_top + 0.08 * u)], fill=shade(L.shirt, 0.35))
    if "tie" in L.acc:
        d.polygon([(cx - 0.025 * u, torso_top + 0.03 * u), (cx + 0.025 * u, torso_top + 0.03 * u),
                   (cx + 0.04 * u, torso_top + 0.22 * u), (cx, torso_top + 0.27 * u), (cx - 0.04 * u, torso_top + 0.22 * u)],
                  fill=(200, 30, 50))
    if "bowtie" in L.acc:
        d.polygon([(cx, torso_top + 0.03 * u), (cx - 0.07 * u, torso_top), (cx - 0.07 * u, torso_top + 0.07 * u)], fill=(200, 30, 50))
        d.polygon([(cx, torso_top + 0.03 * u), (cx + 0.07 * u, torso_top), (cx + 0.07 * u, torso_top + 0.07 * u)], fill=(200, 30, 50))
    if "scarf" in L.acc:
        d.rounded_rectangle([cx - 0.15 * u, torso_top - 0.03 * u, cx + 0.15 * u, torso_top + 0.06 * u], radius=0.03 * u, fill=(220, 60, 60))
    if not arms_back:
        for side in (-1, 1):
            hand, elbow = _pose_hands(pose, cx, torso_top, u, side)
            _arm(d, cx + side * 0.17 * u, torso_top + 0.06 * u, *hand, u, shade(body, -0.08), L.skin, elbow)
    # neck + head
    d.rectangle([cx - 0.05 * u, head_y + hr * 0.7, cx + 0.05 * u, torso_top + 0.02 * u], fill=shade(L.skin, -0.12))
    d.ellipse([cx - hr * 1.1, head_y - 0.06 * u, cx - hr * 0.8, head_y + 0.12 * u], fill=L.skin, outline=OUTLINE, width=int(0.01 * u))
    d.ellipse([cx + hr * 0.8, head_y - 0.06 * u, cx + hr * 1.1, head_y + 0.12 * u], fill=L.skin, outline=OUTLINE, width=int(0.01 * u))
    d.ellipse([cx - hr, head_y - hr, cx + hr, head_y + hr * 1.08], fill=L.skin, outline=OUTLINE, width=int(0.014 * u))
    # hair front
    hs = L.hair_style
    if hs != "bald":
        if hs == "spiky":
            pts = [(cx - hr * 1.02, head_y - hr * 0.1)]
            for i in range(7):
                a = math.pi + i * math.pi / 6
                pts.append((cx + math.cos(a + 0.26) * hr * 1.35, head_y - 0.05 * u + math.sin(a + 0.26) * hr * 1.35))
                pts.append((cx + math.cos(a + 0.52) * hr * 0.95, head_y + math.sin(a + 0.52) * hr * 0.95))
            pts.append((cx + hr * 1.02, head_y - hr * 0.1))
            d.polygon(pts, fill=L.hair)
        elif hs == "curly":
            for i in range(9):
                a = math.pi + i * math.pi / 8
                x, y = cx + math.cos(a) * hr * 0.95, head_y - 0.02 * u + math.sin(a) * hr * 0.95
                d.ellipse([x - hr * 0.32, y - hr * 0.32, x + hr * 0.32, y + hr * 0.32], fill=L.hair)
        else:
            d.chord([cx - hr * 1.04, head_y - hr * 1.08, cx + hr * 1.04, head_y + hr * 0.02], 180, 360, fill=L.hair)
            if hs == "side":
                d.polygon([(cx - hr, head_y - hr * 0.1), (cx + hr * 0.3, head_y - hr * 0.95), (cx + hr, head_y - hr * 0.2),
                           (cx + hr * 0.2, head_y - hr * 0.45)], fill=L.hair)
            if hs == "bun":
                d.ellipse([cx - hr * 0.38, head_y - hr * 1.55, cx + hr * 0.38, head_y - hr * 0.85], fill=L.hair)
    else:
        d.arc([cx - hr * 0.95, head_y - hr * 0.6, cx + hr * 0.95, head_y + hr * 0.9], 160, 200, fill=L.hair, width=int(0.04 * u))
        d.arc([cx - hr * 0.95, head_y - hr * 0.6, cx + hr * 0.95, head_y + hr * 0.9], 340, 20, fill=L.hair, width=int(0.04 * u))
    ey = head_y + 0.01 * fu
    if expr in ("happy", "smug"):
        for side in (-1, 1):
            d.ellipse([cx + side * 0.13 * fu - 0.035 * fu, ey + 0.06 * fu, cx + side * 0.13 * fu + 0.035 * fu, ey + 0.1 * fu],
                      fill=(255, 150, 150))
    _eyes(d, cx, ey, fu, expr, blink, gap=0.075)
    _brows(d, cx, ey, fu, expr, shade(L.hair, -0.2) if hs != "bald" else (90, 60, 40), gap=0.075, off=0.095)
    _mouth(d, cx, head_y + 0.105 * fu, fu * 0.8, expr, mouth)
    if "glasses" in L.acc or "sunglasses" in L.acc:
        dark = "sunglasses" in L.acc
        for side in (-1, 1):
            gx = cx + side * 0.075 * fu
            box = [gx - 0.06 * fu, ey - 0.05 * fu, gx + 0.06 * fu, ey + 0.05 * fu]
            if dark:
                d.rounded_rectangle(box, radius=0.02 * fu, fill=(20, 20, 30))
            else:
                d.ellipse(box, outline=OUTLINE, width=int(0.014 * fu))
        d.line([(cx - 0.015 * fu, ey), (cx + 0.015 * fu, ey)], fill=OUTLINE, width=int(0.012 * fu))
    if "headset" in L.acc:
        d.arc([cx - hr * 1.1, head_y - hr * 1.15, cx + hr * 1.1, head_y + hr * 0.9], 190, 350, fill=(40, 40, 50), width=int(0.03 * fu))
        d.rounded_rectangle([cx - hr * 1.18, head_y - 0.03 * fu, cx - hr * 0.92, head_y + 0.09 * fu], radius=0.02 * fu, fill=(40, 40, 50))
        d.line([(cx - hr * 1.05, head_y + 0.08 * fu), (cx - 0.05 * fu, head_y + 0.14 * fu)], fill=(40, 40, 50), width=int(0.012 * fu))
    if "hat" in L.acc:
        d.chord([cx - hr * 1.05, head_y - hr * 1.2, cx + hr * 1.05, head_y + hr * 0.2], 180, 360, fill=(230, 57, 70))
        d.rounded_rectangle([cx - hr * 0.2, head_y - hr * 0.5, cx + hr * 1.6, head_y - hr * 0.32], radius=0.02 * fu, fill=(200, 40, 55))
    if "crown" in L.acc:
        b = head_y - hr * 0.85
        d.polygon([(cx - hr * 0.6, b), (cx - hr * 0.6, b - hr * 0.45), (cx - hr * 0.3, b - hr * 0.2), (cx, b - hr * 0.55),
                   (cx + hr * 0.3, b - hr * 0.2), (cx + hr * 0.6, b - hr * 0.45), (cx + hr * 0.6, b)], fill=(255, 200, 40))


def _draw_animal(d, L: Look, w, h, expr, mouth, blink, pose, kind):
    u = h * 0.5
    cx = w / 2
    fur, light = L.fur, L.fur2
    # tail
    if kind == "cat":
        d.arc([cx + 0.05 * u, h * 0.45, cx + 0.6 * u, h * 0.95], 270, 80, fill=fur, width=int(0.08 * u))
    else:
        d.line([(cx + 0.25 * u, h * 0.78), (cx + 0.45 * u, h * 0.6)], fill=fur, width=int(0.08 * u))
    # body (sitting)
    d.ellipse([cx - 0.34 * u, h * 0.42, cx + 0.34 * u, h * 0.98], fill=fur, outline=OUTLINE, width=int(0.012 * u))
    d.ellipse([cx - 0.17 * u, h * 0.55, cx + 0.17 * u, h * 0.93], fill=light)
    # paws / arms
    for side in (-1, 1):
        if pose == "up":
            px, py = cx + side * 0.36 * u, h * 0.38
        elif pose == "type":
            px, py = cx + side * 0.1 * u, h * 0.72
        else:
            px, py = cx + side * 0.14 * u, h * 0.93
        d.line([(cx + side * 0.16 * u, h * 0.62), (px, py)], fill=fur, width=int(0.1 * u))
        d.ellipse([px - 0.07 * u, py - 0.05 * u, px + 0.07 * u, py + 0.05 * u], fill=light, outline=OUTLINE, width=int(0.01 * u))
    hy, hr = h * 0.31, 0.34 * u
    if kind == "cat":
        for side in (-1, 1):
            d.polygon([(cx + side * hr * 0.95, hy - hr * 0.2), (cx + side * hr * 0.85, hy - hr * 1.25), (cx + side * hr * 0.2, hy - hr * 0.8)],
                      fill=fur, outline=OUTLINE)
            d.polygon([(cx + side * hr * 0.8, hy - hr * 0.35), (cx + side * hr * 0.78, hy - hr * 1.0), (cx + side * hr * 0.35, hy - hr * 0.75)],
                      fill=(255, 170, 190))
    d.ellipse([cx - hr * 1.05, hy - hr * 0.85, cx + hr * 1.05, hy + hr * 0.85], fill=fur, outline=OUTLINE, width=int(0.014 * u))
    if kind == "dog":
        for side in (-1, 1):
            d.ellipse([cx + side * hr * 0.9 - hr * 0.3, hy - hr * 0.7, cx + side * hr * 0.9 + hr * 0.3, hy + hr * 0.5],
                      fill=shade(fur, -0.3), outline=OUTLINE)
        d.ellipse([cx - hr * 0.45, hy + hr * 0.05, cx + hr * 0.45, hy + hr * 0.7], fill=light)
    ey = hy - hr * 0.12
    _eyes(d, cx, ey, u, expr, blink, iris=(60, 140, 60) if kind == "cat" else (50, 30, 20), gap=0.12, cat=kind == "cat")
    if expr in ("angry", "sad", "surprised", "scared"):
        _brows(d, cx, ey + 0.02 * u, u, expr, shade(fur, -0.5), gap=0.12)
    ny = hy + hr * 0.2
    d.polygon([(cx - 0.04 * u, ny), (cx + 0.04 * u, ny), (cx, ny + 0.035 * u)], fill=(240, 120, 150) if kind == "cat" else (30, 20, 20))
    my = ny + 0.06 * u
    if mouth > 0 or expr in ("surprised", "scared"):
        _mouth(d, cx, my, u * 0.8, "surprised" if expr in ("surprised", "scared") else "talk", max(1, mouth))
    else:
        d.arc([cx - 0.06 * u, my - 0.04 * u, cx, my + 0.02 * u], 0, 160, fill=OUTLINE, width=int(0.014 * u))
        d.arc([cx, my - 0.04 * u, cx + 0.06 * u, my + 0.02 * u], 20, 180, fill=OUTLINE, width=int(0.014 * u))
        if kind == "dog" and expr == "happy":
            d.ellipse([cx - 0.03 * u, my, cx + 0.03 * u, my + 0.08 * u], fill=(240, 110, 120))
    if kind == "cat":
        for side in (-1, 1):
            for k in (-1, 0, 1):
                d.line([(cx + side * 0.08 * u, ny + 0.02 * u), (cx + side * 0.3 * u, ny + k * 0.04 * u)], fill=OUTLINE, width=int(0.006 * u))
    for a in L.acc:
        if a in ("tie", "bowtie"):
            d.polygon([(cx, h * 0.53), (cx - 0.08 * u, h * 0.5), (cx - 0.08 * u, h * 0.57)], fill=(200, 30, 50))
            d.polygon([(cx, h * 0.53), (cx + 0.08 * u, h * 0.5), (cx + 0.08 * u, h * 0.57)], fill=(200, 30, 50))
        if a in ("glasses", "sunglasses"):
            for side in (-1, 1):
                gx = cx + side * 0.12 * u
                box = [gx - 0.07 * u, ey - 0.06 * u, gx + 0.07 * u, ey + 0.06 * u]
                d.ellipse(box, outline=OUTLINE, width=int(0.014 * u), fill=(20, 20, 30) if a == "sunglasses" else None)


def _draw_robot(d, L: Look, w, h, expr, mouth, blink, pose):
    u = h * 0.5
    cx = w / 2
    m, led = L.metal, L.led
    for side in (-1, 1):  # legs
        d.rounded_rectangle([cx + side * 0.1 * u - 0.06 * u, h * 0.72, cx + side * 0.1 * u + 0.06 * u, h * 0.95], radius=0.02 * u, fill=shade(m, -0.25))
        d.rounded_rectangle([cx + side * 0.1 * u - 0.1 * u, h * 0.93, cx + side * 0.1 * u + 0.1 * u, h * 0.99], radius=0.02 * u, fill=shade(m, -0.45))
    top = h * 0.42
    for side in (-1, 1):
        hand, elbow = _pose_hands(pose, cx, top, u, side)
        d.line([(cx + side * 0.22 * u, top + 0.06 * u)] + ([elbow] if elbow else []) + [hand], fill=shade(m, -0.3), width=int(0.06 * u), joint="curve")
        d.ellipse([hand[0] - 0.05 * u, hand[1] - 0.05 * u, hand[0] + 0.05 * u, hand[1] + 0.05 * u], fill=shade(m, -0.1), outline=OUTLINE)
    d.rounded_rectangle([cx - 0.25 * u, top, cx + 0.25 * u, h * 0.75], radius=0.06 * u, fill=m, outline=OUTLINE, width=int(0.014 * u))
    d.rounded_rectangle([cx - 0.14 * u, top + 0.07 * u, cx + 0.14 * u, top + 0.22 * u], radius=0.02 * u, fill=(30, 36, 52))
    for i, c in enumerate([(255, 80, 80), (255, 210, 60), (80, 220, 120)]):
        d.ellipse([cx - 0.1 * u + i * 0.08 * u, top + 0.12 * u, cx - 0.06 * u + i * 0.08 * u, top + 0.16 * u], fill=c)
    hy = h * 0.22
    d.line([(cx, hy - 0.22 * u), (cx, hy - 0.32 * u)], fill=OUTLINE, width=int(0.02 * u))
    d.ellipse([cx - 0.04 * u, hy - 0.37 * u, cx + 0.04 * u, hy - 0.29 * u], fill=led)
    d.rounded_rectangle([cx - 0.3 * u, hy - 0.22 * u, cx + 0.3 * u, hy + 0.22 * u], radius=0.08 * u, fill=m, outline=OUTLINE, width=int(0.014 * u))
    d.rounded_rectangle([cx - 0.24 * u, hy - 0.16 * u, cx + 0.24 * u, hy + 0.16 * u], radius=0.05 * u, fill=(16, 20, 34))
    ew = int(0.025 * u)
    for side in (-1, 1):
        ex, ey = cx + side * 0.1 * u, hy - 0.04 * u
        if blink or expr == "sleepy":
            d.line([(ex - 0.04 * u, ey), (ex + 0.04 * u, ey)], fill=led, width=ew)
        elif expr == "happy":
            d.arc([ex - 0.045 * u, ey - 0.02 * u, ex + 0.045 * u, ey + 0.06 * u], 200, 340, fill=led, width=ew)
        elif expr == "angry":
            d.line([(ex - 0.045 * u, ey - side * 0.03 * u), (ex + 0.045 * u, ey + side * 0.03 * u)], fill=(255, 70, 70), width=ew)
        elif expr in ("surprised", "scared"):
            d.ellipse([ex - 0.045 * u, ey - 0.045 * u, ex + 0.045 * u, ey + 0.045 * u], outline=led, width=ew)
        elif expr == "sad":
            d.arc([ex - 0.045 * u, ey - 0.0 * u, ex + 0.045 * u, ey + 0.08 * u], 200, 340, fill=led, width=ew)
        else:
            d.rounded_rectangle([ex - 0.035 * u, ey - 0.035 * u, ex + 0.035 * u, ey + 0.035 * u], radius=0.01 * u, fill=led)
    my = hy + 0.08 * u
    if mouth:
        for i in range(5):
            bh = (0.015 + 0.02 * mouth * (1 - abs(i - 2) / 3)) * u
            x = cx - 0.1 * u + i * 0.05 * u
            d.rectangle([x - 0.015 * u, my - bh, x + 0.015 * u, my + bh], fill=led)
    elif expr == "happy" or expr == "smug":
        d.arc([cx - 0.08 * u, my - 0.05 * u, cx + 0.08 * u, my + 0.03 * u], 20, 160, fill=led, width=ew)
    else:
        d.line([(cx - 0.07 * u, my), (cx + 0.07 * u, my)], fill=led, width=ew)


def _draw_mascot(d, L: Look, w, h, expr, mouth, blink, pose):
    u = h * 0.5
    cx = w / 2
    for side in (-1, 1):
        hand, elbow = _pose_hands(pose, cx, h * 0.45, u, side)
        d.line([(cx + side * 0.3 * u, h * 0.6), hand], fill=shade(L.blob, -0.2), width=int(0.07 * u))
    d.ellipse([cx - 0.42 * u, h * 0.2, cx + 0.42 * u, h * 0.98], fill=L.blob, outline=OUTLINE, width=int(0.016 * u))
    d.ellipse([cx - 0.25 * u, h * 0.28, cx - 0.05 * u, h * 0.4], fill=shade(L.blob, 0.4))
    _eyes(d, cx, h * 0.5, u, expr, blink, gap=0.13)
    _brows(d, cx, h * 0.5, u, expr, OUTLINE, gap=0.13)
    _mouth(d, cx, h * 0.64, u, expr, mouth)


SPRITE_RATIO = 0.82  # width / height


@lru_cache(maxsize=512)
def _render(key: tuple, height: int) -> Image.Image:
    ch_id, name, kind, role, acc, pal, expr, mouth, blink, pose = key
    ch = Character(id=ch_id, name=name, kind=kind, role=role, accessories=list(acc), palette=dict(pal))
    L = Look(ch)
    s = 2
    w, h = int(height * SPRITE_RATIO), int(height)
    big = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    if kind == "human":
        _draw_human(d, L, w * s, h * s, expr, mouth, blink, pose)
    elif kind in ("cat", "dog"):
        _draw_animal(d, L, w * s, h * s, expr, mouth, blink, pose, kind)
    elif kind == "robot":
        _draw_robot(d, L, w * s, h * s, expr, mouth, blink, pose)
    else:
        _draw_mascot(d, L, w * s, h * s, expr, mouth, blink, pose)
    return big.resize((w, h), Image.LANCZOS)


def sprite(ch: Character, height: int, expr="neutral", mouth=0, blink=False, pose="down") -> Image.Image:
    key = (ch.id, ch.name, ch.kind, ch.role, tuple(ch.accessories), tuple(sorted(ch.palette.items())),
           expr, int(mouth), bool(blink), pose)
    return _render(key, int(height))


def pose_for(action: str, t: float) -> str:
    if action == "type":
        return "type"
    if action == "celebrate":
        return "up"
    if action == "talk":
        return "wave" if int(t * 0.7) % 3 == 1 else "down"
    return "down"
