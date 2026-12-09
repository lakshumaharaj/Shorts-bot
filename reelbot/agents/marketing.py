"""Agent - Marketing Manager (owner, 7 Dec 2026).

Once a day (TEST key, one AI request):
1. our channel's numbers: YouTube views/likes for our shorts when the login allows reading them (today the YouTube
   login is upload-only and the videos are private, so there are no views to read yet: it says so in the brief);
2. what the world is curious about today: Google Trends (US, India) and Wikipedia's most-read articles, plus the
   Reels channel's real Instagram numbers (its data/marketing.json);
3. one AI request turns that into a brief and ready ideas in the channel's format mix
   (1 what-if, 1 rare once-in-history event, 1 how-it-works, 1 animal superpower).
Saved in data/marketing.json; the topic planner (ideation) uses the brief and puts up to 2 of these ideas into the
next videos.

    python -m reelbot.agents.marketing
"""
import json
import sys
from datetime import datetime, timezone

from .. import config

FILE = config.DATA_DIR / "marketing.json"
SISTER_URL = "https://raw.githubusercontent.com/lakshumaharaj/reels-bot/main/data/marketing.json"
MAX_AGE_H = 72
N_IDEAS = 4

PROMPT = """You are the marketing manager of a YouTube Shorts channel: 3D cinematic explainers hosted by SYNAPTIC (a
cartoon guy in a yellow hoodie), for a 13-year-old and a 50-year-old alike, plain everyday words, real checkable
facts. Formats: {formats}

OUR SHORTS AND THEIR NUMBERS: {stats}
OUR SISTER INSTAGRAM CHANNEL (silly what-if questions) - its real numbers and notes: {sister}

WHAT PEOPLE ARE SEARCHING / READING TODAY:
Google Trends US: {g_us}
Google Trends India: {g_in}
Most-read Wikipedia articles yesterday: {wiki}

Do this:
1. What works and what doesn't (from any numbers we have; if there are none, say what to measure).
2. Pick trends that can become a family-safe, fascinating explainer (skip politics, tragedies, deaths, crime,
   celebrities' private lives, anything that could offend).
3. Write {n} video ideas people would actually search and click, riding these trends, in this format mix:
   {mix}. Different subjects.
   3D ONLY: every idea must be fully SHOWABLE with concrete things (objects, animals, people, vehicles, food, money,
   buildings, planets, places); skip abstract or invisible topics (atoms, frequencies, laws, statistics, feelings).

Return ONLY JSON: {{"working": ["..."], "not_working": ["..."], "trend_picks": [{{"trend": "...", "angle": "..."}}],
"ideas": [{{"title": "25-50 char curiosity title", "topic": "...", "format": "<format key>", "hook": "first spoken
line, max 10 words", "hook_card": "1-4 BIG words", "angle": "the surprising twist", "why": "which trend it rides"}}],
"advice": "2-3 sentences for the script writer"}}"""


def _stats(history: list[dict]) -> tuple[list[dict], str]:
    """(rows, note). Reading views needs the YouTube login's read permission (youtube.readonly)."""
    ids = [h["video_id"] for h in history if h.get("video_id")][-40:]
    if not ids:
        return [], "no uploads yet"
    try:
        from ..youtube import _client
        res = _client().videos().list(part="statistics", id=",".join(ids[-50:])).execute()
        by = {v["id"]: v.get("statistics", {}) for v in res.get("items", [])}
        rows = [{"title": h.get("title"), "format": h.get("format"), "views": int(by[h["video_id"]].get("viewCount", 0)),
                 "likes": int(by[h["video_id"]].get("likeCount", 0))} for h in history if h.get("video_id") in by]
        rows.sort(key=lambda r: r["views"], reverse=True)
        return rows, "" if any(r["views"] for r in rows) else "videos are private, so they have no views yet"
    except Exception as e:  # noqa: BLE001
        return [], ("no views: the YouTube login can only upload (re-run scripts/get_youtube_token.py with the "
                    f"youtube.readonly scope to let the marketing manager read them) [{str(e)[:80]}]")


def _sister() -> str:
    try:
        import requests
        d = requests.get(SISTER_URL, timeout=20).json()
        top = [f"{r.get('title')} ({r.get('views')} views)" for r in (d.get("stats") or [])[:5]]
        b = d.get("brief") or {}
        return "; ".join(top + (b.get("working") or [])[:3]) or "(none)"
    except Exception:  # noqa: BLE001
        return "(none)"


def run() -> int:
    from .. import trends
    try:
        history = json.loads(config.HISTORY_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        history = []
    rows, note = _stats(history)
    if note:
        print(f"[marketing] our numbers: {note}")
    tr = trends.collect()
    out = {"date": datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"), "stats": rows[:30], "stats_note": note,
           "trends": tr}
    from ..script_gen import _gemini
    j = lambda xs: "; ".join(xs[:25]) or "(unavailable)"  # noqa: E731
    try:
        brief = _gemini(PROMPT.format(formats="; ".join(f"{k} = {v}" for k, v in config.FORMATS.items()),
                                      stats=json.dumps(rows[:20], ensure_ascii=False) if rows else f"(none: {note})",
                                      sister=_sister(), g_us=j(tr["google_us"]), g_in=j(tr["google_in"]),
                                      wiki=j(tr["wikipedia"]), n=N_IDEAS, mix=", ".join(config.FORMAT_MIX)),
                        0.8, tag="marketing", light=True)
        if isinstance(brief, dict) and brief.get("ideas"):
            out["brief"], out["brief_date"] = brief, out["date"]
            print(f"[marketing] {len(brief['ideas'])} ideas: {[i.get('title') for i in brief['ideas']]}")
    except Exception as e:  # noqa: BLE001 - Google busy: tomorrow's run tries again
        print(f"[marketing] no AI brief today: {str(e)[:160]}")
    old = load()
    if "brief" not in out and old.get("brief"):
        out["brief"], out["brief_date"] = old["brief"], old.get("brief_date") or old.get("date")
    FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    return 0


def load() -> dict:
    try:
        return json.loads(FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def brief_for_planner() -> tuple[str, list[dict]]:
    d = load()
    b, when = d.get("brief") or {}, d.get("brief_date") or d.get("date") or ""
    try:
        age_h = (datetime.now(timezone.utc) - datetime.strptime(when, "%Y%m%d-%H%M%S").replace(
            tzinfo=timezone.utc)).total_seconds() / 3600
    except ValueError:
        return "", []
    if not b or age_h > MAX_AGE_H:
        return "", []
    lines = []
    if b.get("working"):
        lines.append("Works: " + "; ".join(b["working"][:5]))
    if b.get("not_working"):
        lines.append("Does NOT work: " + "; ".join(b["not_working"][:5]))
    if b.get("trend_picks"):
        lines.append("Trends to ride: " + "; ".join(f"{t.get('trend')} -> {t.get('angle')}" for t in b["trend_picks"][:6]))
    if b.get("advice"):
        lines.append("Advice: " + str(b["advice"]))
    ideas = [i for i in b.get("ideas") or [] if isinstance(i, dict) and i.get("title") and i.get("hook")]
    return "\n".join(lines), ideas


if __name__ == "__main__":
    sys.exit(run())
