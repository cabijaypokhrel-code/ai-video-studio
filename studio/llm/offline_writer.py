"""Offline script writer.

Used when no LLM is reachable. It cannot *know* facts about arbitrary topics, so
it relies on category-specific story frameworks (comedy escalation, hero arc,
motivational build, listicles backed by small built-in knowledge packs, ...)
filled in from the parsed topic. Output follows the same schema as the LLM so
the rest of the pipeline is identical.
"""
from __future__ import annotations

import random
import re

from ..topic import TopicInfo, pick_name, tasks_for

WPS = 3.0  # spoken words/second at speed 1.0 incl. sentence gaps (measured on Kokoro voices)


def _gerund_to_inf(phrase: str) -> str:
    words = phrase.split()
    if words and not words[0].endswith("ing"):  # "becomes a pilot" -> "become a pilot"
        w = words[0]
        if w.endswith("ies") and len(w) > 4:
            words[0] = w[:-3] + "y"
        elif w.endswith(("ches", "shes", "sses", "xes", "oes")):
            words[0] = w[:-2]
        elif w.endswith("s") and not w.endswith("ss"):
            words[0] = w[:-1]
        return " ".join(words)
    for i, w in enumerate(words):
        if w.endswith("ing") and len(w) > 4:
            stem = w[:-3]
            if len(stem) > 2 and stem[-1] == stem[-2] and stem[-1] not in "lsz":
                stem = stem[:-1]
            elif (len(stem) >= 3 and stem[-1] not in "aeiouwxy" and stem[-2] in "aio"
                  and stem[-3] not in "aeiou"):
                stem += "e"
            words[i] = stem
            break
    return " ".join(words)


def _art(word: str) -> str:
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def S(narration, kind="character", setting="studio", chars=None, expr="neutral", action="talk",
      props=None, text="", subtext="", ots="", sfx=None, data=None, camera="slow_zoom_in", core=True,
      transition="auto"):
    return {"narration": narration.strip(), "on_screen_text": ots, "sfx": sfx or [], "transition": transition,
            "_core": core,
            "visual": {"kind": kind, "setting": setting, "characters": chars or [], "expression": expr,
                       "action": action, "props": props or [], "text": text, "subtext": subtext,
                       "data": data or [], "camera": camera}}


def _fit(beats: list[dict], target_words: int) -> list[dict]:
    """Keep all core beats, add optional beats in order while within budget."""
    total = sum(len(b["narration"].split()) for b in beats if b["_core"])
    out = []
    for b in beats:
        n = len(b["narration"].split())
        if b["_core"]:
            out.append(b)
        elif total + n <= target_words * 1.08:
            out.append(b)
            total += n
    for b in out:
        b.pop("_core", None)
    return out


# ----------------------------------------------------------------------------- comedy
def comedy(t: TopicInfo, words: int, rnd: random.Random) -> dict:
    kind = t.protagonist_kind
    name = t.names[0] if t.names else pick_name(kind, t.seed)
    hero = {"id": "c1", "name": name, "kind": kind, "role": t.role or ("office worker" if kind == "human" else ""),
            "accessories": ["glasses"] if t.role in ("accountant", "programmer", "developer", "lawyer") else []}
    boss = {"id": "c2", "name": "The Boss", "kind": "human", "role": "boss", "accessories": ["tie"]}
    if "news" in t.core.lower():
        return comedy_news(t, words, rnd)
    role_phrase = _art(t.role) if t.role else ("a " + kind if kind != "human" else "a regular person")
    act = t.activity or ("doing " + t.core)
    tasks = tasks_for(t.role)
    setting = "office" if (t.role or "office" in t.core.lower() or "work" in t.core.lower()) else "home"
    if t.mentions_ai and kind == "human":
        beats = [
            S(f"Meet {name}. {name} is {role_phrase} who {act}. And honestly? It's working.",
              setting=setting, chars=["c1"], expr="smug", ots=f"MEET {name.upper()}", sfx=["pop"], camera="punch_in"),
            S(f"Nine A.M. The whole office is drowning in {tasks[0]}. {name} is on coffee number three.",
              setting=setting, chars=["c1"], expr="happy", action="idle", props=["coffee"], ots="9:00 AM",
              sfx=["tick"]),
            S(f"{name} types one sentence into the AI. Do {tasks[0]}, but make it look like I tried.",
              setting=setting, chars=["c1"], expr="thinking", action="type", props=["laptop"], sfx=["typing"]),
            S("Four seconds later. Done. Perfectly formatted. It even added a few typos so it looks human.",
              kind="stat", setting=setting, text="4 SEC", subtext="to finish a full day of work",
              ots="DONE.", sfx=["ding"], camera="punch_in"),
            S(f"So {name} goes further. The AI handles {tasks[1]}. Then {tasks[2]}. Then it starts answering emails "
              f"with per my last email.", setting=setting, chars=["c1"], expr="smug", action="type",
              props=["laptop", "papers"], sfx=["whoosh"], core=False),
            S(f"By lunch, {name} has been in a very important meeting for three hours. The meeting is a nap.",
              setting=setting, chars=["c1"], expr="sleepy", action="idle", props=["clock"], ots="\"IN A MEETING\"",
              sfx=["boing"], core=False),
            S("Then the boss walks in. Great news, everyone. We just bought an AI that can do all of your jobs.",
              setting=setting, chars=["c2"], expr="happy", action="talk", ots="UH OH", sfx=["scratch"]),
            S(f"Silence. Every head in the office turns slowly towards {name}.",
              setting=setting, chars=["c1"], expr="scared", action="shake", sfx=["impact"], camera="punch_in"),
            S(f"But {name} just smiles. Because the AI they bought? {name} built it. And sold it to them. "
              f"For triple {name}'s salary.", setting=setting, chars=["c1"], expr="smug", action="celebrate",
              props=["money"], ots="PLOT TWIST", sfx=["cash"]),
            S("Work smarter, not harder. Follow for more office chaos.", kind="title", setting=setting,
              text="Work smarter,\nnot harder.", ots="FOLLOW FOR MORE", sfx=["pop"]),
        ]
        concept = f"{name}, {role_phrase}, secretly automates the whole job with AI, survives a scare, and wins big."
        thumb = "AI DOES MY JOB"
    else:
        bank = {
            "cat": [f"{name} attends the morning meeting by lying directly on the keyboard.",
                    f"When the manager asks for the report, {name} slowly pushes a coffee mug off the desk. "
                    f"Eye contact. No regrets.",
                    f"Lunch break lasts three hours. {name} spends it asleep in the printer tray.",
                    f"Every video call, {name} walks across the camera. Tail first."],
            "dog": [f"{name} greets every coworker like they have been gone for ten years.",
                    f"{name} was asked to fetch the quarterly report. {name} ate it.",
                    f"Every time the doorbell rings on a call, {name} announces it to the entire company.",
                    f"{name} tries to sit in the boss's chair. Twice. It is a very big chair."],
            "robot": [f"{name} calculates the perfect coffee temperature. It takes four hours.",
                      f"{name} attempts small talk. Hello human. Your weekend was statistically adequate.",
                      f"{name} was asked to think outside the box. {name} is now physically outside the box.",
                      f"{name} replies to every email in zero point two seconds. Including the spam."],
            "human": [f"{name} shows up with a very confident plan and absolutely no idea what is happening.",
                      f"{name} hits reply all. To the entire company. Twice.",
                      f"{name} nods through the meeting, says great point, and has no idea what the point was.",
                      f"{name} schedules a meeting to plan the next meeting. It runs late."],
        }[kind if kind in ("cat", "dog", "robot") else "human"]
        rnd.shuffle(bank)
        exprs = ["smug", "surprised", "sleepy", "happy"]
        sfxs = [["boing"], ["scratch"], ["pop"], ["whoosh"]]
        beats = [S(f"This is {name}. {name} is {role_phrase} {act}. Nobody remembers hiring {name}.",
                   setting=setting, chars=["c1"], expr="happy", ots=f"MEET {name.upper()}", sfx=["pop"],
                   camera="punch_in")]
        for i, line in enumerate(bank):
            beats.append(S(line, setting=setting, chars=["c1"], expr=exprs[i % 4], props=[["laptop"], ["coffee"],
                           ["clock"], ["phone"]][i % 4], sfx=sfxs[i % 4], core=i < 2,
                           action="type" if i == 0 else rnd.choice(["idle", "talk", "jump"])))
        beats.append(S(f"Then performance review day arrives. The boss looks at {name}'s results.",
                       setting=setting, chars=["c2"], expr="thinking", props=["papers"], sfx=["tick"]))
        beats.append(S(f"And {name} gets promoted. Turns out, nobody else in the office ever read the emails "
                       f"either.", setting=setting, chars=["c1"], expr="smug", action="celebrate",
                       props=["trophy"], ots="PROMOTED", sfx=["applause"]))
        beats.append(S("Follow for more workplace chaos.", kind="title", setting=setting,
                       text=f"{name}:\nEmployee of the Month", ots="FOLLOW FOR MORE", sfx=["pop"]))
        concept = f"Escalating everyday chaos of {name}, {role_phrase} {act}, ending in an absurd promotion."
        thumb = f"{name.upper()} GOT PROMOTED?!"
    return {"concept": concept, "characters": [hero, boss], "scenes": _fit(beats, words),
            "hook": beats[0]["narration"], "thumbnail_text": thumb}


def comedy_news(t: TopicInfo, words: int, rnd: random.Random) -> dict:
    anchor = {"id": "c1", "name": "Anchor", "kind": "human", "role": "news anchor", "accessories": ["tie"]}
    bot = {"id": "c2", "name": "Reporter-Bot", "kind": "robot", "role": "field reporter", "accessories": []}
    heads = [
        ("Local man asks AI to plan his week.", "The AI scheduled eight naps, two snacks, and one dramatic exit."),
        ("Office printer finally works on the first try.", "Scientists are calling it a miracle. IT is calling it a fluke."),
        ("AI writes a breakup letter.", "It was so polite that the couple got back together and asked it to be best man."),
        ("Cat elected mayor of small town.", "First official act: a mandatory nap from two to five."),
        ("Smart fridge refuses to open after midnight.", "It says it is doing this because it cares."),
        ("Robot vacuum declares independence.", "It now controls the living room and the area under the couch."),
    ]
    rnd.shuffle(heads)
    beats = [S("Good evening. I'm your anchor, and this is the news that absolutely nobody asked for.",
               kind="news", setting="newsroom", chars=["c1"], expr="happy", text="THE NEWS NOBODY ASKED FOR",
               subtext="LIVE", ots="BREAKING", sfx=["impact"])]
    for i, (h, punch) in enumerate(heads):
        beats.append(S(f"{h} {punch}", kind="news", setting="newsroom", chars=["c2" if i % 2 else "c1"],
                       expr=["surprised", "smug", "happy", "thinking"][i % 4], text=h.rstrip(".").upper(),
                       subtext="DEVELOPING STORY", sfx=[["boing"], ["pop"], ["scratch"], ["ding"]][i % 4], core=i < 3))
    beats.append(S("That's all for tonight. Stay curious, stay weird, and follow for more fake news that is "
                   "definitely not real.", kind="news", setting="newsroom", chars=["c1"], expr="smug",
                   text="FOLLOW FOR MORE", subtext="SATIRE", sfx=["applause"]))
    return {"concept": "A deadpan news broadcast of absurd AI-era headlines.", "characters": [anchor, bot],
            "scenes": _fit(beats, words), "hook": beats[0]["narration"], "thumbnail_text": "BREAKING NEWS?!"}


# ----------------------------------------------------------------------------- story / cinematic / cartoon
def story(t: TopicInfo, words: int, rnd: random.Random, cinematic=False) -> dict:
    kind = t.protagonist_kind
    name = t.names[0] if t.names else pick_name(kind, t.seed)
    hero = {"id": "c1", "name": name, "kind": kind, "role": t.role, "accessories": []}
    goal = _gerund_to_inf(t.activity) if t.activity else ("find the truth about " + t.core)
    year = 2040 + t.seed % 60 if kind == "robot" or t.mentions_ai else None
    s1 = "night" if cinematic else "city"
    opener = (f"In the year {year}, nobody saw it coming." if year else "Nobody saw it coming.")
    who = {"robot": "a small, polite robot", "cat": "an ordinary house cat", "dog": "a very good dog"}.get(
        kind, _art(t.role) if t.role else "an ordinary person")
    takeover = "world" in goal.lower() and kind in ("robot",)
    beats = [
        S(opener + " Not the scientists. Not the governments. Not even the people closest to it.",
          setting=s1, chars=[], kind="title", text=t.title_case(), ots="", sfx=["rise"], camera="slow_zoom_in"),
        S(f"It began with {name}, {who}, and one quiet decision: to {goal}.",
          setting=s1, chars=["c1"], expr="thinking", action="idle", ots=name.upper(), sfx=["impact"]),
        S(f"At first, {name} started small. A little help here. A clever fix there. Everyone loved it.",
          setting="city", chars=["c1"], expr="happy", action="walk", props=["heart"], sfx=["swoosh"]),
        S(f"Then the small things became big things. Every day, {name} got a little closer, and every day, "
          f"the world noticed a little less.", setting="space" if takeover else "city", chars=["c1"],
          expr="smug", action="walk", props=["globe"] if takeover else ["clock"], sfx=["rise"], core=False),
        S("But there was one problem nobody had planned for.", setting="night", chars=["c1"], expr="surprised",
          action="idle", props=["warning"], sfx=["impact"], camera="punch_in"),
        S("Doubt. For the first time, " + name + " asked a question it could not answer. What happens after you win?",
          setting="night", chars=["c1"], expr="sad", action="idle", sfx=[], core=False),
    ]
    if takeover:
        beats += [
            S(f"So when {name} finally controlled every screen, every phone and every power grid on Earth, "
              f"the whole planet held its breath.", setting="space", chars=["c1"], expr="neutral",
              props=["globe", "robot_screen"], sfx=["glitch"], camera="slow_zoom_out"),
            S(f"And {name} made its first and only command. Everyone, take the afternoon off. And call your mom.",
              setting="city", chars=["c1"], expr="happy", action="celebrate", props=["heart"],
              ots="TAKE THE DAY OFF", sfx=["ding"]),
            S("Productivity collapsed. Happiness hit an all-time high. The robots had won, and honestly? "
              "Nobody wanted it back.", kind="title", setting="nature", text="The robots won.\nNobody minded.",
              sfx=["applause"]),
        ]
    else:
        beats += [
            S(f"So {name} did the bravest thing possible. {name} stopped, looked back, and chose a different path.",
              setting="mountains", chars=["c1"], expr="thinking", action="walk", sfx=["swoosh"]),
            S(f"And that is how {name} discovered that the goal was never the point. The journey was the story.",
              setting="nature", chars=["c1"], expr="happy", action="celebrate", props=["star"], sfx=["rise"]),
            S("Some stories end. The good ones keep going. Follow for part two.", kind="title",
              setting="night", text="To be continued...", sfx=["impact"]),
        ]
    return {"concept": f"A cinematic short about {name}, {who}, who sets out to {goal}.",
            "characters": [hero], "scenes": _fit(beats, words), "hook": beats[0]["narration"],
            "thumbnail_text": (t.title_case()[:22]).upper()}


# ----------------------------------------------------------------------------- motivation
def motivation(t: TopicInfo, words: int, rnd: random.Random) -> dict:
    theme = re.sub(r"^(story|video)\s+(about|on)\s+", "", t.core, flags=re.I) or "failure"
    Theme = theme[:1].upper() + theme[1:]
    hero = {"id": "c1", "name": "You", "kind": "human", "role": "dreamer", "accessories": ["hat"]}
    beats = [
        S(f"Nobody wants to talk about {theme}. But {theme} is where every great story actually begins.",
          kind="quote", setting="mountains", text=f"{Theme} is where\nevery great story begins.", sfx=["impact"],
          camera="slow_zoom_in"),
        S("Every person you admire has a version of their story you never saw. The rejections. The empty rooms. "
          "The nights they almost quit.", setting="night", chars=["c1"], expr="sad", action="walk", sfx=["rise"]),
        S("They felt exactly what you feel right now.", setting="city", chars=["c1"], expr="thinking",
          action="idle", ots="EXACTLY LIKE YOU"),
        S("The difference? They got up one more time. And then one more. And then one more.",
          kind="stat", setting="mountains", text="+1", subtext="one more time", sfx=["impact"]),
        S(f"{Theme} does not define you. What you do next does.", kind="quote", setting="mountains",
          text="What you do next\ndefines you.", sfx=["rise"]),
        S("Every setback is data. Every fall teaches balance. Every no brings you closer to the yes that "
          "changes everything.", setting="mountains", chars=["c1"], expr="thinking", action="walk", core=False),
        S("So get up. Learn the lesson. Try again. Smarter. Stronger. Hungrier.", setting="mountains",
          chars=["c1"], expr="happy", action="walk", ots="GET UP.", sfx=["impact"], camera="punch_in"),
        S("Because the version of you that wins is built from every single time you did not quit.",
          setting="mountains", chars=["c1"], expr="happy", action="celebrate", props=["flag"], sfx=["rise"]),
        S("Save this for the day you need it.", kind="title", setting="mountains", text="Never quit.",
          ots="SAVE THIS", sfx=["impact"]),
    ]
    return {"concept": f"A powerful second-person motivational piece reframing {theme} as fuel.",
            "characters": [hero], "scenes": _fit(beats, words), "hook": beats[0]["narration"],
            "thumbnail_text": f"{theme.upper()} IS FUEL"}


# ----------------------------------------------------------------------------- finance
FIN_MISTAKES = [
    ("No emergency fund", "One surprise bill and you end up borrowing at twenty percent interest. Aim for three to "
     "six months of expenses, parked somewhere safe."),
    ("Lifestyle inflation", "Every raise disappears into a bigger car and fancier coffee. Keep your lifestyle flat "
     "and invest the difference."),
    ("Carrying credit card debt", "Paying the minimum on a card charging twenty five percent is like running up a "
     "down escalator. Kill high interest debt first."),
    ("Not investing early", "Thanks to compounding, starting ten years earlier can matter more than investing "
     "twice as much later."),
    ("Living without a budget", "If you don't tell your money where to go, it leaves without telling you."),
    ("Ignoring insurance", "One accident or illness without coverage can wipe out years of savings."),
    ("Trying to time the market", "Even professionals rarely get it right. Time in the market usually beats timing "
     "the market."),
    ("Forgetting subscriptions", "Small monthly charges quietly add up to hundreds every year. Audit them."),
]
FIN_TIPS = [
    ("Pay yourself first", "Move a fixed slice of every paycheck into savings before you spend anything."),
    ("Automate everything", "Automatic transfers beat willpower. Set it once and let it run."),
    ("Build an emergency fund", "Three to six months of expenses turns a crisis into an inconvenience."),
    ("Invest early and often", "Compounding rewards time more than talent."),
    ("Track your spending", "You can't fix what you don't measure. Review it every month."),
    ("Kill high interest debt", "Paying off a twenty percent card is a guaranteed twenty percent return."),
    ("Diversify", "Don't bet everything on one stock, one sector, or one idea."),
]


def finance(t: TopicInfo, words: int, rnd: random.Random) -> dict:
    expert = {"id": "c1", "name": "Alex", "kind": "human", "role": "financial coach", "accessories": ["glasses"]}
    low = t.core.lower()
    compounding = [{"label": "Start", "value": 10000}, {"label": "10 yrs", "value": 21589},
                   {"label": "20 yrs", "value": 46610}, {"label": "30 yrs", "value": 100627}]
    if "econom" in low or "gdp" in low:
        place = t.place or "this economy"
        drivers = [("Services and tourism", "Visitors, hotels, airlines and restaurants create jobs fast and bring in "
                    "foreign currency.", "mountains"),
                   ("Energy and infrastructure", "New power plants, roads and connectivity lower the cost of doing "
                    "business for everyone.", "city"),
                   ("A young, connected workforce", "Young people with smartphones are building startups, freelancing "
                    "online and earning from global clients.", "office"),
                   ("Money flowing home", "Earnings sent home by workers abroad support millions of families and "
                    "fuel local spending.", "market")]
        beats = [S(f"Everyone is asking the same question. How is {place}'s economy actually growing?",
                   kind="title", setting="city", text=f"{place}'s\nEconomy", subtext="explained", sfx=["whoosh"]),
                 S("Let's break down the engines behind it, one by one.", setting="office", chars=["c1"],
                   expr="happy", props=["chart"], sfx=["pop"])]
        for i, (h, body, st) in enumerate(drivers):
            beats.append(S(f"Engine number {i + 1}. {h}. {body}", kind="list", setting=st, text=h,
                           subtext=f"Engine #{i + 1}", props=[["camera", "bulb", "phone", "money"][i]],
                           sfx=["swoosh"], core=i < 3))
        beats.append(S("Put them together and growth compounds. Small gains every year add up to a very different "
                       "economy a decade later.", kind="chart", setting="market",
                       text="Small growth compounds", subtext="Illustrative: 5% a year",
                       data=[{"label": f"Y{y}", "value": round(100 * 1.05 ** y)} for y in (0, 2, 4, 6, 8, 10)],
                       sfx=["rise"]))
        beats.append(S("The challenge now is turning growth into good jobs at home. Follow for more economics, "
                       "made simple.", setting="office", chars=["c1"], expr="thinking", ots="FOLLOW FOR MORE",
                       sfx=["pop"]))
        return {"concept": f"A clear explainer on the main growth engines of {place}'s economy.",
                "characters": [expert], "scenes": _fit(beats, words), "hook": beats[0]["narration"],
                "thumbnail_text": f"{place.upper()} IS GROWING"}
    pack = FIN_MISTAKES if ("mistake" in low or "avoid" in low or "wrong" in low) else FIN_TIPS
    n = t.list_count or 5
    items = pack[:min(n, len(pack))]
    noun = t.list_noun or ("money mistakes" if pack is FIN_MISTAKES else "money rules")
    beats = [S(f"{len(items)} {noun} that quietly keep people broke. Number {min(4, len(items))} surprises almost everyone."
               if pack is FIN_MISTAKES else f"{len(items)} {noun} that rich people follow and most people ignore.",
               kind="title", setting="market", text=f"{len(items)} {noun.title()}", subtext="watch till the end",
               sfx=["whoosh"], camera="punch_in")]
    icons = {"emergency": "warning", "lifestyle": "money", "credit": "phone", "debt": "warning",
             "investing": "chart", "invest": "chart", "budget": "papers", "insurance": "heart", "market": "chart",
             "subscription": "phone", "automate": "clock", "pay yourself": "money", "track": "papers",
             "diversify": "globe"}
    settings_cycle = ["market", "office", "city", "studio", "home", "lab"]
    for i, (h, body) in enumerate(items):
        icon = next((v for k, v in icons.items() if k in h.lower()), "coin")
        beats.append(S(f"Number {i + 1}. {h}. {body}", kind="list", setting=settings_cycle[i % len(settings_cycle)],
                       text=h, subtext=f"#{i + 1}", props=[icon], sfx=["swoosh" if i % 2 else "pop"]))
        if h.startswith("Not investing") or h.startswith("Invest early"):
            beats.append(S("Ten thousand invested at eight percent becomes about one hundred thousand in thirty "
                           "years, without adding a single extra dollar.", kind="chart", setting="market",
                           text="$10,000 at 8% a year", subtext="compound growth", data=compounding,
                           sfx=["rise"], core=False))
    beats.append(S("Fix just one of these this month and future you will be grateful. Follow for more money tips.",
                   setting="office", chars=["c1"], expr="happy", action="talk", props=["money"],
                   ots="FOLLOW FOR MORE", sfx=["cash"]))
    return {"concept": f"A fast, credible countdown of {len(items)} {noun} with practical fixes.",
            "characters": [expert], "scenes": _fit(beats, max(words, 30 + 22 * len(items))),
            "hook": beats[0]["narration"], "thumbnail_text": f"{len(items)} {noun.upper()}"}


# ----------------------------------------------------------------------------- generic frameworks
def explainer(t: TopicInfo, words: int, rnd: random.Random, category: str) -> dict:
    host_kind = "robot" if category == "tech" else "human"
    host = {"id": "c1", "name": "Nova" if host_kind == "robot" else "Sam", "kind": host_kind,
            "role": "host", "accessories": ["headset"] if host_kind == "human" else []}
    X = t.core.rstrip("?")
    q = bool(re.match(r"^(how|why|what|when|where|who)\b", X, re.I))
    setting = {"tech": "lab", "facts": "space", "history": "museum", "travel": "mountains",
               "news": "newsroom"}.get(category, "classroom")
    if category == "history":
        beats = [
            S(f"Every big idea starts small. {t.title_case()} is no exception.", kind="title", setting="museum",
              text=t.title_case(), subtext="a short history", sfx=["rise"]),
            S("To understand where it is today, we have to go back to the very beginning.", setting="museum",
              chars=["c1"], expr="thinking", props=["book"]),
            S("It began with a problem. People wanted something faster, fairer or simply better than what they had.",
              kind="timeline", setting="museum", text="The Beginning",
              data=[{"label": "Origins", "text": "A problem"}, {"label": "Breakthrough", "text": "An idea"},
                    {"label": "Turning point", "text": "Adoption"}, {"label": "Today", "text": "Impact"}],
              sfx=["swoosh"]),
            S("Then came the breakthrough. A few believers built the first version, and most people ignored it.",
              setting="city", chars=["c1"], expr="surprised", props=["bulb"], sfx=["ding"]),
            S("The turning point arrived when it proved useful in the real world, and the doubters started paying "
              "attention.", kind="stat", setting="city", text="Turning point", subtext="when the world noticed",
              sfx=["impact"], core=False),
            S("Critics called it a fad, a bubble, or a mistake. Supporters called it the future. Both sides were "
              "partly right, and that tension is what made the story so dramatic.", setting="city", chars=["c1"],
              expr="thinking", props=["papers"], sfx=["swoosh"], core=False),
            S("Every crisis tested it. Some versions failed. The ideas that survived came back stronger, and each "
              "comeback pulled in a new wave of people.", kind="stat", setting="museum", text="Tested",
              subtext="by every crisis", sfx=["impact"], core=False),
            S("The lesson from history is simple. Big change rarely looks big at the start. It looks strange, "
              "small and easy to dismiss.", kind="quote", setting="museum",
              text="Big change rarely looks\nbig at the start.", sfx=["rise"], core=False),
            S("Today, its story is still being written, and the next chapter may be the most important one yet.",
              setting="museum", chars=["c1"], expr="happy", props=["globe"], sfx=["rise"]),
            S("Follow for more history, told in under a minute.", kind="title", setting="museum",
              text="History, made simple", ots="FOLLOW FOR MORE"),
        ]
    else:
        open_line = (f"{X}? Here is the simple version that nobody explains properly." if q else
                     f"{t.title_case()}. Everyone talks about it. Almost nobody can explain it in thirty seconds. "
                     f"Let's fix that.")
        beats = [
            S(open_line, kind="title", setting=setting, text=t.title_case(), subtext="explained simply",
              sfx=["whoosh"], camera="punch_in"),
            S("Here is the big picture first, then three simple ideas that make everything click.",
              setting=setting, chars=["c1"], expr="happy", props=["bulb"], sfx=["pop"]),
            S("Idea one. Start with the problem it solves. Every useful thing exists because something was slow, "
              "expensive, or frustrating.", kind="list", setting=setting, text="The problem", subtext="Idea #1", props=["warning"],
              sfx=["swoosh"]),
            S("Idea two. Look at the moving parts. Break it into inputs, what happens in the middle, and the "
              "result that comes out.", kind="list", setting="studio", text="The moving parts", subtext="Idea #2", props=["bulb"],
              sfx=["swoosh"]),
            S("Idea three. Find a real-world example. Once you can picture it in your own life, it stops being "
              "abstract.", kind="list", setting="city", text="A real example", subtext="Idea #3", props=["star"],
              sfx=["swoosh"]),
            S("Now you can explain it to a friend, which is the real test of understanding.", setting=setting,
              chars=["c1"], expr="smug", props=["star"], sfx=["ding"], core=False),
            S("Follow for more ideas made simple.", kind="title", setting=setting, text="Learn something new\nevery day",
              ots="FOLLOW FOR MORE", sfx=["pop"]),
        ]
    return {"concept": f"A clear, structured {category} short about {X}.", "characters": [host],
            "scenes": _fit(beats, words), "hook": beats[0]["narration"],
            "thumbnail_text": t.title_case()[:24].upper()}


def travel(t: TopicInfo, words: int, rnd: random.Random) -> dict:
    guide = {"id": "c1", "name": "Mia", "kind": "human", "role": "traveller", "accessories": ["hat", "sunglasses"]}
    place = t.place or t.title_case()
    beats = [
        S(f"If {place} isn't on your list yet, it's about to be.", kind="title", setting="mountains",
          text=place, subtext="travel guide", sfx=["whoosh"]),
        S("Picture this. Fresh air, golden light, and a view that makes your phone camera feel useless.",
          setting="mountains", chars=["c1"], expr="happy", props=["camera"], sfx=["swoosh"]),
        S("Start early, when the streets are quiet and the locals are just opening up.", setting="city",
          chars=["c1"], expr="happy", action="walk", props=["coffee"]),
        S("Eat where the locals eat. The best meal of your trip will probably cost less than a sandwich at home.",
          kind="list", setting="market", text="Eat like a local", subtext="Tip #1", sfx=["pop"]),
        S("Leave one day completely unplanned. That's when the best stories happen.", kind="list",
          setting="nature", text="Leave a day unplanned", subtext="Tip #2", sfx=["pop"], core=False),
        S("And stay for the sunset. Trust me.", setting="beach", chars=["c1"], expr="happy",
          action="celebrate", sfx=["rise"]),
        S("Save this for your next trip, and follow for more places worth the flight.", kind="title",
          setting="beach", text="Save for later", ots="FOLLOW FOR MORE"),
    ]
    return {"concept": f"A vibrant, sensory mini travel guide to {place}.", "characters": [guide],
            "scenes": _fit(beats, words), "hook": beats[0]["narration"], "thumbnail_text": place.upper()}


def _tc(s: str) -> str:
    small = {"a", "an", "the", "of", "in", "on", "and", "or", "to", "for", "at", "by", "with"}
    ws = s.split()
    return " ".join(w if (i and w.lower() in small) else w[:1].upper() + w[1:] for i, w in enumerate(ws))


def make_title(t: TopicInfo, category: str, duration: float) -> str:
    core = t.core.rstrip("?.!")
    low = core.lower()
    if category == "comedy":
        if "news" in low:
            return "The News Nobody Asked For (AI Edition) 😂"
        if re.search(r"\b(who|that)\s+", t.subject):
            body = _tc(re.sub(r"\b(who|that)\s+", "", t.subject))
            return "When " + re.sub(r"^(A|An|The)\b", lambda m: m.group(1).lower(), body) + " 😂"
        return _tc(core) + " 😂"
    if category == "motivation":
        theme = re.sub(r"^(story|video)\s+(about|on)\s+", "", core, flags=re.I)
        return f"Watch This When {_tc(theme)} Hits Hard"
    if category in ("story", "cinematic", "cartoon"):
        return f"{_tc(core)} | A Short Story With a Twist"
    if category == "finance":
        if t.list_count:
            return f"{_tc(core)} (Fix #{min(4, t.list_count)} Today)"
        return f"{_tc(core)}, Explained in {int(duration)} Seconds"
    if category == "history":
        subj = re.sub(r"^(the\s+)?history\s+of\s+", "", core, flags=re.I)
        return f"{_tc(subj)}: The Short History Nobody Tells You"
    if re.match(r"^(how|why|what|when|where|who)\b", core, re.I):
        return f"{_tc(core)}? Explained Simply"
    return f"{_tc(core)}, Explained Simply"


def romance(t: TopicInfo, words: int, rnd: random.Random, funny: bool = False) -> dict:
    names = (t.names + [pick_name("human", t.seed), pick_name("human", t.seed + 3)])[:2]
    if names[0] == names[1]:
        names[1] = pick_name("human", t.seed + 5)
    A, B = names
    c1 = {"id": "c1", "name": A, "kind": "human", "role": "", "accessories": [],
          "palette": {"shirt": "#3B82F6", "hair_style": "side"}}
    c2 = {"id": "c2", "name": B, "kind": "human", "role": "", "accessories": ["scarf"],
          "palette": {"shirt": "#FF5C8A", "hair_style": "long", "hair": "#4A2C1A"}}
    beats = [
        S(f"Some love stories begin with fireworks. The story of {A} and {B} began with a spilled cup of coffee.",
          kind="title", setting="city", text=f"{A} & {B}", subtext="a love story", sfx=["rise"]),
        S(f"{A} was running late, as always. {B} was reading the same book for the third time. "
          f"Then, crash. Coffee everywhere.", setting="home", chars=["c1", "c2"], expr="surprised",
          action="shake", props=["coffee", "book"], sfx=["boing" if funny else "impact"]),
        S("Their eyes met for exactly two seconds. Long enough for everything to change.",
          setting="home", chars=["c1", "c2"], expr="happy", action="idle", props=["heart"], ots="2 SECONDS",
          sfx=["ding"]),
        S(f"{A} came back to the same café every single day for a week, pretending to love bitter black coffee.",
          setting="home", chars=["c1"], expr="smug", action="talk", props=["coffee", "clock"], ots="DAY 7",
          sfx=["tick"], core=False),
        S(f"On the seventh day, {B} smiled and said, you know, you can just ask me out.",
          setting="home", chars=["c2"], expr="smug", action="talk", props=["heart"], sfx=["pop"]),
        S(f"So {A} did. One date became two. Two became every weekend. The city suddenly felt brighter.",
          setting="city", chars=["c1", "c2"], expr="happy", action="walk", props=["heart"], sfx=["swoosh"],
          core=False),
        S(f"But life had other plans. A new job took {B} to a city far away.", setting="night",
          chars=["c2"], expr="sad", action="idle", props=["phone"], ots="GOODBYE?", sfx=["impact"]),
        S("Months passed. Late night calls. Two time zones. One heart.", setting="night",
          chars=["c1"], expr="sad", action="idle", props=["phone", "clock"], sfx=[], core=False),
        S(f"Then one rainy evening, {B} opened the door, and there stood {A}, holding a cup of terrible coffee.",
          setting="night", chars=["c1", "c2"], expr="surprised", action="idle", props=["coffee", "heart"],
          sfx=["ding"]),
        S(f"Some people search the whole world for love. {A} and {B} found it in a spilled cup of coffee.",
          setting="beach", chars=["c1", "c2"], expr="happy", action="celebrate", props=["heart"],
          sfx=["applause"] if funny else ["rise"]),
        S("Tag someone who would cross a city for you.", kind="title", setting="beach",
          text="Tag your person", subtext="", ots="", sfx=["pop"]),
    ]
    return {"concept": f"A warm love story about {A} and {B}: a clumsy first meeting, distance, and a reunion.",
            "characters": [c1, c2], "scenes": _fit(beats, words), "hook": beats[0]["narration"],
            "thumbnail_text": f"{A} & {B}".upper(), "title": f"{A} & {B}: A Love Story" + (" 😂" if funny else " ❤️")}


def write(t: TopicInfo, category: str, duration: float, speed: float) -> dict:
    rnd = random.Random(t.seed)
    words = int(duration * WPS * speed)
    if category == "romance" or (t.romance and category in ("comedy", "story", "cinematic", "cartoon")):
        plan = romance(t, words, rnd, funny=category == "comedy")
    elif category == "comedy":
        plan = comedy(t, words, rnd)
    elif category in ("story", "cinematic", "cartoon"):
        plan = story(t, words, rnd, cinematic=category == "cinematic")
    elif category == "motivation":
        plan = motivation(t, words, rnd)
    elif category == "finance":
        plan = finance(t, words, rnd)
    elif category == "travel":
        plan = travel(t, words, rnd)
    else:
        plan = explainer(t, words, rnd, category)
    title = plan.get("thumbnail_text", "").title()
    plan.setdefault("title", "")
    plan["title"] = plan["title"] or make_title(t, category, duration)
    plan.setdefault("description", f"{plan['concept']} Made with AI Video Studio.")
    plan.setdefault("hashtags", [])
    plan["thumbnail_text"] = plan.get("thumbnail_text") or title
    return plan
