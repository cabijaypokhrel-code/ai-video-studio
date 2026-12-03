"""The fully automated pipeline: topic -> finished, quality-checked video package.

    topic ─► plan (LLM / offline) ─► voice (TTS per scene) ─► timing & duration fit
          ─► visuals (AI images optional, procedural always) ─► sound (music, SFX, ducking)
          ─► captions ─► render (parallel) ─► QC (retry/fallback) ─► thumbnail ─► package + history
"""
from __future__ import annotations

import json
import logging
import shutil
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from . import categories, library, qc, subtitles, thumbnail
from .audio import mixer
from .config import FORMATS, settings
from .models import VideoPlan
from .planner import plan_video
from .render import compositor
from .topic import seed_for
from .tts import engine as tts
from .visuals import providers

log = logging.getLogger("studio")

Progress = Callable[[float, str], None]


@dataclass
class Result:
    ok: bool
    folder: str = ""
    video: str = ""
    thumbnail: str = ""
    cover: str = ""
    subtitles: str = ""
    script: str = ""
    metadata: dict = field(default_factory=dict)
    plan: dict = field(default_factory=dict)
    qc: dict = field(default_factory=dict)
    error: str = ""
    seconds: float = 0.0
    log: list[str] = field(default_factory=list)


def _envelope_per_frame(clip: np.ndarray, fps: int) -> np.ndarray:
    hop = tts.SR // fps
    n = len(clip) // hop + 1
    pad = np.zeros(n * hop, np.float32)
    pad[: len(clip)] = clip
    rms = np.sqrt(np.mean(pad.reshape(n, hop) ** 2, axis=1))
    peak = np.percentile(rms, 95) or 1.0
    return np.clip(rms / peak, 0, 1)


def _voice_all(plan: VideoPlan, speed: float, prog: Progress, p0: float, p1: float):
    clips, engines = [], set()
    for i, sc in enumerate(plan.scenes):
        r = tts.speak(sc.narration, plan.voice, speed)
        clips.append(r)
        engines.add(r.engine)
        prog(p0 + (p1 - p0) * (i + 1) / len(plan.scenes), f"Voicing scene {i + 1}/{len(plan.scenes)} ({r.engine})")
    return clips, engines


def _layout(plan: VideoPlan, clips, lead_in: float = 0.12, tail: float = 0.7) -> float:
    """Place narration back-to-back (with per-category pauses); each scene's
    visuals start exactly when its narration starts. Returns total length."""
    t = lead_in
    for sc, r in zip(plan.scenes, clips):
        sc.voice_start = t  # type: ignore[attr-defined]
        sc.words = [{"w": w["w"], "start": round(t + w["start"], 3), "end": round(t + w["end"], 3)} for w in r.words]
        t += r.duration + sc.pause_after
    total = t + tail
    for i, sc in enumerate(plan.scenes):
        sc.start = 0.0 if i == 0 else sc.voice_start  # type: ignore[attr-defined]
    for i, sc in enumerate(plan.scenes):
        end = plan.scenes[i + 1].start if i + 1 < len(plan.scenes) else total
        sc.duration = round(end - sc.start, 3)
    return round(total, 3)


def _fetch_images(plan: VideoPlan, provider, size, work: Path, seed: int) -> int:
    """One AI image per scene. Failed scenes are retried once; any still missing reuse the
    nearest AI image (same characters preferred) so a video never mixes photos with cartoons.
    Returns how many images were freshly generated (0 = service unavailable: cartoon art)."""
    import time
    scenes = plan.scenes
    made: dict[int, str] = {}

    def attempt(i: int) -> bool:
        out = work / f"img_{i:02d}.png"
        try:
            provider.generate(providers.scene_prompt(plan, scenes[i]), size, out, seed)
            made[i] = str(out)
            return True
        except Exception as e:
            log.warning("AI image for scene %d failed (%s)", i + 1, e)
            return False

    fails_in_row = 0
    for i in range(len(scenes)):
        if fails_in_row >= 3 and not made:  # service clearly unavailable
            break
        fails_in_row = 0 if attempt(i) else fails_in_row + 1
    missing = [i for i in range(len(scenes)) if i not in made]
    if made and missing:
        time.sleep(8)
        for i in missing:
            attempt(i)
    if not made:
        return 0
    for i, sc in enumerate(scenes):
        if i in made:
            sc.image_path = made[i]
            continue
        chars = set(sc.visual.characters)
        best = min(made, key=lambda j: (0 if chars and chars & set(scenes[j].visual.characters) else 1, abs(j - i)))
        sc.image_path = made[best]
        sc.visual.camera = "pan_left" if scenes[best].visual.camera != "pan_left" else "pan_right"
        log.info("scene %d reuses the AI image of scene %d", i + 1, best + 1)
    return len(made)


def _fetch_media(plan: VideoPlan, mode: str, size, work: Path, seed: int) -> dict:
    """Stock video clips first (mode 'video'), AI images for every scene without a clip."""
    import copy
    from .visuals import stock
    stats = {"clips": 0, "images": 0}
    missing = list(plan.scenes)
    if mode == "video" and stock.available():
        used: set[int] = set()
        missing = []
        fails = 0
        for sc in plan.scenes:
            if fails >= 3 and not stats["clips"]:
                missing.append(sc)
                continue
            try:
                raw = work / f"raw_{sc.index:02d}.mp4"
                sc.clip_info = stock.find_clip(plan, sc, size[1] > size[0], used, raw)
                sc.raw_clip = str(raw)  # type: ignore[attr-defined]
                stats["clips"] += 1
                fails = 0
            except Exception as e:
                log.warning("no stock clip for scene %d (%s)", sc.index + 1, e)
                missing.append(sc)
                fails += 1
    if missing:
        provider = providers.get_provider("auto")
        sub = copy.copy(plan)
        sub.scenes = missing
        stats["images"] = _fetch_images(sub, provider, size, work, seed) if provider else 0
    return stats


def generate(topic: str, duration: float | None = None, fmt: str | None = None, category: str | None = None,
             progress: Progress | None = None, workers: int | None = None, visuals: str | None = None) -> Result:
    """visuals: "video" = stock video clips (Pexels key) + AI images for the rest, "auto" = AI images,
    "procedural" = cartoon only. None picks "video" when a Pexels key is saved, else "auto"."""
    t_start = time.time()
    settings.ensure_dirs()
    notes: list[str] = []

    def prog(p, msg):
        log.info("[%3d%%] %s", int(p * 100), msg)
        notes.append(msg)
        if progress:
            try:
                progress(min(1.0, max(0.0, p)), msg)
            except Exception:
                pass

    folder = None
    try:
        prog(0.02, "Understanding the topic and writing the script…")
        plan = plan_video(topic, duration, fmt, category)
        prof = categories.PROFILES[plan.category]
        folder = library.new_job_dir(plan.topic)
        work = folder / "_work"
        work.mkdir(exist_ok=True)
        prog(0.1, f"Category: {prof.label} · {len(plan.scenes)} scenes · writer: {plan.writer}")

        # ---- AI images in the background while the narration is voiced
        from concurrent.futures import ThreadPoolExecutor
        from .visuals import stock
        mode = visuals or ("video" if stock.available() else "auto")
        if mode == "video" and not stock.available():
            prog(0.1, "No Pexels key saved – using AI images instead of video clips")
            mode = "auto"
        use_media = mode in ("video", "auto", "pollinations")
        img_pool = ThreadPoolExecutor(max_workers=1) if use_media else None
        img_future = img_pool.submit(_fetch_media, plan, mode, FORMATS[plan.format]["size"], work,
                                     seed_for(topic) % 100000) if use_media else None

        # ---- voice + duration fit
        speed = plan.voice_speed
        # pre-calibrate pace from the word count so a second TTS pass is rarely needed
        from .llm.offline_writer import WPS
        pauses = sum(s.pause_after for s in plan.scenes) + 0.8
        est = len(plan.full_script().split()) / (WPS * speed)
        want = max(1.0, plan.target_duration - pauses)
        if abs(est / want - 1) > 0.08:
            speed = float(np.clip(speed * est / want, 0.9, 1.15))
        clips, engines = _voice_all(plan, speed, prog, 0.1, 0.32)
        spoken = sum(r.duration + s.pause_after for r, s in zip(clips, plan.scenes))
        ratio = spoken / plan.target_duration
        if abs(ratio - 1) > 0.1:
            new_speed = float(np.clip(speed * ratio, 0.9, 1.18))
            if abs(new_speed - speed) > 0.03:
                prog(0.32, f"Adjusting narration pace {speed:.2f}→{new_speed:.2f} to fit {plan.target_duration:.0f}s")
                speed = new_speed
                clips, engines = _voice_all(plan, speed, prog, 0.32, 0.45)
        plan.voice_speed = speed
        total = _layout(plan, clips)
        fps = settings.fps
        size = FORMATS[plan.format]["size"]
        envelopes = []
        for sc, r in zip(plan.scenes, clips):
            lead = sc.voice_start - sc.start  # type: ignore[attr-defined]
            env = _envelope_per_frame(np.concatenate([np.zeros(int(lead * tts.SR), np.float32), r.audio]), fps)
            envelopes.append(env)

        media = {"clips": 0, "images": 0}
        if img_future:
            prog(0.47, "Finishing video clips / AI images for each scene…")
            try:
                media = img_future.result(timeout=900)
            except Exception as e:
                log.warning("media unavailable (%s) – using cartoon art", e)
            img_pool.shutdown(wait=False)
            clip_scenes = [sc for sc in plan.scenes if getattr(sc, "raw_clip", "")]
            if clip_scenes:  # fit each clip to its scene: crop, fps, loop/trim to the exact length
                with ThreadPoolExecutor(max_workers=3) as ex:
                    futs = {sc.index: ex.submit(stock.normalize, sc.raw_clip, str(work / f"clip_{sc.index:02d}.mp4"),
                                                size, fps, sc.duration) for sc in clip_scenes}
                for sc in clip_scenes:
                    try:
                        sc.video_path = futs[sc.index].result()
                    except Exception as e:
                        log.warning("clip for scene %d unusable (%s)", sc.index + 1, e)
            n_vid = sum(1 for sc in plan.scenes if sc.video_path)
            prog(0.53, f"Visuals: {n_vid} video clips, {sum(1 for sc in plan.scenes if sc.image_path and not sc.video_path)}"
                 f" AI images, {sum(1 for sc in plan.scenes if not sc.image_path and not sc.video_path)} drawings")
        n_images = media.get("images", 0)

        # ---- sound
        prog(0.55, "Composing music, placing sound effects, mixing…")
        voice_clips = [(sc.voice_start, mixer.to48k(r.audio, tts.SR)) for sc, r in zip(plan.scenes, clips)]  # type: ignore
        events = []
        rnd = np.random.default_rng(seed_for(topic))
        transitions = []
        for i, sc in enumerate(plan.scenes):
            tr = sc.transition if sc.transition != "auto" else prof.transitions[i % len(prof.transitions)]
            if i == 0:
                tr = "cut"
            transitions.append(tr)
            for k, name in enumerate(sc.sfx):
                events.append((sc.start + 0.05 + k * 0.25, name, 0.85 if name in ("impact", "applause", "scratch") else 0.7))
            if i and tr in ("whip", "slide", "zoom", "glitch") and rnd.random() < prof.sfx_density:
                events.append((sc.start - 0.15, "glitch" if tr == "glitch" else "swoosh", 0.5))
        audio_path = str(work / "mix.wav")
        mixer.mix(total, voice_clips, events, plan.music_mood, seed_for(topic), audio_path,
                  music_level=0.22 if plan.category in ("motivation", "story", "cinematic") else 0.17)

        # ---- captions
        words = [w for sc in plan.scenes for w in sc.words]
        cues = subtitles.build_cues(words, prof.caption_style)
        srt = folder / "subtitles.srt"
        srt.write_text(subtitles.to_srt(cues), encoding="utf-8")
        (folder / "subtitles.vtt").write_text(subtitles.to_vtt(cues), encoding="utf-8")

        # ---- render with QC + fallbacks
        job = compositor.RenderJob(plan=plan, size=size, fps=fps, total=total, envelopes=envelopes, cues=cues,
                                   caption_style=prof.caption_style, overlay=prof.overlay, transitions=transitions)
        video = str(folder / "video.mp4")
        attempts = [("full quality", job, workers),
                    ("safe mode: simple cuts, single process",
                     compositor.RenderJob(**{**job.__dict__, "transitions": ["cut"] * len(transitions), "overlay": "none"}), 1)]
        report = {}
        for k, (label, j, wk) in enumerate(attempts):
            prog(0.6, f"Rendering video ({label})…")
            try:
                compositor.render(j, audio_path, video, work,
                                  progress=lambda f: prog(0.6 + 0.3 * f, f"Rendering video… {int(f * 100)}%"),
                                  workers=wk)
                prog(0.91, "Quality control…")
                report = qc.check(video, size, fps, plan.target_duration, total, cues)
                if report["passed"]:
                    break
                log.warning("QC failed on attempt %d: %s", k + 1, [c for c in report["checks"] if not c["ok"]])
            except Exception as e:
                log.error("render attempt %d failed: %s", k + 1, e)
                report = {"passed": False, "checks": [{"check": "render", "ok": False, "detail": str(e), "severity": "error"}]}
        if not Path(video).exists():
            raise RuntimeError("Rendering failed: " + json.dumps(report)[:500])

        # ---- thumbnail(s)
        prog(0.95, "Designing thumbnail…")
        bi = thumbnail.best_scene(plan)
        t_th = plan.scenes[bi].start + min(1.4, plan.scenes[bi].duration * 0.5)
        yt_job = compositor.RenderJob(**{**job.__dict__, "size": (1280, 720), "overlay": "none", "captions": False,
                                                    "thumb": True})
        thumb = thumbnail.decorate(compositor.render_still(yt_job, t_th), plan.thumbnail_text or plan.title,
                                   plan.palette[1], portrait=False)
        thumb_path = folder / "thumbnail.jpg"
        thumb.save(thumb_path, quality=92)
        cover_path = ""
        if plan.format == "shorts":
            cv_job = compositor.RenderJob(**{**job.__dict__, "overlay": "none", "captions": False})
            cover = thumbnail.decorate(compositor.render_still(cv_job, t_th), plan.thumbnail_text or plan.title,
                                       plan.palette[1], portrait=True)
            cover_path = str(folder / "cover.jpg")
            cover.save(cover_path, quality=92)

        # ---- package
        desc = plan.description.strip()
        sources = sorted({(s.clip_info.split("(")[-1].split(" #")[0]) for s in plan.scenes if s.clip_info})
        if sources:
            desc += f"\n\nStock footage: {', '.join(sources)}."
        if plan.hashtags and not any(h in desc for h in plan.hashtags):
            desc = f"{desc}\n\n{' '.join(plan.hashtags)}"
        meta = {"title": plan.title, "description": desc, "hashtags": plan.hashtags, "category": plan.category,
                "category_label": prof.label, "format": plan.format, "resolution": f"{size[0]}x{size[1]}",
                "duration": round(report.get("duration", total), 2), "topic": topic, "writer": plan.writer,
                "voice": f"{'/'.join(sorted(engines))}:{plan.voice}", "music": f"procedural:{plan.music_mood}",
                "images": (f"{sum(1 for s in plan.scenes if s.video_path)} stock video clips, "
                           f"{sum(1 for s in plan.scenes if s.image_path and not s.video_path)} AI images, "
                           f"{sum(1 for s in plan.scenes if not s.image_path and not s.video_path)} drawings")}
        (folder / "metadata.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
        (folder / "title.txt").write_text(plan.title + "\n", encoding="utf-8")
        (folder / "description.txt").write_text(desc + "\n", encoding="utf-8")
        (folder / "hashtags.txt").write_text(" ".join(plan.hashtags) + "\n", encoding="utf-8")
        script_md = [f"# {plan.title}", "", f"**Topic:** {topic}  ", f"**Category:** {prof.label}  ",
                     f"**Concept:** {plan.concept}  ", f"**Writer:** {plan.writer}", "", "## Characters"]
        script_md += [f"- **{c.name}** ({c.kind}{', ' + c.role if c.role else ''})" for c in plan.characters] or ["- (none)"]
        script_md += ["", "## Script"]
        for sc in plan.scenes:
            script_md += [f"### Scene {sc.index + 1} · {sc.start:.1f}s–{sc.start + sc.duration:.1f}s · "
                          f"{sc.visual.kind} / {sc.visual.setting}",
                          f"{sc.narration}", ""]
            if sc.on_screen_text:
                script_md.append(f"*On screen:* {sc.on_screen_text}\n")
        (folder / "script.md").write_text("\n".join(script_md), encoding="utf-8")
        (folder / "plan.json").write_text(json.dumps(plan.to_dict(), indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        (folder / "qc_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        shutil.rmtree(work, ignore_errors=True)
        secs = time.time() - t_start
        library.add_history({"topic": topic, "title": plan.title, "category": plan.category, "format": plan.format,
                             "duration": meta["duration"], "folder": str(folder), "video": video,
                             "thumbnail": str(thumb_path), "qc_passed": report.get("passed", False),
                             "writer": plan.writer, "render_seconds": round(secs, 1)})
        prog(1.0, f"Done in {secs:.0f}s · QC {'passed' if report.get('passed') else 'FAILED'}")
        return Result(ok=bool(report.get("passed")), folder=str(folder), video=video, thumbnail=str(thumb_path),
                      cover=cover_path, subtitles=str(srt), script=str(folder / "script.md"), metadata=meta,
                      plan=plan.to_dict(), qc=report, seconds=secs, log=notes,
                      error="" if report.get("passed") else "Quality control reported problems (see qc_report.json)")
    except Exception as e:
        log.error("generation failed: %s\n%s", e, traceback.format_exc())
        return Result(ok=False, folder=str(folder or ""), error=str(e), seconds=time.time() - t_start, log=notes)
