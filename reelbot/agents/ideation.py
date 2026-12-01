"""Agent 1 - Topic & Hook (ideation).

plan_batch(): one AI call plans 6 distinct ideas (one per daily slot): different themes and formats, none close to
any earlier video. The batch is saved in data/plan.json and each slot run takes the next unused idea.
write(): turns one idea into the full structured script (hook, lines with visual cues, music mood), within the
pacing and word limits. rewrite(): applies the audit agent's targeted notes.
"""
import difflib
import json
import re
from datetime import datetime, timezone

from .. import config
from ..script_gen import (SCHEMA_HINT, WRITER_PROMPT, LENGTH_PROMPT, ScriptError, _gemini, _validate)
from ..spec import prompt_catalog

PLAN_FILE = config.DATA_DIR / "plan.json"
BATCH = 6

BATCH_PROMPT = """You are the head of ideas for a hit animated YouTube Shorts channel (2D cinematic explainers hosted
by SYNAPTIC, a cartoon guy in a yellow hoodie). Plan the next {n} videos.

Rules:
- REAL KNOWLEDGE ONLY: each video teaches something true and genuinely useful or fascinating about how the world
  works - science, the body, space, Earth, nature, history, inventions, everyday technology. The viewer should walk
  away knowing something real. Basic level of understanding: anyone aged 13-50 follows it, no jargon.
- NO silly, absurd or impossible hypotheticals (no "what if Earth was a cube", "what if the Moon vanished",
  "could you survive being buried alive", "cat the size of an elephant"), no gimmicks, no clickbait.
  Good: "Why is the sky blue?", "How do vaccines train your body?", "How did the Romans build roads that last
  2,000 years?", "What happens to your body when you don't sleep?", "Why does ice float?", "How do planes stay up?".
- It must still be something a 13-year-old and a 50-year-old would both click: big, clear, curious.
- All {n} must be clearly different: different themes and different formats; no two about the same subject.
- None may repeat or closely resemble these earlier videos:
{previous}
- Themes to spread across: {themes}
- Formats (use each at most once): {formats}
- "hook": the spoken first line, max 10 words, drops the viewer into the most surprising moment or the question.
- "hook_card": the same idea in 1-4 BIG words for the screen (readable in 1 second).
- "angle": in one sentence, the surprising angle/twist that makes this better than a normal explainer.

Return ONLY JSON: {{"ideas": [{{"topic": "...", "theme": "...", "format": "<format key>", "hook": "...",
"hook_card": "...", "angle": "...", "title": "25-50 char curiosity title"}}]}}"""

REWRITE_PROMPT = """You wrote this short-video script. The script auditor sent these notes. Fix EXACTLY these
problems and keep everything else (topic, hook, story, visuals, JSON shape). Keep 100-125 narration words in total,
5-13 words per line.

Auditor notes:
{notes}

Script JSON:
{script}

Catalog:
{catalog}

Return ONLY the full revised script JSON (same keys, with "scenes")."""


def _similar(a: str, b: str) -> float:
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower())  # noqa: E731
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def is_duplicate(title: str, previous: list[str], limit: float = 0.72) -> bool:
    return any(_similar(title, p) >= limit for p in previous if p)


def load_plan() -> dict:
    try:
        return json.loads(PLAN_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {"ideas": []}


def save_plan(plan: dict) -> None:
    config.DATA_DIR.mkdir(exist_ok=True)
    PLAN_FILE.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")


def plan_batch(previous_titles: list[str]) -> list[dict]:
    prev = "\n".join(f"- {t}" for t in previous_titles[-80:]) or "- (none yet)"
    res = _gemini(BATCH_PROMPT.format(n=BATCH, previous=prev, themes="; ".join(config.CATEGORIES),
                                      formats="; ".join(f"{k} = {v}" for k, v in config.FORMATS.items())), 1.0,
                  tag="ideas")
    ideas, seen = [], list(previous_titles)
    for it in (res.get("ideas") or []) if isinstance(res, dict) else []:
        if not isinstance(it, dict) or not it.get("topic") or not it.get("hook"):
            continue
        name = str(it.get("title") or it["topic"])
        if is_duplicate(name, seen) or is_duplicate(str(it["topic"]), seen):
            print(f"[ideas] dropped (too close to an earlier video): {name}")
            continue
        it["format"] = it.get("format") if it.get("format") in config.FORMATS else next(iter(config.FORMATS))
        it["hook"] = " ".join(str(it["hook"]).split()[:12])
        it["hook_card"] = " ".join(str(it.get("hook_card") or "").split()[:4]).upper()
        ideas.append(it)
        seen.append(name)
    print(f"[ideas] planned {len(ideas)} ideas: {[i.get('title') or i['topic'] for i in ideas]}")
    return ideas


def next_idea(previous_titles: list[str]) -> dict:
    """The next unused idea from the current batch; plans a new batch of 6 when it runs out."""
    plan = load_plan()
    fresh = [i for i in plan.get("ideas", []) if not i.get("used")
             and not is_duplicate(str(i.get("title") or i.get("topic")), previous_titles)]
    if not fresh:
        ideas = plan_batch(previous_titles)
        if not ideas:
            raise ScriptError("ideation produced no usable ideas")
        plan = {"created": datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"), "ideas": ideas}
        fresh = ideas
    idea = fresh[0]
    idea["used"] = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    save_plan(plan)
    return idea


def _brief(idea: dict) -> str:
    return (f"{idea.get('theme', '')}\nTOPIC (decided): {idea['topic']}\nANGLE: {idea.get('angle', '')}\n"
            f"LINE 1 / HOOK (use it, you may polish a word): {idea['hook']}\n"
            f"HOOK CARD on screen (1-4 words): {idea.get('hook_card', '')}")


def _words(draft: dict) -> int:
    return sum(len(sc["narration"].split()) for sc in draft["scenes"])


def write(idea: dict, previous_titles: list[str]) -> dict:
    prev = "\n".join(f"- {t}" for t in previous_titles[-80:]) or "- (none yet)"
    draft = _validate(_gemini(WRITER_PROMPT.format(
        category=_brief(idea), previous=prev, format=config.FORMATS[idea["format"]], catalog=prompt_catalog(),
        schema=SCHEMA_HINT), 1.0))
    n = _words(draft)
    if not (92 <= n <= 135):  # one cheap length fix keeps the idea
        print(f"[ideas] draft is {n} words (target 100-125), adjusting length")
        try:
            draft = _validate(_gemini(LENGTH_PROMPT.format(
                n=n, script=json.dumps(_core(draft), ensure_ascii=False), catalog=prompt_catalog()), 0.7))
        except (ScriptError, ValueError, KeyError) as e:
            print(f"[ideas] length fix failed: {e}")
    draft["category"], draft["format"], draft["idea"] = idea.get("theme", ""), idea["format"], idea
    return draft


def _core(d: dict) -> dict:
    return {k: d[k] for k in ("title", "star", "scenes", "cast", "objects", "costume", "description", "tags", "claims",
                              "music") if k in d}


def rewrite(draft: dict, notes: list[str]) -> dict:
    new = _validate(_gemini(REWRITE_PROMPT.format(notes="\n".join(f"- {n}" for n in notes),
                                                  script=json.dumps(_core(draft), ensure_ascii=False),
                                                  catalog=prompt_catalog()), 0.6))
    for k in ("category", "format", "idea"):
        new[k] = draft.get(k)
    return new
