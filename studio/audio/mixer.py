"""Builds the final soundtrack: narration + ducked music + sound effects."""
from __future__ import annotations

import numpy as np
import soundfile as sf

from . import music, sfx

SR = 48000


def to48k(y: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return y.astype(np.float32)
    n_new = int(round(len(y) * SR / sr))
    return np.interp(np.linspace(0, len(y) - 1, n_new), np.arange(len(y)), y).astype(np.float32)


def envelope(voice: np.ndarray, win: float = 0.05) -> np.ndarray:
    w = int(win * SR)
    n = len(voice) // w + 1
    pad = np.zeros(n * w, np.float32)
    pad[: len(voice)] = np.abs(voice)
    e = pad.reshape(n, w).max(axis=1)
    return np.repeat(e, w)[: len(voice)]


def duck_gain(voice: np.ndarray, depth: float = 0.6, attack=0.06, release=0.35) -> np.ndarray:
    """Sidechain-style gain curve for the music: dips while someone is speaking."""
    e = envelope(voice)
    active = (e > 0.04).astype(np.float32)
    w = int(0.05 * SR)
    blocks = active[::w]
    g = np.empty_like(blocks)
    cur = 0.0
    a, r = 1 - np.exp(-0.05 / attack), 1 - np.exp(-0.05 / release)
    for i, v in enumerate(blocks):
        cur += (v - cur) * (a if v > cur else r)
        g[i] = cur
    g = np.repeat(g, w)[: len(voice)]
    if len(g) < len(voice):
        g = np.pad(g, (0, len(voice) - len(g)), constant_values=g[-1] if len(g) else 0)
    return 1 - depth * g


def mix(total: float, voice_clips: list[tuple[float, np.ndarray]], sfx_events: list[tuple[float, str, float]],
        mood: str, seed: int, out_path: str, music_level: float = 0.2) -> dict:
    n = int(total * SR) + 1
    voice = np.zeros(n, np.float32)
    for start, clip in voice_clips:
        i = int(start * SR)
        j = min(n, i + len(clip))
        voice[i:j] += clip[: j - i]
    mus = music.compose(mood, total, seed)
    if len(mus) < n:
        mus = np.pad(mus, ((0, n - len(mus)), (0, 0)))
    mus = mus[:n]
    g = duck_gain(voice)
    fx = np.zeros(n, np.float32)
    for t0, name, level in sfx_events:
        s = sfx.sfx(name)
        i = int(max(0, t0) * SR)
        j = min(n, i + len(s))
        if j > i:
            fx[i:j] += s[: j - i] * level
    left = voice * 0.92 + mus[:, 0] * music_level * g + fx * 0.32
    right = voice * 0.92 + mus[:, 1] * music_level * g + fx * 0.32
    out = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(out))) or 1.0
    if peak > 0.98:
        out = out / peak * 0.98
    sf.write(out_path, out, SR, subtype="PCM_16")
    return {"peak": peak, "voice_rms": float(np.sqrt(np.mean(voice ** 2))), "samples": n}
