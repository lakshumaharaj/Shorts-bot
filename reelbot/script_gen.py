"""Writes and fact-checks the reel script with Gemini (free tier)."""
import json
import random
import re
import time

import requests

from . import config

SCHEMA_HINT = """Return ONLY JSON in this exact shape:
{
  "title": "YouTube title, max 70 chars, curiosity-driven, no clickbait lies",
  "topic": "short topic label",
  "category": "the category you used",
  "scenes": [
    {"narration": "1-2 short spoken sentences", "image_prompt": "visual description of this exact moment"}
  ],
  "description": "2-3 sentence YouTube description explaining the facts",
  "tags": ["8-12 lowercase tags"],
  "claims": ["each factual claim made in the narration, one per item"]
}"""

WRITER_PROMPT = """You write viral, genuinely educational vertical short videos in the style of
"what happens if..." / "this is what happens to your body when..." explainer animations.

Category for this video: {category}
Do NOT repeat or closely resemble any of these previous videos:
{previous}

Rules:
- 6 to 8 scenes, total narration 100-140 words (about 35-50 seconds spoken).
- Scene 1 is the hook: a vivid second-person question or scenario that makes people stop scrolling.
- Explain the real mechanism step by step; every scene escalates curiosity.
- Last scene lands a surprising final fact or twist. No "follow for more", no emojis.
- Only use facts that are well established and widely documented. No myths, no invented numbers.
  If a number is uncertain, leave it out.
- Keep it family-friendly: describe injuries or medical events without gore.
- Narration is plain spoken English: no headings, no hashtags, no stage directions.
- image_prompt: describe ONE clear, centered subject for a vertical frame, consistent characters
  across scenes (e.g. "a man in a grey t-shirt"). Never ask for text or letters in the image.

{schema}"""

CHECK_PROMPT = """You are a strict science fact-checker. Review this short-video script.
For each claim decide if it is accurate and well established.

Script JSON:
{script}

Return ONLY JSON:
{{
  "verdicts": [{{"claim": "...", "ok": true, "note": "why / correction"}}],
  "pass": true,
  "fixed_script": <the same script JSON with any inaccurate or exaggerated sentence rewritten to be
                   accurate (keep length and style), or null if nothing needed fixing>
}}
Set "pass" to false only if the core premise of the video is false or misleading."""


class ScriptError(RuntimeError):
    pass


def _gemini(prompt: str, temperature: float) -> dict:
    if not config.GEMINI_API_KEY:
        raise ScriptError("GEMINI_API_KEY is not set (get a free key at aistudio.google.com).")
    last_err = None
    for model in config.GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
        }
        for attempt in range(4):
            try:
                r = requests.post(url, json=body, timeout=120,
                                  headers={"x-goog-api-key": config.GEMINI_API_KEY})
            except requests.RequestException as e:
                last_err = e
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 404:  # model retired -> try the next one
                last_err = ScriptError(f"{model}: not found")
                break
            if r.status_code in (429, 500, 502, 503, 504):
                last_err = ScriptError(f"{model}: HTTP {r.status_code} {r.text[:200]}")
                time.sleep(15 * (attempt + 1))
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
    scenes = [sc for sc in s.get("scenes", []) if sc.get("narration") and sc.get("image_prompt")]
    if not (4 <= len(scenes) <= 10):
        raise ScriptError(f"Bad scene count: {len(scenes)}")
    s["scenes"] = scenes
    s["title"] = (s.get("title") or scenes[0]["narration"])[:90]
    s.setdefault("description", "")
    s.setdefault("tags", [])
    s.setdefault("topic", s["title"])
    return s


def write_script(previous_titles: list[str], category: str | None = None) -> dict:
    category = category or random.choice(config.CATEGORIES)
    previous = "\n".join(f"- {t}" for t in previous_titles[-80:]) or "- (none yet)"
    for attempt in range(3):
        draft = _validate(_gemini(
            WRITER_PROMPT.format(category=category, previous=previous, schema=SCHEMA_HINT), 1.0))
        review = _gemini(CHECK_PROMPT.format(script=json.dumps(draft, ensure_ascii=False)), 0.1)
        if not review.get("pass", False):
            print(f"[script] fact-check rejected draft {attempt + 1}: {draft['title']}")
            continue
        final = review.get("fixed_script") or draft
        final = _validate(final)
        final["category"] = category
        final["fact_check"] = review.get("verdicts", [])
        return final
    raise ScriptError("Three drafts in a row failed fact-checking; skipping this run.")
