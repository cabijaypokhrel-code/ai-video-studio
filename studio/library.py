"""Output folder organisation and generation history."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from .config import settings

_lock = threading.Lock()


def slugify(s: str, n: int = 48) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.lower()).strip("-")
    return s[:n].strip("-") or "video"


def new_job_dir(topic: str) -> Path:
    now = datetime.now()
    d = settings.output_dir / now.strftime("%Y-%m-%d") / f"{now.strftime('%H%M%S')}_{slugify(topic)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def history_path() -> Path:
    return settings.output_dir / "history.json"


def load_history() -> list[dict]:
    p = history_path()
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def add_history(entry: dict) -> None:
    with _lock:
        h = load_history()
        h.insert(0, {**entry, "created": entry.get("created") or time.strftime("%Y-%m-%d %H:%M:%S")})
        settings.output_dir.mkdir(parents=True, exist_ok=True)
        tmp = history_path().with_suffix(".tmp")
        tmp.write_text(json.dumps(h, indent=1), encoding="utf-8")
        tmp.replace(history_path())
