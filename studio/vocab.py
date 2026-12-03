"""Closed vocabularies that the renderer understands. LLM output is coerced onto
these so a creative-but-unknown value can never break rendering."""

VISUAL_KINDS = ["character", "chart", "stat", "list", "quote", "title", "timeline", "news", "icon"]
SETTINGS = ["office", "city", "space", "nature", "mountains", "home", "newsroom", "classroom",
            "studio", "market", "lab", "night", "beach", "museum"]
CHARACTER_KINDS = ["human", "cat", "robot", "dog", "mascot"]
EXPRESSIONS = ["happy", "sad", "surprised", "angry", "smug", "sleepy", "neutral", "thinking", "scared"]
ACTIONS = ["idle", "talk", "type", "jump", "shake", "walk", "celebrate"]
PROPS = ["laptop", "coffee", "money", "coin", "phone", "clock", "bulb", "trophy", "globe", "rocket",
         "book", "papers", "chart", "robot_screen", "plant", "flag", "camera", "heart", "warning", "star"]
ACCESSORIES = ["glasses", "tie", "headset", "hat", "crown", "sunglasses", "bowtie", "scarf"]
SFX = ["whoosh", "pop", "boing", "ding", "cash", "scratch", "typing", "impact", "rise", "swoosh",
       "laugh", "beep", "glitch", "tick", "applause"]
TRANSITIONS = ["crossfade", "slide", "zoom", "whip", "flash", "glitch", "cut", "dip"]
CAMERAS = ["slow_zoom_in", "slow_zoom_out", "pan_left", "pan_right", "static", "punch_in"]
MUSIC_MOODS = ["romance", "comedy", "cinematic", "corporate", "news", "inspire", "curious", "documentary",
               "tech", "travel", "epic", "calm", "upbeat"]
