"""Text-to-speech with automatic fallback: Kokoro (best, Apache-2.0, CPU ONNX) ->
Piper (fast, MIT) -> espeak-ng (robotic, always works).

Narration is synthesised sentence by sentence. Knowing the exact length of each
sentence lets us time subtitles accurately without a separate alignment model;
leading/trailing silence is trimmed so there are no awkward pauses."""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

from ..config import settings

log = logging.getLogger(__name__)
SR = 24000

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def num_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + num_words(n % 100))
    for div, word in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= div:
            return num_words(n // div) + " " + word + ("" if n % div == 0 else " " + num_words(n % div))
    return str(n)


def normalize_text(text: str) -> str:
    t = text.replace("’", "'").replace("“", '"').replace("”", '"').replace("—", ", ").replace("–", " to ")
    t = re.sub(r"\$(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?:\s*(k|m|bn|b|million|billion|thousand)\b)?",
               lambda m: m.group(1) + (" " + {"k": "thousand", "m": "million", "b": "billion", "bn": "billion"}
                                       .get((m.group(2) or "").lower(), m.group(2) or "")).rstrip() + " dollars", t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", t)

    def _n(m):
        s = m.group(0).replace(",", "")
        if "." in s:
            a, b = s.split(".", 1)
            return (num_words(int(a)) if len(a) < 13 else a) + " point " + " ".join(_ONES[int(c)] for c in b)
        if len(s) == 4 and 1100 <= int(s) <= 2099:  # years read as "twenty twenty-four"
            hi, lo = int(s[:2]), int(s[2:])
            return num_words(int(s)) if lo == 0 and hi % 10 == 0 else \
                num_words(hi) + " " + ("hundred" if lo == 0 else ("oh " + _ONES[lo] if lo < 10 else num_words(lo)))
        return num_words(int(s)) if len(s) < 13 else s
    t = re.sub(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", _n, t)
    t = t.replace("&", " and ").replace("#", "number ")
    return " ".join(t.split())


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text.strip())
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # very long sentences get split at commas so each TTS call stays natural
        if len(p.split()) > 28 and "," in p:
            chunks, cur = [], []
            for piece in p.split(","):
                cur.append(piece)
                if len(" ".join(cur).split()) >= 12:
                    chunks.append(",".join(cur).strip() + ",")
                    cur = []
            if cur:
                chunks.append(",".join(cur).strip())
            out.extend(c for c in chunks if c.strip(", "))
        else:
            out.append(p)
    return out


def trim_silence(y: np.ndarray, thresh_db: float = -42, pad: float = 0.03) -> np.ndarray:
    if len(y) == 0:
        return y
    win = int(SR * 0.01)
    n = len(y) // win
    if n == 0:
        return y
    rms = np.sqrt(np.mean(y[: n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms / (np.max(np.abs(y)) + 1e-9) + 1e-12)
    voiced = np.where(db > thresh_db)[0]
    if len(voiced) == 0:
        return y
    a = max(0, voiced[0] * win - int(pad * SR))
    b = min(len(y), (voiced[-1] + 1) * win + int(pad * SR))
    return y[a:b]


def _resample(y: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return y.astype(np.float32)
    x_old = np.linspace(0, 1, len(y), endpoint=False)
    x_new = np.linspace(0, 1, int(len(y) * SR / sr), endpoint=False)
    return np.interp(x_new, x_old, y).astype(np.float32)


class KokoroTTS:
    name = "kokoro"
    _model = None

    def __init__(self):
        d = settings.models_dir / "kokoro"
        self.model_path, self.voices_path = d / "kokoro-v1.0.int8.onnx", d / "voices-v1.0.bin"
        if not self.model_path.exists():
            alt = d / "kokoro-v1.0.onnx"
            if alt.exists():
                self.model_path = alt

    def available(self) -> bool:
        try:
            import kokoro_onnx  # noqa: F401
        except ImportError:
            return False
        return self.model_path.exists() and self.voices_path.exists()

    def synth(self, text: str, voice: str, speed: float) -> np.ndarray:
        if KokoroTTS._model is None:
            from kokoro_onnx import Kokoro
            KokoroTTS._model = Kokoro(str(self.model_path), str(self.voices_path))
        voices = KokoroTTS._model.get_voices()
        if voice not in voices:
            voice = "am_michael"
        lang = {"a": "en-us", "b": "en-gb"}.get(voice[0], "en-us")
        y, sr = KokoroTTS._model.create(text, voice=voice, speed=float(np.clip(speed, 0.5, 2.0)), lang=lang)
        return _resample(np.asarray(y, dtype=np.float32), sr)


class PiperTTS:
    name = "piper"
    _voice = None

    def __init__(self):
        d = settings.models_dir / "piper"
        self.models = sorted(d.glob("*.onnx")) if d.exists() else []

    def available(self) -> bool:
        try:
            import piper  # noqa: F401
        except ImportError:
            return False
        return bool(self.models)

    def synth(self, text: str, voice: str, speed: float) -> np.ndarray:
        from piper import PiperVoice
        if PiperTTS._voice is None:
            PiperTTS._voice = PiperVoice.load(str(self.models[0]))
        v = PiperTTS._voice
        try:
            from piper import SynthesisConfig
            cfg = SynthesisConfig(length_scale=1.0 / max(0.5, speed))
            chunks = list(v.synthesize(text, syn_config=cfg))
        except (ImportError, TypeError):
            chunks = list(v.synthesize(text))
        y = np.concatenate([c.audio_float_array for c in chunks]) if chunks else np.zeros(1, np.float32)
        return _resample(y, chunks[0].sample_rate if chunks else SR)


class EspeakTTS:
    name = "espeak"

    def available(self) -> bool:
        return bool(shutil.which("espeak-ng") or shutil.which("espeak"))

    def synth(self, text: str, voice: str, speed: float) -> np.ndarray:
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            path = f.name
        v = "en-gb" if voice.startswith("b") else ("en-us+f3" if voice[1:2] == "f" else "en-us")
        subprocess.run([exe, "-v", v, "-s", str(int(165 * speed)), "-w", path, text], check=True,
                       capture_output=True, timeout=120)
        y, sr = sf.read(path, dtype="float32")
        Path(path).unlink(missing_ok=True)
        if y.ndim > 1:
            y = y.mean(axis=1)
        return _resample(y, sr)


def engines() -> list:
    order = {"kokoro": [KokoroTTS], "piper": [PiperTTS], "espeak": [EspeakTTS]}.get(
        settings.tts_provider, [KokoroTTS, PiperTTS, EspeakTTS])
    if settings.tts_provider in ("kokoro", "piper"):
        order = order + [EspeakTTS]
    return [e() for e in order]


def _word_weights(words: list[str]) -> np.ndarray:
    w = []
    for word in words:
        core = re.sub(r"[^\w']", "", word)
        syl = max(1, len(re.findall(r"[aeiouy]+", core.lower())))
        extra = 1.6 if word.endswith((",", ";", ":")) else (2.2 if word.endswith((".", "!", "?")) else 0)
        w.append(syl * 1.0 + len(core) * 0.12 + extra)
    return np.array(w, dtype=np.float64)


class VoiceResult:
    def __init__(self, audio: np.ndarray, words: list[dict], engine: str):
        self.audio, self.words, self.engine = audio, words, engine

    @property
    def duration(self) -> float:
        return len(self.audio) / SR


def speak(text: str, voice: str, speed: float, sentence_gap: float = 0.16) -> VoiceResult:
    """Synthesize a scene's narration. Returns audio + per-word timings (seconds,
    relative to the start of this clip). Tries engines in order."""
    sentences = split_sentences(text)
    last_err = None
    for eng in engines():
        if not eng.available():
            continue
        try:
            pieces, words, t = [], [], 0.0
            for i, sent in enumerate(sentences):
                y = trim_silence(eng.synth(normalize_text(sent), voice, speed))
                if len(y) < SR * 0.08:
                    raise RuntimeError(f"{eng.name} produced empty audio for {sent!r}")
                dur = len(y) / SR
                toks = sent.split()
                wts = _word_weights(toks)
                edges = np.concatenate([[0], np.cumsum(wts)]) / wts.sum() * dur
                for j, tok in enumerate(toks):
                    words.append({"w": tok, "start": round(float(t + edges[j]), 3), "end": round(float(t + edges[j + 1]), 3)})
                pieces.append(y)
                t += dur
                if i < len(sentences) - 1:
                    gap = sentence_gap * (1.6 if sent.endswith("?") else 1.0)
                    pieces.append(np.zeros(int(SR * gap), np.float32))
                    t += gap
            audio = np.concatenate(pieces).astype(np.float32)
            peak = np.max(np.abs(audio)) or 1.0
            audio = audio / peak * 0.89
            return VoiceResult(audio, words, eng.name)
        except Exception as e:  # try next engine
            last_err = e
            log.warning("TTS engine %s failed: %s", eng.name, e)
    raise RuntimeError(f"All TTS engines failed: {last_err}")
