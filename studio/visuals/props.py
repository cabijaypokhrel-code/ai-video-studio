"""Vector prop icons (laptop, coffee, money, ...) rendered with anti-aliasing."""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from .draw import font

O = (34, 30, 46)


def _draw(d: ImageDraw.ImageDraw, name: str, S: int):
    s = S
    lw = max(2, s // 40)
    if name == "laptop":
        d.rounded_rectangle([s * .12, s * .18, s * .88, s * .7], radius=s * .04, fill=(60, 66, 80), outline=O, width=lw)
        d.rectangle([s * .17, s * .23, s * .83, s * .65], fill=(120, 200, 255))
        for i in range(4):
            d.line([(s * .23, s * (.3 + i * .08)), (s * (.5 + (i % 2) * .2), s * (.3 + i * .08))], fill=(255, 255, 255), width=lw)
        d.polygon([(s * .04, s * .78), (s * .96, s * .78), (s * .88, s * .7), (s * .12, s * .7)], fill=(170, 176, 190), outline=O)
    elif name == "coffee":
        d.rounded_rectangle([s * .22, s * .3, s * .7, s * .86], radius=s * .06, fill=(255, 255, 255), outline=O, width=lw)
        d.arc([s * .58, s * .42, s * .86, s * .7], 270, 90, fill=O, width=lw * 3)
        d.rectangle([s * .22, s * .45, s * .7, s * .6], fill=(200, 90, 60))
        for k in range(3):
            x = s * (.32 + k * .13)
            d.arc([x, s * .06, x + s * .1, s * .26], 90, 270, fill=(180, 180, 190), width=lw * 2)
    elif name == "money":
        for k in range(3):
            y = s * (.55 - k * .14)
            d.rounded_rectangle([s * .1, y, s * .9, y + s * .3], radius=s * .03, fill=(46, 160, 90), outline=O, width=lw)
            d.ellipse([s * .4, y + s * .05, s * .6, y + s * .25], outline=(220, 255, 220), width=lw)
        d.text((s * .5, s * .41), "$", font=font("black", int(s * .18)), fill=(220, 255, 220), anchor="mm")
    elif name == "coin":
        d.ellipse([s * .12, s * .12, s * .88, s * .88], fill=(247, 147, 26), outline=O, width=lw)
        d.ellipse([s * .2, s * .2, s * .8, s * .8], outline=(255, 210, 120), width=lw * 2)
        d.text((s * .5, s * .5), "₿", font=font("black", int(s * .4)), fill=(255, 255, 255), anchor="mm")
    elif name == "phone":
        d.rounded_rectangle([s * .3, s * .08, s * .7, s * .92], radius=s * .07, fill=(30, 30, 40), outline=O, width=lw)
        d.rounded_rectangle([s * .34, s * .15, s * .66, s * .82], radius=s * .03, fill=(130, 210, 255))
        d.rounded_rectangle([s * .38, s * .25, s * .6, s * .35], radius=s * .02, fill=(255, 255, 255))
        d.rounded_rectangle([s * .4, s * .42, s * .62, s * .52], radius=s * .02, fill=(80, 220, 120))
    elif name == "clock":
        d.ellipse([s * .1, s * .1, s * .9, s * .9], fill=(255, 255, 255), outline=O, width=lw * 2)
        for i in range(12):
            a = i * math.pi / 6
            d.line([(s * .5 + math.cos(a) * s * .33, s * .5 + math.sin(a) * s * .33),
                    (s * .5 + math.cos(a) * s * .37, s * .5 + math.sin(a) * s * .37)], fill=O, width=lw)
        d.line([(s * .5, s * .5), (s * .5, s * .24)], fill=O, width=lw * 2)
        d.line([(s * .5, s * .5), (s * .68, s * .58)], fill=(220, 40, 40), width=lw * 2)
    elif name == "bulb":
        d.ellipse([s * .2, s * .08, s * .8, s * .66], fill=(255, 220, 80), outline=O, width=lw)
        d.rectangle([s * .37, s * .64, s * .63, s * .84], fill=(150, 150, 160), outline=O, width=lw)
        for a in range(-60, 241, 50):
            r = math.radians(a)
            d.line([(s * .5 + math.cos(r) * s * .4, s * .37 - math.sin(r) * s * .4),
                    (s * .5 + math.cos(r) * s * .48, s * .37 - math.sin(r) * s * .48)], fill=(255, 200, 40), width=lw * 2)
    elif name == "trophy":
        d.polygon([(s * .25, s * .12), (s * .75, s * .12), (s * .68, s * .5), (s * .32, s * .5)], fill=(255, 196, 40), outline=O)
        d.arc([s * .08, s * .14, s * .36, s * .42], 90, 270, fill=(255, 196, 40), width=lw * 3)
        d.arc([s * .64, s * .14, s * .92, s * .42], 270, 90, fill=(255, 196, 40), width=lw * 3)
        d.rectangle([s * .44, s * .5, s * .56, s * .72], fill=(230, 170, 30))
        d.rounded_rectangle([s * .28, s * .72, s * .72, s * .86], radius=s * .02, fill=(120, 70, 30))
    elif name == "globe":
        d.ellipse([s * .1, s * .1, s * .9, s * .9], fill=(60, 150, 230), outline=O, width=lw)
        for blob in ([.25, .25, .5, .45], [.5, .45, .75, .75], [.3, .6, .45, .8]):
            d.ellipse([s * blob[0], s * blob[1], s * blob[2], s * blob[3]], fill=(80, 190, 110))
        d.arc([s * .3, s * .1, s * .7, s * .9], 0, 360, fill=(220, 240, 255), width=lw)
        d.line([(s * .1, s * .5), (s * .9, s * .5)], fill=(220, 240, 255), width=lw)
    elif name == "rocket":
        d.polygon([(s * .5, s * .05), (s * .66, s * .3), (s * .66, s * .7), (s * .34, s * .7), (s * .34, s * .3)], fill=(240, 240, 245), outline=O)
        d.ellipse([s * .42, s * .28, s * .58, s * .44], fill=(90, 170, 240), outline=O)
        d.polygon([(s * .34, s * .5), (s * .18, s * .75), (s * .34, s * .7)], fill=(230, 60, 60))
        d.polygon([(s * .66, s * .5), (s * .82, s * .75), (s * .66, s * .7)], fill=(230, 60, 60))
        d.polygon([(s * .4, s * .7), (s * .6, s * .7), (s * .5, s * .95)], fill=(255, 170, 40))
    elif name == "book":
        d.polygon([(s * .5, s * .25), (s * .1, s * .15), (s * .1, s * .78), (s * .5, s * .88)], fill=(70, 120, 220), outline=O)
        d.polygon([(s * .5, s * .25), (s * .9, s * .15), (s * .9, s * .78), (s * .5, s * .88)], fill=(90, 140, 240), outline=O)
        for i in range(3):
            d.line([(s * .58, s * (.35 + i * .12)), (s * .82, s * (.3 + i * .12))], fill=(230, 240, 255), width=lw)
    elif name == "papers":
        for k, ang in enumerate((-8, 5, 0)):
            x, y = s * (.18 + k * .04), s * (.1 + k * .04)
            d.rectangle([x, y, x + s * .55, y + s * .72], fill=(255, 255, 255), outline=O, width=lw)
            for i in range(5):
                d.line([(x + s * .07, y + s * (.12 + i * .11)), (x + s * .47, y + s * (.12 + i * .11))], fill=(170, 180, 200), width=lw)
    elif name == "chart":
        d.rounded_rectangle([s * .08, s * .1, s * .92, s * .85], radius=s * .04, fill=(255, 255, 255), outline=O, width=lw)
        for i, hgt in enumerate((.2, .35, .3, .5, .6)):
            x = s * (.17 + i * .15)
            d.rectangle([x, s * (.76 - hgt), x + s * .1, s * .76], fill=(16, 185, 129))
        d.line([(s * .17, s * .6), (s * .4, s * .45), (s * .6, s * .5), (s * .85, s * .2)], fill=(239, 68, 68), width=lw * 2)
    elif name == "robot_screen":
        d.rounded_rectangle([s * .08, s * .12, s * .92, s * .76], radius=s * .05, fill=(16, 22, 40), outline=(0, 229, 255), width=lw * 2)
        d.rounded_rectangle([s * .3, s * .3, s * .42, s * .44], radius=s * .02, fill=(0, 229, 255))
        d.rounded_rectangle([s * .58, s * .3, s * .7, s * .44], radius=s * .02, fill=(0, 229, 255))
        d.arc([s * .35, s * .42, s * .65, s * .62], 20, 160, fill=(0, 229, 255), width=lw * 2)
        d.rectangle([s * .45, s * .76, s * .55, s * .88], fill=(80, 90, 110))
    elif name == "plant":
        d.polygon([(s * .3, s * .6), (s * .7, s * .6), (s * .64, s * .92), (s * .36, s * .92)], fill=(196, 98, 60), outline=O)
        for a in (-50, -20, 10, 40, 70, 100, 130):
            r = math.radians(a - 90 + 45)
            cx, cy = s * .5 + math.cos(r) * s * .2, s * .38 + math.sin(r) * s * .2
            d.ellipse([cx - s * .09, cy - s * .14, cx + s * .09, cy + s * .14], fill=(52, 168, 83))
    elif name == "flag":
        d.line([(s * .25, s * .08), (s * .25, s * .95)], fill=O, width=lw * 2)
        d.polygon([(s * .27, s * .1), (s * .85, s * .22), (s * .27, s * .42)], fill=(239, 68, 68), outline=O)
    elif name == "camera":
        d.rounded_rectangle([s * .1, s * .3, s * .9, s * .8], radius=s * .06, fill=(50, 54, 66), outline=O, width=lw)
        d.rectangle([s * .35, s * .2, s * .6, s * .3], fill=(50, 54, 66))
        d.ellipse([s * .33, s * .38, s * .67, s * .72], fill=(30, 30, 40), outline=(160, 170, 190), width=lw * 2)
        d.ellipse([s * .44, s * .47, s * .54, s * .57], fill=(120, 190, 255))
    elif name == "heart":
        d.ellipse([s * .1, s * .15, s * .52, s * .55], fill=(239, 68, 100))
        d.ellipse([s * .48, s * .15, s * .9, s * .55], fill=(239, 68, 100))
        d.polygon([(s * .12, s * .42), (s * .88, s * .42), (s * .5, s * .88)], fill=(239, 68, 100))
    elif name == "warning":
        d.polygon([(s * .5, s * .08), (s * .94, s * .88), (s * .06, s * .88)], fill=(255, 200, 40), outline=O)
        d.text((s * .5, s * .6), "!", font=font("black", int(s * .45)), fill=O, anchor="mm")
    else:  # star
        pts = []
        for i in range(10):
            r = s * (.45 if i % 2 == 0 else .2)
            a = -math.pi / 2 + i * math.pi / 5
            pts.append((s * .5 + math.cos(a) * r, s * .52 + math.sin(a) * r))
        d.polygon(pts, fill=(255, 210, 40), outline=O)


@lru_cache(maxsize=256)
def prop(name: str, size: int) -> Image.Image:
    big = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    _draw(ImageDraw.Draw(big), name, size * 2)
    return big.resize((size, size), Image.LANCZOS)
