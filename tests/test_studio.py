"""Tests for AI Video Studio. Fast unit tests run by default; the full render
test is marked slow:   pytest -q            (fast)
                       pytest -q -m slow    (end-to-end render, ~1-3 min)"""
import json
import random
import time

import numpy as np
import pytest
from PIL import Image

from studio import categories, planner, subtitles, vocab
from studio.audio import music, sfx
from studio.llm import providers
from studio.llm.providers import extract_json
from studio.models import Character, VideoPlan
from studio.render import compositor
from studio.topic import analyse
from studio.tts.engine import normalize_text, split_sentences
from studio.visuals.characters import sprite
from studio.visuals.scene import SceneRenderer

SAMPLES = {
    "A funny cat working in an office.": "comedy",
    "How Nepal's economy is growing.": "finance",
    "5 financial mistakes people make.": "finance",
    "A motivational story about failure.": "motivation",
    "A robot taking over the world.": "story",
    "Funny AI-generated news.": "comedy",
    "The history of Bitcoin.": "history",
    "Create a funny 45-second video about an accountant who uses AI to avoid working.": "comedy",
    "How does the internet work?": "tech",
    "Top 5 beaches to visit in Thailand": "travel",
}


@pytest.mark.parametrize("topic,cat", SAMPLES.items())
def test_category_detection(topic, cat):
    assert categories.detect(topic)[0] == cat


def test_duration_and_topic_parsing():
    assert categories.parse_duration("a funny 45-second video") == 45
    assert categories.parse_duration("2 minute explainer") == 120
    i = analyse("Create a funny 45-second video about an accountant who uses AI to avoid working.")
    assert i.role == "accountant" and i.mentions_ai and i.activity.startswith("uses AI")
    assert analyse("5 financial mistakes people make").list_count == 5


@pytest.mark.parametrize("topic", list(SAMPLES))
def test_offline_plans_are_valid(topic, monkeypatch):
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    p = planner.plan_video(topic)
    assert p.writer == "offline-templates" and len(p.scenes) >= 4 and p.title and p.hashtags
    for s in p.scenes:
        assert s.narration and s.visual.kind in vocab.VISUAL_KINDS and s.visual.setting in vocab.SETTINGS
        assert all(c in {c.id for c in p.characters} for c in s.visual.characters)
    words = len(p.full_script().split())
    assert 0.5 * p.target_duration * 3.0 * 0.6 < words < p.target_duration * 3.2


class FakeLLM:
    name = "fake"

    def complete_json(self, system, user):
        return {"category": "finance", "concept": "x", "music_mood": "jazzy-unknown",
                "characters": [{"id": "c1", "name": "Ana", "kind": "Human", "accessories": ["glasses", "jetpack"]}],
                "scenes": [{"narration": f"Scene {i} line 🎉 [pause] with **bold** words and more words here to count.",
                            "visual": {"kind": "bar chart" if i == 1 else "character", "setting": "Space station",
                                       "characters": ["c1", "ghost"], "expression": "ecstatic",
                                       "data": [{"label": "2020", "value": "12.5"}, {"label": "2021", "value": 15}],
                                       "camera": "zoom_in"},
                            "sfx": ["pop", "explosion"], "transition": "wipe"} for i in range(12)],
                "title": "T", "hashtags": ["money", "#tips"], "thumbnail_text": "BIG"}


def test_llm_output_is_coerced(monkeypatch):
    monkeypatch.setattr(planner, "available_llms", lambda: [FakeLLM()])
    p = planner.plan_video("money tips", duration=30)
    assert p.writer == "fake" and p.category == "finance"
    s0, s1 = p.scenes[0], p.scenes[1]
    assert "🎉" not in s0.narration and "[pause]" not in s0.narration and "*" not in s0.narration
    assert s1.visual.kind == "chart" and s1.visual.data[0]["value"] == 12.5
    assert s0.visual.setting == "space" and s0.visual.characters == ["c1"] and s0.visual.camera == "slow_zoom_in"
    assert s0.visual.expression == "neutral" and s0.sfx == ["pop"] and s0.transition == "auto"
    assert p.characters[0].kind == "human" and p.characters[0].accessories == ["glasses"]
    assert p.music_mood in vocab.MUSIC_MOODS and "#money" in p.hashtags


def test_llm_failure_falls_back(monkeypatch):
    class Broken:
        name = "broken"

        def complete_json(self, s, u):
            raise providers.LLMError("down")
    monkeypatch.setattr(planner, "available_llms", lambda: [Broken()])
    assert planner.plan_video("A funny cat working in an office.").writer == "offline-templates"


def test_extract_json_tolerant():
    assert extract_json('Sure!\n```json\n{"a": [1,2,],}\n```') == {"a": [1, 2]}
    with pytest.raises(providers.LLMError):
        extract_json("no json here")


def test_text_normalisation():
    assert normalize_text("Invest $10,000 at 8% in 2024.") == "Invest ten thousand dollars at eight percent in twenty twenty four."
    assert split_sentences("One. Two? Three!") == ["One.", "Two?", "Three!"]


def test_cues_and_srt():
    words = [{"w": w, "start": i * 0.3, "end": i * 0.3 + 0.28} for i, w in enumerate("Hello there. This is a quick caption test, okay?".split())]
    cues = subtitles.build_cues(words, "pop")
    assert all(c.end > c.start for c in cues)
    assert all(b.start >= a.end - 1e-6 for a, b in zip(cues, cues[1:]))
    srt = subtitles.to_srt(cues)
    assert srt.startswith("1\n00:00:00,000 --> ") and "Hello there." in srt


def test_music_and_sfx():
    for mood in music.MOODS:
        x = music.compose(mood, 6, 1)
        assert x.shape == (6 * music.SR, 2) and np.isfinite(x).all() and np.abs(x).max() <= 1.0 + 1e-6
    for name in vocab.SFX:
        s = sfx.sfx(name)
        assert len(s) > 100 and np.abs(s).max() <= 1.0 + 1e-6


def test_sprites_all_kinds():
    for kind in vocab.CHARACTER_KINDS:
        for expr in vocab.EXPRESSIONS:
            im = sprite(Character("c1", "X", kind, accessories=list(vocab.ACCESSORIES[:3])), 200, expr, 1, True, "up")
            assert im.size == (164, 200) and im.getbbox()


def _plan_for(kind, setting, fmt="shorts"):
    p = VideoPlan.from_dict({"topic": "t", "category": "finance", "format": fmt, "palette": ["#111111", "#10B981", "#F59E0B"],
                             "characters": [{"id": "c1", "name": "A", "kind": "human"}],
                             "scenes": [{"index": 0, "narration": "x", "duration": 3, "on_screen_text": "HI",
                                         "visual": {"kind": kind, "setting": setting, "characters": ["c1"],
                                                    "props": ["laptop", "bulb"], "text": "42%", "subtext": "sub",
                                                    "action": "celebrate", "expression": "sleepy",
                                                    "data": [{"label": "a", "value": 1}, {"label": "b", "value": 3}]}}]})
    return p


@pytest.mark.parametrize("kind", vocab.VISUAL_KINDS)
@pytest.mark.parametrize("fmt", ["shorts", "youtube"])
def test_scene_kinds_render(kind, fmt):
    size = (540, 960) if fmt == "shorts" else (960, 540)
    p = _plan_for(kind, "office", fmt)
    r = SceneRenderer(p.scenes[0], p, size, np.ones(100), 30)
    for t in (0.0, 0.5, 2.0):
        f = r.frame(t)
        assert f.size == size
        assert np.asarray(f.convert("L")).std() > 5  # not a blank frame


@pytest.mark.parametrize("setting", vocab.SETTINGS)
def test_settings_render(setting):
    p = _plan_for("character", setting)
    f = SceneRenderer(p.scenes[0], p, (360, 640), None, 30).frame(1.0)
    assert np.asarray(f.convert("L")).std() > 5


def test_transitions():
    A, B = Image.new("RGB", (64, 36), "red"), Image.new("RGB", (64, 36), "blue")
    for k in compositor.TRANS_DUR:
        for p in (0, 0.5, 1):
            assert compositor.transition(k, A, B, p, random.Random(0)).size == (64, 36)


def test_schedule_queue(tmp_path, monkeypatch):
    from studio.config import settings
    from studio.publishing import base
    monkeypatch.setattr(settings, "output_dir", tmp_path)
    (tmp_path / "v").mkdir()
    (tmp_path / "v" / "metadata.json").write_text(json.dumps({"title": "t", "description": "d", "hashtags": []}), encoding="utf-8")
    base.schedule(str(tmp_path / "v"), "youtube", time.time() - 1)
    ran = base.run_due()
    assert len(ran) == 1 and ran[0].status == "failed" and "not configured" in ran[0].result


@pytest.mark.slow
def test_end_to_end_render(tmp_path, monkeypatch):
    from studio.config import settings
    from studio.pipeline import generate
    monkeypatch.setattr(settings, "output_dir", tmp_path)
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    r = generate("Funny AI-generated news.", duration=20, fmt="youtube", visuals="procedural")
    assert r.ok, r.qc
    names = {p.name for p in (tmp_path).rglob("*") if p.is_file()}
    for f in ("video.mp4", "thumbnail.jpg", "subtitles.srt", "script.md", "metadata.json", "qc_report.json"):
        assert f in names


SCRIPT = '''AI VIDEO GENERATION PROMPT: THE HISTORY OF BITCOIN
Video Title: Bitcoin: From Zero to a Global Financial Revolution
Duration: 60 Seconds
Format: YouTube Shorts (9:16 Vertical, 1080 x 1920)
Style: Cinematic, futuristic, documentary
Scene 1 – The Hook (0–5 seconds)
Visual: A glowing golden Bitcoin spinning in a dark digital universe.
Voiceover:
"What if I told you that a mysterious person created money that needed no bank?"
On-screen text: "THE STORY OF BITCOIN"
Scene 2 – The Beginning (5–13 seconds)
Visual: A mysterious anonymous figure working on a computer in New York.
Voiceover:
"In 2008, someone using the name Satoshi Nakamoto published a revolutionary idea."
On-screen text: "2008 – THE REVOLUTION BEGINS"
Scene 3 – The Future
Visual: A futuristic Earth.
Voiceover:
"From an anonymous idea to a worldwide financial
'''


def test_user_script_is_followed(monkeypatch):
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    p = planner.plan_video(SCRIPT)
    assert p.writer == "your-script"
    assert p.title == "Bitcoin: From Zero to a Global Financial Revolution"
    assert p.target_duration == 60 and p.format == "shorts"
    assert [s.narration for s in p.scenes] == [
        "What if I told you that a mysterious person created money that needed no bank?",
        "In 2008, someone using the name Satoshi Nakamoto published a revolutionary idea."]  # cut-off scene dropped
    assert p.scenes[0].visual.text == "THE STORY OF BITCOIN" and p.scenes[0].visual.setting == "space"
    assert p.scenes[1].visual.kind == "character" and p.scenes[1].on_screen_text == "2008 – THE REVOLUTION BEGINS"
    assert "economy" not in " ".join(s.narration for s in p.scenes).lower()


def test_place_name_alone_is_not_an_economy_video(monkeypatch):
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    p = planner.plan_video("Best street food in New York for investors on a budget")
    assert "economy" not in p.full_script().lower()


def test_plain_topic_is_not_a_script():
    from studio import script_parser
    assert not script_parser.is_script("A funny cat working in an office.")


def test_markdown_script_has_no_scene_labels(monkeypatch):
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    md = "\n".join(("**" + l + "**") if l.startswith("Scene") else
                   l.replace("Visual:", "**Visual:**").replace("Voiceover:", "**Voiceover:**")
                    .replace("On-screen text:", "**On-screen text:**") for l in SCRIPT.split("\n"))
    p = planner.plan_video(md)
    assert p.writer == "your-script" and len(p.scenes) == 2
    for s in p.scenes:
        assert "scene" not in s.visual.subtext.lower() and "*" not in s.visual.text + s.on_screen_text + s.narration
    assert p.scenes[0].visual.text == "THE STORY OF BITCOIN"


@pytest.mark.parametrize("topic", ["lovestory of aakash and strawberry", "love story of Aakash and Strawberry",
                                   "funny love story of aakash and strawberry"])
def test_love_story_uses_given_names(topic, monkeypatch):
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    p = planner.plan_video(topic)
    assert [c.name for c in p.characters] == ["Aakash", "Strawberry"]
    script = p.full_script()
    assert "Aakash" in script and "Strawberry" in script
    assert not any(n in script for n in ("Anita", "Linda", "Dave", "office"))
    assert p.category in ("romance", "comedy")


def test_names_extraction():
    from studio.topic import extract_names
    assert extract_names("a story about Aakash who becomes a pilot") == ["Aakash"]
    assert extract_names("A funny cat working in an office.") == []
    assert extract_names("a dog named biscuit") == ["Biscuit"]


def test_ai_images_fill_gaps_without_cartoons(tmp_path, monkeypatch):
    from studio import pipeline
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    monkeypatch.setattr("time.sleep", lambda s: None)
    p = planner.plan_video("lovestory of aakash and strawberry")

    class Flaky:
        name = "flaky"
        calls = 0

        def generate(self, prompt, size, out, seed):
            Flaky.calls += 1
            if Flaky.calls in (3, 5, 9, 11, 12, 13, 14):  # some scenes fail twice
                raise RuntimeError("402")
            Image.new("RGB", (64, 112), "pink").save(out)
            return out
    n = pipeline._fetch_images(p, Flaky(), (1080, 1920), tmp_path, 1)
    assert n >= 1 and all(s.image_path for s in p.scenes)


def test_ai_images_unavailable_means_cartoons(tmp_path, monkeypatch):
    from studio import pipeline
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    p = planner.plan_video("lovestory of aakash and strawberry")

    class Down:
        name = "down"

        def generate(self, *a):
            raise RuntimeError("offline")
    assert pipeline._fetch_images(p, Down(), (1080, 1920), tmp_path, 1) == 0
    assert not any(s.image_path for s in p.scenes)


def test_clip_normalise_and_reader(tmp_path):
    import subprocess
    from studio.render.compositor import ffmpeg_bin
    from studio.visuals import stock
    src = tmp_path / "src.mp4"
    subprocess.run([ffmpeg_bin(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25",
                    "-t", "1.5", str(src)], check=True)
    out = stock.normalize(str(src), str(tmp_path / "n.mp4"), (216, 384), 30, 3.0)  # loops a 1.5 s clip to 3 s
    r = stock.ClipReader(out, (216, 384), 30)
    a, b, late = r.frame(0.0), r.frame(0.5), r.frame(2.8)
    assert a.size == (216, 384) and np.asarray(a).std() > 5
    assert np.abs(np.asarray(a, float) - np.asarray(b, float)).mean() > 1  # it moves
    assert late.size == (216, 384)
    r.close()


def test_stock_queries_and_no_key_fallback(tmp_path, monkeypatch):
    from studio import pipeline
    from studio.visuals import stock
    monkeypatch.setattr(planner, "available_llms", lambda: [])
    monkeypatch.setattr(stock, "available", lambda: False)
    p = planner.plan_video("lovestory of aakash and strawberry")
    q = stock.scene_queries(p, p.scenes[1])
    assert q and all(isinstance(x, str) and x for x in q)

    class NoImages:
        name = "none"

        def generate(self, *a):
            raise RuntimeError("offline")
    monkeypatch.setattr(pipeline.providers, "get_provider", lambda *a: NoImages())
    stats = pipeline._fetch_media(p, "video", (1080, 1920), tmp_path, 1)
    assert stats["clips"] == 0 and not any(s.video_path for s in p.scenes)
