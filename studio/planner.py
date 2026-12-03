"""Topic -> VideoPlan. Tries each configured LLM, validates/coerces the result onto
the renderer's vocabulary, and falls back to the offline writer on any failure."""
from __future__ import annotations

import json
import logging
import re

from . import categories, script_parser, vocab
from .llm import offline_writer
from .llm.providers import available_llms
from .models import Character, Scene, VideoPlan, Visual
from .topic import analyse

log = logging.getLogger(__name__)

SYSTEM = """You are the head writer, director and editor of a viral short-video studio.
Given a topic you independently decide the concept, characters, scenes and metadata,
then return ONE JSON object only (no prose, no markdown fences).
Rules:
- Open with a hook that earns the next 3 seconds. Every line must be speakable naturally (no emojis, no stage directions, write numbers as words when spoken).
- Match the production style of the category. Comedy: setup, escalation, twist, punchline with timing. Finance/education: concrete, accurate, practical; never invent precise statistics — if you are unsure of a number, describe the trend or label it "illustrative". Stories: cinematic arc with a twist. Motivation: second person, short powerful lines.
- Keep characters consistent: define each once in "characters" and reference them by id in scenes.
- Use ONLY the allowed enum values listed in the schema.
"""

SCHEMA = """Return JSON with this shape:
{
 "category": one of %(cats)s,
 "concept": "one sentence", "audience": "...", "tone": "...", "hook": "first line",
 "music_mood": one of %(moods)s,
 "characters": [{"id":"c1","name":"...","kind": one of %(kinds)s,"role":"...","accessories":[subset of %(acc)s]}],
 "scenes": [{
   "narration": "what the voice says in this scene (1-3 sentences)",
   "on_screen_text": "0-4 punchy words or empty",
   "visual": {"kind": one of %(vk)s, "setting": one of %(settings)s, "characters": ["c1"],
              "expression": one of %(expr)s, "action": one of %(act)s, "props": [subset of %(props)s],
              "text": "headline / big number / quote / list item text (for non-character kinds)",
              "subtext": "small label", "data": [{"label":"2020","value":12.5}] (only for chart/timeline),
              "camera": one of %(cams)s,
              "image_prompt": "a detailed, self-contained image-generation prompt for this scene, repeating each character's full visual description for consistency"},
   "sfx": [subset of %(sfx)s], "transition": one of %(tr)s
 }],
 "title": "click-worthy title under 70 chars", "description": "2-3 sentences + call to action",
 "hashtags": ["#...", 5-8 items], "thumbnail_text": "2-4 WORDS"
}""" % dict(cats=list(categories.PROFILES), moods=vocab.MUSIC_MOODS, kinds=vocab.CHARACTER_KINDS,
            acc=vocab.ACCESSORIES, vk=vocab.VISUAL_KINDS, settings=vocab.SETTINGS, expr=vocab.EXPRESSIONS,
            act=vocab.ACTIONS, props=vocab.PROPS, cams=vocab.CAMERAS, sfx=vocab.SFX, tr=vocab.TRANSITIONS)


def _pick(v, allowed, default):
    v = str(v or "").lower().strip().replace(" ", "_")
    if v in allowed:
        return v
    for a in allowed:  # tolerate near-misses like "zoom_in" -> "slow_zoom_in"
        if v and (v in a or a in v):
            return a
    return default


def _subset(vs, allowed):
    out = []
    for v in vs or []:
        p = _pick(v, allowed, "")
        if p and p not in out:
            out.append(p)
    return out


def _clean_narr(s: str) -> str:
    s = re.sub(r"\[[^\]]*\]|\([^)]*(pause|beat|sfx|music)[^)]*\)|\*+", "", str(s), flags=re.I)
    s = re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", "", s)
    return " ".join(s.split())


def sanitize(raw: dict, topic: str, category: str, fmt: str, duration: float) -> VideoPlan:
    prof = categories.PROFILES[category]
    chars = []
    for i, c in enumerate(raw.get("characters") or []):
        chars.append(Character(id=str(c.get("id") or f"c{i + 1}"), name=str(c.get("name") or f"Character {i + 1}")[:24],
                               kind=_pick(c.get("kind"), vocab.CHARACTER_KINDS, "human"), role=str(c.get("role") or ""),
                               accessories=_subset(c.get("accessories"), vocab.ACCESSORIES),
                               palette={k: str(v) for k, v in (c.get("palette") or {}).items()
                                        if k in ("skin", "hair", "shirt", "hair_style") and isinstance(v, str)}))
    ids = {c.id for c in chars}
    scenes = []
    for i, s in enumerate(raw.get("scenes") or []):
        narr = _clean_narr(s.get("narration", ""))
        if not narr:
            continue
        v = s.get("visual") or {}
        kind = _pick(v.get("kind"), vocab.VISUAL_KINDS, "character")
        data = []
        for d in (v.get("data") or [])[:8]:
            if isinstance(d, dict):
                item = {"label": str(d.get("label", ""))[:14]}
                try:
                    item["value"] = float(d.get("value"))
                except (TypeError, ValueError):
                    item["text"] = str(d.get("text", d.get("value", "")))[:40]
                data.append(item)
        if kind == "chart" and not any("value" in d for d in data):
            kind = "stat" if v.get("text") else "character"
        sc_chars = [c for c in (v.get("characters") or []) if c in ids][:2]
        if kind == "character" and not sc_chars and chars:
            sc_chars = [chars[0].id]
        if kind == "character" and not chars:
            kind = "title" if v.get("text") else "icon"
        visual = Visual(kind=kind, setting=_pick(v.get("setting"), vocab.SETTINGS, prof.default_settings[0]),
                        characters=sc_chars, expression=_pick(v.get("expression"), vocab.EXPRESSIONS, "neutral"),
                        action=_pick(v.get("action"), vocab.ACTIONS, "talk"),
                        props=_subset(v.get("props"), vocab.PROPS)[:3], text=str(v.get("text") or "")[:90],
                        subtext=str(v.get("subtext") or "")[:50], data=data,
                        image_prompt=str(v.get("image_prompt") or "")[:900],
                        camera=_pick(v.get("camera"), vocab.CAMERAS, "slow_zoom_in"))
        if visual.kind in ("title", "quote", "stat", "list", "news") and not visual.text:
            visual.text = str(s.get("on_screen_text") or narr.split(".")[0])[:80]
        tr = _pick(s.get("transition"), vocab.TRANSITIONS + ["auto"], "auto")
        scenes.append(Scene(index=len(scenes), narration=narr, visual=visual,
                            on_screen_text=str(s.get("on_screen_text") or "")[:40],
                            sfx=_subset(s.get("sfx"), vocab.SFX)[:2], transition=tr, pause_after=prof.pause))
    if not scenes:
        raise ValueError("plan has no scenes")
    tags = [h if str(h).startswith("#") else "#" + str(h) for h in (raw.get("hashtags") or [])]
    tags = [re.sub(r"[^#\w]", "", h) for h in tags if len(h) > 1]
    for h in prof.hashtags:
        if h not in tags and len(tags) < 10:
            tags.append(h)
    return VideoPlan(topic=topic, category=category, format=fmt, target_duration=duration,
                     tone=str(raw.get("tone") or prof.tone), audience=str(raw.get("audience") or "general social media audience"),
                     concept=str(raw.get("concept") or ""), hook=str(raw.get("hook") or scenes[0].narration),
                     voice=prof.voice, voice_speed=prof.voice_speed,
                     music_mood=_pick(raw.get("music_mood"), vocab.MUSIC_MOODS, prof.music_mood),
                     palette=list(prof.palette), characters=chars, scenes=scenes,
                     title=str(raw.get("title") or topic)[:100], description=str(raw.get("description") or ""),
                     hashtags=tags[:10], thumbnail_text=str(raw.get("thumbnail_text") or "")[:40])


def plan_video(topic: str, duration: float | None = None, fmt: str | None = None,
               category: str | None = None) -> VideoPlan:
    topic = topic.strip()
    if not topic:
        raise ValueError("Please enter a topic")
    if script_parser.is_script(topic):  # the user wrote the script: follow it exactly
        parsed = script_parser.parse(topic)
        if parsed["raw"]["scenes"]:
            cat = categories.normalize(category) if category and category != "auto" else parsed["category"]
            prof = categories.PROFILES[cat]
            dur = float(duration or parsed["duration"] or 0) or \
                max(15.0, len(" ".join(s["narration"] for s in parsed["raw"]["scenes"]).split()) / 2.7)
            f = fmt if fmt in ("shorts", "youtube") else (parsed["format"] or ("youtube" if dur > 75 else "shorts"))
            plan = sanitize(parsed["raw"], parsed["topic"], cat, f, dur)
            plan.writer = "your-script"
            log.info("using the user's script: %d scenes, category=%s, %.0fs, %s", len(plan.scenes), cat, dur, f)
            return plan
    info = analyse(topic)
    detected, scores = categories.detect(topic)
    cat = categories.normalize(category) if category and category != "auto" else detected
    prof = categories.PROFILES[cat]
    duration = float(duration or categories.parse_duration(topic) or prof.default_duration)
    fmt = fmt if fmt in ("shorts", "youtube") else (categories.parse_format(topic) or
                                                    ("youtube" if duration > 75 else prof.default_format))
    log.info("topic=%r category=%s (scores %s) duration=%.0fs format=%s", topic, cat,
             {k: v for k, v in scores.items() if v}, duration, fmt)

    n_scenes = max(4, min(16, round(duration / (5.5 if fmt == "shorts" else 7.5))))
    speak_time = max(duration * 0.6, duration - n_scenes * prof.pause - 0.8)
    words = int(speak_time * offline_writer.WPS * prof.voice_speed)
    user = (f"Topic: {topic}\nDetected category: {cat} ({prof.label}). You may change it only if clearly wrong.\n"
            f"Production style: {prof.tone}. Default settings: {', '.join(prof.default_settings)}.\n"
            f"Format: {fmt} ({'9:16 vertical' if fmt == 'shorts' else '16:9 landscape'}). "
            f"Target duration: {duration:.0f} seconds, so write about {words} spoken words in total across "
            f"about {n_scenes} scenes.\n\n{SCHEMA}")
    for llm in available_llms():
        for attempt in range(2):
            try:
                raw = llm.complete_json(SYSTEM, user if attempt == 0 else user +
                                        "\n\nYour previous reply was not valid. Return ONLY the JSON object.")
                c2 = categories.normalize(raw.get("category") or cat)
                plan = sanitize(raw, topic, c2 if c2 in categories.PROFILES else cat, fmt, duration)
                plan.writer = llm.name
                n_words = len(plan.full_script().split())
                if n_words < words * 0.4:
                    raise ValueError(f"script too short ({n_words} words)")
                log.info("plan written by %s: %d scenes, %d words", llm.name, len(plan.scenes), n_words)
                return plan
            except Exception as e:
                log.warning("LLM %s attempt %d failed: %s", llm.name, attempt + 1, e)
    raw = offline_writer.write(info, cat, speak_time, prof.voice_speed)
    plan = sanitize(raw, topic, cat, fmt, duration)
    plan.writer = "offline-templates"
    log.info("plan written offline: %d scenes, %d words", len(plan.scenes), len(plan.full_script().split()))
    return plan


if __name__ == "__main__":  # quick manual check
    import sys
    logging.basicConfig(level=logging.INFO)
    p = plan_video(" ".join(sys.argv[1:]) or "A funny cat working in an office")
    print(json.dumps(p.to_dict(), indent=1)[:4000])
