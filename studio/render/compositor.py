"""Assembles scenes into the final video: timeline, transitions, captions,
category overlays, parallel frame rendering and FFmpeg encoding."""
from __future__ import annotations

import logging
import math
import os
import random
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..config import settings
from ..models import VideoPlan
from ..subtitles import CaptionRenderer, Cue
from ..visuals.draw import ease_in_out, vignette
from ..visuals.scene import SceneRenderer

log = logging.getLogger(__name__)

TRANS_DUR = {"crossfade": 0.35, "dip": 0.45, "flash": 0.3, "slide": 0.3, "whip": 0.24, "zoom": 0.32,
             "glitch": 0.26, "cut": 0.0}


def ffmpeg_bin() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # pragma: no cover
        raise RuntimeError("FFmpeg not found. Install ffmpeg or `pip install imageio-ffmpeg`.") from e


@dataclass
class RenderJob:
    plan: VideoPlan
    size: tuple[int, int]
    fps: int
    total: float
    envelopes: list
    cues: list[Cue]
    caption_style: str
    overlay: str
    transitions: list[str]
    captions: bool = True
    stickers: bool = True
    thumb: bool = False


# ----------------------------------------------------------------------------- transitions
def _hblur(img: Image.Image, amount: int) -> Image.Image:
    if amount < 2:
        return img
    w, h = img.size
    return img.resize((max(1, w // amount), h), Image.BILINEAR).resize((w, h), Image.BILINEAR)


def _zoom(img: Image.Image, z: float) -> Image.Image:
    w, h = img.size
    cw, ch = w / z, h / z
    return img.resize((w, h), Image.BILINEAR, box=((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2))


def transition(kind: str, A: Image.Image, B: Image.Image, p: float, rnd: random.Random) -> Image.Image:
    W, H = A.size
    p = min(1.0, max(0.0, p))
    e = ease_in_out(p)
    if kind == "crossfade":
        return Image.blend(A, B, e)
    if kind == "dip":
        black = Image.new("RGB", A.size, (0, 0, 0))
        return Image.blend(A, black, min(1, p * 2)) if p < 0.5 else Image.blend(black, B, (p - 0.5) * 2)
    if kind == "flash":
        white = Image.new("RGB", A.size, (255, 255, 255))
        base = A if p < 0.5 else B
        return Image.blend(base, white, max(0.0, 1 - abs(2 * p - 1)) * 0.9)
    if kind in ("slide", "whip"):
        off = int(e * W)
        out = Image.new("RGB", A.size)
        out.paste(A, (-off, 0))
        out.paste(B, (W - off, 0))
        if kind == "whip":
            out = _hblur(out, int(2 + 40 * math.sin(math.pi * p)))
        return out
    if kind == "zoom":
        if p < 0.5:
            return Image.blend(_zoom(A, 1 + 0.5 * e), B, max(0, e - 0.3) * 0.6)
        return Image.blend(A, _zoom(B, 1.25 - 0.25 * ease_in_out((p - 0.5) * 2)), min(1, 0.4 + e * 0.6))
    if kind == "glitch":
        base = A if p < 0.5 else B
        r, g, b = base.split()
        k = int(W * 0.02 * math.sin(math.pi * p))
        rr, bb = Image.new("L", A.size), Image.new("L", A.size)
        rr.paste(r, (k, 0))
        bb.paste(b, (-k, 0))
        out = Image.merge("RGB", (rr, g, bb))
        d = out.copy()
        for _ in range(6):
            y0 = rnd.randint(0, H - 20)
            hh = rnd.randint(8, max(9, H // 20))
            strip = d.crop((0, y0, W, y0 + hh))
            out.paste(strip, (rnd.randint(-W // 15, W // 15), y0))
        return out
    return A if p < 0.5 else B


# ----------------------------------------------------------------------------- overlays
def build_overlays(kind: str, size, n_grain: int = 4) -> list[Image.Image]:
    W, H = size
    portrait = H > W
    base = vignette(size, 0.32)
    if kind == "letterbox" and not portrait:
        d = ImageDraw.Draw(base)
        bh = int(H * 0.075)
        d.rectangle([0, 0, W, bh], fill=(0, 0, 0, 255))
        d.rectangle([0, H - bh, W, H], fill=(0, 0, 0, 255))
    elif kind == "scanlines":
        lines = Image.new("RGBA", size, (0, 0, 0, 0))
        d = ImageDraw.Draw(lines)
        for y in range(0, H, 5):
            d.line([(0, y), (W, y)], fill=(0, 0, 0, 28))
        base.alpha_composite(lines)
    elif kind == "grid":
        g = Image.new("RGBA", size, (0, 0, 0, 0))
        d = ImageDraw.Draw(g)
        step = W // 12
        for x in range(0, W, step):
            d.line([(x, 0), (x, H)], fill=(255, 255, 255, 10))
        for y in range(0, H, step):
            d.line([(0, y), (W, y)], fill=(255, 255, 255, 10))
        base.alpha_composite(g)
    if kind in ("grain", "letterbox"):
        out = []
        rng = np.random.default_rng(7)
        for _ in range(n_grain):
            small = (W // 3, H // 3)
            noise = rng.normal(128, 40, (small[1], small[0])).clip(0, 255).astype(np.uint8)
            n = Image.fromarray(noise, "L").resize(size, Image.BILINEAR)
            layer = Image.merge("RGBA", (n, n, n, Image.new("L", size, 14)))
            frame = base.copy()
            frame.alpha_composite(layer)
            out.append(frame)
        return out
    return [base]


# ----------------------------------------------------------------------------- timeline
def scene_at(starts: list[float], t: float) -> int:
    i = 0
    for k, s in enumerate(starts):
        if t >= s:
            i = k
    return i


class FrameMaker:
    def __init__(self, job: RenderJob):
        self.job = job
        plan = job.plan
        self.renderers = [SceneRenderer(s, plan, job.size, job.envelopes[i], job.fps, seed=i,
                                        stickers=job.stickers, thumb=job.thumb)
                          for i, s in enumerate(plan.scenes)]
        self.starts = [s.start for s in plan.scenes]
        self.overlays = build_overlays(job.overlay, job.size)
        self.captions = CaptionRenderer(job.cues, job.caption_style, job.size, plan.palette[1]) if job.captions else None
        self.rnd = random.Random(1)

    def frame(self, fi: int) -> Image.Image:
        job = self.job
        t = fi / job.fps
        scenes = job.plan.scenes
        i = scene_at(self.starts, t)
        img = None
        # transition into scene i+1 (centred on its start) or out of scene i-1
        for j in (i, i + 1):
            if 0 < j < len(scenes):
                kind = job.transitions[j]
                d = TRANS_DUR.get(kind, 0.3)
                b = self.starts[j]
                if d > 0 and b - d / 2 <= t < b + d / 2:
                    A = self.renderers[j - 1].frame(t - self.starts[j - 1]).convert("RGB")
                    B = self.renderers[j].frame(max(0.0, t - b)).convert("RGB")
                    img = transition(kind, A, B, (t - (b - d / 2)) / d, self.rnd).convert("RGBA")
                    break
        if img is None:
            img = self.renderers[i].frame(t - self.starts[i])
            if img.mode != "RGBA":
                img = img.convert("RGBA")
        ov = self.overlays[fi % len(self.overlays)]
        img.alpha_composite(ov)
        if self.captions:
            self.captions.draw(img, t)
        return img.convert("RGB")


def _encode_cmd(path: str, size, fps, audio: str | None = None) -> list[str]:
    cmd = [ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-"]
    cmd += ["-c:v", "libx264", "-preset", settings.x264_preset, "-crf", str(settings.crf), "-pix_fmt", "yuv420p",
            "-profile:v", "high", "-g", str(fps * 2), path]
    return cmd


def _render_chunk(args) -> str:
    job, f0, f1, path = args
    fm = FrameMaker(job)
    proc = subprocess.Popen(_encode_cmd(path, job.size, job.fps), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for fi in range(f0, f1):
            proc.stdin.write(fm.frame(fi).tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg segment failed: {err[-500:]}")
    except BrokenPipeError:
        raise RuntimeError(f"ffmpeg crashed: {proc.stderr.read().decode(errors='ignore')[-500:]}")
    return path


def render(job: RenderJob, audio_path: str, out_path: str, workdir: Path, progress=None, workers: int | None = None) -> str:
    n_frames = int(math.ceil(job.total * job.fps))
    workers = workers or max(1, min(os.cpu_count() or 1, 6))
    chunks = max(1, min(workers * 2, n_frames // (job.fps * 2) or 1))
    bounds = np.linspace(0, n_frames, chunks + 1).astype(int)
    segs = [(job, int(bounds[k]), int(bounds[k + 1]), str(workdir / f"seg_{k:03d}.mp4")) for k in range(chunks)]
    done = 0
    try:
        if workers > 1 and chunks > 1:
            with ProcessPoolExecutor(max_workers=workers) as ex:
                for _ in ex.map(_render_chunk, segs):
                    done += 1
                    if progress:
                        progress(done / chunks)
        else:
            raise RuntimeError("single")
    except Exception as e:
        if str(e) != "single":
            log.warning("parallel render failed (%s); falling back to single process", e)
        done = 0
        for s in segs:
            _render_chunk(s)
            done += 1
            if progress:
                progress(done / chunks)
    lst = workdir / "segments.txt"
    lst.write_text("".join(f"file '{Path(s[3]).name}'\n" for s in segs), encoding="utf-8")
    cmd = [ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", audio_path,
           "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
           "-af", f"loudnorm=I={settings.target_lufs}:TP=-1.5:LRA=11", "-ar", "48000",
           "-t", f"{job.total:.3f}", "-movflags", "+faststart", out_path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg mux failed: {r.stderr[-800:]}")
    return out_path


def render_still(job: RenderJob, t: float) -> Image.Image:
    job2 = RenderJob(**{**job.__dict__, "captions": False, "stickers": False})
    return FrameMaker(job2).frame(int(t * job.fps))
