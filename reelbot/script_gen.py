"""Writes and fact-checks the reel script with Gemini (free tier)."""
import json
import random
import re
import time

import requests

from . import config
from .spec import normalize_script, prompt_catalog

SCHEMA_HINT = """Return ONLY JSON in this exact shape:
{
  "title": "YouTube Shorts title, 40-65 chars, curiosity gap + the key subject, true (no clickbait lies), e.g. 'Australia Lost a War to Emus' or 'What Happens If You Never Sleep?'",
  "topic": "short topic label",
  "category": "the category you used",
  "costume": "one costume from the list that fits the topic (or none)",
  "hooks_considered": ["3 different hook lines you considered; line 1 below must be the strongest"],
  "visuals": [
    {
      "background": "one background from the list",
      "mood": "day | dusk | night",
      "label": "2-3 word section tag, e.g. THE PROBLEM",
      "card": {"type": "headline", "title": "BIG SHORT TEXT, a date/number/name (max 22 chars)", "subtitle": "small line"},
      "props": [{"name": "library prop or ONE emoji", "slot": "back_right", "count": 1, "anim": "pop", "label": "optional sign text, e.g. HORSE SHOE BREWERY"}],
      "effect": null,
      "lines": [
        {
          "narration": "1 short spoken sentence or half-sentence (4-14 words)",
          "emotion": "voice delivery for this line",
          "character": {"expression": "...", "pose": "...", "position": "center"},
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
  {"type": "none"}"""

WRITER_PROMPT = """You write viral, genuinely educational vertical short videos hosted by SYNAPTIC, a friendly
cartoon guy in a yellow hoodie and glasses. The visuals are flat 2D animation built from a fixed library.

Category for this video: {category}
Do NOT repeat or closely resemble any of these previous videos:
{previous}

Audience & depth (very important):
- Aim at curious teens and adults with normal everyday knowledge, the way a fun friend explains it, not a professor.
- Use simple everyday words. No jargon or technical units (no "newtons", "g/cm³", "colloidal", "liquefaction").
  If a science idea is needed, explain it with a familiar comparison ("heavier than a car", "like a sponge").
- Pick topics people can instantly relate to or find surprising. Keep numbers few and easy to picture.
- Not childish either: no baby talk, no talking down. Interesting, a bit witty, and confident.

Story rules (match this proven format exactly):
- LENGTH: the video must run 50-70 seconds when spoken (about 150-190 words at a lively pace).
  Aim for about 60 seconds. Every line must earn its place: cut filler, keep the story moving.
  Balance: not too wordy and not too busy. Usually 6-12 visuals; never a new visual for every line.
- Use as many visuals as the story needs (no fixed number). Start a new visual whenever the story moves to a
  new place, idea, number or moment; keep the same visual while the lines continue that moment.
  Each visual has 1-4 lines. Fast, punchy storyteller tone,
  mostly short past-tense sentences (present tense for science), sometimes split mid-sentence across lines.
- Line 1 = THE HOOK, spoken in the first 2 seconds (max 12 words). It must stop the scroll with a bold
  claim, a shocking number, or a "what would happen if" question that creates a curiosity gap, e.g.
  "In 1814, London was hit by a tidal wave... of beer." / "Australia once lost a war. To birds."
  Never open with "Did you know", "Today we", "Hey guys", "Have you ever", "X can actually...", or slow background.
  Weak: "Walking through a doorway can actually disrupt your short-term memory."
  Strong: "Walking through a door makes your brain delete things. On purpose."
  Write 3 different hooks in "hooks_considered" and use the most surprising, most concrete one as line 1.
  Visual for line 1: label = "PLACE, YEAR" (or the topic), headline card = the exact date or the striking
  number, subtitle = place or short detail; SYNAPTIC looks shocked or excited, with a popup if it fits.
- Keep viewers watching: open a question early and only answer it near the end ("but that's not the
  weirdest part..."), escalate every 2-3 lines, and add a "wait, what?" turn around the middle.
- The final line should land a twist and, if possible, link back to the hook so the video loops nicely.
- Then build the story step by step with section labels like "THE BREWERY", "THE PROBLEM", "THE BURST",
  "THE ARMY", "BATTLE", "THE RESULT", "THE QUOTE", "FACT CHECK". Each headline card carries a concrete
  fact: a date, a number with unit ("1,000,000+ PINTS"), a name, or a punchy phrase ("IT DID NOT GO WELL").
  Put the detail in the subtitle ("22 feet tall, bound with iron hoops").
- Include a "stat" card with the final numbers when the story has them, and a "FACT CHECK" scene that
  separates legend from fact when a popular claim is exaggerated.
- The LAST scene recaps: headline card = the full name of the event/topic, subtitle = the date or one-line
  takeaway; narration lands a twist, irony or lingering image. No "follow for more", no emojis in narration.
- Only use facts that are well established and widely documented. No myths, no invented numbers or quotes.
  If a number is uncertain, say "about" / "reportedly" or leave it out.
- Family-friendly: mention deaths or injuries plainly and respectfully, never graphically (use a "big_text"
  card on the "dark" background with a "spotlight" effect and props like candles for sombre moments).

Voice rules (the narration is read by an expressive voice that follows punctuation and "emotion"):
- Write for the ear: short sentences, natural rhythm, contractions ("it's", "didn't").
- Use punctuation to perform: "!" for excitement, "?" for questions, "..." for a dramatic pause before a reveal,
  commas for small breaths. Split a sentence across lines only at a natural breath point.
- Set "emotion" on EVERY line and vary it with the story: excited/shocked for surprises (higher, faster),
  funny for punchlines, dramatic/mysterious for build-ups (lower, slower), sad for tragedy, calm for explaining.
  Use at least 4 different emotions per video, and "calm" on at most 1 in 4 lines.

Visual rules (use ONLY values from the catalog below):
- Each visual (background + label + card + props) stays on screen for all of its lines; only the narration
  and SYNAPTIC's reaction change line by line.
- Make every visual as good as possible: it should SHOW what is being said (the right place, the objects,
  the numbers), be easy to read at a glance, and add something the narration doesn't (a date, a number,
  a sign, a comparison). Vary backgrounds, card types and props so the video never feels repetitive.
- Give named places a sign: e.g. {{"name": "building", "slot": "back_center", "label": "HORSE SHOE BREWERY"}}.
- Pick backgrounds that match the place; keep the same background for consecutive scenes in one location.
- Most scenes get a "headline" card with the key date / number / name. Use "stat" for 2-3 numbers,
  "quote" only for real quotes, "big_text" for sombre or huge moments (use the "dark" background), "pair" for comparisons.
- Props show what the narration talks about (0-3 per scene). Use count for groups (crowds, animals, soldiers).
  Prefer the library when something similar exists (big_bird for emus/ostriches, soldier for troops,
  person for crowds, building with a label for named places, barrel/vat for containers).
  For things not in the prop library, use ONE emoji character as the name.
- SYNAPTIC reacts to every line: vary expression AND pose a lot (use at least 6 different expressions
  and 6 different poses across the video). Shocked/scared for surprises, laugh/smug for funny bits,
  sad/worried for tragedy, thinking/confused for mysteries, notepad/present/point when explaining.
- Popups: big 1-3 word reactions on the most surprising 3-5 lines. Popups and cards must be TRUE too:
  never put a number or claim in a popup/card that the narration and sources don't support ("WAIT, WHAT?!", "JAMMED", "BOOM", "NOPE").
- Effects only when they fit (flood for floods, rain, snow, explosion, fire_glow, spotlight, sparkles, shake).
- SYNAPTIC is the one constant host of every video: he opens it (the hook), reacts at the key moments and
  closes it. He does NOT need to be in every scene: use position "hidden" for scenes where the visual
  (a big object, a place, supporting characters, a big card) works better on its own. Other people in the story
  (scientists, kings, soldiers, crowds) appear as supporting characters via props: person, soldier, child,
  or a person emoji (e.g. 👨‍🔬 👑 🧑‍🚀 👮). They can change from story to story; SYNAPTIC never does.
- Use position "left"/"right" when big props or supporting characters share the scene.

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
Set "pass" to false only if the core premise of the video is false or misleading."""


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


def _models() -> list[str]:
    global _models_cache
    if _models_cache is None:
        found = _discover_models()
        _models_cache = list(dict.fromkeys(found + config.GEMINI_MODELS))
    return _models_cache


def _gemini(prompt: str, temperature: float) -> dict:
    if not config.GEMINI_API_KEY:
        raise ScriptError("GEMINI_API_KEY is not set (get a free key at aistudio.google.com).")
    last_err = None
    for model in _models()[:6]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
        }
        for attempt in range(3):
            try:
                r = requests.post(url, json=body, timeout=90,
                                  headers={"x-goog-api-key": config.GEMINI_API_KEY})
            except requests.RequestException as e:
                last_err = e
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code in (403, 404) or (r.status_code == 400 and "not supported" in r.text):
                # model retired / not on free tier -> try the next one
                last_err = ScriptError(f"{model}: HTTP {r.status_code} {r.text[:200]}")
                print(f"[script] skipping {last_err}")
                break
            if r.status_code == 400 and "API key" in r.text:
                raise ScriptError(f"Gemini rejected the API key: {r.text[:300]}")
            if r.status_code == 429 and "limit: 0" in r.text:  # not available on free tier
                last_err = ScriptError(f"{model}: no free quota")
                print(f"[script] skipping {last_err}")
                break
            if r.status_code in (429, 500, 502, 503, 504):
                last_err = ScriptError(f"{model}: HTTP {r.status_code} {r.text[:200]}")
                time.sleep(10 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise ScriptError(f"{model}: HTTP {r.status_code} {r.text[:500]}")
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                return _parse_json(text)
            except (KeyError, IndexError, ValueError) as e:
                last_err = ScriptError(f"{model}: bad response {e}: {r.text[:300]}")
                continue
    raise ScriptError(f"Gemini failed: {last_err}")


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


def write_script(previous_titles: list[str], category: str | None = None) -> dict:
    category = category or random.choice(config.CATEGORIES)
    previous = "\n".join(f"- {t}" for t in previous_titles[-80:]) or "- (none yet)"
    for attempt in range(3):
        draft = _validate(_gemini(WRITER_PROMPT.format(
            category=category, previous=previous, catalog=prompt_catalog(), schema=SCHEMA_HINT), 1.0))
        n_words = sum(len(sc["narration"].split()) for sc in draft["scenes"])
        if not (125 <= n_words <= 230) and attempt < 2:
            print(f"[script] draft {attempt + 1} is {n_words} words (target 150-200), rewriting")
            continue
        def _screen(sc):
            bits = [sc["card"].get("title") or sc["card"].get("text") or "", (sc.get("popup") or {}).get("text", "")]
            items = " / ".join(f"{i['label']}: {i['value']}" for i in sc["card"].get("items", []))
            return " | ".join(b for b in bits + [items] if b)
        narration = "\n".join(f"{i}: {sc['narration']}   [on screen: {_screen(sc)}]" for i, sc in enumerate(draft["scenes"]))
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
        draft["category"] = category
        draft["fact_check"] = review.get("verdicts", [])
        print(f"[script] hook: {draft['scenes'][0]['narration']} | {n_words} words")
        return draft
    raise ScriptError("Three drafts in a row failed fact-checking; skipping this run.")
