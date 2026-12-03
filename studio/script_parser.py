"""User-written scripts.

When the user pastes a full brief/script (scenes with `Visual:`, `Voiceover:`,
`On-screen text:` ...), the studio must follow it exactly instead of inventing
its own story. This module detects such input and turns it into the same raw
plan structure the LLM/offline writer produce: the user's narration is used
verbatim, visuals are chosen from each scene's description."""
from __future__ import annotations

import re

from . import categories

_LABEL = r"(?:visuals?|voice\s*-?\s*over|narration|narrator|vo|on[\s-]*screen\s*text|text\s*on\s*screen|caption|sfx|sound|music|transition|duration)"
_SCENE_HEAD = re.compile(r"(?im)^[ \t#*>-]*(?:scene|shot|part)\s*(\d+)\b[^\n]*$")


def is_script(text: str) -> bool:
    t = text.lower()
    vo = len(re.findall(r"\b(voice\s*-?\s*over|narration|vo)\s*:", t))
    scenes = len(_SCENE_HEAD.findall(text))
    return vo >= 2 or (scenes >= 2 and ("visual" in t or "on-screen" in t or "on screen" in t))


def _field(block: str, names: str) -> str:
    """Value of `Name:` in a block: same line and/or following lines until the next label."""
    m = re.search(rf"(?is)(?:^|\n)[ \t*\-]*(?:{names})\s*:\s*(.*?)(?=\n[ \t*\-]*{_LABEL}\s*:|\Z)", block)
    if not m:
        return ""
    val = " ".join(m.group(1).split())
    return val.strip().strip('"“”\'').strip()


def _header(text: str, names: str) -> str:
    m = re.search(rf"(?im)^[ \t*#\-]*(?:{names})\s*:\s*(.+)$", text)
    return m.group(1).strip().strip('"“”') if m else ""


def _complete(narr: str) -> str:
    """Drop a trailing unfinished sentence (e.g. a paste that was cut off)."""
    narr = narr.strip().strip('"“”').strip()
    if not narr or narr[-1] in ".!?…":
        return narr
    cut = max(narr.rfind(". "), narr.rfind("! "), narr.rfind("? "))
    return narr[: cut + 1].strip() if cut > 0 else ""


SETTING_WORDS = [
    ("space", r"universe|space|galaxy|cosmos|planet|earth|orbit|stars?\b"),
    ("market", r"wall street|stock exchange|stock market|financial institution|investor|trading|exchange|price chart|chart|market|bank"),
    ("lab", r"computer|screen|blockchain|network|code|coding|server|ai|robot|laboratory|lab|tech"),
    ("newsroom", r"news|anchor|broadcast|studio desk"),
    ("museum", r"museum|ancient|history|historical|archive|old photo"),
    ("office", r"office|desk|meeting|workplace|boss"),
    ("classroom", r"classroom|school|teacher|lesson|student"),
    ("mountains", r"mountain|himalaya|everest|summit|peak"),
    ("beach", r"beach|ocean|sea\b|island"),
    ("nature", r"forest|nature|field|garden|village|farm"),
    ("home", r"home|house|living room|kitchen|restaurant|pizza|cafe|shop"),
    ("city", r"city|street|skyline|town|people|crowd"),
]
FALLBACK_SETTINGS = [("night", r"night|dark|mysterious|shadow")]  # only when nothing more specific matches
PROP_WORDS = [
    ("coin", r"bitcoin|crypto|coin|btc"), ("chart", r"chart|graph|price|growth|rising"),
    ("laptop", r"computer|laptop|screen|whitepaper|coding"), ("globe", r"earth|globe|world|global"),
    ("money", r"money|cash|dollar|payment|paying|bank|pizza"), ("papers", r"paper|document|whitepaper|report"),
    ("bulb", r"idea|invent|innovation"), ("rocket", r"future|futuristic|launch|rocket"),
    ("trophy", r"milestone|award|win|success|record"), ("warning", r"crash|danger|risk|warning|scam"),
    ("phone", r"phone|app|mobile"), ("clock", r"time|deadline|year"), ("heart", r"love|heart"),
    ("flag", r"government|country|nation|approved|law"), ("camera", r"camera|photo|film"),
]
PERSON = r"\b(person|figure|programmer|man|woman|someone|developer|investor|people|he|she|guy|girl|boy|founder|creator|entrepreneur|character)\b"


def _setting(desc: str, default: str) -> str:
    d = desc.lower()
    best, pos = default, 10 ** 9
    for name, pat in SETTING_WORDS:  # earliest mentioned setting wins
        m = re.search(rf"\b(?:{pat})", d)
        if m and m.start() < pos:
            best, pos = name, m.start()
    if pos == 10 ** 9:
        for name, pat in FALLBACK_SETTINGS:
            if re.search(rf"\b(?:{pat})", d):
                return name
    return best


def _props(desc: str) -> list[str]:
    d = desc.lower()
    found = []
    for name, pat in PROP_WORDS:
        m = re.search(rf"\b(?:{pat})s?\b", d)
        if m:
            found.append((m.start(), name))
    return [n for _, n in sorted(found)][:3]


def parse(text: str) -> dict:
    """Return (raw_plan, meta). raw_plan matches planner.sanitize's input."""
    title = _header(text, r"video\s*title|title")
    style = _header(text, r"style|tone|genre")
    dur = categories.parse_duration(_header(text, r"duration|length") or "")
    fmt_line = (_header(text, r"format|aspect\s*ratio") + " " + _header(text, r"platform")).lower()
    fmt = "youtube" if ("16:9" in fmt_line or "landscape" in fmt_line or "horizontal" in fmt_line) else \
        ("shorts" if fmt_line.strip() else None)
    heading = text.strip().split("\n", 1)[0]
    heading = re.sub(r"(?i)^.*?prompt\s*:\s*", "", heading)
    topic_line = title or heading

    heads = list(_SCENE_HEAD.finditer(text))
    blocks = []
    if heads:
        for i, h in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            blocks.append((h.group(0).strip(), text[h.end():end]))
    else:  # no scene headings: split on each Voiceover
        parts = re.split(r"(?i)\n(?=[ \t*\-]*visuals?\s*:)", text)
        blocks = [("", p) for p in parts if re.search(r"(?i)voice\s*-?\s*over|narration", p)]

    cat_text = " ".join([topic_line, style, heading])
    category, _ = categories.detect(cat_text)
    s = (style or "").lower()
    if "documentary" in s or "history" in cat_text.lower():
        category = "history"
    elif "cinematic" in s and category not in ("comedy", "finance", "news", "motivation"):
        category = "cinematic"
    prof = categories.PROFILES[category]

    scenes, any_person = [], False
    cams = ["punch_in", "slow_zoom_in", "pan_right", "slow_zoom_out", "pan_left", "slow_zoom_in"]
    for i, (head, block) in enumerate(blocks):
        narr = _complete(_field(block, r"voice\s*-?\s*over|narration|narrator|vo"))
        if not narr:
            continue
        visual = _field(block, r"visuals?")
        ots = _field(block, r"on[\s-]*screen\s*text|text\s*on\s*screen|caption")
        desc = visual or head
        props = _props(desc + " " + narr)
        person = bool(re.search(PERSON, desc.lower()))
        any_person |= person
        has_number = bool(re.search(r"\d", ots))
        if i == 0 and ots:
            kind, text_ = "title", ots
        elif person:
            kind, text_ = "character", ""
        elif has_number and len(ots) <= 34:
            kind, text_ = "stat", ots
        elif ots:
            kind, text_ = "title", ots
        else:
            kind, text_ = "icon", ""
        sub = re.sub(r"(?i)^(scene|shot|part)\s*\d+\s*[–—:\-]*\s*", "", head)
        sub = re.sub(r"\(.*?\)", "", sub).strip(" –—-:")
        scenes.append({
            "narration": narr,
            # a long on-screen text is shown as the card itself; short ones also as a sticker
            "on_screen_text": ots if kind == "character" else "",
            "visual": {"kind": kind, "setting": _setting(desc, prof.default_settings[0]),
                       "characters": ["c1"] if person else [], "expression": "thinking" if i == 1 else "happy",
                       "action": "type" if re.search(r"computer|typing|working", desc.lower()) else "talk",
                       "props": props, "text": text_, "subtext": sub[:40] if kind != "character" else "",
                       "camera": cams[i % len(cams)], "image_prompt": visual},
            "sfx": ["impact"] if i == 0 else (["whoosh"] if i % 2 else ["swoosh"]),
        })
    hashtags = ["#" + w for w in dict.fromkeys(re.findall(r"[A-Za-z]{4,}", topic_line)) if w.lower() not in
                {"from", "with", "that", "this", "what", "into", "your", "video", "prompt", "generation"}][:4]
    raw = {
        "category": category, "concept": topic_line, "tone": style or prof.tone,
        "characters": [{"id": "c1", "name": "Narrator", "kind": "human", "role": "storyteller",
                        "accessories": ["glasses"]}] if any_person else [],
        "scenes": scenes, "title": title or topic_line,
        "description": (" ".join(sc["narration"] for sc in scenes[:2]))[:280],
        "hashtags": hashtags, "thumbnail_text": (scenes[0]["visual"]["text"] if scenes and scenes[0]["visual"]["text"]
                                                 else topic_line)[:30],
    }
    return {"raw": raw, "topic": topic_line, "duration": dur, "format": fmt, "category": category}
