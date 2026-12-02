"""Bridges the script (from Gemini) and the 2D renderer.

The allowed backgrounds / props / poses / expressions / costumes are read from
the renderer's JS files, so there is one source of truth.
"""
import json
import math
import re
import unicodedata

from . import config

R = config.ROOT / "renderer"


def _keys(file: str, pattern: str) -> list[str]:
    return re.findall(pattern, (R / file).read_text(encoding="utf-8"), flags=re.M)


def _array(file: str, var: str) -> list[str]:
    src = (R / file).read_text(encoding="utf-8")
    m = re.search(rf"{var}\s*=\s*\[([^\]]*)\]", src)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


CINE_BACKGROUNDS = _keys("cine.js", r"^    (\w+)\(r\) \{")
BACKGROUNDS = CINE_BACKGROUNDS + _keys("backgrounds.js", r"^    (\w+)\(r\) \{")
PROPS = _keys("props.js", r"^    (\w+): \(\) =>")
POSES = _keys("character.js", r"^    (\w+):\s*\{ L:")
EXPRESSIONS = _array("character.js", "SYNAPTIC_EXPRESSIONS")
COSTUMES = _array("character.js", "SYNAPTIC_COSTUMES")
_cine = (R / "cine.js").read_text(encoding="utf-8")
def _cine_list(var):
    m = re.search(rf"const {var} = \[([^\]]*)\]", _cine)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []
HEADWEAR, OUTFITS, ITEMS = _cine_list("HEADWEAR"), _cine_list("OUTFITS"), _cine_list("ITEMS")
_pm = re.search(r"const PEOPLE = \{(.*?)\n  \};", _cine, re.S)
CINE_PEOPLE = re.findall(r"(\w+): \{", _pm.group(1)) if _pm else []
HAIR = ["none", "tuft", "ponytail", "curly", "bun"]
ACTIONS, STATES = _cine_list("ACTIONS"), _cine_list("STATES")
_EXTRA_NAMES: set[str] = set()
_animals_js = (R / "animals.js").read_text(encoding="utf-8")


def _obj_keys(var: str) -> list[str]:
    m = re.search(rf"const {var} = \{{(.*?)\n  \}};", _animals_js, re.S)
    return re.findall(r"^\s{4}(\w+):", m.group(1), re.M) if m else []


ANIMAL_NAMES, FURNITURE_NAMES = _obj_keys("ANIMALS"), _obj_keys("FURNITURE")
_om = re.search(r"const O = \{(.*?)\n  \};", (R / "objects.js").read_text(encoding="utf-8"), re.S)
OBJECT_NAMES = re.findall(r"^\s{4}(\w+):", _om.group(1), re.M) if _om else []
READY = set(ANIMAL_NAMES) | set(FURNITURE_NAMES) | set(OBJECT_NAMES)


def _load_library() -> dict:
    """Realistic drawings made ahead of time (scripts/build_library.py): exact species, landmarks, people, things."""
    try:
        lib = json.loads((config.DATA_DIR / "library" / "drawings.json").read_text(encoding="utf-8"))
        # only drawings that passed the vision check (score 8+/10) are used in videos
        return {k: v["svg"] for k, v in lib.items() if isinstance(v, dict) and v.get("svg") and v.get("score", 0) >= 8
                and ("part-move" in v["svg"] or "part-spin" in v["svg"])}   # only drawings that pass AND move
    except (FileNotFoundError, ValueError):
        return {}


LIBRARY = _load_library()


def named_in(name: str, text: str) -> bool:
    """Does the narration actually name this thing? ('sea_turtle' -> 'sea turtle(s)'; 'goldfish' -> 'goldfish')."""
    words = [w for w in str(name).lower().split("_") if len(w) >= 3]
    text = re.sub(r"[^a-z ]", " ", text.lower())
    return bool(words) and all(re.search(rf"\b{re.escape(w[:max(4, len(w) - 2)])}", text) for w in words)


def library_for(scenes: list[dict]) -> dict:
    """Library drawings for things the script's words actually name (props, symbols, comparison cards).
    A library drawing never appears just because the writer picked it: the narration must say that thing."""
    said = " ".join(sc.get("narration", "") for sc in scenes)
    used = set()
    for sc in scenes:
        used.update(p.get("name") for p in sc.get("props") or [])
        used.update(sc.get("symbols") or [])
        c = sc.get("card") or {}
        used.update(c.get(k) for k in ("left", "right", "icon"))
    return {n: LIBRARY[n] for n in used if n in LIBRARY and named_in(n, said)}

SLOTS = ["back_left", "back_center", "back_right", "front_left", "front_right", "center",
         "sky_left", "sky_center", "sky_right"]
ANIMS = ["pop", "rise", "fall", "float", "shake", "spin", "grow", "pulse", "march", "flash", "fly_in", "orbit", "zoom_in", "none"]
EFFECTS = ["flood", "rain", "snow", "explosion", "fire_glow", "spotlight", "sparkles", "shake", "shockwave", "impact",
           "speed_lines", "dust", "light_rays", "stars", "smell", "steam", "sound_waves"]
# atmospheric effects only appear on lines that are actually about them (no random sand storms or hiss)
EFFECT_NEEDS = {"dust": r"sand|dust|desert|storm|wind|dirt|dry", "rain": r"rain|storm|flood|wet|monsoon|downpour",
                "snow": r"snow|cold|ice|freez|winter|frost|blizzard", "flood": r"flood|water|ocean|sea|wave|drown|rain",
                "fire_glow": r"fire|burn|hot|heat|flame|lava|boil|cook|sun", "speed_lines": r"fast|speed|race|rush|fly|zoom|travel|light",
                "smell": r"smell|stink|stench|odou?r|rott|reek|fumes", "steam": r"steam|boil|hot|cook|vapou?r|sweat"}
SMELL_RX = r"\b(smell\w*|stink\w*|stench|odou?rs?|reek\w*|fumes)\b"
STEAM_RX = r"\b(boil\w*|steam\w*|simmer\w*)\b"
SHOTS = ["wide", "closeup"]
PEOPLE = ["person", "man", "woman", "child", "scientist", "elder", "worker", "soldier", "farmer", "king"]
CARDS = ["headline", "stat", "quote", "big_text", "pair", "pie", "calendar", "timeline", "bars", "icon_grid", "equation",
         "gauge", "clock", "thermometer", "list", "none"]
POSITIONS = ["center", "left", "right", "corner", "hidden"]
MOODS = ["day", "dusk", "night"]
POPUP_COLORS = ["red", "yellow", "white", "dark"]
EMOTIONS = ["calm", "excited", "dramatic", "sad", "funny", "mysterious", "shocked"]

SYNONYMS = {
    "man": "person", "woman": "person", "people": "person", "crowd": "person", "kid": "child",
    "army": "soldier", "troops": "soldier", "emu": "big_bird", "ostrich": "big_bird",
    "money": "coins", "cash": "coins", "dollar": "coins", "flame": "fire", "boom": "explosion",
    "beer": "barrel", "drink": "cup", "coffee": "cup", "medicine": "pill", "cell": "bacteria",
    "germ": "bacteria", "bug": "virus", "earth": "planet", "boat": "ship", "storm": "lightning",
    "water": "water_drop", "ice": "snowflake", "computer_screen": "computer", "laptop": "computer",
}


def _is_emoji(s: str) -> bool:
    s = s.strip()
    return 0 < len(s) <= 8 and not re.search(r"[A-Za-z0-9]", s) and any(
        unicodedata.category(c) in ("So", "Sk") for c in s)


def _pick(value, allowed, default):
    v = str(value or "").strip().lower().replace(" ", "_").replace("-", "_")
    return v if v in allowed else default


def _prop_name(name) -> str | None:
    raw = str(name or "").strip()
    if _is_emoji(raw):
        return None  # no emoji: objects are drawn (library, characters, or newly drawn "objects")
    key = raw.lower().replace(" ", "_").replace("-", "_")
    if key in PROPS or key in CINE_PEOPLE or key in READY or key in _EXTRA_NAMES or key in LIBRARY:
        return key
    if key in SYNONYMS:
        return SYNONYMS[key]
    for p in PROPS:  # "old_barrel" -> barrel
        if p in key:
            return p
    return None


def _text(v, n=80) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _word(w) -> str:
    """A spoken trigger word, normalised for matching ('Mutes.' -> 'mutes')."""
    return re.sub(r"[^a-z0-9%']", "", str(w or "").split()[0].lower()) if str(w or "").strip() else ""


def normalize_scene(s: dict, idx: int) -> dict:
    card = s.get("card") or {}
    ctype = _pick(card.get("type"), CARDS, "headline" if card.get("title") else "none")
    clean_card = {"type": ctype}
    if ctype == "headline":
        clean_card.update(title=_text(card.get("title"), 40).upper(), subtitle=_text(card.get("subtitle"), 50))
        if not clean_card["title"]:
            clean_card = {"type": "none"}
    elif ctype == "stat":
        items = [{"label": _text(i.get("label"), 30), "value": _text(i.get("value"), 14),
                  "color": _pick(i.get("color"), ["yellow", "orange", "red"], "yellow")}
                 for i in (card.get("items") or []) if isinstance(i, dict) and i.get("value")][:3]
        clean_card.update(title=_text(card.get("title"), 30).upper(), items=items)
        if not items:
            clean_card = {"type": "none"}
    elif ctype == "quote":
        clean_card.update(text=_text(card.get("text") or card.get("title"), 160), author=_text(card.get("author"), 50))
    elif ctype == "big_text":
        clean_card.update(title=_text(card.get("title"), 40).upper(),
                          lines=[_text(x, 40) for x in (card.get("lines") or [])][:3])
    elif ctype == "gauge":
        try:
            v = float(re.sub(r"[^0-9.]", "", str(card.get("value", ""))) or 0)
        except ValueError:
            v = 0
        clean_card.update(value=max(0, min(100, v)), display=_text(card.get("display") or f"{v:g}%", 12),
                          label=_text(card.get("label"), 22))
    elif ctype == "clock":
        clean_card.update(title=_text(card.get("title"), 22).upper(),
                          speed=max(1, min(60, int(re.sub(r"[^0-9]", "", str(card.get("speed", "8"))) or 8))))
    elif ctype == "thermometer":
        try:
            v = float(re.sub(r"[^0-9.]", "", str(card.get("value", ""))) or 50)
        except ValueError:
            v = 50
        clean_card.update(value=max(0, min(100, v)), title=_text(card.get("title"), 16))
    elif ctype == "equation":
        left, right = _prop_name(card.get("left")), _prop_name(card.get("right"))
        clean_card.update(title=_text(card.get("title"), 26).upper(), left=left, right=right,
                          op=_text(card.get("op") or "=", 2), left_label=_text(card.get("left_label"), 18).upper(),
                          right_label=_text(card.get("right_label"), 18).upper())
        if not (left and right):
            clean_card = {"type": "none"}
    elif ctype == "pie":
        try:
            val = float(re.sub(r"[^0-9.]", "", str(card.get("value", ""))) or 0)
        except ValueError:
            val = 0
        clean_card.update(value=max(0.5, min(100, val or 1)), title=_text(card.get("title"), 20).upper(),
                          subtitle=_text(card.get("subtitle"), 40))
    elif ctype == "calendar":
        clean_card.update(title=_text(card.get("title"), 24).upper(), value=_text(card.get("value"), 8).upper(),
                          unit=_text(card.get("unit"), 12).upper())
        if not clean_card["value"]:
            clean_card = {"type": "none"}
    elif ctype == "timeline":
        items = [{"year": _text(i.get("year"), 10), "label": _text(i.get("label"), 22)}
                 for i in (card.get("items") or []) if isinstance(i, dict) and i.get("year")][:5]
        clean_card.update(title=_text(card.get("title"), 26).upper(), items=items)
        if len(items) < 2:
            clean_card = {"type": "none"}
    elif ctype == "bars":
        items = [{"label": _text(i.get("label"), 16), "value": _text(i.get("value"), 14),
                  "display": _text(i.get("display") or i.get("value"), 10)}
                 for i in (card.get("items") or []) if isinstance(i, dict) and i.get("value")][:4]
        clean_card.update(title=_text(card.get("title"), 26).upper(), items=items)
        if len(items) < 2:
            clean_card = {"type": "none"}
    elif ctype == "icon_grid":
        clean_card.update(title=_text(card.get("title"), 26).upper(), subtitle=_text(card.get("subtitle"), 40),
                          icon=_prop_name(card.get("icon")) or "person",
                          total=max(4, min(100, int(re.sub(r"[^0-9]", "", str(card.get("total", "10"))) or 10))),
                          highlight=max(0, min(100, int(re.sub(r"[^0-9]", "", str(card.get("highlight", "1"))) or 1))))
    elif ctype == "pair":
        clean_card.update(title=_text(card.get("title"), 30).upper(),
                          left=_text(card.get("left"), 24).upper(), right=_text(card.get("right"), 24).upper())
    elif ctype == "list":   # words that appear one by one as they're spoken, and get struck through on a word
        items = [{"label": _text(i.get("label"), 20).upper(), "on": _word(i.get("on") or i.get("label")),
                  "strike_on": _word(i.get("strike_on"))}
                 for i in (card.get("items") or []) if isinstance(i, dict) and i.get("label")][:5]
        clean_card.update(title=_text(card.get("title"), 26).upper(), items=items)
        if not items:
            clean_card = {"type": "none"}
    if clean_card.get("type") != "none" and _word(card.get("on")):
        clean_card["on"] = _word(card.get("on"))   # the card slams in on this spoken word

    props = []
    for p in (s.get("props") or [])[:4]:
        if not isinstance(p, dict):
            continue
        name = _prop_name(p.get("name"))
        if not name:
            continue
        item = {"name": name, "slot": _pick(p.get("slot"), SLOTS, "back_right"),
                **({"action": p["action"]} if p.get("action") in ACTIONS else {}),
                **({"state": p["state"]} if p.get("state") in STATES or p.get("state") in OBJECT_STATES else {}),
                **({"expression": p["expression"]} if p.get("expression") in EXPRESSIONS else {}),
                "count": max(1, min(12, int(p.get("count") or 1))) if str(p.get("count") or "1").isdigit() else 1,
                "anim": _pick(p.get("anim"), ANIMS, "pop")}
        if _text(p.get("label"), 26):
            item["label"] = _text(p.get("label"), 26)
        try:
            if p.get("size") is not None:
                item["size"] = round(max(0.3, min(6.0, float(p["size"]))), 2)
        except (TypeError, ValueError):
            pass
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(p.get("cover", ""))):
            item["cover"] = p["cover"]
        if _word(p.get("on")):
            item["on"] = _word(p.get("on"))              # appears exactly when this word is spoken
        if _word(p.get("state_on")):
            item["state_on"] = _word(p.get("state_on"))  # its state change starts on this word
        props.append(item)

    ch = s.get("character") or {}
    eff = s.get("effect")
    effect = None
    if isinstance(eff, dict) and _pick(eff.get("type"), EFFECTS, None):
        effect = {"type": _pick(eff.get("type"), EFFECTS, None)}
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(eff.get("color", ""))):
            effect["color"] = eff["color"]
    elif _pick(eff, EFFECTS, None):
        effect = _pick(eff, EFFECTS, None)

    pop = s.get("popup") or {}
    popup = None
    if isinstance(pop, dict) and _text(pop.get("text"), 24):
        popup = {"text": _text(pop.get("text"), 24), "color": _pick(pop.get("color"), POPUP_COLORS, "red")}
        if _word(pop.get("on")):
            popup["on"] = _word(pop.get("on"))

    symbols = [n for n in (_prop_name(x) for x in (s.get("symbols") or [])[:5]) if n]
    return {
        "narration": _text(s.get("narration"), 400),
        "symbols": symbols,
        "emotion": _pick(s.get("emotion"), EMOTIONS, "calm"),
        "background": _pick(s.get("background"), BACKGROUNDS, "night_city"),
        "shot": _pick(s.get("shot"), SHOTS, "wide"),
        "mood": _pick(s.get("mood"), MOODS, "day"),
        "light": _pick(s.get("light"), LIGHTS, None),
        "label": _text(s.get("label"), 24).upper(),
        "card": clean_card,
        "props": props,
        "character": {"who": _prop_name(ch.get("who")) if ch.get("who") and str(ch.get("who")).lower() != "synaptic" else None,
                      "expression": _pick(ch.get("expression"), EXPRESSIONS, "neutral"),
                      "action": ch.get("action") if ch.get("action") in ACTIONS else None,
                      "state": ch.get("state") if ch.get("state") in STATES else None,
                      "hold": _prop_name(ch.get("hold")) if ch.get("hold") else None,
                      "pose": _pick(ch.get("pose"), POSES, "idle"),
                      "position": _pick(ch.get("position"), POSITIONS, "center")},
        "popup": popup,
        "effect": effect,
        "highlight": [_text(h, 20) for h in (s.get("highlight") or [])][:4],
    }


VISUAL_KEYS = ("background", "mood", "light", "label", "card", "props", "effect", "symbols", "shot")

# --- what the line SAYS must show on screen: light and object states follow the narration ---
OBJECT_STATES = ["glow", "off", "dying", "wilted", "broken", "frozen", "burning", "grow", "shrink", "stretch", "shake", "spin",
                 "flip", "muted", "checked"]
LIGHTS = ["sunny", "normal", "dim", "dark"]
PLANTS = {"crops", "corn_plant", "grass", "tree", "palm_tree", "pine_tree", "flower", "bush", "cactus"}
MENTION = {"crops": r"crops?|wheat|harvests?|farms?|fields?|plants?|food", "corn_plant": r"corn|crops?|plants?",
           "grass": r"grass|plants?", "boat": r"boats?|ships?", "ship": r"ships?|boats?", "sun": r"sun|sunlight",
           "tree": r"trees?|forests?", "earth": r"earth|planet|world", "planet": r"planet|earth|world"}
_RX = {
    "sun_off": r"\bsun\b[^.?!]*\b(dies|died|dead|goes out|went out|burns? out|disappear\w*|vanish\w*|gone|stops?|stopped|switch\w* off|turns? off|explod\w*|broke|breaks)|(without|no) (the )?sun|\b(darkness|pitch black|goes dark|went dark|total dark)",
    "sunny": r"\b(sunlight|sunshine|sunny|sun shines|sun is shining|bright sun|warm sun|daylight)\b",
    "dim": r"\b(dim\w*|fading|fades|getting darker|growing darker|dusk|twilight|colder and darker)\b",
    "broken": r"\b(break|breaks|broke|broken|shatter\w*|crack\w*|smash\w*|collaps\w*|crumbl\w*|split\w*|snap\w*|destroy\w*|crush\w*|sinks?|sank|sunk|wreck\w*)\b",
    "wilted": r"\b(die|dies|died|dying|dead|wilt\w*|wither\w*|rot\w*|fail\w*|starv\w*|shrivel\w*)\b",
    "frozen": r"\b(freez\w*|froze|frozen|ice over|iced over|turns? to ice)\b",
    "burning": r"\b(burn\w*|on fire|flames?|melt\w*|boil\w*|scorch\w*)\b",
    "stretch": r"\b(stretch\w*|spaghetti\w*|taffy|pulled? apart|elongat\w*)\b",
    "grow": r"\b(grows|growing|grew|expand\w*|gets? bigger|swell\w*)\b",   # a change, not just "huge"
    "shrink": r"\b(shrink\w*|shrank|gets? smaller|compress\w*)\b",
    "shake": r"\b(shak\w*|trembl\w*|quake\w*|rumbl\w*|vibrat\w*|wobbl\w*)\b",
    "flip": r"\b(flip\w*|twist\w*|lands? on (its|their|his|her) feet|turns? (itself |themselves )?(over|around)|righting|somersault\w*|mid-?air)\b",
    "spin": r"\b(spin\w*|rotat\w*|twirl\w*|whirl\w*|tilt\w*)\b",
}


def _mentioned(name: str, text: str) -> bool:
    pat = MENTION.get(name) or "|".join(re.escape(w) + "s?" for w in name.split("_") if len(w) > 2)
    return bool(pat) and re.search(rf"\b({pat})\b", text) is not None


# "break the law", "break a record", "crack the code"... are figures of speech: nothing physically breaks
IDIOMS = r"\b(break|breaks|broke|broken|breaking|crack\w*|smash\w*|shatter\w*|split\w*|snap\w*|destroy\w*|crush\w*)\s+(a |an |the |every |all |its |their |your |his |her |this |that |these |those |some |any |no )?(\w+ ){0,2}?(laws?|rules?|records?|habits?|silence|news|promises?|hearts?|ice|codes?|cases?|myths?|barriers?|limits?|expectations?|stereotypes?|traditions?|deals?|bank|spell|mold|mould|world records?)\b"


def _physical(t: str) -> str:
    return re.sub(IDIOMS, " ", t)


def infer_states(scenes: list[dict]) -> None:
    """Make the picture follow the words: sunlight is golden and the sun glows; when the sun goes out the light goes
    dull and the sun stops glowing; things that break are shown breaking, crops that die wilt, frozen things freeze.
    States carry on to the next lines while the same object stays on screen; the light carries on until it changes."""
    light, carried = None, {}
    for sc in scenes:
        t = (sc.get("narration") or "").lower()
        if sc.get("light"):
            light = sc["light"]
        elif re.search(_RX["sun_off"], t):
            light = "dark"
        elif re.search(_RX["dim"], t):
            light = "dim"
        elif re.search(_RX["sunny"], t):
            light = "sunny"
        sc["light"] = light or "normal"
        sc["props"] = [dict(p) for p in sc.get("props") or []]  # lines sharing a visual must not share states
        objs = [p for p in sc["props"] if p["name"] not in CINE_PEOPLE]
        for p in objs:
            if p.get("state"):
                continue
            hit = _mentioned(p["name"], t)
            if p["name"] == "sun":
                p["state"] = {"dark": "off", "dim": "dying", "sunny": "glow"}.get(sc["light"]) or carried.get("sun")
            elif hit and re.search(_RX["broken"], _physical(t)):
                p["state"] = "broken"
            elif hit and p["name"] in PLANTS and re.search(_RX["wilted"], t):
                p["state"] = "wilted"
            elif hit and re.search(_RX["frozen"], t):
                p["state"] = "frozen"
            elif hit and re.search(_RX["burning"], t):
                p["state"] = "burning"
            elif (hit or p is objs[0]) and any(re.search(_RX[k], _physical(t)) for k in ("flip", "stretch", "shake", "spin", "grow", "shrink")):
                p["state"] = next(k for k in ("flip", "stretch", "shake", "spin", "grow", "shrink") if re.search(_RX[k], t))
            else:
                p["state"] = carried.get(p["name"])
                if not p["state"] and p["name"] in PLANTS and sc["light"] == "dark":
                    p["state"] = "dying"
            if not p.get("state"):
                p.pop("state", None)
        carried = {p["name"]: p.get("state") for p in objs if p.get("state")}


def _flatten_visuals(visuals: list) -> list[dict]:
    """visuals[{background, card, ..., lines:[{narration, emotion, character, popup}]}] -> one scene per line."""
    out = []
    for v in visuals:
        if not isinstance(v, dict):
            continue
        lines = [ln for ln in (v.get("lines") or []) if isinstance(ln, dict)] or [{"narration": v.get("narration", "")}]
        for k, ln in enumerate(lines):
            sc = {key: v.get(key) for key in VISUAL_KEYS}
            sc.update({key: ln.get(key) for key in ("narration", "emotion", "character", "popup", "highlight")})
            if ln.get("shot"):
                sc["shot"] = ln["shot"]
            sc["continue"] = k > 0
            out.append(sc)
    return out


_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def normalize_cast(cast) -> dict:
    """Characters the script invents for this story, built from the shared parts (same minimal style)."""
    out = {}
    if not isinstance(cast, dict):
        return out
    for name, d in list(cast.items())[:8]:
        key = re.sub(r"[^a-z_]", "", str(name).lower().replace(" ", "_"))[:24]
        if not key or key == "synaptic" or not isinstance(d, dict):
            continue
        c = {}
        for k in ("color", "legs", "cape", "head_color", "glow"):
            if _COLOR.fullmatch(str(d.get(k, ""))):
                c[k] = d[k]
        if d.get("beard") is True or _COLOR.fullmatch(str(d.get("beard", ""))):
            c["beard"] = d["beard"]
        if d.get("head") in HEADWEAR:
            c["head"] = d["head"]
        if d.get("body") in OUTFITS:
            c["body"] = d["body"]
        if d.get("hold") in ITEMS:
            c["hold"] = d["hold"]
        if d.get("hair") in HAIR:
            c["hair"] = d["hair"]
        if d.get("eyes") == "glow":
            c["eyes"] = "glow"
        if d.get("glasses") is True:
            c["glasses"] = True
        if d.get("child") is True:
            c["scale"] = 0.72
        out[key] = c
    return out


def _obj_key(k) -> str:
    return re.sub(r"[^a-z0-9_]", "", str(k).lower().replace(" ", "_"))[:30]


def normalize_script(script: dict) -> dict:
    script["cast"] = normalize_cast(script.get("cast"))
    objs = script.get("objects") if isinstance(script.get("objects"), dict) else {}
    script["objects"] = {_obj_key(k): str(v)[:200] for k, v in list(objs.items())[:10] if _obj_key(k) and _obj_key(k) not in PROPS and _obj_key(k) not in READY
                         and _obj_key(k) not in LIBRARY}
    _EXTRA_NAMES.clear()
    _EXTRA_NAMES.update(script["cast"].keys())
    _EXTRA_NAMES.update(script["objects"].keys())
    if script.get("visuals"):
        script["scenes"] = _flatten_visuals(script["visuals"])
    raw = [s for s in (script.get("scenes") or []) if isinstance(s, dict)]
    scenes = []
    for i, s in enumerate(raw):
        sc = normalize_scene(s, i)
        if s.get("continue") and scenes:  # keep the previous visual on screen; only the line + reaction change
            for k in VISUAL_KEYS:
                sc[k] = scenes[-1][k]
        scenes.append(sc)
    scenes = [s for s in scenes if s["narration"]]
    # Synaptic is in every video: he always opens and closes it, and is never missing from the whole video
    if scenes:
        for sc in (scenes[0], scenes[-1]):
            if sc["character"]["position"] == "hidden":
                sc["character"]["position"] = "corner"
    # close-ups are pure reaction shots: only a short glowing headline may sit above the face
    for sc in scenes:
        if sc.get("shot") == "closeup" and sc["card"].get("type") not in ("none", "headline"):
            sc["shot"] = "wide"
    for sc in scenes:   # effects follow the words of each line
        t = (sc.get("narration") or "").lower()
        e = sc.get("effect")
        et = e.get("type") if isinstance(e, dict) else e
        if et in EFFECT_NEEDS and not re.search(EFFECT_NEEDS[et], t):
            sc["effect"] = None
        if re.search(SMELL_RX, t):
            sc["effect"] = "smell"
            # "smelled like rotting fish": the fish is a comparison, not something on screen
            m = re.search(r"\b(like|as)\b(.*)", t)
            if m:
                sc["props"] = [p for p in sc.get("props") or [] if not _mentioned(p["name"], m.group(2))]
        elif re.search(STEAM_RX, t) and not sc.get("effect"):
            sc["effect"] = "steam"
    infer_states(scenes)
    script["star"] = _prop_name(script.get("star")) if script.get("star") else None
    if script["star"] is None and script.get("star_object"):
        script["star"] = _prop_name(script["star_object"])
    script["scenes"] = scenes
    script["costume"] = _pick(script.get("costume"), COSTUMES, "none")
    return script


def prune_undrawn(script: dict, drawn: dict) -> dict:
    """Drop references to objects that could not be drawn, so nothing renders as a blank or an emoji."""
    missing = set(script.get("objects", {})) - set(drawn)
    if not missing:
        return script
    # a species that couldn't be drawn falls back to the closest library animal (goldfish -> fish, male_lion -> lion)
    near = {m: next((a for a in sorted(READY, key=len, reverse=True) if len(a) >= 3 and a in m), None) for m in missing}
    for sc in script["scenes"]:
        for p in sc["props"]:
            if near.get(p["name"]):
                p["name"] = near[p["name"]]
    missing = {m for m in missing if not near[m]}
    for sc in script["scenes"]:
        sc["props"] = [p for p in sc["props"] if p["name"] not in missing]
        sc["symbols"] = [x for x in sc.get("symbols", []) if x not in missing]
        c = sc["card"]
        if c.get("type") == "equation" and (c.get("left") in missing or c.get("right") in missing):
            sc["card"] = {"type": "none"}
        if c.get("type") == "icon_grid" and c.get("icon") in missing:
            c["icon"] = "person"
    return script


MAX_SHOT = 2.4  # seconds: a new picture at least this often (viewers swipe if the screen sits still)


def _visual_key(sc: dict) -> str:
    return json.dumps([sc.get("background"), sc.get("card"), [p.get("name") for p in sc.get("props") or []],
                       sc.get("shot")], sort_keys=True, default=str)


def plan_shots(scenes: list[dict], star: str | None = None) -> list[dict]:
    """Split the timeline into shots of at most MAX_SHOT seconds. Each shot is one of:
    base  - the scene as written (place, host, props, card)
    hero  - the scene's main subject huge in the centre, glowing, with light and particles (no host)
    detail - an extreme close-up on the front/top of the subject (a cat's head and front paws, a planet's surface)
    react - a close-up of SYNAPTIC (or the story character) reacting with the line's emotion
    tight - (close-up lines only) an extreme close-up of the same face (eyes and expression fill the screen)
    Consecutive shots are always different kinds, and a new visual always opens on its base shot."""
    shots, prev_kind, prev_key = [], None, None
    hero_runs: dict = {}   # subject -> visuals it already had a close-up in (max 2, so no object is repeated everywhere)
    last_react = -9        # host face close-ups only on big emotional moments, about one every 3 lines
    STRONG = {"shocked", "scared", "excited", "sad", "worried", "angry", "laugh"}
    for i, sc in enumerate(scenes):
        d = sc["end"] - sc["start"]
        n = max(1, math.ceil(d / MAX_SHOT - 0.15))
        key = _visual_key(sc)
        closeup = sc.get("shot") == "closeup"
        subj = ((sc.get("props") or [{}])[0].get("name") if sc.get("props") else None) or ((sc.get("symbols") or [None])[0]) or star
        seen_runs = hero_runs.setdefault(subj, set())
        # close-ups only of what the line actually talks about: no zooming into a speaker on a line about "sound"
        said = re.sub(r"[^a-z ]", " ", sc.get("narration", "").lower())
        named = bool(subj) and any(w[:5] in said for w in re.split(r"[_ ]", str(subj)) if len(w) >= 3)
        has_subject = named and (key in seen_runs or len(seen_runs) < 2)
        # the extreme "detail" crop only when the line is about a part of it; otherwise the whole subject stays in frame
        part = bool(re.search(r"\b(eyes?|head|face|teeth|mouth|fins?|tail|paws?|claws?|skin|scales?|surface|inside|"
                              r"close|tiny|wings?|brain|core|screen|chip)\b", said))
        starred = bool(star) and any(p.get("name") == star for p in sc.get("props") or [])
        # a line that explains with a gauge/list/chart, or has a change keyed to a word, stays on its scene:
        # cutting away would hide the very thing being said (variety comes from camera framing inside it)
        card = sc.get("card") or {}
        explains = card.get("type") not in (None, "none", "headline") or bool(card.get("on")) or \
            any(p.get("on") or p.get("state_on") for p in sc.get("props") or [])
        emo = (sc.get("character") or {}).get("expression")
        can_react = emo in STRONG and i - last_react >= 3
        for j in range(n):
            a, b = sc["start"] + d * j / n, sc["start"] + d * (j + 1) / n
            if explains and not closeup:
                kind = "base"
            elif j == 0 and (key != prev_key or i == 0):
                kind = "hero" if starred and has_subject and i > 0 and prev_kind != "hero" else "base"
            else:
                order = ((["hero", "detail", "base"] if part else ["hero", "base"]) if has_subject else ["base"]) + \
                    (["react"] if can_react else [])
                if closeup:  # a close-up's own shot already is a reaction: cut to the subject or an extreme close-up
                    order = (["hero"] if has_subject else []) + ["tight", "base"]
                kind = next((k for k in order if k != prev_kind), "base")
            if kind == "react":
                last_react, can_react = i, False
            if kind in ("hero", "detail"):
                seen_runs.add(key)
            shots.append({"scene": i, "start": round(a, 3), "end": round(b, 3), "kind": kind})
            prev_kind = kind
        prev_key = key
    return shots


def build_render_spec(script: dict, words: list[dict], durations: list[float], audio: str) -> dict:
    t, scenes = 0.0, []
    for sc, d in zip(script["scenes"], durations):
        scenes.append({**sc, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    def when(word: str, a: float, b: float) -> float | None:
        """Time the trigger word is spoken inside [a, b] (prefix match: 'absorb' matches 'absorbed')."""
        if not word:
            return None
        for w in words:
            if a - 0.05 <= w["start"] <= b:
                ww = re.sub(r"[^a-z0-9%']", "", w["word"].lower())
                if ww and (ww.startswith(word[:6]) or word.startswith(ww[:6])) and min(len(ww), len(word)) >= 2:
                    return round(w["start"], 3)
        return None
    for sc in scenes:   # everything keyed to a spoken word happens exactly on that word
        a, b = sc["start"], sc["end"]
        for p in sc.get("props") or []:
            if p.get("on") and (tw := when(p["on"], a, b)) is not None:
                p["appear_t"] = tw
        card = sc.get("card") or {}
        if card.get("on") and (tw := when(card["on"], a, b)) is not None:
            sc["card"] = {**card, "at": tw}
        for it in (sc.get("card") or {}).get("items") or []:
            if isinstance(it, dict) and it.get("on") is not None:
                it["at"] = when(it.get("on"), a, b)
                it["strike_at"] = when(it.get("strike_on"), a, b)
        pop = sc.get("popup") or {}
        if pop.get("on") and (tw := when(pop["on"], a, b)) is not None:
            sc["popup"] = {**pop, "delay": round(tw - a, 3)}
    since: dict = {}  # when each object's current state began, so animations (breaking, wilting) play once
    for sc in scenes:
        sc["props"] = [dict(p) for p in sc.get("props") or []]
        for p in sc["props"]:
            if p.get("state"):
                key = (p["name"], p["state"])
                trig = when(p.get("state_on"), sc["start"], sc["end"]) if p.get("state_on") else None
                since.setdefault(key, trig if trig is not None else sc["start"])
                p["state_t0"] = since[key]
    star = script.get("star")
    if star:  # the star leads a visual only when its line is about it; otherwise the line's own subject gets the close-up
        for sc in scenes:
            ps = sc.get("props") or []
            k = next((n for n, p in enumerate(ps) if p.get("name") == star), None)
            if k and _mentioned(star, (sc.get("narration") or "").lower()):
                ps.insert(0, ps.pop(k))
    lib = library_for(scenes)
    drawn = script.get("drawn", {}) or {}
    has_art = lambda n: n in lib or n in drawn or n in READY or n in PROPS or n in CINE_PEOPLE or n in _EXTRA_NAMES  # noqa: E731
    for sc in scenes:   # a library-only thing the narration never names is not shown (no blanks, no random pictures)
        sc["props"] = [p for p in sc.get("props") or [] if has_art(p.get("name"))]
        sc["symbols"] = [x for x in sc.get("symbols") or [] if has_art(x)]
    return {"shots": plan_shots(scenes, star), "star": star, "fps": config.FPS, "duration": round(t + 0.6, 3), "costume": script.get("costume", "none"),
            "style": config.STYLE, "captions": config.CAPTIONS, "cast": script.get("cast", {}),
            "objects": {**lib, **drawn},
            "scenes": scenes, "words": words, "audio": audio}


def prompt_catalog() -> str:
    return (f"backgrounds: {', '.join(BACKGROUNDS)}\n"
            f"props (library): {', '.join(PROPS)} (anything else: add it to \"objects\" and it will be drawn; never emoji)\n"
            f"prop slots: {', '.join(SLOTS)}\n"
            f"prop anims: {', '.join(ANIMS)}\n"
            f"character expressions: {', '.join(EXPRESSIONS)}\n"
            f"character poses: {', '.join(POSES)}\n"
            f"character positions: {', '.join(POSITIONS)}\n"
            f"costumes (one per video): {', '.join(COSTUMES)}\n"
            f"ready-made characters: {', '.join(CINE_PEOPLE)}\n"
            + (f"REALISTIC DRAWN LIBRARY (exact animal species, landmarks, people, historic things, places; use one ONLY when "
               f"the narration names that thing, then use the name directly as a prop - no need to add it to \"objects\"): "
               f"{', '.join(sorted(LIBRARY))}\n" if LIBRARY else "") +
            f"ANIMATED ANIMALS (use as props; they walk/run/jump/sit/sleep/fall via \"action\"; \"size\" 0.3-6): {', '.join(ANIMAL_NAMES)}\n"
            f"furniture & home: {', '.join(FURNITURE_NAMES)}\n"
            f"READY-MADE OBJECTS (sky & space, buildings, vehicles, nature, food, everyday; animated; "
            f"\"cover\": \"#hex\" slowly coats it in that colour): {', '.join(OBJECT_NAMES)}\n"
            f"character parts (for new cast members): head: {', '.join(HEADWEAR)}; body: {', '.join(OUTFITS)}; "
            f"hold: {', '.join(ITEMS)}; hair: {', '.join(HAIR)}; also color/legs/cape/head_color as #hex, beard, eyes:\"glow\", glasses, child\n"
            f"character actions: {', '.join(ACTIONS)}\n"
            f"body states (animated): {', '.join(STATES)}\n"
            f"effects: {', '.join(EFFECTS)}\n"
            f"moods: {', '.join(MOODS)}\n"
            f"popup colors: {', '.join(POPUP_COLORS)}\n"
            f"emotions (voice delivery): {', '.join(EMOTIONS)}")
