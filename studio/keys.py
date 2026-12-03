"""Local API keys (e.g. the free Pexels key). Stored only on this computer in
`keys.json` next to the app (git-ignored); environment variables take priority."""
from __future__ import annotations

import json
import os

from .config import ROOT

PATH = ROOT / "keys.json"


def _load() -> dict:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def get(name: str) -> str:
    return (os.environ.get(name) or _load().get(name) or "").strip()


def set(name: str, value: str) -> None:  # noqa: A001 - simple API
    data = _load()
    value = (value or "").strip()
    if value:
        data[name] = value
    else:
        data.pop(name, None)
    PATH.write_text(json.dumps(data, indent=1), encoding="utf-8")
