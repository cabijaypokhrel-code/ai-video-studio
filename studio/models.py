"""Data model shared by every pipeline stage. A VideoPlan is what the LLM (or the
offline writer) produces; every later stage only reads/annotates it."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Character:
    id: str
    name: str
    kind: str = "human"            # human | cat | robot | dog | mascot
    role: str = ""                 # "accountant", "CEO", ...
    palette: dict[str, str] = field(default_factory=dict)  # skin/hair/shirt/accent colours
    accessories: list[str] = field(default_factory=list)   # glasses, tie, headset, hat


@dataclass
class Visual:
    kind: str = "character"        # character | chart | stat | list | quote | title | timeline | news | icon
    setting: str = "studio"        # office | city | space | nature | mountains | home | newsroom | classroom | studio | market | lab | night
    characters: list[str] = field(default_factory=list)  # character ids on screen
    expression: str = "neutral"    # happy | sad | surprised | angry | smug | sleepy | neutral | thinking
    action: str = "idle"           # idle | talk | type | jump | shake | walk | celebrate
    props: list[str] = field(default_factory=list)       # laptop, coffee, money, coin, phone, clock, bulb, trophy, globe, rocket, book, papers, chart
    text: str = ""                 # headline / big number / quote / list item
    subtext: str = ""
    data: list[dict[str, Any]] = field(default_factory=list)  # chart points [{label, value}] / timeline [{label, text}]
    image_prompt: str = ""         # for AI image providers
    camera: str = "slow_zoom_in"   # slow_zoom_in | slow_zoom_out | pan_left | pan_right | static | punch_in


@dataclass
class Scene:
    index: int
    narration: str
    visual: Visual = field(default_factory=Visual)
    on_screen_text: str = ""
    sfx: list[str] = field(default_factory=list)      # whoosh | pop | boing | ding | cash | scratch | typing | impact | rise | swoosh
    transition: str = "auto"                          # auto | crossfade | slide | zoom | whip | flash | glitch | cut | dip
    pause_after: float = 0.25
    # filled in by later stages
    audio_path: str = ""
    duration: float = 0.0
    start: float = 0.0
    words: list[dict[str, Any]] = field(default_factory=list)  # [{w, start, end}] absolute times
    image_path: str = ""
    video_path: str = ""           # normalised stock clip (exact frame size/fps, covers the scene)
    clip_info: str = ""


@dataclass
class VideoPlan:
    topic: str
    category: str
    format: str = "shorts"
    target_duration: float = 45.0
    tone: str = ""
    audience: str = ""
    concept: str = ""
    hook: str = ""
    voice: str = "am_michael"
    voice_speed: float = 1.0
    music_mood: str = "upbeat"
    palette: list[str] = field(default_factory=list)
    characters: list[Character] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    title: str = ""
    description: str = ""
    hashtags: list[str] = field(default_factory=list)
    thumbnail_text: str = ""
    writer: str = ""               # which LLM / writer produced the plan

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "VideoPlan":
        d = dict(d)
        chars = [Character(**c) for c in d.pop("characters", [])]
        scenes = []
        for s in d.pop("scenes", []):
            s = dict(s)
            v = Visual(**s.pop("visual", {}))
            scenes.append(Scene(visual=v, **s))
        return VideoPlan(characters=chars, scenes=scenes, **d)

    def full_script(self) -> str:
        return " ".join(s.narration for s in self.scenes)
