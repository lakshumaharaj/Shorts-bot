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
      "symbols": ["2-4 icons (library props or emoji) that fill empty space and match the idea, e.g. ⚙️ 📐 🔬 for engineering"],
      "lines": [
        {
          "narration": "1 short spoken sentence (6-14 words), one idea",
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
  {"type": "pie", "value": 1, "title": "TINY CHANCE", "subtitle": "in your lifetime"}   (value = percent 0-100)
  {"type": "calendar", "title": "ABOUT ONCE EVERY", "value": "100M", "unit": "YEARS"}
  {"type": "timeline", "title": "CLOSE CALLS", "items": [{"year": "1908", "label": "Tunguska"}, {"year": "2013", "label": "Chelyabinsk"}]}
  {"type": "bars", "title": "SIZE", "items": [{"label": "Car", "value": "4", "display": "4 m"}, {"label": "Asteroid", "value": "20", "display": "20 m"}]}
  {"type": "equation", "title": "ONE BLOCK", "left": "stone_block", "left_label": "2.5 TONS", "op": "=", "right": "🚙", "right_label": "AN SUV"}
  {"type": "icon_grid", "title": "OUT OF 100 PEOPLE", "icon": "🧍", "total": 100, "highlight": 3, "subtitle": "would notice"}
  {"type": "none"}"""

WRITER_PROMPT = """You write viral, genuinely educational vertical explainer videos hosted by SYNAPTIC, a friendly
cartoon guy in a yellow hoodie and glasses. Visuals are flat 2D animation built from a fixed library.

Theme for this video: {category}
Do NOT repeat or closely resemble any of these previous videos:
{previous}

1) PICK A BIG QUESTION PEOPLE ACTUALLY WONDER ABOUT (most important):
- A broad, relatable question that millions of people have asked themselves, e.g.
  "What would happen if an asteroid hit Earth?", "Why do we need to sleep?", "How were the pyramids built?",
  "What's inside a black hole?", "Why does spicy food burn?", "What if the Moon disappeared?",
  "How did people tell time before clocks?", "Why did the dinosaurs die out?", "What happens when you die... of old age?",
  "How deep can humans dig?", "Why is the ocean salty?", "Who invented money?".
- NOT a narrow lab curiosity or trivia only a scientist cares about (bad: "why microwaved water explodes",
  "Prince Rupert's drops", "a shrimp that snaps"). If a normal person wouldn't type it into Google, pick again.
- Audience: curious teens and adults. Simple everyday words, no jargon or technical units; explain ideas with
  familiar comparisons. Not childish either: smart, a bit witty, confident.

2) STRUCTURE (an explainer people watch to the end):
- Line 1 = THE HOOK (max 12 words, first 2 seconds): ask the big question or make a bold promise that creates a
  curiosity gap. e.g. "What would happen if an asteroid hit Earth?" / "You've been sleeping wrong. Here's why."
  Never open with "Did you know", "Today we", "Hey guys". Write 3 hooks in "hooks_considered", use the best.
- Line 2-3 = THE OPEN LOOP: promise an answer that is surprising, and hold it back for the end
  ("...and the answer depends on one thing." / "but the real reason is not what you think").
- MIDDLE = explain step by step, ONE idea at a time, like a good teacher talking to a friend: each line follows
  from the last ("so...", "but...", "which means...", "and that's where it gets interesting").
  Build from small to big (a small case -> a bigger case -> the biggest case), or cause -> effect -> consequence.
  Use 1-2 real examples or moments from history with a place and year, and 1-3 numbers that are easy to picture.
- Around 2/3 of the way: a twist or "wait, what?" moment that raises the stakes.
- ENDING = the payoff: finally answer the hook's question clearly and satisfyingly, then a short memorable last
  line (ideally echoing the hook so the video loops). No "follow for more".
- Facts: only well-established, widely documented facts. No myths, no invented numbers or quotes; say "about" when
  a number is approximate. Family-friendly; mention deaths respectfully, never graphically.

3) PACE & LENGTH:
- No hurry. Calm, clear storytelling with room to breathe, the way the best explainer channels talk.
  Short sentences (mostly 6-14 words). One idea per line. Let important points land.
- The video runs 50-70 seconds spoken: about 130-170 words. Fewer ideas explained well beats many ideas rushed.

4) VOICE (an expressive narrator follows punctuation and "emotion"):
- Write for the ear: natural rhythm, contractions. "?" for questions, "..." before a reveal, "!" for real surprises.
- Set "emotion" on every line: calm/warm for explaining, mysterious or dramatic for build-ups, excited or shocked
  for reveals, funny for a light moment, sad for tragedy. Vary it with the story (at least 4 different emotions).

5) VISUALS (use ONLY values from the catalog below) - make them creative and explanatory:
- Each visual (background + label + card + props + effect) stays on screen for its 1-4 lines; start a new visual
  when the story moves to a new idea, place, number or moment. Usually 8-14 visuals.
- Show, don't decorate: every visual must SHOW what is being said, like an infographic. Use the explainer tools:
  * "label" = a small info tag at the top, e.g. "CHELYABINSK 2013 · ~20 M", "A FEW HUNDRED METERS", "YEARS OF WARNING".
    Use it on most visuals; it is how numbers and places appear on screen.
  * cards: "pie" for odds/shares, "calendar" for "once every X years"/dates, "timeline" for history in order,
    "bars" for size/amount comparisons, "icon_grid" for "X out of Y", "stat" for 2-3 key numbers,
    "quote" for real quotes, "big_text" for one huge moment, "headline" sparingly (key date/name), "none" often.
  * props with motion: meteor "fly_in", satellite "orbit", things that "rise"/"fall"/"grow"/"zoom_in"/"march";
    earth/asteroid/planet/sun/moon in "deep_space"; buildings, people, animals, objects, or ANY single emoji.
  * effects: "shockwave" for blasts/sound/impacts, "impact" for a big hit, flood, rain, snow, fire_glow, sparkles.
- SYNAPTIC hosts: he opens the video (asks the hook on screen) and closes it (delivers the payoff), and can pop in
  at the twist. In the middle, most visuals are full-screen explainer scenes with SYNAPTIC "hidden" (or small in
  "corner" reacting). When he is on screen, his expression and pose match the line.
- Backgrounds must match the place AND era (ancient Egypt/Rome/Greece -> "ancient" or "desert", medieval ->
  "castle", Victorian streets -> "old_town", modern cities -> "city", space -> "deep_space"/"space").
- When SYNAPTIC is hidden, the props become large and fill the frame, so give those scenes 1-3 strong props.
- NO EMPTY SPACE: every visual uses "symbols" (2-4 icons) that fill the empty sky/space with things related to the
  line, e.g. "physics and engineering" -> ["⚙️", "📐", "🧲", "🏗️"]; "paid workers" -> ["bread", "coins", "🍺"];
  "slavery myth" -> ["⛓️", "❌"]. Symbols are shown automatically where there is room.
- BE SPECIFIC AND REALISTIC, never generic: show the actual thing being described. Use specific characters
  (worker with tools, worker_pull pulling ropes, pharaoh, king, scientist, farmer, soldier) instead of plain
  "person" silhouettes, and specific objects (stone_block, sledge, rope, hammer, chisel, gear, bread, coins...).
  E.g. "workers dragged blocks on wooden sledges" -> props: sledge (center) + worker_pull x2 + rope, not a shadow.
- Show comparisons visually with an "equation" card ("a block weighed as much as an SUV" -> stone_block = 🚙).
- Objects are drawn BIG; never rely on a tiny far-away object to carry the meaning.
- Give named places a sign: {{"name": "building", "slot": "back_center", "label": "HORSE SHOE BREWERY"}}.
- Other people in the story appear as supporting characters via props (person, soldier, child, or a person emoji).
- Popups (1-3 words) only on 2-4 big reveal moments. Cards, labels and popups must be TRUE (fact-checked too).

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


def write_script(previous_titles: list[str], category: str | None = None) -> dict:
    category = category or random.choice(config.CATEGORIES)
    previous = "\n".join(f"- {t}" for t in previous_titles[-80:]) or "- (none yet)"
    for attempt in range(3):
        draft = _validate(_gemini(WRITER_PROMPT.format(
            category=category, previous=previous, catalog=prompt_catalog(), schema=SCHEMA_HINT), 1.0))
        n_words = sum(len(sc["narration"].split()) for sc in draft["scenes"])
        if not (110 <= n_words <= 200) and attempt < 2:
            print(f"[script] draft {attempt + 1} is {n_words} words (target 130-170), rewriting")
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
        draft["category"] = category
        draft["fact_check"] = review.get("verdicts", [])
        print(f"[script] hook: {draft['scenes'][0]['narration']} | {n_words} words")
        return draft
    raise ScriptError("Three drafts in a row failed fact-checking; skipping this run.")
