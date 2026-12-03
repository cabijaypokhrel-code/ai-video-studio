"""Per-scene frame renderer. frame(t) returns an RGB image of the scene at local
time t: camera move over the painted stage (or an AI image), animated
characters with lip-sync/blinks/gestures, props, particles and motion graphics."""
from __future__ import annotations

import math
import random
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from ..models import Scene, VideoPlan
from ..topic import seed_for
from . import graphics
from .backgrounds import Stage, paint
from .characters import SPRITE_RATIO, pose_for, sprite
from .draw import composite_at, ease_out, ease_out_back, font, paste_center
from .props import prop

OVERSCAN = 1.14


@lru_cache(maxsize=32)
def _stage(setting: str, size: tuple, palette: tuple, seed: int) -> tuple[Stage, Image.Image, Image.Image]:
    st = paint(setting, size, list(palette), seed)
    rgba = st.bg.convert("RGBA")
    dim = st.bg.filter(ImageFilter.GaussianBlur(size[0] // 120)).convert("RGBA")
    dim.alpha_composite(Image.new("RGBA", size, (8, 10, 20, 120)))
    return st, rgba, dim


def _cover(img: Image.Image, size) -> Image.Image:
    return ImageOps.fit(img.convert("RGB"), size, Image.LANCZOS)


class SceneRenderer:
    def __init__(self, scene: Scene, plan: VideoPlan, size: tuple[int, int], envelope: np.ndarray | None,
                 fps: int, seed: int = 0, stickers: bool = True, thumb: bool = False):
        self.s, self.plan, self.W, self.H, self.fps = scene, plan, size[0], size[1], fps
        self.v = scene.visual
        self.env = envelope if envelope is not None else np.zeros(1)
        self.portrait = self.H > self.W
        self.big = (int(self.W * OVERSCAN), int(self.H * OVERSCAN))
        self.accent = plan.palette[1] if len(plan.palette) > 1 else "#FF6B6B"
        self.accent2 = plan.palette[2] if len(plan.palette) > 2 else "#FFD23F"
        self.rnd = random.Random(seed * 31 + scene.index)
        self.chars = [c for c in plan.characters if c.id in self.v.characters]
        self.graphic = self.v.kind not in ("character", "news")
        self.ai_bg = None
        if scene.image_path:
            try:
                self.ai_bg = _cover(Image.open(scene.image_path), self.big).convert("RGBA")
            except Exception:
                self.ai_bg = None
        seed_setting = seed_for(plan.topic) & 0xFFFF
        self.stage, self.bg, self.bg_dim = _stage(self.v.setting, self.big, tuple(plan.palette), seed_setting)
        if self.ai_bg is not None:
            self.bg = self.ai_bg
            dim = self.ai_bg.filter(ImageFilter.GaussianBlur(self.W // 120))
            dim.alpha_composite(Image.new("RGBA", self.big, (8, 10, 20, 120)))
            self.bg_dim = dim
        self.fg_box = self.stage.fg.getbbox() if (self.stage.fg is not None and self.ai_bg is None) else None
        self.fg_crop = self.stage.fg.crop(self.fg_box) if self.fg_box else None
        self.blink_phase = self.rnd.uniform(0, 3)
        self.thumb = thumb
        self.reader = None
        if scene.video_path:
            from .stock import ClipReader
            self.reader = ClipReader(scene.video_path, (self.W, self.H), fps)
            self._shade = Image.new("RGB", (self.W, self.H), (8, 10, 20))
        self._sticker = None if not stickers else graphics.sticker(scene.on_screen_text.upper(), self.W, self.accent2,
                                         tilt=self.rnd.choice([-5, -3, 3, 5])) if scene.on_screen_text else None

    # ------------------------------------------------------------------ camera
    def _camera(self, t: float):
        dur = max(0.5, self.s.duration)
        p = min(1.0, t / dur)
        cam = self.v.camera
        z, dx = 1.0, 0.0
        if cam == "slow_zoom_in":
            z = 1.0 + 0.07 * ease_out(p)
        elif cam == "slow_zoom_out":
            z = 1.07 - 0.07 * ease_out(p)
        elif cam == "punch_in":
            z = 1.0 + 0.1 * ease_out_back(t / 0.35) if t < 0.6 else 1.1 + 0.02 * p
        elif cam == "pan_left":
            dx = 0.5 - p
        elif cam == "pan_right":
            dx = p - 0.5
        bw, bh = self.big
        cw, ch = self.W / z, self.H / z
        max_dx = (bw - cw) / 2
        cx = bw / 2 + dx * max_dx * 0.9
        cy = bh / 2
        return (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)

    # ------------------------------------------------------------------ characters
    def _mouth(self, t: float) -> int:
        i = int(t * self.fps)
        if i >= len(self.env):
            return 0
        e = self.env[i]
        return 2 if e > 0.5 else (1 if e > 0.16 else 0)

    def _char_layout(self):
        n = len(self.chars)
        st = self.stage
        bw, bh = self.big
        if self.portrait:
            sh = bh * (0.6 if n == 1 else 0.5)
            xs = [0.5] if n == 1 else [0.3, 0.7]
        else:
            sh = bh * (0.72 if n == 1 else 0.62)
            xs = [0.5] if n == 1 else [0.33, 0.67]
        if self.v.kind == "news":
            xs = [0.5] if n == 1 else [0.33, 0.67]
        if self.thumb and not self.portrait:
            sh = bh * 0.95
            xs = [0.7] if n == 1 else [0.6, 0.85]
        if st.desk_y and self.ai_bg is None:
            top = bh * st.desk_y - sh * 0.62
        else:
            top = bh * st.floor_y - sh
        return sh, [(bw * x, top) for x in xs]

    def _draw_world_chars(self, world: Image.Image, t: float):
        if not self.chars:
            return None
        sh, spots = self._char_layout()
        act, expr = self.v.action, self.v.expression
        talking = act == "talk" or self.v.kind == "news"
        heads = []
        for idx, (ch, (cx, top)) in enumerate(zip(self.chars, spots)):
            tt = t + idx * 0.37
            blink = ((tt + self.blink_phase) % 3.1) < 0.12
            mouth = self._mouth(t) if (talking and (idx == 0 or len(self.chars) == 1)) else 0
            pose = pose_for(act, tt)
            if expr == "thinking" and act in ("idle", "talk"):
                pose = "chin"
            img = sprite(ch, int(sh), expr, mouth, blink, pose)
            dx = dy = 0.0
            if act in ("idle", "talk", "type"):
                dy = math.sin(tt * 2 * math.pi * 0.9) * sh * 0.008
            if act == "type":
                dx = math.sin(tt * 30) * sh * 0.002
            elif act == "jump":
                dy = -abs(math.sin(tt * math.pi * 1.6)) * sh * 0.12
            elif act == "celebrate":
                dy = -abs(math.sin(tt * math.pi * 2.2)) * sh * 0.07
            elif act == "shake":
                dx = math.sin(tt * 45) * sh * 0.02 * max(0.15, 1 - t / 1.2)
            elif act == "walk":
                dx = (min(1, t / max(1, self.s.duration)) - 0.5) * self.big[0] * 0.12
                dy = -abs(math.sin(tt * math.pi * 2.4)) * sh * 0.02
            k = ease_out_back(t / 0.35) * 0.08 + 0.92 if t < 0.35 else 1.0  # squash-in on entrance
            if k != 1.0:
                img = img.resize((max(1, int(img.width * k)), max(1, int(img.height * (2 - k)))), Image.BILINEAR)
            x = cx - img.width / 2 + dx
            y = top + (sh - img.height) + dy
            # soft contact shadow
            if not self.stage.desk_y:
                sd = ImageDraw.Draw(world)
                sw = img.width * 0.45
                sd.ellipse([cx + dx - sw / 2, top + sh * 0.975, cx + dx + sw / 2, top + sh * 1.01], fill=(0, 0, 0, 60))
            composite_at(world, img, x, y)
            heads.append((cx + dx, y + img.height * 0.2, sh))
        return heads

    def _particles(self, world: Image.Image, t: float, heads):
        if not heads:
            return
        d = ImageDraw.Draw(world)
        hx, hy, sh = heads[0]
        expr, act = self.v.expression, self.v.action
        if expr == "sleepy":
            for i in range(3):
                ph = (t * 0.6 + i / 3) % 1
                d.text((hx + sh * (0.15 + ph * 0.15), hy - sh * (0.1 + ph * 0.25)), "Z",
                       font=font("black", int(sh * (0.05 + 0.04 * i))), fill=(255, 255, 255, int(255 * (1 - ph))),
                       stroke_width=3, stroke_fill=(40, 40, 60))
        elif expr in ("surprised", "scared") and t < 1.5:
            k = ease_out_back(t / 0.3)
            d.text((hx + sh * 0.22, hy - sh * 0.18), "!", font=font("black", int(sh * 0.14 * k + 2)),
                   fill=(255, 220, 40), stroke_width=5, stroke_fill=(30, 30, 40))
        elif expr == "thinking":
            for i in range(3):
                if t > i * 0.3:
                    r = sh * (0.012 + i * 0.01)
                    x, y = hx + sh * (0.2 + i * 0.06), hy - sh * (0.12 + i * 0.07)
                    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 230))
        if act == "celebrate" or expr == "happy" and "trophy" in self.v.props:
            rnd = random.Random(self.s.index)
            for i in range(60):
                x0, sp = rnd.uniform(0, self.big[0]), rnd.uniform(0.3, 0.7)
                y = ((t * sp + rnd.random()) % 1.0) * self.big[1]
                x = x0 + math.sin(t * 3 + i) * 20
                col = random.Random(i).choice([(255, 90, 90), (255, 210, 60), (80, 200, 255), (120, 230, 120), (200, 120, 255)])
                w = self.W * 0.012
                d.rectangle([x, y, x + w, y + w * 0.6], fill=col)

    def _props(self, world: Image.Image, t: float, heads):
        props = [p for p in self.v.props if p]
        if not props:
            return
        bw, bh = self.big
        base = int(min(bw, bh) * (0.17 if self.portrait else 0.13))
        hx = heads[0][0] if heads else bw / 2
        hy = heads[0][1] if heads else bh * 0.4
        sh = heads[0][2] if heads else bh * 0.4
        slots = [(-0.36, 0.05), (0.36, 0.05), (0.0, -0.32)]
        si = 0
        for i, name in enumerate(props[:3]):
            k = ease_out_back((t - 0.15 - i * 0.12) / 0.35)
            if k <= 0.02:
                continue
            if name == "laptop" and self.stage.desk_y and self.ai_bg is None:
                im = prop(name, int(base * 1.5))
                im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.BILINEAR)
                composite_at(world, im, hx - im.width / 2, bh * self.stage.desk_y - im.height * 0.78)
                continue
            if name == "bulb" or (name == "warning" and len(props) == 1):
                ox, oy = 0.0, -0.32
            else:
                ox, oy = slots[si % 2]
                si += 1
            bob = math.sin(t * 2.2 + i) * base * 0.06
            im = prop(name, base)
            if k != 1:
                im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.BILINEAR)
            paste_center(world, im, hx + ox * sh * 1.05, hy + oy * sh + sh * 0.05 + bob)

    # ------------------------------------------------------------------ frame
    def _video_frame(self, t: float) -> Image.Image:
        """Stock footage under the graphics; darkened behind title/stat/list cards for readability."""
        base = self.reader.frame(t)
        if self.graphic:
            base = Image.blend(base, self._shade, 0.5)
        return base.convert("RGBA")

    def frame(self, t: float) -> Image.Image:
        t = max(0.0, t)
        if self.reader is not None:
            return self._overlays(self._video_frame(t), t)
        world = (self.bg_dim if self.graphic else self.bg).copy()
        heads = None
        if not self.graphic and not (self.ai_bg is not None and self.v.kind == "character"):
            heads = self._draw_world_chars(world, t)
            if self.fg_crop is not None:
                composite_at(world, self.fg_crop, self.fg_box[0], self.fg_box[1])
            self._props(world, t, heads)
            self._particles(world, t, heads)
        elif self.graphic and self.v.kind == "icon" and self.v.props:
            self._props(world, t, None)
        hero_prop = self.v.props[0] if (self.graphic and self.v.kind in ("list", "stat", "quote", "title")
                                          and self.v.props) else None
        box = self._camera(t)
        out = world.resize((self.W, self.H), Image.BILINEAR, box=box)
        return self._overlays(out, t, hero_prop)

    def _overlays(self, out: Image.Image, t: float, hero_prop: str | None = None) -> Image.Image:
        """Motion graphics, icons and stickers on top of the scene background (drawing, image or video)."""
        if hero_prop:  # big animated icon filling the space between card and captions
            k = ease_out_back((t - 0.25) / 0.45)
            if k > 0.02:
                sz = int(min(self.W, self.H) * (0.3 if self.portrait else 0.26))
                im = prop(hero_prop, sz)
                im = im.resize((max(1, int(sz * k)), max(1, int(sz * k))), Image.BILINEAR)
                bob = math.sin(t * 2.4) * sz * 0.04
                rot = math.sin(t * 1.7) * 4
                im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
                low = {"stat": 0.62, "title": 0.62}.get(self.v.kind, 0.565)  # keep clear of headline + underline
                cx, cy = (self.W / 2, self.H * low) if self.portrait else (self.W * 0.82, self.H * 0.66)
                paste_center(out, im, cx, cy + bob)
        v = self.v
        if v.kind == "title":
            graphics.title(out, t, v.text or self.s.on_screen_text, v.subtext, self.accent, self.stage.dark)
        elif v.kind == "quote":
            graphics.quote(out, t, v.text, self.accent)
        elif v.kind == "stat":
            graphics.stat(out, t, v.text, v.subtext, self.accent2 if self.accent2 else self.accent)
        elif v.kind == "list":
            graphics.list_item(out, t, v.text, v.subtext or f"#{self.s.index}", self.accent)
        elif v.kind == "chart":
            graphics.chart(out, t, v.text, v.subtext, v.data, self.accent, self.stage.dark)
        elif v.kind == "timeline":
            graphics.timeline(out, t, v.text, v.data, self.accent)
        elif v.kind == "icon":
            if v.text:
                graphics.title(out, t, v.text, v.subtext, self.accent, True)
        elif v.kind == "news":
            graphics.news_lower_third(out, t, v.text or self.s.on_screen_text, v.subtext or "BREAKING", self.accent)
        if self._sticker is not None and t > 0.12 and (v.text or "").upper() != self.s.on_screen_text.upper():
            k = ease_out_back((t - 0.12) / 0.3)
            st = self._sticker
            if k < 0.99:
                st = st.resize((max(1, int(st.width * k)), max(1, int(st.height * k))), Image.BILINEAR)
            paste_center(out, st, self.W / 2, self.H * (0.17 if self.portrait else 0.14))
        return out
