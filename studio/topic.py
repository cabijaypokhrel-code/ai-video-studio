"""Light-weight topic understanding used by the offline writer and as hints for
LLM prompts: extracts the subject, protagonist, list counts, places, etc."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

_PREFIX = re.compile(
    r"^\s*(please\s+)?(create|make|generate|produce|give me|write|build|i want|i need|do)?\s*"
    r"(me\s+)?(an?\s+|the\s+)?"
    r"((funny|hilarious|short|quick|cinematic|motivational|inspiring|educational|animated|epic|dramatic|"
    r"viral|cool|professional|informative|engaging|\d+(\.\d+)?[- ]?(second|sec|minute|min)s?(-long)?|long)[\s,-]*)*"
    r"(youtube\s+|tiktok\s+|instagram\s+)?(video|short|reel|clip|story|skit|explainer|documentary|film)s?\s+"
    r"(about|on|of|explaining|showing|where|in which)\s+", re.I)

NAMES = {
    "human": ["Dave", "Priya", "Marco", "Linda", "Raj", "Sophie", "Kevin", "Maya", "Bob", "Anita", "Steve", "Nina"],
    "cat": ["Whiskers", "Mittens", "Sir Fluffington", "Luna", "Biscuit", "Mr. Paws"],
    "dog": ["Buddy", "Rex", "Biscuit", "Max", "Daisy"],
    "robot": ["Unit-7", "RX-9", "Bolt", "Circuit", "AXIOM"],
    "mascot": ["Blip", "Zuzu", "Pip", "Momo"],
}

ROLES = ["accountant", "teacher", "programmer", "developer", "doctor", "nurse", "chef", "student", "intern",
         "manager", "boss", "ceo", "lawyer", "banker", "farmer", "pilot", "scientist", "artist", "designer",
         "engineer", "salesman", "cashier", "driver", "detective", "writer", "youtuber", "influencer",
         "employee", "worker", "astronaut", "doctor", "trader", "investor", "dad", "mom", "grandma"]

ROLE_TASKS = {
    "accountant": ["the spreadsheets", "the tax returns", "the quarterly report", "the invoices"],
    "teacher": ["the grading", "the lesson plans", "the parent emails", "the attendance"],
    "programmer": ["the bug fixes", "the code reviews", "the documentation", "the stand-up updates"],
    "developer": ["the bug fixes", "the code reviews", "the documentation", "the stand-up updates"],
    "student": ["the homework", "the essay", "the group project", "the exam notes"],
    "manager": ["the meetings", "the status reports", "the performance reviews", "the emails"],
    "chef": ["the menu", "the grocery orders", "the recipes", "the food reviews"],
    "lawyer": ["the contracts", "the case files", "the billing hours", "the emails"],
    "doctor": ["the paperwork", "the reports", "the appointment notes", "the emails"],
    "intern": ["the coffee runs", "the photocopies", "the spreadsheets", "the emails"],
}
GENERIC_TASKS = ["the reports", "the emails", "the meetings", "the paperwork"]

PLACES = ["nepal", "india", "japan", "china", "usa", "america", "europe", "africa", "brazil", "germany",
          "france", "uk", "britain", "canada", "australia", "kathmandu", "pokhara", "tokyo", "paris",
          "london", "new york", "dubai", "bali", "thailand", "italy", "spain", "mexico", "korea"]


@dataclass
class TopicInfo:
    raw: str
    subject: str                       # "an accountant who uses AI to avoid working"
    core: str                          # subject without leading article
    protagonist_kind: str = "human"
    role: str = ""
    activity: str = ""                 # "uses AI to avoid working"
    list_count: int = 0
    list_noun: str = ""                # "financial mistakes"
    place: str = ""
    mentions_ai: bool = False
    seed: int = 0
    keywords: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)   # character names the user gave ("Aakash", "Strawberry")
    romance: bool = False

    def title_case(self) -> str:
        small = {"a", "an", "the", "of", "in", "on", "and", "or", "to", "for", "who", "at", "by", "with"}
        words = self.core.split()
        return " ".join(w if (i and w.lower() in small) else (w[:1].upper() + w[1:]) for i, w in enumerate(words))


def seed_for(text: str) -> int:
    return int(hashlib.sha1(text.lower().encode()).hexdigest()[:8], 16)


def analyse(topic: str) -> TopicInfo:
    raw = " ".join(topic.strip().split())
    subj = _PREFIX.sub("", raw).strip().rstrip(".!?")
    # second pass for things like "a funny 45-second video about ..."
    subj = re.sub(r"^(a|an)\s+(funny|short|quick)\s+", lambda m: m.group(1) + " ", subj, flags=re.I)
    subj = re.sub(r"\s*\b(for|on)\s+(youtube|tiktok|instagram|reels|shorts)\b.*$", "", subj, flags=re.I)
    subj = re.sub(r"^(funny|hilarious)\s+", "", subj, flags=re.I)
    if not subj:
        subj = raw
    core = re.sub(r"^(a|an|the)\s+", "", subj, flags=re.I)
    low = " " + core.lower() + " "

    kind = "human"
    if re.search(r"\b(cat|kitten|kitty)\b", low):
        kind = "cat"
    elif re.search(r"\b(dog|puppy|doggo)\b", low):
        kind = "dog"
    elif re.search(r"\b(robot|android|machine|cyborg)\b", low):
        kind = "robot"

    role = ""
    for r in ROLES:
        if re.search(rf"\b{r}s?\b", low):
            role = r
            break

    activity = ""
    m = re.search(r"\b(who|that|which)\s+(.+)$", core, re.I)
    if m:
        activity = m.group(2)
    else:
        m = re.search(r"\b(\w+ing\b.*)$", core)
        if m:
            activity = m.group(1)

    n, noun = 0, ""
    m = re.match(r"^(top\s+)?(\d{1,2})\s+(.+?)(\s+(people|you|that|which|to|for|about|of|in)\b.*)?$", core, re.I)
    if m:
        n = int(m.group(2))
        noun = m.group(3)
    place = next((p for p in PLACES if re.search(rf"\b{re.escape(p)}", low)), "")
    words = [w for w in re.findall(r"[a-zA-Z']+", core.lower()) if len(w) > 3]
    return TopicInfo(raw=raw, subject=subj, core=core, protagonist_kind=kind, role=role, activity=activity,
                     list_count=max(0, min(n, 10)), list_noun=noun, place=place.title() if place else "",
                     mentions_ai=bool(re.search(r"\b(ai|a\.i\.|artificial intelligence|chatgpt|robot)\b", low)),
                     seed=seed_for(raw), keywords=words[:8], names=extract_names(raw),
                     romance=bool(ROMANCE.search(low)))


ROMANCE = re.compile(r"love|romanc|romantic|crush|valentine|wedding|propos|girlfriend|boyfriend|couple|dating|"
                     r"first date|soulmate|sweetheart|marriage|honeymoon")
_NOT_NAMES = {"a", "an", "the", "my", "his", "her", "their", "our", "your", "two", "love", "story", "video", "funny",
              "short", "cat", "dog", "robot", "boy", "girl", "man", "woman", "people", "friends", "family", "life",
              "money", "time", "work", "office", "school", "world", "me", "him", "them", "us", "it", "this", "that"}


def extract_names(text: str) -> list[str]:
    """Names the user typed, e.g. 'love story of aakash and strawberry' -> ['Aakash', 'Strawberry']."""
    out: list[str] = []
    m = re.search(r"\b(?:of|about|between|with|for|starring)\s+([A-Za-z][\w'-]{1,20})\s*(?:and|&|\+|x)\s*"
                  r"([A-Za-z][\w'-]{1,20})\b", text, re.I)
    if m:
        out = [m.group(1), m.group(2)]
    else:
        m = re.search(r"\b(?:named|called)\s+([A-Za-z][\w'-]{1,20})", text, re.I)
        if m:
            out = [m.group(1)]
        else:  # Capitalised words that are not the first word (e.g. "a story about Aakash")
            for w in re.findall(r"(?<!^)(?<![.!?]\s)\b([A-Z][a-z]{2,20})\b", text.strip()):
                if w.lower() not in _NOT_NAMES and w not in out and w.lower() not in PLACES:
                    out.append(w)
    names = [n[:1].upper() + n[1:] for n in out if n.lower() not in _NOT_NAMES]
    return names[:2]


def pick_name(kind: str, seed: int) -> str:
    pool = NAMES.get(kind, NAMES["human"])
    return pool[seed % len(pool)]


def tasks_for(role: str) -> list[str]:
    return ROLE_TASKS.get(role, GENERIC_TASKS)
