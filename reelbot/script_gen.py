"""Writes and fact-checks the reel script with Gemini (free tier)."""
import json
from contextlib import contextmanager
import random
import re
import time

import requests

from . import config
from .spec import normalize_script, prompt_catalog

SCHEMA_HINT = """Return ONLY JSON in this exact shape:
{
  "title": "YouTube Shorts title, 25-50 chars, curiosity gap + the key subject, true (no clickbait lies), e.g. 'Australia Lost a War to Emus' or 'What If You Never Slept?'",
  "format": "the format key you used",
  "star": "THE ONE main subject of the whole video (library/ready-made/drawn object name, e.g. sun, stomach, earth, crops) - it stays on screen most of the video and changes with every line",
  "music": "background music mood that fits the story: mysterious | epic | warm | tense",
  "topic": "short topic label",
  "category": "the category you used",
  "costume": "one costume from the list that fits the topic (or none)",
  "objects": {"knocker_pole": "a long thin bamboo pole with a small hook at the top", "brass_pan": "a round shiny brass tray"},
  "cast": {"mummy_priest": {"color": "#E8DFC8", "body": "bandage", "head": "nemes", "eyes": "glow", "hold": "ankh"}},
  "hooks_considered": ["3 different hook lines you considered; line 1 below must be the strongest"],
  "visuals": [
    {
      "shot": "wide | closeup",
      "background": "one background from the list",
      "mood": "day | dusk | night",
      "light": "sunny | normal | dim | dark (follows the story)",
      "label": "2-3 word section tag, e.g. THE PROBLEM",
      "card": {"type": "headline", "title": "BIG SHORT TEXT, a date/number/name (max 22 chars)", "subtitle": "small line"},
      "props": [{"name": "an animal, ready-made object, library prop or character (up to 4)", "slot": "back_right", "count": 1, "anim": "pop", "size": 1, "label": "optional sign text, e.g. HORSE SHOE BREWERY", "on": "optional: the spoken word it appears on", "state": "optional", "state_on": "optional: the word its state change happens on, e.g. mutes"}],
      "effect": null,
      "symbols": ["0-3 library props or drawn objects that fill empty space and match the idea"],
      "lines": [
        {
          "narration": "1 short spoken sentence (5-13 words), one idea",
          "emotion": "voice delivery for this line",
          "character": {"expression": "...", "pose": "...", "position": "center", "who": "synaptic or a cast/ready-made name (used in close-ups)",
                        "action": "optional: drink | eat | phone | read | run | sleep | cough | carry", "state": "optional: red_face | sweat | tears | steam | fire_mouth | shiver | sick | zzz | dizzy | glow | cold", "hold": "optional object in hand, e.g. chili_pepper"},
          "popup": {"text": "1-3 WORDS", "color": "red"},
          "highlight": ["1-2 key words from this line to colour yellow"]
        }
      ]
    }
  ],
  "description": "2-3 sentences: the hook as a question, then the key facts in plain words",
  "tags": ["8-12 lowercase tags"],
  "claims": ["each factual claim made in the narration, one per item"]
}
Other card shapes you may use instead of headline:
  {"type": "stat", "title": "THE FINAL TALLY", "items": [{"label": "Emus down", "value": "986", "color": "yellow"}, {"label": "Bullets used", "value": "9,860", "color": "orange"}]}
  {"type": "quote", "text": "a real, well-documented quote", "author": "who said it"}
  {"type": "big_text", "title": "8 LIVES LOST", "lines": ["short line", "short line"]}
  {"type": "pair", "title": "THE ARMY", "left": "3 SOLDIERS", "right": "2 GUNS"}
  {"type": "pie", "value": 1, "title": "TINY CHANCE", "subtitle": "in your lifetime"}   (value = percent 0-100)
  {"type": "calendar", "title": "ABOUT ONCE EVERY", "value": "100M", "unit": "YEARS"}
  {"type": "timeline", "title": "CLOSE CALLS", "items": [{"year": "1908", "label": "Tunguska"}, {"year": "2013", "label": "Chelyabinsk"}]}
  {"type": "bars", "title": "SIZE", "items": [{"label": "Car", "value": "4", "display": "4 m"}, {"label": "Asteroid", "value": "20", "display": "20 m"}]}
  {"type": "equation", "title": "ONE BLOCK", "left": "stone_block", "left_label": "2.5 TONS", "op": "=", "right": "car", "right_label": "AN SUV"}
  {"type": "gauge", "value": 99.9, "display": "99.999%", "label": "speed of light"}
  {"type": "clock", "title": "YEAR 2", "speed": 20}
  {"type": "thermometer", "value": 20, "title": "-10°C"}
  {"type": "icon_grid", "title": "OUT OF 100 PEOPLE", "icon": "person", "total": 100, "highlight": 3, "subtitle": "would notice"}
  {"type": "list", "title": "VANISHING NOISE", "items": [{"label": "TRAFFIC", "on": "traffic", "strike_on": "vanish"}, {"label": "FOOTSTEPS", "on": "footsteps", "strike_on": "vanish"}]}
  Any card may add "on": "word" so it slams in exactly when that word is spoken.
  {"type": "none"}"""

WRITER_PROMPT = """You write viral, genuinely educational vertical explainer videos hosted by SYNAPTIC, a friendly
cartoon guy in a yellow hoodie and glasses. Visuals are flat 2D animation built from a fixed library.

Theme for this video: {category}
Do NOT repeat or closely resemble any of these previous videos:
{previous}

1) PICK A BIG, EVERYDAY QUESTION ANYONE AGED 13 TO 50 WOULD CLICK (most important):
- Something a 13-year-old and their 50-year-old parent would BOTH wonder about and enjoy together, e.g.
  "Why do we need to sleep?", "What if the Moon disappeared?", "Why is the ocean salty?", "Why do we get goosebumps?",
  "What happens if you don't drink water?", "How were the pyramids built?", "Why do onions make you cry?",
  "What if humans could fly?", "Why does time feel faster as you get older?", "Who invented money?".
- It must connect to daily life, the body, food, famous places/history everyone knows, or a big "what if".
- NOT nerdy or niche (bad: "how birds navigate with magnetic fields", "how ice was shipped before fridges",
  "quantum tunnelling", "why microwaved water explodes"). If it needs background knowledge, or most people
  wouldn't type it into Google, pick another question.
- NOT childish either (no baby-ish tone or topics): smart, a bit witty, confident.
- LANGUAGE: words a 13-year-old knows. No science or technical terms (quantum, molecule, atoms, magnetic field,
  electromagnetic, neurons, photons, enzyme, wavelength, metabolism...). Say what it DOES in everyday words
  ("tiny pieces", "signals in your brain", "light"). No units people don't use daily.

2) FORMAT for this video: {format}
   Use this format's structure, told as a cinematic story that "you" (shown as SYNAPTIC) live through.

3) THE FIRST 2 SECONDS DECIDE EVERYTHING (viewers swipe away instantly):
- NO intro, no "today we...", no greeting, no channel name. Line 1 drops the viewer straight into the most
  surprising moment or the question itself (max 10 words), e.g. "What if your cat was the size of an elephant?"
  or "Your body is glowing right now. Literally." Write 3 different hooks in "hooks_considered"; line 1 = strongest.
- Visual 1 = the most striking, surprising IMAGE of the whole video (the giant cat on the house, the frozen city),
  with the question as a big headline card, plus SYNAPTIC reacting (shocked / scared / excited), never just standing.
- Line 2 opens a loop the viewer needs closed ("And by day three, it gets much worse..."). Give a reason to stay
  every ~10 seconds: a new escalation, a number, a twist. Around 2/3: a twist that changes everything.
- Every line must add something new. Cut anything slow or obvious. Fast, clear, never rushed.

4) LOOP ENDING (replays count a lot on Shorts):
- The LAST line ends unfinished so it flows naturally back into line 1 when the video replays, e.g. last line
  "...and that's exactly why scientists still ask:" -> (replay) "What if the Moon disappeared?".
  The payoff must already have been given before the last line. No "thanks for watching", no "subscribe".
- SYNAPTIC's signature: in the final visual he does his trademark reaction - a close-up, expression "smug"
  (eyebrow up, "told you so") or "shocked", depending on the ending. Keep him funny, curious, a bit cheeky.

5) PACE & LENGTH:
- Short sentences (5-13 words), one idea per line, written for the ear.
- 35-50 seconds spoken: the narration MUST total 100-125 words (about 10-14 lines). Count them.
- Facts: only well-established, widely documented facts; "about" for approximations. Family-friendly.
- VOICE: "?" for questions, "..." before reveals, "!" rarely. Set "emotion" on every line and vary it
  (calm, mysterious, dramatic, shocked, sad, excited, funny).

6) VISUALS - CINEMATIC STYLE (dark, moody, glowing; NOT cartoon wallpapers with emoji). Use ONLY catalog values.
- Shots: each visual has "shot": "wide" (a scene: place + small characters + objects) or "closeup" (a giant close-up
  of SYNAPTIC's face reacting with an emotion; nothing else on screen). Alternate them: about 1 close-up for every
  2-3 wide shots, on the strongest emotional moments (shock, worry, wonder). You may also set "shot" per line.
- Backgrounds: prefer the cinematic ones: night_city, rain_city, rooftop, interior_window, lab_dark, space_warp,
  planet_view, earth_orbit, launch_dusk, alien_lights, glow_dark (for data/number shots). Others look darker/blurred.
- On-screen text is SHORT and glowing, no subtitles: "label" = small time/place stamp ("DAY 30", "YEAR 2",
  "EARTH 2251", "ATMOSPHERE"); headline card = one big number or phrase ("100 YEARS", "MILLIONS AT RISK", "99.999%").
- Data shots on glow_dark/space: "gauge" (speed/percent), "clock" (time passing; "speed" makes hands spin faster),
  "thermometer" (temperature), "bars" (you vs Earth, before vs after), "timeline", "calendar", "pie", "icon_grid",
  "stat", "equation". Use 2-4 data shots per video.
- USE THE EXACT THING THE LINE NAMES. Crops are "crops" (or corn_plant), never a tree; a boat is "boat"; the Sun is
  "sun". If there is no exact library object, add it to "objects" so it gets drawn - never substitute a lookalike.
- ANIMALS ARE THE EXACT SPECIES: when the narration names an animal (goldfish, lion, octopus, eagle), add it to
  "objects" with the features that make it recognisable (e.g. "goldfish": "round orange-gold fish with shiny scales,
  big flowing double tail, large eyes") and use that name as the prop - even if the library has a generic animal.
- SHOW WHAT HAPPENS TO THINGS, literally and realistically: set a prop's "state" when the line says so -
  "glow" (shining, alive, powered), "off" (gone dark, dead, switched off), "dying" (fading out), "wilted" (plants
  dying), "broken" (it breaks, cracks, shatters, collapses, sinks - it splits apart on screen), "frozen", "burning",
  "grow", "shrink", "stretch" (pulled long, like spaghetti), "shake", "spin", "flip" (rotates in mid-air and lands,
  e.g. a cat twisting to land on its feet). Also "size" to show big vs small.
  If the line says the crops break, the crops break; if a boat breaks, the boat breaks.
- LIGHT follows the story: set "light" on each visual: "sunny" (warm golden sunlight, the sun glowing), "normal",
  "dim" (fading, colder), "dark" (the sun/light is gone: everything dull and grey).
- ONE STAR, LIKE THE BEST CHANNELS: pick ONE main subject for the whole video ("star": the Sun, the stomach,
  the Earth...). Keep it on screen in most visuals (first prop) and make EVERY LINE CHANGE IT visibly: it lights up,
  dims, cracks, grows, shrinks, freezes, gets coated, splits in half, a number card shows its new value. The picture
  must EXPLAIN the line (show the idea happening), not just decorate it. Fewer things on screen, but each one
  meaningful; the host is a reactor, not the star.
- THE FIRST PROP OF EVERY VISUAL IS ITS STAR: the video cuts to it in a huge glowing close-up, so put the line's
  real subject first (the stomach, the battery, the cat), never a generic filler. Describe drawn objects so they look
  REAL and specific (shape, parts, what is inside, what moves), e.g. "a human stomach, curved bean shape with folds,
  half full of glowing yellow-green acid that sloshes, bubbles rising".
- BEAT SHEET THINKING (what makes great explainers): for EVERY line, ask "what does the viewer literally see that
  shows this?" and draw the literal nouns and verbs. Foam -> acoustic foam panels; trapped air -> bubbles/pores;
  absorbed -> a gauge filling up with the label "absorbed" while waves fade; ice -> a hard blue sheet with waves
  bouncing off it; "the world mutes" -> a "speaker" with state "muted" and state_on "mutes"; noises vanishing ->
  a "list" card of the noises, each struck through on "vanish"; sound -> effect "sound_waves".
- COMPARISONS ARE SHOWN SIDE BY SIDE: whenever a line compares or equates two things ("turns the snow into
  natural acoustic foam", "as big as", "like a", "versus", "X is to Y"), use an "equation" card with BOTH objects
  ("left": "snow_layer", "op": "=", "right": "acoustic_foam", with short labels) so the viewer sees the link.
- MECHANISMS ARE SHOWN INSIDE: "trapped air" -> "snow_layer" (snow cut open, full of air pockets) and/or
  "air_bubbles"; "packed into ice" -> "ice_block"; sound -> "speaker" + effect "sound_waves". Every line must give
  the viewer context: the thing, where it is, and what is happening to it.
- KEY THE CHANGE TO THE WORD: use "on" (appear) and "state_on" (change) on props, and "on" on cards/popups, so the
  thing happens exactly when its word is said ("on": "mutes", "on": "shatters", "on": "absorbed").
- VARIETY: the same close-up object may appear in at most 2 visuals; change background/place every 2-3 visuals.
- LABELS USE THE NARRATION'S OWN WORDS AND NUMBERS: if the line says "sixty percent ... absorbed", the card says
  "60%" and "absorbed" (never "trapped"); never two labels with the same number on screen.
- SYNAPTIC ACTS THE LINE in most visuals: listening (hand at ear), covering ears, shivering, pointing, shocked.
- PEOPLE AS DESCRIBED: a named person is on screen and looks the part ("only emperors could wear purple" -> an
  emperor in a PURPLE robe: create him in "cast" with color "#6B2A8A" and a crown). People doing work are shown
  doing it ("workers boiled shells in huge vats" -> workers + a big vat with steam/fire_glow + shells).
- SENSES AS EFFECTS: smells -> effect "smell" (rising stink lines), steam -> "steam"; never a random object for a
  smell ("smelled like rotting fish" -> smell effect, NOT a fish). No effects the line doesn't mention.
- EVERY VISUAL MUST SHOW WHAT ITS LINES SAY. No unrelated grids, icons or charts. The hook card says the SAME idea
  as line 1 (line 1 "You have acid inside your belly" -> card "ACID INSIDE YOU", not a different phrase).
- Comparisons must be fair and true (compare like with like, e.g. acid strength vs acid strength).
- THE SUBJECT MUST BE ON SCREEN, BIG: if the line is about a cat, show the cat (animals use "size": 0.3-6, e.g. a
  cat with size 5 next to a house for "a cat as big as an elephant"); about the Sun, show the sun; about a bus,
  the bus. Prefer the ANIMATED ANIMALS and READY-MADE OBJECTS (sun, moon, earth, planets, buildings, vehicles,
  food, nature...) over generic props. "cover": "#hex" makes something slowly get coated (Earth turning red).
- People: supporting characters are minimal figures: person, man, woman, child, elder, scientist, worker, soldier,
  farmer, king (use count for crowds and "march" to make them walk). Objects from the prop library (rocket, earth,
  planet, satellite, building, clock, car, ship, ...). Avoid emoji; use library objects and people instead.
- Atmosphere effects make it cinematic: rain, snow, dust, stars, speed_lines (fast travel), light_rays, shockwave,
  fire_glow, flood. Use one on most visuals when it fits.
- CHARACTERS: use any ready-made character (king, queen, pharaoh, mummy, knight, roman, viking, astronaut, pirate,
  caveman, monk, wizard, doctor, chef, explorer, miner, police, businessman, samurai, priest, greek, scientist, ...)
  as props. OBJECTS: use library props when they exist; for anything else, add it to "objects" with a short
  visual description and use that name as a prop/symbol/equation side - it will be drawn in the same style.
  NEVER use emoji anywhere. If the story needs someone else (e.g. "Cleopatra", "a medieval doctor", "an Aztec warrior"), CREATE them in
  "cast" from the character parts (head, body, hold, hair, colors, beard, eyes) and use their cast name as a prop.
  All characters share the same minimal round-head style. Every person in the story should look like who they are.
- SHOW THE ACTION, LITERALLY: whenever a line describes someone doing something or something happening to a body,
  act it out with "action" and "state" on SYNAPTIC (character) or on a person prop. Examples:
  "you gulp cold water... it makes it worse" -> action "drink" + state "red_face" (face turns red, steam rises);
  "you bite the pepper" -> action "eat", hold "chili_pepper", state "fire_mouth"; "you can't sleep" -> state "zzz"/"dizzy";
  "you'd freeze" -> state "cold"/"shiver"; "people cried" -> people with state "tears"; "he ran" -> action "run".
  A close-up with an action (drink/eat) shows the cup/food at the mouth. Never just stand when the line describes action.
- Close-ups: set character.who to show a close-up of a story character (e.g. "mummy") instead of SYNAPTIC.
- SYNAPTIC (yellow body, glasses) is "you": he opens and closes the video, appears in wide shots living the story,
  and in close-ups reacting. Other people react around him.
- CHANGE WHAT'S ON SCREEN OFTEN: a new visual (new background, shot or prop) about every 2 lines, never the same
  framing for more than ~5 seconds. Mix wide shots, close-ups and data shots.
- Popups: at most 2 per video, 1-3 words, for the biggest reveals.

Catalog:
{catalog}

{schema}"""


CHECK_PROMPT = """You are a strict fact-checker. Review this short-video script's narration.
For each claim decide if it is accurate and well established.

Title: {title}

Narration by scene index (with the on-screen card and popup text for that scene):
{narration}

Claims listed by the writer:
{claims}

Return ONLY JSON:
{{
  "verdicts": [{{"claim": "...", "ok": true, "note": "why / correction"}}],
  "pass": true,
  "fixes": [{{"scene": 0, "narration": "corrected sentence(s), same length and style"}}],
  "card_fixes": [{{"scene": 0, "title": "corrected card title if its number/date was wrong"}}],
  "popup_fixes": [{{"scene": 0, "text": "corrected popup (1-3 words) or empty string to remove it"}}],
  "title_fix": "corrected title, or empty string if it is fine"
}}
Check narration, card text, popups AND the title. Only include fixes for inaccurate or exaggerated items
(e.g. a made-up multiplier like "3X FASTER" that the research doesn't state).
Set "pass" to false only if the core premise of the video is false or misleading.
ALSO (plain language, for viewers aged 13-50): if any line, card or popup uses a word a 13-year-old wouldn't know
(e.g. quantum, molecule, magnetic field, neurons, photons, enzyme, metabolism), add a fix that says the same
thing in everyday words, same length and style. Use the same "fixes" / "card_fixes" / "popup_fixes" lists."""


LENGTH_PROMPT = """This short-video script's narration is {n} words. It MUST be 100-125 words in total.
Keep the same question, story, style, humour and JSON shape. If too short, add 2-5 new lines (each with its own
visual fields from the catalog) that deepen the real science or add a funny consequence, and lengthen thin lines.
If too long, cut the weakest lines (never line 1 or the loop ending). Every narration line stays 5-13 words. Keep "claims" accurate and complete.

Script JSON:
{script}

Catalog:
{catalog}

Return ONLY the full revised script JSON (same keys, with "scenes")."""


def lessons() -> str:
    """Everything the channel owner has taught us so far (data/lessons.md); fed to every writer/audit/review prompt."""
    try:
        return (config.DATA_DIR / "lessons.md").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


class ScriptError(RuntimeError):
    pass


_SKIP = ("lite", "image", "tts", "live", "audio", "embedding", "thinking-exp", "learnlm", "gemma")


def _version_key(name: str):
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", name.split("-flash")[0])] or [0.0]
    return (nums[0], "preview" not in name and "exp" not in name, name)


def _discover_models() -> list[str]:
    """Ask Google which models this key can use; newest 'flash' first (free tier friendly)."""
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                         headers={"x-goog-api-key": config.GEMINI_API_KEY}, timeout=60)
        r.raise_for_status()
        models = [m["name"].removeprefix("models/") for m in r.json().get("models", [])
                  if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception as e:  # noqa: BLE001
        print(f"[script] couldn't list models: {e}")
        return []
    flash = [m for m in models if "flash" in m and not any(s in m for s in _SKIP)]
    flash.sort(key=_version_key, reverse=True)
    lite = sorted((m for m in models if "flash-lite" in m), key=_version_key, reverse=True)
    print(f"[script] available flash models: {flash[:5]}")
    return flash + lite


_models_cache: list[str] | None = None
RETIRED = config.DATA_DIR / "retired_models.json"   # kept up to date by the Problem Manager


def _retired() -> set[str]:
    try:
        return set(json.loads(RETIRED.read_text()))
    except (FileNotFoundError, ValueError, OSError):
        return set()


def _models() -> list[str]:
    global _models_cache
    if _models_cache is None:
        found = _discover_models()
        retired = _retired()   # models Google answered "no longer available" (404) in any earlier run
        _models_cache = [m for m in dict.fromkeys(found + config.GEMINI_MODELS) if m not in retired]
    return _models_cache


_limited: set[str] = set()  # models that said "limit reached" during this run


def _thinking(model: str) -> dict:
    """Keep 'thinking' short: these are quick, structured tasks, and long thinking made every call take minutes."""
    if re.search(r"gemini-(3|[4-9])", model):
        return {"thinkingLevel": "low"}
    if "2.5" in model:
        return {"thinkingBudget": 1024}
    return {}


PATIENCE = 15 * 60  # when Google is overloaded, keep waiting and retrying for up to 15 minutes
MAX_TRIES_PER_CALL = 10  # cap on BUSY answers one step may collect (~15 min of patience at 2 per 3-min round);
# "limit reached" answers don't count here: each model says it once and is then skipped
# Requests one video may spend on the main key. 6 videos x RUN_BUDGET must stay well inside the key's daily limit.
# Essential steps (idea, script, audit, drawings) always run; extras (2nd rewrite, picture review + fix) only run
# while spare() says there is room, so the 6 daily videos never run the key dry.
RUN_BUDGET = 9
DAILY_BUDGET = 54   # the main key's share for 4 videos per quota day (Google resets it at 1:30 PM IST)
USAGE = {"attempts": 0, "ok": 0}


def plan_budget(history: list[dict], now=None, extra: int = 0) -> int:
    """This video's request allowance: what is left of today's main-key budget, shared fairly among the videos still
    to come before the quota resets (08:00 UTC = 1:30 PM IST). Never below 5 (a plain video), never above 12."""
    from datetime import datetime, timedelta, timezone
    global RUN_BUDGET
    now = now or datetime.now(timezone.utc)
    day = now.replace(hour=8, minute=0, second=0, microsecond=0)
    if now < day:
        day -= timedelta(days=1)
    used, per_day = 0, {}
    for h in sorted(history, key=lambda x: str(x.get("date"))):
        try:
            t = datetime.strptime(h["date"], "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        g = h.get("gemini") or {}
        main_used = int(g.get("main_attempts", 0) if g.get("backup") else g.get("attempts") or 0)
        qday = (t - timedelta(hours=8)).date()              # the quota day this run belonged to
        d = per_day.setdefault(qday, {"used": 0, "limit_at": None})
        d["used"] += main_used
        if g.get("backup") and d["limit_at"] is None:
            d["limit_at"] = d["used"]                       # the main key said "limit reached" at this point
        if t >= day:
            used += main_used
    # learn: if the main key ran out on a recent day before our budget did, the real limit is lower -> plan below it
    recent = [v["limit_at"] for k, v in per_day.items() if v["limit_at"] and (now.date() - k).days <= 7]
    budget = max(30, min(DAILY_BUDGET, min(recent) - 4)) if recent else DAILY_BUDGET
    slots_left = max(1, 3 - int((now - day).total_seconds() // (8 * 3600))) + extra   # + the spare video if not made yet
    RUN_BUDGET = max(5, min(12, (budget - used) // slots_left))
    print(f"[budget] main key today: {used} of {budget} requests used"
          + (f" (learned: main key ran out at {min(recent)} on a recent day)" if recent else "")
          + f", {slots_left} video(s) left -> this video may use {RUN_BUDGET}")
    return RUN_BUDGET


_ON_BACKUP = {"on": False}
_GONE: set = set()   # models Google has retired (HTTP 404)


_QUALITY = {"on": False}


def _next_keys() -> list[tuple[str, str]]:
    """Keys to fall back to, in order: backup (daily + spare videos), then the test key - for the spare video, or
    for a daily video's quality steps only (inside quality_step())."""
    test = config.GEMINI_SPARE_EXTRA_KEY or (config.GEMINI_QUALITY_EXTRA_KEY if _QUALITY["on"] else "")
    return [(n, k) for n, k in (("backup", config.GEMINI_BACKUP_API_KEY), ("test", test)) if k]


@contextmanager
def quality_step():
    """Audit/rewrite and visual review: may fall back to the test key when main and backup are both used up, so these
    steps are never skipped. Afterwards the run goes back to its own key (the test key is never used for anything else)."""
    key, used, limited = config.GEMINI_API_KEY, list(_ON_BACKUP.get("used", [])), set(_limited)
    _QUALITY["on"] = True
    try:
        yield
    finally:
        _QUALITY["on"] = False
        if config.GEMINI_API_KEY != key and config.GEMINI_API_KEY == config.GEMINI_QUALITY_EXTRA_KEY:
            print("[quality] quality step done on the test key; back to this video's own key")
            config.GEMINI_API_KEY = key
            _ON_BACKUP["used"] = used
            _limited.clear()
            _limited.update(limited)


def _use_backup(tag: str) -> bool:
    """Every model on the current key said "limit reached" (daily quota used up): move this run to the next key.
    Busy servers never trigger this. Order: main -> backup -> (spare video only) test."""
    used = _ON_BACKUP.setdefault("used", [])
    for name, key in _next_keys():
        if name in used or key == config.GEMINI_API_KEY:
            continue
        print(f"[{tag}] the current key's daily quota is used up; switching this video to the {name} key")
        if not used:
            USAGE["main_attempts"] = USAGE["attempts"]   # what the main key took before "limit reached" (budget learns)
        config.GEMINI_API_KEY = key
        used.append(name)
        _ON_BACKUP["on"] = True
        USAGE["backup"] = True
        USAGE["keys"] = ["main", *used]
        _limited.clear()
        return True
    return False


def spare() -> int:
    """Requests this video can still spend on optional extras."""
    return RUN_BUDGET - USAGE["attempts"]


def _try_model(model: str, parts: list[dict], temperature: float, timeout: int, tag: str, quick: bool, t_all: float):
    """Ask one model. Returns (json_or_None, error, kind) where kind is 'ok', 'quota', 'busy' or 'skip'."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen = {"temperature": temperature, "responseMimeType": "application/json"}
    if quick and _thinking(model):  # full thinking for writing and checks; short only for simple steps
        gen["thinkingConfig"] = _thinking(model)
    err, kind = None, "busy"
    for attempt in range(3):
        body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": gen}
        t0 = time.time()
        USAGE["attempts"] += 1
        try:
            r = requests.post(url, json=body, timeout=timeout, headers={"x-goog-api-key": config.GEMINI_API_KEY})
        except requests.RequestException as e:
            err = ScriptError(f"{model}: {type(e).__name__} after {time.time() - t0:.0f}s")
            print(f"[{tag}] {err}")
            if isinstance(e, requests.Timeout):
                return None, err, "busy"  # too slow right now: try the next model instead of waiting again
            time.sleep(5)
            continue
        if r.status_code == 400 and "thinking" in r.text.lower() and "thinkingConfig" in gen:
            gen.pop("thinkingConfig")  # this model doesn't accept the setting: ask again without it
            continue
        if r.status_code == 400 and "API key" in r.text:
            raise ScriptError(f"Gemini rejected the API key: {r.text[:300]}")
        if r.status_code in (400, 403, 404) or (r.status_code == 429 and "limit: 0" in r.text):
            err = ScriptError(f"{model}: HTTP {r.status_code} {r.text[:160]}")
            print(f"[{tag}] skipping {err}")
            return None, err, "skip"
        if r.status_code == 429:  # this model's daily/minute limit is used up: another model has its own
            err = ScriptError(f"{model}: HTTP 429")
            print(f"[{tag}] {err} (limit reached), trying another model")
            return None, err, "quota"
        if r.status_code in (500, 502, 503, 504):
            # busy: never hammer it (every try may count against the key's daily limit); move on, come back later
            err = ScriptError(f"{model}: HTTP {r.status_code}")
            print(f"[{tag}] {err}, trying another model later")
            return None, err, "busy"
        try:
            out = _parse_json(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, ValueError) as e:
            err = ScriptError(f"{model}: bad response {e}")
            print(f"[{tag}] {err}")
            continue
        USAGE["ok"] += 1
        print(f"[{tag}] {model} answered in {time.time() - t0:.0f}s (total {time.time() - t_all:.0f}s)")
        return out, None, "ok"
    return None, err, kind


def call_gemini(parts: list[dict], temperature: float, timeout: int = 300, tag: str = "gemini",
                quick: bool = False, light: bool = False) -> dict:
    """One JSON request to Gemini, shared by every step. Logs each wait, so slow runs are easy to diagnose.
    light=True (planning ideas, drawing objects) starts on the older models, keeping the newest model's small daily
    limit for writing and auditing the script, which decide the video's quality."""
    if not config.GEMINI_API_KEY:
        raise ScriptError("GEMINI_API_KEY is not set (get a free key at aistudio.google.com).")
    order = _models()[:6]
    if light:
        main = [m for m in order if "lite" not in m]
        order = list(reversed(main)) + [m for m in order if m not in main]
    # models that hit their limit earlier in this run go to the back; otherwise the best model is always tried first
    order = [m for m in order if m not in _GONE] or order   # retired models (404) are never asked again this run
    order = [m for m in order if m not in _limited] + [m for m in order if m in _limited]
    last_err, t_all, dead = None, time.time(), set()
    from . import llm_fallback
    paused_for_quota = False
    tries = 0
    while True:
        kinds = []
        for model in order:
            if model in dead or model in _limited and kinds:
                continue
            if tries >= MAX_TRIES_PER_CALL:
                break
            out, err, kind = _try_model(model, parts, temperature, timeout, tag, quick, t_all)
            if kind == "busy":
                tries += 1
            if kind == "ok":
                return out
            if kind == "quota":
                _limited.add(model)
            last_err = err or last_err
            kinds.append(kind)
            if kind == "skip":
                dead.add(model)
                if "404" in str(err):
                    _GONE.add(model)
            if kinds.count("busy") >= 2:   # Google is overloaded: stop this round, wait, then try again
                break
        main_out = "quota" in kinds and "busy" not in kinds and all(m in _limited or m in dead for m in order)
        if main_out and _use_backup(tag):   # every model on the key said "limit reached": the day's quota is gone
            tries, paused_for_quota, dead = 0, False, set()
            continue
        if llm_fallback.available() or tries >= MAX_TRIES_PER_CALL:
            break
        waited = time.time() - t_all
        if "busy" in kinds and waited < PATIENCE:
            # Google is overloaded: take a real break (no hammering), then go round again
            print(f"[{tag}] all models busy; waiting 3 min and trying again ({waited / 60:.0f} of {PATIENCE // 60} min used)")
            time.sleep(180)
            continue
        if kinds and all(k == "quota" for k in kinds) and not paused_for_quota and len(kinds) < 3:
            print(f"[{tag}] all models at their per-minute limit; waiting 65s")  # per-minute limits reset quickly
            paused_for_quota = True
            time.sleep(65)
            continue
        break
    if llm_fallback.available():
        print(f"[{tag}] Gemini unavailable ({last_err}); switching to the free backup AI")
        out = llm_fallback.call(parts, temperature, tag=tag)
        if out is not None:
            return out
    raise ScriptError(f"Gemini failed after {time.time() - t_all:.0f}s: {last_err}")


def _gemini(prompt: str, temperature: float, tag: str = "script", quick: bool = False, light: bool = False) -> dict:
    return call_gemini([{"text": prompt}], temperature, tag=tag, quick=quick, light=light)


def _parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    return json.loads(text)


def _validate(s: dict) -> dict:
    s = normalize_script(s)
    if not (5 <= len(s["scenes"]) <= 26):
        raise ScriptError(f"Bad scene count: {len(s['scenes'])}")
    s["title"] = (s.get("title") or s["scenes"][0]["narration"])[:90]
    s.setdefault("description", "")
    s.setdefault("tags", [])
    s.setdefault("topic", s["title"])
    return s


def screen_text(sc: dict) -> str:
    """All text shown on screen for a scene (card, items, popup, label), for the fact-checker. Works for every card type."""
    card = sc.get("card") or {}
    bits = [sc.get("label") or ""]
    for k in ("title", "subtitle", "text", "value", "unit", "left", "right", "left_label", "right_label"):
        v = card.get(k)
        if v not in (None, "") and not (k in ("left", "right") and card.get("type") == "equation"):
            bits.append(str(v))
    for it in card.get("items") or []:
        if isinstance(it, dict):
            bits.append(" ".join(str(it.get(k, "")) for k in ("year", "label", "display", "value") if it.get(k)))
    bits.append(str((sc.get("popup") or {}).get("text", "")))
    return " | ".join(b for b in bits if b)


# Words most 13-year-olds wouldn't know. If any survive the writer and the check, those lines get one quick rewrite.
HARD_WORDS = ("trilateration", "satellite constellation", "algorithm", "quantum", "molecule", "molecular", "atom", "magnetic field", "electromagnetic", "neuron", "photon",
              "enzyme", "metabolism", "wavelength", "particle", "radiation", "thermodynamic", "kinetic", "velocity",
              "gravitational", "atmospheric", "cellular", "hormone", "isotope", "frequency", "momentum", "orbital",
              "equilibrium", "hypothesis", "phenomenon", "spectrum", "magnetoreception", "circadian", "neural")

SIMPLIFY_PROMPT = """Rewrite these lines of a short video so anyone aged 13-50 understands them instantly.
Use everyday words a 13-year-old knows; replace hard words by saying what the thing DOES or what it's LIKE
("tiny pieces", "signals in your brain", "light", "how fast"). Keep the meaning true, the same length (6-14 words)
and the same tone. Not babyish. Lines (index: text):
{lines}
Return ONLY JSON: {{"lines": [{{"index": 0, "text": "rewritten line"}}]}}"""


def _hard(text: str) -> list[str]:
    t = text.lower()
    return [w for w in HARD_WORDS if re.search(rf"\b{re.escape(w)}", t)]


def simplify_language(draft: dict) -> None:
    """Free word scan; one small Gemini request only if hard words are found."""
    bad = {i: sc["narration"] for i, sc in enumerate(draft["scenes"]) if _hard(sc["narration"])}
    if not bad:
        return
    print(f"[script] hard words in {len(bad)} line(s): {sorted({w for t in bad.values() for w in _hard(t)})}")
    try:
        res = _gemini(SIMPLIFY_PROMPT.format(lines="\n".join(f"{i}: {t}" for i, t in bad.items())), 0.4)
    except Exception as e:  # noqa: BLE001 - keep the original lines rather than lose the video
        print(f"[script] simplify failed: {e}")
        return
    for it in res.get("lines") or []:
        try:
            i, txt = int(it["index"]), str(it["text"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if i in bad and txt and 4 <= len(txt.split()) <= 20:
            draft["scenes"][i]["narration"] = txt[:400]


def pick_format(previous_formats: list[str] | None = None) -> str:
    recent = [f for f in (previous_formats or []) if f][-2:]
    return random.choice([k for k in config.FORMATS if k not in recent] or list(config.FORMATS))


def write_script(previous_titles: list[str], category: str | None = None,
                 previous_categories: list[str] | None = None, previous_formats: list[str] | None = None) -> dict:
    fmt = pick_format(previous_formats)
    if not category:
        recent = [c for c in (previous_categories or [])][-4:]
        fresh = [c for c in config.CATEGORIES if c not in recent] or config.CATEGORIES
        category = random.choice(fresh)
    previous = "\n".join(f"- {t}" for t in previous_titles[-80:]) or "- (none yet)"
    for attempt in range(3):
        draft = _validate(_gemini(WRITER_PROMPT.format(
            category=category, previous=previous, format=config.FORMATS[fmt], catalog=prompt_catalog(),
            schema=SCHEMA_HINT), 1.0))
        n_words = sum(len(sc["narration"].split()) for sc in draft["scenes"])
        if not (92 <= n_words <= 135):
            # keep the idea and fix the length (one cheap call) instead of writing a whole new script
            print(f"[script] draft {attempt + 1} is {n_words} words (target 100-125), adjusting length")
            try:
                draft = _validate(_gemini(LENGTH_PROMPT.format(
                    n=n_words, script=json.dumps({k: draft[k] for k in ("title", "scenes", "cast", "objects", "costume",
                                                                        "description", "tags", "claims") if k in draft},
                                                 ensure_ascii=False),
                    catalog=prompt_catalog()), 0.7, tag="script"))
                n_words = sum(len(sc["narration"].split()) for sc in draft["scenes"])
            except (ScriptError, ValueError, KeyError) as e:
                print(f"[script] length fix failed: {e}")
            if not (80 <= n_words <= 150):  # still usable if a bit short/long; only reject if far off
                continue
        narration = "\n".join(f"{i}: {sc['narration']}   [on screen: {screen_text(sc)}]" for i, sc in enumerate(draft["scenes"]))
        review = _gemini(CHECK_PROMPT.format(title=draft["title"], narration=narration,
                                             claims=json.dumps(draft.get("claims", []), ensure_ascii=False)), 0.1)
        if not review.get("pass", False):
            print(f"[script] fact-check rejected draft {attempt + 1}: {draft['title']}")
            continue
        for fx in review.get("fixes") or []:
            try:
                i = int(fx["scene"])
                if 0 <= i < len(draft["scenes"]) and fx.get("narration"):
                    print(f"[script] fact-fix scene {i}: {fx['narration'][:80]}")
                    draft["scenes"][i]["narration"] = str(fx["narration"]).strip()[:400]
            except (KeyError, ValueError, TypeError):
                pass
        for fx in review.get("card_fixes") or []:
            try:
                i = int(fx["scene"])
                card = draft["scenes"][i]["card"]
                if fx.get("title") and "title" in card:
                    card["title"] = str(fx["title"]).upper()[:40]
            except (KeyError, ValueError, TypeError, IndexError):
                pass
        for fx in review.get("popup_fixes") or []:
            try:
                i = int(fx["scene"])
                txt = str(fx.get("text") or "").strip()[:24]
                draft["scenes"][i]["popup"] = {**(draft["scenes"][i].get("popup") or {}), "text": txt} if txt else None
                print(f"[script] popup-fix scene {i}: {txt or '(removed)'}")
            except (KeyError, ValueError, TypeError, IndexError):
                pass
        if str(review.get("title_fix") or "").strip():
            draft["title"] = str(review["title_fix"]).strip()[:90]
            print(f"[script] title-fix: {draft['title']}")
        simplify_language(draft)
        draft["category"] = category
        draft["format"] = fmt
        draft["fact_check"] = review.get("verdicts", [])
        print(f"[script] hook: {draft['scenes'][0]['narration']} | {n_words} words")
        return draft
    raise ScriptError("Three drafts in a row failed fact-checking; skipping this run.")
