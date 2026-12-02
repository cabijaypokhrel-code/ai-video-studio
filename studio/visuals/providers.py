"""Optional AI image providers. The procedural illustrator is always available;
these are used only when enabled via AVS_IMAGES and they work, otherwise the
scene silently falls back to procedural art.

  AVS_IMAGES=procedural    (default) vector illustrations, offline, consistent characters
  AVS_IMAGES=pollinations  free hosted FLUX/SD endpoint (no key; network required; rate-limited)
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
    }.get(category, "high quality digital illustration, detailed, vibrant")


class Pollinations:
    name = "pollinations"

    def generate(self, prompt: str, size, out: Path, seed: int) -> Path:
        q = urllib.parse.quote(prompt[:800])
        url = f"https://image.pollinations.ai/prompt/{q}?width={size[0]}&height={size[1]}&seed={seed}&nologo=true"
        with urllib.request.urlopen(url, timeout=120) as r:
            data = r.read()
        if len(data) < 5000:
            raise RuntimeError("image too small / error page")
        out.write_bytes(data)
        return out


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


PROVIDERS = {"pollinations": Pollinations, "stability": Stability, "diffusers": LocalDiffusers}


def get_provider():
    name = settings.image_provider.lower()
    cls = PROVIDERS.get(name)
    return cls() if cls else None


def scene_prompt(plan, scene) -> str:
    chars = {c.id: c for c in plan.characters}
    base = scene.visual.image_prompt
    if not base:
        who = ", ".join(f"{chars[c].name}, a {chars[c].kind} {chars[c].role}".strip() for c in scene.visual.characters if c in chars)
        base = f"{who + ' ' if who else ''}{scene.visual.expression} in a {scene.visual.setting}, {scene.narration[:160]}"
    return f"{base}. {_style_suffix(plan.category)}. no text, no watermark"
