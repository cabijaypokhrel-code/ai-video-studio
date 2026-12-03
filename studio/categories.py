"""Category detection and per-category production styles.

Each category gets its own *production profile* (voice, pacing, music, caption
style, colour palette, transitions, overlays) so videos never share a single
template."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Profile:
    key: str
    label: str
    default_duration: float
    default_format: str
    music_mood: str
    voice: str
    voice_speed: float
    palette: tuple[str, ...]
    caption_style: str          # pop | clean | bold | news | cinematic
    transitions: tuple[str, ...]
    overlay: str                # none | news | grid | letterbox | grain | scanlines
    sfx_density: float          # 0..1 how often to sprinkle sound effects
    pause: float                # default pause between scenes (comedic beats are longer)
    default_settings: tuple[str, ...]
    hashtags: tuple[str, ...]
    tone: str
    keywords: dict[str, float] = field(default_factory=dict)


PROFILES: dict[str, Profile] = {}


def _p(**kw):
    PROFILES[kw["key"]] = Profile(**kw)


_p(key="comedy", label="Funny / Comedy skit", default_duration=40, default_format="shorts",
   music_mood="comedy", voice="am_puck", voice_speed=1.05,
   palette=("#FFD23F", "#FF6B6B", "#4ECDC4", "#1A1A2E", "#FFFFFF"),
   caption_style="pop", transitions=("whip", "zoom", "flash", "slide"), overlay="none",
   sfx_density=0.9, pause=0.35, default_settings=("office", "home", "city"),
   hashtags=("#funny", "#comedy", "#lol", "#relatable"),
   tone="playful, witty, absurd escalation, punchlines with comedic timing",
   keywords={"funny": 3, "comedy": 3, "hilarious": 3, "joke": 2, "prank": 2, "lol": 2, "silly": 2,
             "skit": 3, "meme": 2, "parody": 2, "satire": 2, "avoid working": 2, "lazy": 1.5,
             "cat": 1, "dog": 1, "awkward": 1.5, "fails": 1.5})
_p(key="story", label="AI-generated story", default_duration=50, default_format="shorts",
   music_mood="cinematic", voice="bm_george", voice_speed=0.95,
   palette=("#0B132B", "#1C2541", "#3A506B", "#5BC0BE", "#F4D35E"),
   caption_style="cinematic", transitions=("crossfade", "dip", "crossfade"), overlay="letterbox",
   sfx_density=0.4, pause=0.45, default_settings=("night", "city", "nature"),
   hashtags=("#story", "#storytime", "#shortstory", "#aistory"),
   tone="cinematic narrative, vivid imagery, rising tension and a satisfying twist",
   keywords={"story": 3, "tale": 3, "once upon": 4, "legend": 2, "adventure": 2, "journey": 1.5,
             "mystery": 2, "who ": 0.5, "robot taking over": 3, "taking over the world": 3})
_p(key="finance", label="Finance & business", default_duration=55, default_format="shorts",
   music_mood="corporate", voice="af_heart", voice_speed=1.0,
   palette=("#0F172A", "#10B981", "#F59E0B", "#EF4444", "#E2E8F0"),
   caption_style="bold", transitions=("slide", "zoom", "crossfade"), overlay="grid",
   sfx_density=0.5, pause=0.25, default_settings=("office", "market", "studio"),
   hashtags=("#finance", "#money", "#personalfinance", "#investing", "#moneytips"),
   tone="clear, credible, practical, numbers-driven, no hype",
   keywords={"financ": 3, "money": 3, "invest": 3, "stock": 3, "economy": 3, "economic": 3,
             "budget": 3, "saving": 2.5, "debt": 2.5, "tax": 2.5, "salary": 2, "rich": 1.5,
             "business": 2, "startup": 2, "gdp": 3, "inflation": 3, "market": 2, "crypto": 2,
             "bitcoin": 1.5, "accountant": 1, "bank": 2, "loan": 2, "profit": 2, "wealth": 2.5})
_p(key="news", label="News & information", default_duration=45, default_format="shorts",
   music_mood="news", voice="af_nicole", voice_speed=1.0,
   palette=("#0A1F44", "#C8102E", "#FFFFFF", "#1E90FF", "#FFC72C"),
   caption_style="news", transitions=("slide", "whip", "slide"), overlay="news",
   sfx_density=0.5, pause=0.2, default_settings=("newsroom", "city", "studio"),
   hashtags=("#news", "#breakingnews", "#update", "#explained"),
   tone="neutral, authoritative, concise news-anchor delivery",
   keywords={"news": 4, "breaking": 3, "update": 2, "report": 2, "election": 3, "announce": 2,
             "today": 1, "latest": 2, "headline": 3, "growing": 0.5})
_p(key="motivation", label="Motivation & inspiration", default_duration=40, default_format="shorts",
   music_mood="inspire", voice="am_fenrir", voice_speed=0.92,
   palette=("#111111", "#F97316", "#FACC15", "#FFFFFF", "#7C3AED"),
   caption_style="bold", transitions=("crossfade", "zoom", "dip"), overlay="grain",
   sfx_density=0.35, pause=0.5, default_settings=("mountains", "city", "nature"),
   hashtags=("#motivation", "#inspiration", "#mindset", "#success", "#nevergiveup"),
   tone="powerful, emotional, second-person, short punchy lines that build to a climax",
   keywords={"motivat": 4, "inspir": 4, "failure": 3, "success": 2.5, "never give up": 4,
             "mindset": 3, "discipline": 3, "dream": 2, "goal": 2, "habit": 2, "courage": 2.5, "grind": 2})
_p(key="facts", label="Facts & discoveries", default_duration=45, default_format="shorts",
   music_mood="curious", voice="am_michael", voice_speed=1.05,
   palette=("#1B1B3A", "#693668", "#A74482", "#F84AA7", "#FF3562"),
   caption_style="pop", transitions=("zoom", "slide", "whip"), overlay="none",
   sfx_density=0.6, pause=0.2, default_settings=("space", "lab", "nature"),
   hashtags=("#facts", "#didyouknow", "#interesting", "#mindblown"),
   tone="curious, surprising, fast-paced 'did you know' energy",
   keywords={"fact": 4, "did you know": 4, "discover": 2.5, "interesting": 2.5, "amazing": 1.5,
             "weird": 2, "secret": 1.5, "science": 2, "space": 2, "ocean": 1.5, "animal": 1.5})
_p(key="history", label="History & documentary", default_duration=60, default_format="youtube",
   music_mood="documentary", voice="bm_george", voice_speed=0.97,
   palette=("#2B2118", "#C9A227", "#E8DCC2", "#7F5539", "#1D3557"),
   caption_style="clean", transitions=("crossfade", "dip", "slide"), overlay="grain",
   sfx_density=0.25, pause=0.35, default_settings=("museum", "city", "mountains"),
   hashtags=("#history", "#documentary", "#historyfacts", "#explained"),
   tone="documentary, chronological, authoritative yet engaging",
   keywords={"history": 4, "historical": 4, "ancient": 3, "war": 2.5, "empire": 3, "century": 2.5,
             "origin": 2, "evolution of": 2, "documentary": 4, "rise and fall": 3, "biography": 3})
_p(key="tech", label="Technology & AI", default_duration=45, default_format="shorts",
   music_mood="tech", voice="am_echo", voice_speed=1.03,
   palette=("#050A1F", "#00E5FF", "#7C4DFF", "#00FF9C", "#E0E6FF"),
   caption_style="pop", transitions=("glitch", "zoom", "slide"), overlay="scanlines",
   sfx_density=0.6, pause=0.2, default_settings=("lab", "space", "city"),
   hashtags=("#tech", "#ai", "#artificialintelligence", "#future", "#technology"),
   tone="sharp, futuristic, accessible tech explainer",
   keywords={" ai": 3, "artificial intelligence": 4, "tech": 3, "robot": 2.5, "computer": 2,
             "software": 2.5, "gadget": 3, "chatgpt": 3, "machine learning": 4, "blockchain": 2.5,
             "smartphone": 3, "internet": 2, "coding": 2.5, "app ": 1.5})
_p(key="explainer", label="Educational explainer", default_duration=60, default_format="shorts",
   music_mood="curious", voice="af_bella", voice_speed=1.0,
   palette=("#F8FAFC", "#2563EB", "#F59E0B", "#0F172A", "#10B981"),
   caption_style="clean", transitions=("slide", "crossfade", "zoom"), overlay="none",
   sfx_density=0.4, pause=0.25, default_settings=("classroom", "studio", "lab"),
   hashtags=("#learn", "#education", "#explained", "#howitworks"),
   tone="friendly teacher, step-by-step, analogies, easy to understand",
   keywords={"how ": 2, "why ": 2, "what is": 3, "explain": 4, "learn": 2.5, "guide": 2,
             "tutorial": 3, "works": 1.5, "beginner": 2.5, "understand": 2})
_p(key="travel", label="Travel & entertainment", default_duration=45, default_format="shorts",
   music_mood="travel", voice="af_heart", voice_speed=1.02,
   palette=("#023E8A", "#00B4D8", "#FFB703", "#FB8500", "#FFFFFF"),
   caption_style="pop", transitions=("whip", "slide", "crossfade"), overlay="none",
   sfx_density=0.4, pause=0.2, default_settings=("mountains", "beach", "city"),
   hashtags=("#travel", "#wanderlust", "#explore", "#traveltips"),
   tone="vibrant, adventurous, sensory, inviting",
   keywords={"travel": 4, "trip": 3, "visit": 2.5, "destination": 3, "tour": 2.5, "beach": 2.5,
             "vacation": 3, "holiday": 2.5, "places": 2, "explore": 2, "hotel": 2, "food": 1.5})
_p(key="cinematic", label="Cinematic storytelling", default_duration=50, default_format="youtube",
   music_mood="epic", voice="bm_george", voice_speed=0.93,
   palette=("#0D0D0D", "#B08D57", "#E5E5E5", "#5C0A0A", "#1F3B4D"),
   caption_style="cinematic", transitions=("dip", "crossfade", "flash"), overlay="letterbox",
   sfx_density=0.5, pause=0.5, default_settings=("night", "space", "city"),
   hashtags=("#cinematic", "#film", "#shortfilm", "#epic"),
   tone="epic, dramatic, trailer-like, weighty pauses",
   keywords={"cinematic": 4, "epic": 3, "trailer": 4, "dramatic": 3, "apocalypse": 3, "war of": 2,
             "film": 2, "movie": 2})
_p(key="romance", label="Love story & romance", default_duration=45, default_format="shorts",
   music_mood="romance", voice="af_heart", voice_speed=0.95,
   palette=("#2B0F1E", "#FF5C8A", "#FFC2D1", "#FFE5EC", "#FFFFFF"),
   caption_style="cinematic", transitions=("crossfade", "dip", "crossfade"), overlay="grain",
   sfx_density=0.3, pause=0.45, default_settings=("city", "home", "beach"),
   hashtags=("#lovestory", "#love", "#romance", "#couplegoals", "#story"),
   tone="warm, romantic, gentle humour, emotional build to a sweet ending",
   keywords={"love": 4, "romanc": 4, "romantic": 4, "crush": 3, "valentine": 4, "wedding": 3, "propos": 3,
             "girlfriend": 3, "boyfriend": 3, "couple": 3, "dating": 3, "soulmate": 4, "first date": 4,
             "marriage": 3, "honeymoon": 3, "sweetheart": 3})
_p(key="cartoon", label="Animated characters & cartoons", default_duration=40, default_format="shorts",
   music_mood="comedy", voice="af_sky", voice_speed=1.05,
   palette=("#FFE066", "#F25F5C", "#247BA0", "#70C1B3", "#50514F"),
   caption_style="pop", transitions=("zoom", "slide", "whip"), overlay="none",
   sfx_density=0.8, pause=0.3, default_settings=("home", "nature", "city"),
   hashtags=("#cartoon", "#animation", "#kids", "#animated"),
   tone="whimsical, colourful, character-driven",
   keywords={"cartoon": 4, "animated": 4, "animation": 4, "kids": 2.5, "character": 1.5,
             "bunny": 2, "puppy": 2, "kitten": 2})

ALIASES = {"funny": "comedy", "comedy skit": "comedy", "finance": "finance", "business": "finance",
           "motivational": "motivation", "documentary": "history", "technology": "tech", "ai": "tech",
           "education": "explainer", "educational": "explainer", "entertainment": "travel",
           "animation": "cartoon", "stories": "story"}


def normalize(category: str) -> str:
    c = (category or "").lower().strip()
    if c in PROFILES:
        return c
    if c in ALIASES:
        return ALIASES[c]
    for k, p in PROFILES.items():
        if c and (c in p.label.lower() or k in c):
            return k
    return "explainer"


def detect(topic: str) -> tuple[str, dict[str, float]]:
    """Keyword-scored category detection. Returns best category and all scores.
    The LLM may override this when one is available."""
    t = " " + topic.lower() + " "
    scores: dict[str, float] = {}
    for key, prof in PROFILES.items():
        s = 0.0
        for kw, w in prof.keywords.items():
            if kw in t:
                s += w
        scores[key] = s
    # numbered list topics ("5 financial mistakes") lean educational unless clearly something else
    if re.search(r"\b\d+\s+\w+", t) and max(scores.values()) < 2:
        scores["facts"] += 1.5
    # explicit humour beats everything else (a "funny" finance video is still comedy)
    if any(w in t for w in ("funny", "comedy", "hilarious", "skit", "parody")):
        scores["comedy"] += 3
    best = max(scores, key=lambda k: scores[k])
    if scores[best] == 0:
        best = "story" if len(t.split()) <= 5 else "explainer"
    return best, scores


def parse_duration(topic: str) -> float | None:
    t = topic.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*[- ]?\s*(seconds?|secs?|s\b|minutes?|mins?|m\b)", t)
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2).startswith("m"):
        v *= 60
    return v if 8 <= v <= 600 else None


def parse_format(topic: str) -> str | None:
    t = topic.lower()
    if any(w in t for w in ("short", "tiktok", "reel", "vertical", "9:16")):
        return "shorts"
    if any(w in t for w in ("youtube video", "landscape", "16:9", "documentary")):
        return "youtube"
    return None
