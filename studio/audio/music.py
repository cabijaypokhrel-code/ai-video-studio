"""Procedural background-music composer. Every mood gets its own tempo, key,
chord progression and arrangement (pads, bass, plucks, arps, piano, drums).
Music is composed to the exact video length, so it never loops awkwardly and is
100% royalty-free."""
from __future__ import annotations

import random

import numpy as np
from scipy.signal import butter, lfilter

SR = 48000

MOODS = {
    #            bpm  root scale    progression(deg)        instruments
    "comedy": (118, 60, "major", [0, 5, 3, 4], ["pluck_melody", "bass_bounce", "hats", "kick_light", "pizz"]),
    "upbeat": (120, 62, "major", [0, 4, 5, 3], ["pluck_chords", "bass", "kick", "clap", "hats"]),
    "corporate": (100, 62, "major", [0, 4, 5, 3], ["piano_arp", "pad_soft", "bass", "kick_light", "clap_soft", "hats"]),
    "news": (112, 57, "minor", [0, 5, 2, 6], ["pulse", "pad", "bass", "timpani", "hats"]),
    "inspire": (84, 60, "major", [5, 3, 0, 4], ["piano", "pad", "bass_long", "build_drums"]),
    "cinematic": (72, 57, "minor", [0, 5, 3, 4], ["strings", "piano_sparse", "drone", "boom"]),
    "epic": (76, 55, "minor", [0, 5, 2, 6], ["strings", "drone", "boom", "build_drums", "pulse"]),
    "documentary": (78, 57, "minor", [0, 3, 5, 4], ["strings", "piano", "drone"]),
    "curious": (105, 62, "dorian", [0, 3, 0, 6], ["arp", "pad_soft", "bass", "kick_light", "hats", "pluck_melody"]),
    "tech": (110, 57, "minor", [0, 5, 6, 4], ["arp", "pad", "bass", "kick", "clap", "hats"]),
    "travel": (116, 64, "major", [0, 4, 5, 3], ["pluck_chords", "bass", "kick", "clap", "hats", "pluck_melody"]),
    "calm": (80, 60, "major", [0, 4, 5, 3], ["piano", "pad_soft", "bass_long"]),
    "romance": (72, 65, "major", [0, 5, 3, 4], ["piano", "strings", "bass_long", "piano_sparse"]),
}
SCALES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10]}


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _env(n, a=0.005, d=0.1, s=0.6, r=0.1, total=None):
    a, d, r = int(a * SR), int(d * SR), int(r * SR)
    n = max(n, a + d + r + 1)
    sus = n - a - d - r
    return np.concatenate([np.linspace(0, 1, a, False), np.linspace(1, s, d, False), np.full(sus, s),
                           np.linspace(s, 0, r)])[:n]


def _osc(f, n, kind="sine", detune=0.0):
    t = np.arange(n) / SR
    ph = 2 * np.pi * f * (1 + detune) * t
    if kind == "sine":
        return np.sin(ph)
    if kind == "tri":
        return 2 / np.pi * np.arcsin(np.sin(ph))
    if kind == "saw":
        return 2 * ((f * (1 + detune) * t) % 1) - 1
    if kind == "square":
        return np.sign(np.sin(ph)) * 0.6
    return np.sin(ph)


def _lp(x, cutoff, order=2):
    b, a = butter(order, min(0.99, cutoff / (SR / 2)), "low")
    return lfilter(b, a, x)


def _hp(x, cutoff, order=2):
    b, a = butter(order, min(0.99, cutoff / (SR / 2)), "high")
    return lfilter(b, a, x)


class Track:
    def __init__(self, seconds):
        self.n = int(seconds * SR) + SR
        self.buf = np.zeros(self.n)

    def add(self, start_s, sig, gain=1.0):
        i = int(start_s * SR)
        if i >= self.n or i < 0:
            return
        j = min(self.n, i + len(sig))
        self.buf[i:j] += sig[: j - i] * gain


def _note(f, dur, kind="sine", a=0.005, d=0.1, s=0.5, r=0.15, harmonics=()):
    n = int((dur + r) * SR)
    x = _osc(f, n, kind)
    for h, g in harmonics:
        x = x + _osc(f * h, n, "sine") * g
    return x * _env(n, a, d, s, r)


def _pluck(f, dur):
    n = int(max(dur, 0.25) * SR)
    t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(4 * np.pi * f * t) + 0.25 * np.sin(6 * np.pi * f * t))
    return x * np.exp(-t * 9) * np.minimum(1, t / 0.002)


def _piano(f, dur):
    n = int((dur + 0.6) * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 3) + 0.15 * np.sin(6 * np.pi * f * t) * np.exp(-t * 5)
    return x * np.exp(-t * 2.2) * np.minimum(1, t / 0.004)


def _kick(level=1.0):
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 50 + 110 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * level


def _snare(rnd, level=1.0, clap=False):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    noise = _hp(np.random.default_rng(rnd.randrange(1 << 30)).uniform(-1, 1, n), 1500 if clap else 900)
    tone = 0 if clap else np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.5
    env = np.exp(-t * (22 if clap else 18))
    if clap:
        env = env * (1 + 0.6 * (np.sin(2 * np.pi * 90 * t) > 0))
    return (noise * env + tone) * level


def _hat(noise, level=0.3):
    n = int(0.06 * SR)
    t = np.arange(n) / SR
    return noise[:n] * np.exp(-t * 70) * level


def compose(mood: str, seconds: float, seed: int = 0) -> np.ndarray:
    """Return stereo float32 array (n, 2) at 48 kHz."""
    bpm, root, scale_name, prog, inst = MOODS.get(mood, MOODS["upbeat"])
    rnd = random.Random(seed)
    nprng = np.random.default_rng(seed)
    root += rnd.choice([-2, 0, 0, 2])
    scale = SCALES[scale_name]
    beat = 60.0 / bpm
    bar = beat * 4
    seconds = max(4.0, seconds)
    bars = int(np.ceil(seconds / bar)) + 1
    T = Track(seconds + bar)
    hat_noise = _hp(nprng.uniform(-1, 1, int(0.1 * SR)), 7000)

    def chord(deg, octave=0):
        notes = []
        for k in (0, 2, 4):
            idx = deg + k
            notes.append(root + 12 * octave + scale[idx % 7] + 12 * (idx // 7))
        return notes

    melody_deg = 0
    for b in range(bars):
        t0 = b * bar
        deg = prog[b % len(prog)]
        ch = chord(deg)
        intensity = min(1.0, 0.45 + 0.55 * t0 / max(1.0, seconds * 0.6))
        for name in inst:
            if name in ("pad", "pad_soft", "strings"):
                for m in ch:
                    f = mtof(m)
                    n = int((bar + 0.4) * SR)
                    if name == "strings":
                        x = sum(_osc(f, n, "saw", dt) for dt in (-0.004, 0, 0.005)) / 3
                    else:
                        x = (_osc(f, n, "saw", -0.003) + _osc(f, n, "saw", 0.003)) / 2
                    x = x * _env(n, 0.4 if name != "pad_soft" else 0.6, 0.3, 0.8, 0.4)
                    T.add(t0, x, (0.05 if name == "pad_soft" else 0.07) * (0.8 + 0.4 * intensity))
            elif name == "drone":
                n = int((bar + 0.5) * SR)
                x = _osc(mtof(root - 24 + scale[deg % 7]), n, "saw") * _env(n, 0.5, 0.2, 0.9, 0.5)
                T.add(t0, x, 0.07)
            elif name in ("bass", "bass_long", "bass_bounce"):
                f = mtof(ch[0] - 24)
                if name == "bass_long":
                    T.add(t0, _note(f, bar * 0.95, "tri", 0.02, 0.2, 0.7, 0.2), 0.35)
                elif name == "bass_bounce":
                    for k, off in enumerate((0, 1, 2, 3)):
                        ff = f * (2 if k % 2 else 1)
                        T.add(t0 + off * beat, _note(ff, beat * 0.4, "tri", 0.005, 0.08, 0.3, 0.05), 0.4)
                else:
                    for off in (0, 1.5, 2, 3.5) if bpm > 100 else (0, 2):
                        T.add(t0 + off * beat, _note(f, beat * 0.8, "tri", 0.005, 0.1, 0.6, 0.08), 0.38)
            elif name == "piano":
                for k in range(4):
                    m = ch[k % 3] + (12 if k == 3 else 0)
                    T.add(t0 + k * beat, _piano(mtof(m), beat), 0.16)
            elif name == "piano_sparse":
                if b % 2 == 0:
                    m = ch[rnd.randrange(3)] + 12
                    T.add(t0 + rnd.choice([0, 1, 2]) * beat, _piano(mtof(m), beat * 2), 0.18)
            elif name == "piano_arp":
                pattern = [0, 1, 2, 1, 2, 0, 1, 2]
                for k, p in enumerate(pattern):
                    T.add(t0 + k * beat / 2, _piano(mtof(ch[p] + 12), beat / 2), 0.11)
            elif name == "arp":
                pattern = [0, 1, 2, 1] * 4
                for k, p in enumerate(pattern):
                    m = ch[p] + 12 + (12 if k % 8 == 7 else 0)
                    x = _note(mtof(m), beat / 4 * 0.8, "square", 0.002, 0.05, 0.2, 0.05)
                    T.add(t0 + k * beat / 4, _lp(x, 2600), 0.06)
            elif name == "pulse":
                for k in range(16):
                    x = _note(mtof(ch[0] - 12), beat / 4 * 0.6, "saw", 0.002, 0.04, 0.3, 0.03)
                    T.add(t0 + k * beat / 4, _lp(x, 1400), 0.07 * (1.2 if k % 4 == 0 else 0.8))
            elif name in ("pluck_melody", "pizz"):
                if name == "pizz":
                    for k in (0, 1, 2, 3):
                        T.add(t0 + k * beat + beat / 2, _pluck(mtof(ch[k % 3] + 12), 0.2), 0.12)
                    continue
                pent = [0, 1, 2, 4, 5] if scale_name == "major" else [0, 2, 3, 4, 6]
                rhythm = rnd.choice([[0, 0.75, 1.5, 2, 3], [0, 1, 1.5, 2.5, 3], [0, 0.5, 1, 2, 2.75, 3.5]])
                for off in rhythm:
                    melody_deg = max(0, min(9, melody_deg + rnd.choice([-1, -1, 0, 1, 1, 2, -2])))
                    idx = pent[melody_deg % 5] + 7 * (melody_deg // 5)
                    m = root + 12 + scale[idx % 7] + 12 * (idx // 7)
                    T.add(t0 + off * beat, _pluck(mtof(m), 0.3), 0.13)
            elif name == "pluck_chords":
                for k in range(8):
                    if k % 2 == 1:
                        for j, m in enumerate(ch):
                            T.add(t0 + k * beat / 2 + j * 0.012, _pluck(mtof(m + 12), 0.25), 0.07)
            elif name in ("kick", "kick_light"):
                lv = 0.55 if name == "kick" else 0.35
                for k in (0, 2) if name == "kick_light" else (0, 1, 2, 3):
                    T.add(t0 + k * beat, _kick(lv))
            elif name in ("clap", "clap_soft"):
                for k in (1, 3):
                    T.add(t0 + k * beat, _snare(rnd, 0.22 if name == "clap" else 0.12, clap=True))
            elif name == "hats":
                for k in range(8):
                    T.add(t0 + k * beat / 2, _hat(hat_noise, 0.12 if k % 2 else 0.06))
            elif name == "timpani":
                if b % 2 == 0:
                    n = int(1.2 * SR)
                    t = np.arange(n) / SR
                    T.add(t0, np.sin(2 * np.pi * mtof(root - 24) * t) * np.exp(-t * 3), 0.35)
            elif name == "boom":
                if b % 2 == 0:
                    n = int(2.5 * SR)
                    t = np.arange(n) / SR
                    f = 40 + 40 * np.exp(-t * 6)
                    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.6)
                    T.add(t0, x, 0.45)
            elif name == "build_drums":
                if t0 > seconds * 0.35:
                    T.add(t0, _kick(0.5))
                    T.add(t0 + 2 * beat, _kick(0.45))
                    for k in (1, 3):
                        T.add(t0 + k * beat, _snare(rnd, 0.18))
    x = T.buf[: int(seconds * SR)]
    x = _lp(x, 9000)
    # gentle stereo: slightly delayed, filtered copy on the right
    d = int(0.012 * SR)
    right = np.concatenate([np.zeros(d), x[:-d]]) * 0.85 + x * 0.15
    st = np.stack([x, right], axis=1)
    peak = np.max(np.abs(st)) or 1
    st = np.tanh(st / peak * 1.3) / np.tanh(1.3)
    fade_in, fade_out = int(0.4 * SR), int(min(2.0, seconds * 0.15) * SR)
    st[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    st[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    return st.astype(np.float32)
