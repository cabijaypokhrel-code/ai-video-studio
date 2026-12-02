"""Synthesised sound effects (no sample libraries / licensing needed)."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.signal import butter, lfilter

SR = 48000


def _bp(x, lo, hi):
    b, a = butter(2, [lo / (SR / 2), min(0.99, hi / (SR / 2))], "band")
    return lfilter(b, a, x)


def _lp(x, c):
    b, a = butter(2, c / (SR / 2), "low")
    return lfilter(b, a, x)


def _t(sec):
    return np.arange(int(sec * SR)) / SR


@lru_cache(maxsize=64)
def sfx(name: str) -> np.ndarray:
    rng = np.random.default_rng(abs(hash(name)) % 1000)
    if name in ("whoosh", "swoosh"):
        dur = 0.55 if name == "whoosh" else 0.32
        t = _t(dur)
        noise = rng.uniform(-1, 1, len(t))
        env = np.sin(np.pi * t / dur) ** 2
        out = np.zeros_like(t)
        for k, (lo, hi) in enumerate(((300, 900), (900, 2500), (2500, 6000))):
            w = np.clip(1 - abs(t / dur - (0.3 + k * 0.2)) * 2.5, 0, 1)
            out += _bp(noise, lo, hi) * w
        x = out * env * 1.6
    elif name == "pop":
        t = _t(0.12)
        f = 900 * np.exp(-t * 30) + 250
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 35)
    elif name == "boing":
        t = _t(0.7)
        f = 180 + 120 * np.sin(2 * np.pi * 9 * t) * np.exp(-t * 3) + 160 * (1 - np.exp(-t * 6))
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4) * 0.8
    elif name == "ding":
        t = _t(1.2)
        x = (np.sin(2 * np.pi * 1318 * t) + 0.5 * np.sin(2 * np.pi * 2637 * t) + 0.2 * np.sin(2 * np.pi * 3951 * t)) * np.exp(-t * 4) * 0.5
    elif name == "cash":
        t = _t(0.9)
        x = (np.sin(2 * np.pi * 2093 * t) + 0.6 * np.sin(2 * np.pi * 2637 * t)) * np.exp(-t * 5) * 0.4
        x[: int(0.15 * SR)] += _bp(rng.uniform(-1, 1, int(0.15 * SR)), 2000, 8000) * 0.5 * np.exp(-_t(0.15) * 20)
        x2 = np.roll(x, int(0.12 * SR)) * 0.6
        x = x + x2
    elif name == "scratch":
        t = _t(0.45)
        rate = 1 + 0.8 * np.sin(2 * np.pi * 7 * t)
        noise = rng.uniform(-1, 1, len(t))
        x = _bp(noise, 400, 3000) * np.abs(np.sin(2 * np.pi * 3.5 * t)) * 1.2
        x = x * rate * np.exp(-t * 2)
    elif name == "typing":
        x = np.zeros(int(1.2 * SR))
        pos = 0
        while pos < len(x) - 2000:
            n = 600
            click = _bp(rng.uniform(-1, 1, n), 1500, 6000) * np.exp(-np.arange(n) / SR * 400)
            x[pos:pos + n] += click * rng.uniform(0.4, 0.9)
            pos += int(SR * rng.uniform(0.07, 0.16))
    elif name == "impact":
        t = _t(1.3)
        f = 45 + 80 * np.exp(-t * 12)
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3)
        x[: int(0.2 * SR)] += _lp(rng.uniform(-1, 1, int(0.2 * SR)), 1200) * np.exp(-_t(0.2) * 15) * 0.8
    elif name == "rise":
        t = _t(1.4)
        f = 200 + 900 * (t / t[-1]) ** 2
        x = (np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.3 + _bp(rng.uniform(-1, 1, len(t)), 1000, 6000) * 0.5) * (t / t[-1]) ** 2
    elif name == "beep":
        t = _t(0.36)
        x = np.sign(np.sin(2 * np.pi * 880 * t)) * 0.25 * ((t < 0.12) | (t > 0.2) & (t < 0.32))
    elif name == "glitch":
        t = _t(0.35)
        x = rng.uniform(-1, 1, len(t))
        x = np.round(x * 3) / 3 * (np.sin(2 * np.pi * 23 * t) > 0) * 0.5
    elif name == "tick":
        x = np.zeros(int(1.0 * SR))
        for k in range(4):
            n = 400
            x[int(k * 0.25 * SR):int(k * 0.25 * SR) + n] += _bp(rng.uniform(-1, 1, n), 2000, 6000) * np.exp(-np.arange(n) / SR * 600)
    elif name in ("applause", "laugh"):
        dur = 2.0
        x = np.zeros(int(dur * SR))
        for _ in range(500):
            p = int(rng.uniform(0, dur - 0.02) * SR)
            n = 300
            x[p:p + n] += _bp(rng.uniform(-1, 1, n), 800, 5000) * np.exp(-np.arange(n) / SR * 500) * rng.uniform(0.2, 0.6)
        t = _t(dur)
        x *= np.minimum(1, t / 0.2) * np.minimum(1, (dur - t) / 0.8)
    else:
        return sfx("pop")
    x = np.asarray(x, dtype=np.float64)
    peak = np.max(np.abs(x)) or 1
    return (x / peak).astype(np.float32)
