"""Download the free models the studio uses (about 120 MB total).

    python setup_models.py           # Kokoro TTS (int8, 88 MB + 27 MB voices)
    python setup_models.py --full    # Kokoro full-precision model instead (310 MB)
"""
import sys
import urllib.request
from pathlib import Path

from studio.config import settings

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


def fetch(url: str, dest: Path):
    if dest.exists() and dest.stat().st_size > 1_000_000:
        print(f"✓ {dest.name} already present")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"↓ {url}")
    tmp = dest.with_suffix(".part")

    def hook(n, bs, total):
        if total > 0:
            print(f"\r  {min(100, n * bs * 100 // total):3d}%", end="", flush=True)
    urllib.request.urlretrieve(url, tmp, hook)
    tmp.rename(dest)
    print(f"\n✓ saved {dest} ({dest.stat().st_size // 1_000_000} MB)")


if __name__ == "__main__":
    d = settings.models_dir / "kokoro"
    model = "kokoro-v1.0.onnx" if "--full" in sys.argv else "kokoro-v1.0.int8.onnx"
    fetch(BASE + model, d / model)
    fetch(BASE + "voices-v1.0.bin", d / "voices-v1.0.bin")
    print("Done. Run:  python app.py")
