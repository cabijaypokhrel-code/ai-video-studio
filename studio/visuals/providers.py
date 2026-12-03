"""Optional AI image providers. The procedural illustrator is always available;
these are used only when enabled via AVS_IMAGES and they work, otherwise the
scene silently falls back to procedural art.

  AVS_IMAGES=auto          (default) free AI images from Pollinations, cartoon art for any scene that fails
  AVS_IMAGES=procedural    vector illustrations only, fully offline, consistent characters
  AVS_IMAGES=pollinations  same as auto
  AVS_IMAGES=stability     Stability AI API (paid; STABILITY_API_KEY)
  AVS_IMAGES=diffusers     local Stable Diffusion / SD-Turbo via `diffusers` (needs a GPU for sane speed)

NOTE: only the procedural provider was testable in the development container
(no GPU, image APIs blocked); the others are implemented against their public
APIs but untested here.
"""
from __future__ import annotations

import logging
import os
import urllib.parse
import urllib.request
from pathlib import Path

from ..config import settings

log = logging.getLogger(__name__)


def _style_suffix(category: str) -> str:
    return {
        "comedy": "vibrant cartoon illustration, expressive faces, comedic, bright colors",
        "cartoon": "cute 3D cartoon render, pixar style, soft lighting",
        "finance": "clean professional corporate photography, modern office, shallow depth of field",
        "news": "photojournalism, realistic, news broadcast quality",
        "story": "cinematic film still, dramatic lighting, 35mm, highly detailed",
        "cinematic": "epic cinematic film still, anamorphic, dramatic volumetric light",
        "motivation": "inspiring cinematic photo, golden hour, epic landscape",
        "history": "historical illustration, documentary style, muted film tones",
        "tech": "futuristic sci-fi concept art, neon, high-tech",
        "romance": "romantic cinematic film still, warm golden light, soft focus, emotional",
    }.get(category, "high quality digital illustration, detailed, vibrant")


class Pollinations:
    """Free AI images (no account/key). Tested: ~5 s per 576x1024 image. The anonymous
    tier stamps a small logo in the bottom-right corner, which is cropped off."""
    name = "pollinations"

    def generate(self, prompt: str, size, out: Path, seed: int) -> Path:
        import io
        import time
        from PIL import Image
        portrait = size[1] > size[0]
        w, h = (768, 1408) if portrait else (1408, 768)
        q = urllib.parse.quote(prompt[:700])
        url = f"https://image.pollinations.ai/prompt/{q}?width={w}&height={h}&seed={seed % 1_000_000}&nologo=true"
        last = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "ai-video-studio/1.0"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    ctype = r.headers.get("Content-Type", "")
                    data = r.read()
                if not ctype.startswith("image/") or len(data) < 5000:
                    raise RuntimeError(f"not an image ({ctype}, {len(data)} bytes)")
                img = Image.open(io.BytesIO(data)).convert("RGB")
                cw, ch = img.size
                img = img.crop((0, 0, cw, int(ch * 0.93)))  # remove the corner logo strip
                img.save(out)
                return out
            except Exception as e:  # rate limit / timeout: back off and retry
                last = e
                time.sleep(3 + attempt * 4)
        raise RuntimeError(f"pollinations failed: {last}")


class Stability:
    name = "stability"

    def generate(self, prompt: str, size, out: Path, seed: int) -> Path:
        key = os.environ.get("STABILITY_API_KEY")
        if not key:
            raise RuntimeError("STABILITY_API_KEY not set")
        import uuid
        boundary = uuid.uuid4().hex
        ar = "9:16" if size[1] > size[0] else "16:9"
        fields = {"prompt": prompt[:1500], "aspect_ratio": ar, "output_format": "png", "seed": str(seed % 4294967294)}
        body = b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                        for k, v in fields.items()) + f"--{boundary}--\r\n".encode()
        req = urllib.request.Request("https://api.stability.ai/v2beta/stable-image/generate/core", data=body,
                                     headers={"Authorization": f"Bearer {key}", "Accept": "image/*",
                                              "Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=180) as r:
            out.write_bytes(r.read())
        return out


class LocalDiffusers:
    name = "diffusers"
    _pipe = None

    def generate(self, prompt: str, size, out: Path, seed: int) -> Path:
        import torch
        from diffusers import AutoPipelineForText2Image
        model = os.environ.get("AVS_DIFFUSERS_MODEL", "stabilityai/sd-turbo")
        if LocalDiffusers._pipe is None:
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            dtype = torch.float16 if dev == "cuda" else torch.float32
            LocalDiffusers._pipe = AutoPipelineForText2Image.from_pretrained(model, torch_dtype=dtype).to(dev)
        w, h = (512, 912) if size[1] > size[0] else (912, 512)
        g = torch.Generator().manual_seed(seed)
        img = LocalDiffusers._pipe(prompt=prompt, num_inference_steps=2, guidance_scale=0.0, width=w // 8 * 8,
                                   height=h // 8 * 8, generator=g).images[0]
        img.save(out)
        return out


PROVIDERS = {"auto": Pollinations, "pollinations": Pollinations, "stability": Stability,
             "diffusers": LocalDiffusers}


def get_provider(choice: str | None = None):
    name = (choice or settings.image_provider).lower()
    cls = PROVIDERS.get(name)
    return cls() if cls else None


_COLOURS = {"black": (20, 20, 20), "dark brown": (74, 44, 26), "brown": (139, 90, 43), "blonde": (217, 164, 65),
            "grey": (109, 109, 109), "auburn": (181, 70, 46), "blue": (59, 130, 246), "red": (239, 68, 68),
            "green": (16, 185, 129), "yellow": (245, 158, 11), "purple": (139, 92, 246), "pink": (236, 72, 153),
            "teal": (20, 184, 166), "orange": (249, 115, 22), "white": (240, 240, 240), "navy": (30, 41, 59)}


def _colour_name(rgb) -> str:
    return min(_COLOURS, key=lambda k: sum((a - b) ** 2 for a, b in zip(_COLOURS[k], rgb)))


def describe_character(ch) -> str:
    """Stable visual description so a character looks the same in every generated image."""
    from .characters import Look
    L = Look(ch)
    if ch.kind == "cat":
        return f"a cute {_colour_name(L.fur)} cat"
    if ch.kind == "dog":
        return f"a friendly {_colour_name(L.fur)} dog"
    if ch.kind == "robot":
        return f"a friendly {_colour_name(L.metal)} robot with glowing {_colour_name(L.led)} eyes"
    if ch.kind == "mascot":
        return f"a cute round {_colour_name(L.blob)} cartoon mascot"
    hair = "bald" if L.hair_style == "bald" else f"{L.hair_style if L.hair_style != 'side' else 'short'} " \
        f"{_colour_name(L.hair)} hair"
    outfit = f"a dark suit and tie" if L.suit else f"a {_colour_name(L.shirt)} shirt"
    extra = " and glasses" if "glasses" in ch.accessories else ""
    role = f", a {ch.role}" if ch.role else ""
    return f"{ch.name}{role}, a young adult with {hair}, wearing {outfit}{extra}"


_PLACES = {"office": "a modern office", "city": "a city street", "space": "outer space with stars and planets",
           "nature": "green countryside", "mountains": "majestic Himalayan mountains", "home": "a cozy cafe",
           "newsroom": "a TV news studio", "classroom": "a classroom", "studio": "a stylish studio",
           "market": "a stock market trading floor with screens", "lab": "a high-tech lab with glowing screens",
           "night": "a city at night", "beach": "a beach at sunset", "museum": "an old museum"}
_MOOD = {"happy": "smiling", "sad": "sad", "surprised": "surprised", "angry": "angry", "smug": "confident",
         "sleepy": "sleepy", "thinking": "thoughtful", "scared": "scared", "neutral": "calm"}


def scene_prompt(plan, scene) -> str:
    chars = {c.id: c for c in plan.characters}
    v = scene.visual
    place = _PLACES.get(v.setting, v.setting)
    who = [describe_character(chars[c]) for c in v.characters if c in chars]
    if v.image_prompt:  # the LLM or the user's script described the shot
        base = v.image_prompt
        if who:
            base += ". Characters: " + "; ".join(who)
    elif who and v.kind in ("character", "news"):
        base = f"{' and '.join(who)}, {_MOOD.get(v.expression, '')}, in {place}. Moment: {scene.narration[:180]}"
    else:  # graphic cards get an atmospheric background (it is dimmed behind the text)
        base = f"{place}, atmospheric background about {plan.concept or plan.topic}"[:300]
    return f"{base}. {_style_suffix(plan.category)}. no text, no letters, no logos, no watermark"
