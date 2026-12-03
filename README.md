# 🎬 AI Video Studio — zero-effort video creation

Type a topic → click **GENERATE** → get a finished, quality-checked video package:

`video.mp4` · `thumbnail.jpg` (16:9) · `cover.jpg` (9:16) · `subtitles.srt/.vtt` · `script.md` ·
`title.txt` · `description.txt` · `hashtags.txt` · `metadata.json` · `qc_report.json`

The studio decides the category, concept, characters, script, scenes, voice, music,
sound effects, captions, transitions, thumbnail and post copy by itself.

---

## Easiest start on Windows (no technical knowledge needed)

1. On https://github.com/cabijaypokhrel-code/ai-video-studio click the green **Code** button →
   **Download ZIP**.
2. Open your Downloads folder, right-click `ai-video-studio-main.zip` → **Extract All** → **Extract**.
3. In the extracted folder, double-click **`Start-AI-Video-Studio.bat`**.
   If Windows shows "Windows protected your PC", click **More info → Run anyway**.
4. The first time it installs Python, FFmpeg and the studio (10–15 min) and may ask you to
   double-click the file once more. Then your browser opens the studio.

Keep the black window open while you use it; close it to stop. Videos are saved in `outputs`.

## Quick start

```bash
git clone https://github.com/cabijaypokhrel-code/ai-video-studio
cd ai-video-studio
pip install -r requirements.txt
python setup_models.py          # downloads Kokoro TTS (~115 MB, Apache-2.0)
python app.py                   # open http://127.0.0.1:7860
```

Command line:

```bash
python cli.py "Create a funny 45-second video about an accountant who uses AI to avoid working."
python cli.py "The history of Bitcoin" --duration 90 --format youtube
```

### Run it online for free (no install)

* **Google Colab** — open
  [colab.research.google.com/github/cabijaypokhrel-code/ai-video-studio/blob/main/colab.ipynb](https://colab.research.google.com/github/cabijaypokhrel-code/ai-video-studio/blob/main/colab.ipynb)
  (works while the repo is public; otherwise upload `colab.ipynb` in Colab), choose **Runtime → Run all**,
  and open the `https://….gradio.live` link it prints (valid while the notebook runs, max 72 h).
* **GitHub Codespaces** — on the repo page click **Code → Codespaces → Create codespace on main**.
  Setup runs automatically (a few minutes) and the studio opens on forwarded port 7860. Uses your
  free monthly Codespaces hours; stop the codespace when done.

### Put it online permanently (Hugging Face Spaces)

```bash
HF_TOKEN=hf_xxx ./deploy/deploy_hf.sh <your-hf-username>/ai-video-studio
```

The Space installs ffmpeg/espeak-ng, downloads the voice model on first start and gives you a
public URL. Add `AVS_PASSWORD` as a Space secret to require a login (username `studio`), and
`ANTHROPIC_API_KEY` for topic-specific scripts. On a server it listens on `0.0.0.0`
automatically; locally it stays on `127.0.0.1`.

FFmpeg: uses `ffmpeg` on PATH, otherwise the binary bundled with `imageio-ffmpeg`
(QC additionally needs `ffprobe`, which ships with any normal FFmpeg install).
espeak-ng is optional (last-resort voice and phonemizer fallback).

### Getting topic-specific scripts (recommended)

Without an LLM the studio uses its **offline writer**: category-specific story
frameworks (comedy escalation → twist → punchline, cinematic arc, motivational
build, finance list-icles with a small built-in knowledge pack, explainers…).
It always works, but it **cannot know facts** about arbitrary topics — e.g.
"The history of Bitcoin" offline gives a generic documentary arc, not real dates.
Connect any LLM for real, topic-specific writing:

| Option | Cost | Setup |
|---|---|---|
| **Claude API** (default model `claude-opus-5-5`) | ≈ $0.03–0.10 per video (one call, ~3k in / ~3k out tokens) | `export ANTHROPIC_API_KEY=...` |
| **Ollama** (local, free) | free | `ollama pull qwen2.5:7b` (≈8 GB RAM; on CPU a script takes 2–5 min; `qwen2.5:3b` is faster) |
| Any OpenAI-compatible server (LM Studio, llama.cpp, vLLM…) | varies | `AVS_OPENAI_BASE_URL=http://localhost:1234/v1 AVS_OPENAI_MODEL=...` |

Priority is Claude → Ollama → OpenAI-compatible → offline; any failure (no key,
invalid JSON twice, refusal, too-short script) falls back to the next one.
All LLM output is validated and coerced onto the renderer's vocabulary, so a
creative-but-invalid value can never break rendering.

---

## How it works

```
topic ─► planner ──────────► VideoPlan (category, concept, characters, scenes, metadata)
           │ category detection + production profile (12 categories, different styles)
           │ LLM (Claude / Ollama / OpenAI-compat)  ─fallback─►  offline writer
           ▼
         TTS per sentence (Kokoro → Piper → espeak-ng) ─► exact sentence timings
           │ pace auto-fitted to the target duration, silences trimmed
           ▼
         timeline ─► word timings ─► captions (5 styles) ─► SRT / VTT
           ▼
         visuals: AI images (optional) or procedural illustrator
           │ 14 painted settings · consistent vector characters (human/cat/dog/robot/mascot)
           │ 9 expressions · lip-sync from voice envelope · blinks · gestures · props · particles
           │ motion graphics: title, quote, stat count-up, list cards, bar charts, timelines, news lower-thirds
           ▼
         audio: procedural music per mood (12 arrangements) + 15 synthesized SFX + voice ducking + loudnorm −14 LUFS
           ▼
         compositor: camera moves, 8 transitions, category overlays, parallel rendering on all CPU cores → FFmpeg H.264/AAC
           ▼
         QC (ffprobe/ffmpeg): streams, resolution, aspect, fps, duration, A/V length sync, full decode,
           black-frame detection, silence detection, subtitle timing  ─fail─► safe-mode re-render
           ▼
         thumbnail + cover · metadata · organised folder · history.json
```

### Category-specific production

| Category | Voice | Music | Captions | Transitions / look |
|---|---|---|---|---|
| Comedy | playful (am_puck), faster | bouncy plucks | word-pop karaoke | whip, zoom, flash; heavy SFX; comedic pauses |
| Story / Cinematic | British narrator (bm_george), slower | strings, drones, booms | cinematic | dip, crossfade; letterbox (16:9) |
| Finance | clear (af_heart) | corporate piano + beat | bold | slide; grid overlay; charts, list cards, icons |
| News | anchor (af_nicole) | pulse + timpani | news box | slide/whip; newsroom, LIVE bug, lower thirds |
| Motivation | deep (am_fenrir), slow | building piano + drums | bold | crossfade, zoom; film grain; quote cards |
| Facts / Tech / Explainer / History / Travel / Cartoon | each its own | each its own | … | see `studio/categories.py` |

### Formats

* Shorts / TikTok / Reels: **1080×1920, 9:16, 30 fps**
* YouTube: **1920×1080, 16:9, 30 fps**
* H.264 High (yuv420p, CRF 20) + AAC 192 kb/s 48 kHz, `+faststart`

Auto mode picks vertical for ≤75 s (and for most categories) and 16:9 for long/documentary topics.

---

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | – | enables Claude script writing |
| `AVS_ANTHROPIC_MODEL` | `claude-opus-5-5` | Claude model |
| `AVS_LLM` | `auto` | `auto` \| `claude` \| `ollama` \| `openai_compat` \| `offline` |
| `OLLAMA_HOST`, `AVS_OLLAMA_MODEL` | `http://localhost:11434`, `qwen2.5:7b` | Ollama |
| `AVS_TTS` | `auto` | `auto` \| `kokoro` \| `piper` \| `espeak` |
| `AVS_IMAGES` | `auto` | `auto` (free AI images from Pollinations, cartoon fallback) \| `procedural` (cartoon only, offline) \| `stability` \| `diffusers` |
| `STABILITY_API_KEY` | – | for `AVS_IMAGES=stability` |
| `AVS_FPS`, `AVS_CRF`, `AVS_X264_PRESET` | 30, 20, veryfast | encoding |
| `AVS_OUTPUT_DIR`, `AVS_MODELS_DIR` | `./outputs`, `./models` | folders |
| `AVS_HOST`, `AVS_PORT` | 127.0.0.1, 7860 | web UI |

Outputs: `outputs/YYYY-MM-DD/HHMMSS_<topic-slug>/…` and `outputs/history.json`.

---

## Hardware, cost & licensing reality check

Measured in the development container: **4 CPU threads, 15 GB RAM, no GPU**.

| Component | Choice | Licence | Runs on CPU? | Notes |
|---|---|---|---|---|
| Voice | **Kokoro-82M** ONNX int8 | Apache-2.0 | ✅ ~0.6–1× real-time on 4 threads | best free quality found; 54 voices |
| Voice fallback | Piper / espeak-ng | MIT / GPL-3 (external binary) | ✅ fast | espeak sounds robotic |
| Script | Claude API / Ollama | paid per token / free | Ollama 7B: slow but OK | offline writer always available |
| Visuals | **free AI images (Pollinations)**, ~5 s per image, fetched while the voice is generated | free, no key | ✅ (network) | same character description in every prompt keeps people recognisable; failed scenes are retried, then reuse the nearest AI image |
| Visuals fallback | procedural vector illustrator | own code | ✅ | used only when the image service is unreachable, or when "Cartoon drawings" is chosen |
| Images (optional) | SD-Turbo / FLUX.1-schnell | SD-Turbo: non-commercial; FLUX-schnell: Apache-2.0 | SD-Turbo ~10–20 s/img; FLUX needs ≥12 GB VRAM GPU | not bundled |
| Video models | LTX-Video / Wan / CogVideoX | various | ❌ need 12–24 GB+ VRAM | deliberately **not** used on this hardware |
| Transcription | Faster-Whisper | MIT | ✅ | **not needed**: timings come straight from sentence-level TTS |
| Music / SFX | procedural synthesis | own code | ✅ <1 s | 100 % royalty-free |
| Edit/encode | FFmpeg (+ Pillow compositor) | LGPL/GPL | ✅ | MoviePy was skipped: too slow per frame on CPU |
| Font | Inter (bundled) | OFL-1.1 | – | licence in `assets/fonts/` |

Typical timings here (CPU only): a 45 s Short takes **~2.5–3.5 min** end-to-end, of which TTS ~60–70 %, rendering ~25 %.

---

## Status — what is tested and what is not

Tested in this environment (see `tests/`, 62 fast tests + slow end-to-end test, plus manual full runs from the CLI and from the web UI via a headless browser):

* ✅ category detection, topic parsing, offline scripts for all sample prompts
* ✅ LLM-output validation/coercion and fallback (with a mocked LLM)
* ✅ Kokoro TTS + espeak fallback, number/currency normalisation
* ✅ all settings, character kinds, expressions, visual kinds, transitions, music moods, SFX
* ✅ full pipeline → QC passed for: comedy (accountant), finance list, history (16:9), story, motivation, cat comedy, AI news
* ✅ Gradio UI: topic → GENERATE → preview, thumbnail, title/description/hashtags, downloads, history

**Not tested here** (no API key / network access / GPU in the dev container):

* ⚠️ Claude API, Ollama and OpenAI-compatible providers against a live model (implemented, unit-tested with a mock only)
* ⚠️ AI image providers (Pollinations / Stability / diffusers) — implemented, untested; failures fall back to procedural art
* ⚠️ Piper TTS (needs a voice model in `models/piper/`)
* ⚠️ Publishing adapters (YouTube/TikTok/Instagram/Facebook) — interface + schedule queue only; each platform needs your own OAuth app

## Known limitations

* Offline mode writes structured but generic scripts and cannot state facts; connect an LLM.
* The procedural art style is clean flat 2D cartoon — consistent, but not photo-realistic.
* Lip-sync is amplitude-driven (mouth opens with the voice), not phoneme-accurate.
* Word-level caption timing is estimated inside each sentence (sentence boundaries are exact).

## Project layout

```
app.py                Gradio UI          cli.py        command line
setup_models.py       model download     tests/        pytest suite
studio/
  config.py  models.py  vocab.py  categories.py  topic.py  planner.py  pipeline.py
  subtitles.py  qc.py  thumbnail.py  library.py
  llm/        providers.py (Claude, Ollama, OpenAI-compat)  offline_writer.py
  tts/        engine.py (Kokoro, Piper, espeak)
  visuals/    backgrounds.py characters.py props.py graphics.py scene.py draw.py providers.py
  audio/      music.py sfx.py mixer.py
  render/     compositor.py
  publishing/ base.py (publisher interface + schedule queue)
```
