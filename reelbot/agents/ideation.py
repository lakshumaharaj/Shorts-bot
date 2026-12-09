"""Agent 1 - Topic & Hook (ideation).

plan_batch(): one AI call plans 4 distinct ideas (one per daily slot): different themes and formats, none close to
any earlier video. The batch is saved in data/plan.json and each slot run takes the next unused idea.
write(): turns one idea into the full structured script (hook, lines with visual cues, music mood), within the
pacing and word limits. rewrite(): applies the audit agent's targeted notes.
"""
import difflib
import json
import re
from datetime import datetime, timezone

from .. import config
from ..script_gen import (SCHEMA_HINT, WRITER_PROMPT, ScriptError, _gemini, _validate, lessons)
from ..spec import prompt_catalog

PLAN_FILE = config.DATA_DIR / "plan.json"
BATCH = 4   # one idea per daily slot (4 a day)

BATCH_PROMPT = """You are the head of ideas for a hit animated YouTube Shorts channel (3D cinematic explainers hosted
by SYNAPTIC, a cartoon guy in a yellow hoodie). Plan the next {n} videos.

Rules:
- Each is something people genuinely search and click on YouTube: a 13-year-old and a 50-year-old would both watch it.
  Not niche, not childish, not "high IQ": plain everyday words only (the GPS video was too technical).
- Real, checkable facts only; awareness topics must be genuinely useful.
- All {n} must be clearly different: different themes and different formats; no two about the same subject.
- None may repeat or closely resemble these earlier videos:
{previous}
- Themes to spread across: {themes}
- Formats, use EXACTLY this mix in this order: {mix}
  where: {formats}
- 3D ONLY (owner, 9 Dec 2026): every line becomes a 3D scene built from REAL, CONCRETE things. Pick topics whose
  whole story can be SHOWN with objects, animals, people, vehicles, food, money, buildings, planets and places
  (size comparisons, what-ifs with things, how a machine/animal/body part works). Skip topics that are mostly
  abstract or invisible ideas (atoms, electrons, frequencies, laws, statistics, feelings, history with no objects).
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


_STOP = set("""a an the of to in on at for by with from and or but is are was were be been it its this that these those
what if how why who when where which would could can you your we our they their he his she her i my me do does did
ever every all any no not never just really actually happen happens happened day days year years world earth
there here than then into out up down over under about after before one two first last new old most more
has have had inside outside made make makes making get gets got""".split())


def _keywords(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", str(text).lower()):
        if w in _STOP or len(w) < 3 and not w.isdigit():
            continue
        out.add(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


def same_topic(a: str, b: str) -> bool:
    """Same subject, even reworded: "Driver Licenses Disappeared" ~ "Driver Licenses Vanished Tomorrow",
    "12-Cent Spite Buy That Built an Empire" ~ "How a 12-Cent Insult Built a Trillion-Dollar Empire"."""
    if not a or not b:
        return False
    if _similar(a, b) >= 0.72:
        return True
    wa, wb = _keywords(a), _keywords(b)
    shared = wa & wb
    return len(shared) >= 2 and len(shared) / max(1, min(len(wa), len(wb))) >= 0.5


def is_duplicate(title: str, previous: list[str], limit: float = 0.72) -> bool:
    return any(same_topic(title, p) for p in previous if p)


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
    prompt = BATCH_PROMPT.format(n=BATCH, previous=prev, themes="; ".join(config.CATEGORIES),
                                 formats="; ".join(f"{k} = {v}" for k, v in config.FORMATS.items()),
                                 mix=", ".join(config.FORMAT_MIX))
    try:
        from .marketing import brief_for_planner
        mk, _ = brief_for_planner()
    except Exception:  # noqa: BLE001
        mk = ""
    if mk:
        prompt += "\n\nTHE MARKETING MANAGER'S BRIEF (today's trends + what works; follow it):\n" + mk
    res = _gemini(prompt, 1.0, tag="ideas", light=True)
    ideas, seen = [], list(previous_titles)
    for it in (res.get("ideas") or []) if isinstance(res, dict) else []:
        if not isinstance(it, dict) or not it.get("topic") or not it.get("hook"):
            continue
        name = str(it.get("title") or it["topic"])
        if is_duplicate(name, seen) or is_duplicate(str(it["topic"]), seen):
            print(f"[ideas] dropped (too close to an earlier video): {name}")
            continue
        it["format"] = it.get("format") if it.get("format") in config.FORMATS else \
            config.FORMAT_MIX[len(ideas) % len(config.FORMAT_MIX)]
        it["hook"] = " ".join(str(it["hook"]).split()[:12])
        it["hook_card"] = " ".join(str(it.get("hook_card") or "").split()[:4]).upper()
        ideas.append(it)
        seen.append(name)
    print(f"[ideas] planned {len(ideas)} ideas: {[i.get('title') or i['topic'] for i in ideas]}")
    return ideas


def next_idea(previous_titles: list[str]) -> dict:
    """The next unused idea from the current batch; plans a new batch of 6 when it runs out."""
    plan = load_plan()
    _add_marketing_ideas(plan, previous_titles)
    fresh = [i for i in plan.get("ideas", []) if not i.get("used")
             and not is_duplicate(str(i.get("title") or i.get("topic")), previous_titles)]
    if not fresh:
        ideas = plan_batch(previous_titles)
        if not ideas:
            raise ScriptError("ideation produced no usable ideas")
        plan = {"created": datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"), "ideas": ideas,
                "marketing_taken": plan.get("marketing_taken", [])}
        fresh = ideas
    idea = fresh[0]
    idea["used"] = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    save_plan(plan)
    return idea


def _add_marketing_ideas(plan: dict, previous_titles: list[str]) -> int:
    """Up to 2 of the Marketing Manager's ready ideas a day (built on today's trends) go to the front of the plan,
    each only once ever (plan["marketing_taken"]). No AI request is spent on this."""
    try:
        from .marketing import brief_for_planner
        _, mk_ideas = brief_for_planner()
    except Exception:  # noqa: BLE001
        return 0
    taken = plan.setdefault("marketing_taken", [])
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    if sum(1 for t in plan.get("marketing_days", []) if t == today) >= 2:
        return 0
    have = [str(i.get("title") or i.get("topic")) for i in plan.get("ideas", [])] + taken
    for m in mk_ideas:
        title = str(m.get("title", "")).strip()
        if m.get("format") not in config.FORMATS or not title or is_duplicate(title, have + previous_titles):
            continue
        idea = {"topic": m.get("topic") or title, "title": title, "theme": m.get("why", ""), "format": m["format"],
                "hook": " ".join(str(m["hook"]).split()[:12]),
                "hook_card": " ".join(str(m.get("hook_card") or "").split()[:4]).upper(),
                "angle": m.get("angle") or m.get("why", ""), "source": "marketing"}
        plan["ideas"] = [idea] + plan.get("ideas", [])
        taken.append(title)
        plan.setdefault("marketing_days", []).append(today)
        plan["marketing_days"] = plan["marketing_days"][-20:]
        print(f"[ideas] added an idea from the marketing manager: {title}")
        return 1   # one per video: at most 2 a day (the day's format mix still holds for the rest)
    return 0


# formats that no longer exist (e.g. saved in an older idea batch) map to the closest current one
OLD_FORMATS = {"science": "how_it_works", "why": "how_it_works", "myth": "how_it_works", "history": "rare_history",
               "how_it_was": "rare_history", "what_happens": "what_if", "survive": "what_if", "versus": "animal_power"}


def _format(idea: dict) -> str:
    f = idea.get("format")
    f = f if f in config.FORMATS else OLD_FORMATS.get(f, next(iter(config.FORMATS)))
    idea["format"] = f if f in config.FORMATS else next(iter(config.FORMATS))
    return idea["format"]


def _brief(idea: dict) -> str:
    return (f"{idea.get('theme', '')}\nTOPIC (decided): {idea['topic']}\nANGLE: {idea.get('angle', '')}\n"
            f"LINE 1 / HOOK (use it, you may polish a word): {idea['hook']}\n"
            f"HOOK CARD on screen (1-4 words): {idea.get('hook_card', '')}")


def _words(draft: dict) -> int:
    return sum(len(sc["narration"].split()) for sc in draft["scenes"])


def write(idea: dict, previous_titles: list[str]) -> dict:
    prev = "\n".join(f"- {t}" for t in previous_titles[-80:]) or "- (none yet)"
    draft = _validate(_gemini(WRITER_PROMPT.format(
        category=_brief(idea), previous=prev, format=config.FORMATS[_format(idea)], catalog=prompt_catalog(),
        schema=SCHEMA_HINT) + "\n\nRULES LEARNED FROM THE CHANNEL OWNER (follow every one):\n" + lessons(), 1.0))
    # no separate length request: if the draft is too short/long, the audit sends it back with the other notes
    draft["category"], draft["format"], draft["idea"] = idea.get("theme", ""), idea["format"], idea
    return draft


def _core(d: dict) -> dict:
    return {k: d[k] for k in ("title", "star", "scenes", "cast", "objects", "costume", "description", "tags", "claims",
                              "music") if k in d}


def rewrite(draft: dict, notes: list[str]) -> dict:
    new = _validate(_gemini(REWRITE_PROMPT.format(notes="\n".join(f"- {n}" for n in notes),
                                                  script=json.dumps(_core(draft), ensure_ascii=False),
                                                  catalog=prompt_catalog()) + "\n\nRULES LEARNED FROM THE CHANNEL OWNER:\n" + lessons(), 0.6))
    for k in ("category", "format", "idea"):
        new[k] = draft.get(k)
    return new
