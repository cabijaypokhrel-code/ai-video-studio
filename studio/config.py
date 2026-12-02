"""Central configuration. Everything is overridable through environment variables
so providers can be swapped without touching code."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Settings:
    output_dir: Path = field(default_factory=lambda: Path(_env("AVS_OUTPUT_DIR", str(ROOT / "outputs"))))
    models_dir: Path = field(default_factory=lambda: Path(_env("AVS_MODELS_DIR", str(ROOT / "models"))))

    # LLM provider order. "auto" tries anthropic -> ollama -> openai_compat -> offline
    llm_provider: str = field(default_factory=lambda: _env("AVS_LLM", "auto"))
    anthropic_model: str = field(default_factory=lambda: _env("AVS_ANTHROPIC_MODEL", "claude-opus-5-5"))
    ollama_url: str = field(default_factory=lambda: _env("OLLAMA_HOST", "http://localhost:11434"))
    ollama_model: str = field(default_factory=lambda: _env("AVS_OLLAMA_MODEL", "qwen2.5:7b"))
    openai_base_url: str = field(default_factory=lambda: _env("AVS_OPENAI_BASE_URL", ""))
    openai_model: str = field(default_factory=lambda: _env("AVS_OPENAI_MODEL", ""))

    # Image provider order. "auto" = procedural only unless an AI provider is enabled explicitly
    image_provider: str = field(default_factory=lambda: _env("AVS_IMAGES", "procedural"))

    # TTS provider: auto -> kokoro -> piper -> espeak
    tts_provider: str = field(default_factory=lambda: _env("AVS_TTS", "auto"))

    fps: int = field(default_factory=lambda: int(_env("AVS_FPS", "30")))
    x264_preset: str = field(default_factory=lambda: _env("AVS_X264_PRESET", "veryfast"))
    crf: int = field(default_factory=lambda: int(_env("AVS_CRF", "20")))
    target_lufs: float = -14.0

    def ensure_dirs(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.models_dir.mkdir(parents=True, exist_ok=True)


FORMATS = {
    "shorts": {"label": "YouTube Shorts / TikTok / Reels (9:16)", "size": (1080, 1920)},
    "youtube": {"label": "YouTube (16:9)", "size": (1920, 1080)},
}

settings = Settings()
