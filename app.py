"""AI Video Studio — Gradio interface.

    python app.py            # then open http://localhost:7860

Default workflow: type a topic, click GENERATE. Everything else is optional."""
from __future__ import annotations

import json
import logging
import os
import platform
import shutil

import gradio as gr

from studio import categories, library
from studio.config import settings
from studio.llm.providers import available_llms
from studio.pipeline import generate
from studio.tts.engine import engines

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("phonemizer").setLevel(logging.ERROR)

EXAMPLES = [
    "Create a funny 45-second video about an accountant who uses AI to avoid working.",
    "A funny cat working in an office.",
    "5 financial mistakes people make.",
    "A motivational story about failure.",
    "A robot taking over the world.",
    "Funny AI-generated news.",
    "The history of Bitcoin.",
    "How Nepal's economy is growing.",
]

DURATIONS = ["Auto", "15 s", "30 s", "45 s", "60 s", "90 s", "2 min", "3 min"]
VISUAL_CHOICES = ["Real video clips (free Pixabay/Pexels key)", "AI images (free, needs internet)",
                  "Cartoon drawings (works offline)"]


def default_visual() -> str:
    from studio.visuals import stock
    return VISUAL_CHOICES[0] if stock.available() else VISUAL_CHOICES[1]


def save_keys(pixabay: str, pexels: str):
    from studio import keys
    if pixabay.strip():
        keys.set("PIXABAY_API_KEY", pixabay)
    if pexels.strip():
        keys.set("PEXELS_API_KEY", pexels)
    from studio.visuals import stock
    msg = ("✅ Saved. New videos will use real video clips." if stock.available()
           else "⚠️ No key saved yet — paste your Pixabay key above.")
    return "", "", msg, gr.update(value=default_visual())
FORMAT_CHOICES = ["Auto", "Shorts / TikTok / Reels (9:16, 1080×1920)", "YouTube (16:9, 1920×1080)"]


def system_status() -> str:
    llms = [l.name for l in available_llms()]
    tts = [e.name for e in engines() if e.available()]
    cpu = os.cpu_count()
    try:
        import onnxruntime as ort
        prov = ", ".join(p.replace("ExecutionProvider", "") for p in ort.get_available_providers())
    except Exception:
        prov = "n/a"
    rows = [
        ("Script writer", (" → ".join(llms) + " → offline templates") if llms else
         "offline templates (set ANTHROPIC_API_KEY or run Ollama for topic-specific scripts)"),
        ("Voice", " → ".join(tts) or "none found!"),
        ("Images", settings.image_provider + (" (vector illustrations, offline)" if settings.image_provider == "procedural" else "")),
        ("Music & SFX", "procedural composer (royalty-free)"),
        ("Hardware", f"{platform.machine()} · {cpu} CPU threads · ONNX: {prov}"),
        ("FFmpeg", shutil.which("ffmpeg") or "imageio-ffmpeg bundled binary"),
        ("Output folder", str(settings.output_dir)),
    ]
    return "\n".join(f"- **{k}:** {v}" for k, v in rows)


def detect_preview(topic: str) -> str:
    if not topic.strip():
        return ""
    from studio import script_parser
    if script_parser.is_script(topic):
        p = script_parser.parse(topic)
        n = len(p["raw"]["scenes"])
        prof = categories.PROFILES[p["category"]]
        return (f"📝 **Your script detected:** {n} scenes · *{p['topic']}* · {prof.label} · "
                f"{(str(int(p['duration'])) + 's') if p['duration'] else 'auto length'} · "
                f"{'16:9' if p['format'] == 'youtube' else '9:16'} — your voiceover lines will be used word for word.")
    cat, _ = categories.detect(topic)
    p = categories.PROFILES[cat]
    dur = categories.parse_duration(topic) or p.default_duration
    fmt = categories.parse_format(topic) or ("youtube" if dur > 75 else p.default_format)
    return (f"🎯 **Detected:** {p.label} · ~{dur:.0f}s · {'9:16 vertical' if fmt == 'shorts' else '16:9 landscape'}"
            f" · style: *{p.tone}*")


def _dur(choice: str):
    if not choice or choice == "Auto":
        return None
    v = float(choice.split()[0])
    return v * 60 if "min" in choice else v


def _fmt(choice: str):
    if choice.startswith("Shorts"):
        return "shorts"
    if choice.startswith("YouTube"):
        return "youtube"
    return None


def history_rows():
    rows = []
    for h in library.load_history():
        rows.append([h.get("created", ""), h.get("title", ""), h.get("category", ""), h.get("format", ""),
                     h.get("duration", ""), "✅" if h.get("qc_passed") else "⚠️", h.get("folder", "")])
    return rows


def run(topic, duration, fmt, category, visuals=None, progress=gr.Progress()):
    if not topic or not topic.strip():
        raise gr.Error("Please type a topic first.")
    progress(0.0, desc="Starting…")
    cat = None if category in (None, "", "Auto") else category
    v = visuals or default_visual()
    vis = "procedural" if v.startswith("Cartoon") else ("video" if v.startswith("Real") else "auto")
    r = generate(topic, _dur(duration), _fmt(fmt), cat, progress=lambda p, m: progress(p, desc=m), visuals=vis)
    if not r.video:
        raise gr.Error(f"Generation failed: {r.error}")
    m = r.metadata
    files = [p for p in [r.video, r.thumbnail, r.cover, r.subtitles, r.script,
                         os.path.join(r.folder, "metadata.json")] if p and os.path.exists(p)]
    qc_lines = [f"{'✅' if c['ok'] else ('⚠️' if c['severity'] == 'warning' else '❌')} **{c['check']}** — {c['detail']}"
                for c in r.qc.get("checks", [])]
    summary = (f"### {'✅ Ready to publish' if r.ok else '⚠️ Finished with QC warnings'}\n"
               f"**{m['category_label']}** · {m['format']} {m['resolution']} · {m['duration']}s · "
               f"made in {r.seconds:.0f}s\n\nWriter: `{m['writer']}` · Voice: `{m['voice']}` · "
               f"Visuals: `{m['images']}` · Music: `{m['music']}`\n\n📁 `{r.folder}`")
    script = open(r.script, encoding="utf-8").read() if r.script else ""
    return (r.video, r.thumbnail, summary, m["title"], m["description"], " ".join(m["hashtags"]), script,
            "\n\n".join(qc_lines), files, history_rows())


def load_from_history(evt: gr.SelectData, rows):
    try:
        row = rows.iloc[evt.index[0]] if hasattr(rows, "iloc") else rows[evt.index[0]]
        folder = row[6] if not hasattr(row, "iloc") else row.iloc[6]
        meta = json.load(open(os.path.join(folder, "metadata.json"), encoding="utf-8"))
        return (os.path.join(folder, "video.mp4"), os.path.join(folder, "thumbnail.jpg"),
                f"**{meta['title']}**\n\n{meta['description']}")
    except Exception as e:
        return None, None, f"Could not load: {e}"


CSS = """
#topic textarea {font-size: 1.15rem !important;}
#gen {font-size: 1.25rem !important; min-height: 56px; font-weight: 800;}
.small-md p {margin: 0.2em 0;}
"""


def build() -> gr.Blocks:
    with gr.Blocks(title="AI Video Studio") as demo:
        gr.Markdown("# 🎬 AI Video Studio\nType a topic. Click **GENERATE**. Get a finished video with script, "
                    "voice-over, music, captions, thumbnail and post copy.")
        with gr.Tab("Create"):
            with gr.Row():
                with gr.Column(scale=5):
                    topic = gr.Textbox(label="What should the video be about?", lines=2, elem_id="topic",
                                       placeholder="e.g. A funny 45-second video about an accountant who uses AI to avoid working")
                    detected = gr.Markdown(elem_classes="small-md")
                    with gr.Accordion("Options (optional)", open=False):
                        with gr.Row():
                            duration = gr.Dropdown(DURATIONS, value="Auto", label="Duration")
                            fmt = gr.Dropdown(FORMAT_CHOICES, value="Auto", label="Format")
                            category = gr.Dropdown(["Auto"] + list(categories.PROFILES), value="Auto",
                                                   label="Category override")
                        visuals = gr.Radio(VISUAL_CHOICES, value=default_visual(), label="Visuals")
                    with gr.Accordion("🎥 Real video clips: paste your free key here (one time)",
                                      open=False):
                        gr.Markdown("Get a free key: sign up at **pixabay.com**, then open "
                                    "**pixabay.com/api/docs/** — your key is shown in green next to `key`. "
                                    "It is saved only on this computer.")
                        with gr.Row():
                            pixabay_box = gr.Textbox(label="Pixabay key", type="password")
                            pexels_box = gr.Textbox(label="Pexels key (optional)", type="password")
                        save_btn = gr.Button("Save key")
                        key_msg = gr.Markdown()
                    go = gr.Button("🎬 GENERATE VIDEO", variant="primary", elem_id="gen")
                    gr.Examples(EXAMPLES, inputs=[topic], label="Try one")
                with gr.Column(scale=4):
                    video = gr.Video(label="Preview", height=560)
            summary = gr.Markdown()
            with gr.Row():
                with gr.Column():
                    thumb = gr.Image(label="Thumbnail", height=240)
                    files = gr.File(label="Download (video, thumbnail, cover, subtitles, script, metadata)",
                                    file_count="multiple")
                with gr.Column():
                    title = gr.Textbox(label="Title")
                    desc = gr.Textbox(label="Description", lines=4)
                    tags = gr.Textbox(label="Hashtags")
            with gr.Accordion("Script", open=False):
                script = gr.Markdown()
            with gr.Accordion("Quality control report", open=False):
                qc_md = gr.Markdown()
        with gr.Tab("History"):
            hist = gr.Dataframe(value=history_rows(), headers=["Created", "Title", "Category", "Format", "Seconds", "QC", "Folder"],
                                interactive=False, wrap=True)
            refresh = gr.Button("Refresh")
            with gr.Row():
                h_video = gr.Video(label="Video", height=420)
                with gr.Column():
                    h_thumb = gr.Image(label="Thumbnail", height=220)
                    h_info = gr.Markdown()
        with gr.Tab("System"):
            gr.Markdown(system_status())
            gr.Markdown("Configure providers with environment variables — see README.md "
                        "(`ANTHROPIC_API_KEY`, `AVS_LLM`, `AVS_OLLAMA_MODEL`, `AVS_IMAGES`, `AVS_TTS`, ...).")

        topic.change(detect_preview, topic, detected)
        save_btn.click(save_keys, [pixabay_box, pexels_box], [pixabay_box, pexels_box, key_msg, visuals])
        go.click(run, [topic, duration, fmt, category, visuals],
                 [video, thumb, summary, title, desc, tags, script, qc_md, files, hist], concurrency_limit=1,
                 show_progress_on=[video])
        topic.submit(run, [topic, duration, fmt, category, visuals],
                     [video, thumb, summary, title, desc, tags, script, qc_md, files, hist], concurrency_limit=1,
                 show_progress_on=[video])
        refresh.click(history_rows, None, hist)
        hist.select(load_from_history, hist, [h_video, h_thumb, h_info])
    return demo


def ensure_models():
    """Download the voice model on first start (needed on fresh servers such as Hugging Face Spaces)."""
    d = settings.models_dir / "kokoro"
    if (d / "voices-v1.0.bin").exists() and any(d.glob("kokoro-v1.0*.onnx")):
        return
    try:
        import setup_models
        setup_models.fetch(setup_models.BASE + "kokoro-v1.0.int8.onnx", d / "kokoro-v1.0.int8.onnx")
        setup_models.fetch(setup_models.BASE + "voices-v1.0.bin", d / "voices-v1.0.bin")
    except Exception as e:  # the studio still works with the espeak fallback voice
        logging.warning("could not download Kokoro voice model: %s", e)


def free_port(host: str, start: int, tries: int = 30) -> int:
    """First port from `start` that can be bound (another studio copy or Windows may hold 7860)."""
    import socket
    for port in range(start, start + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return start


if __name__ == "__main__":
    settings.ensure_dirs()
    ensure_models()
    on_space = bool(os.environ.get("SPACE_ID") or os.environ.get("CODESPACES"))
    password = os.environ.get("AVS_PASSWORD", "").strip()
    host = os.environ.get("AVS_HOST", "0.0.0.0" if on_space else "127.0.0.1")
    port = free_port(host, int(os.environ.get("AVS_PORT", "7860")))
    if port != int(os.environ.get("AVS_PORT", "7860")):
        print(f"Port 7860 is busy (another copy may be running) - using http://127.0.0.1:{port}")
    build().queue(default_concurrency_limit=1, max_size=10).launch(
        server_name=host,
        server_port=port,
        inbrowser=not on_space,  # opens the right address even when 7860 was busy
        auth=(os.environ.get("AVS_USERNAME", "studio"), password) if password else None,
        share=os.environ.get("AVS_SHARE", "").lower() in ("1", "true", "yes"),
        allowed_paths=[str(settings.output_dir)], theme=gr.themes.Soft(primary_hue="indigo"), css=CSS)
