"""Saves finished work while a video is being made, so a failed run is never wasted.

After each costly step (idea -> approved script -> drawings + voice-over) the result is pushed to the `checkpoint`
branch. If the run then fails (Google busy for too long, quota, a crash), the next run for any slot picks up the
saved work and only does the steps that are left - no requests are spent twice. Cleared once the video is posted.
Only used by real posting runs on main (never tests, never the spare-video run).
"""
import base64
import json
import os
from datetime import datetime, timedelta, timezone

from . import config
from .reserve import fetch_file, push_files

BRANCH = "checkpoint"
MAX_AGE = timedelta(hours=30)   # older saved work is ignored (topic would be stale)


def enabled() -> bool:
    return os.environ.get("GITHUB_REF_NAME", "main") == "main" and bool(os.environ.get("GITHUB_ACTIONS"))


def save(stage: str, **data) -> None:
    if not enabled():
        return
    files = {}
    if data.get("voice_path"):
        files["voice.wav"] = open(data.pop("voice_path"), "rb").read()
    plan = config.DATA_DIR / "plan.json"
    body = {"stage": stage, "saved_at": datetime.now(timezone.utc).isoformat(), **data,
            "plan": plan.read_text() if plan.exists() else None}
    files["checkpoint.json"] = json.dumps(body, ensure_ascii=False).encode()
    if push_files(BRANCH, files, f"checkpoint: {stage}"):
        print(f"[checkpoint] saved after '{stage}' - a failed run continues from here next time")


def _merge_plan(saved: str) -> None:
    """The saved idea batch, merged into the current one: ideas used since then STAY used and ideas already given by
    the marketing manager stay taken (restoring the old copy re-added a topic that was already posted, 8 Dec 2026)."""
    path = config.DATA_DIR / "plan.json"
    try:
        old = json.loads(saved)
    except ValueError:
        return
    try:
        cur = json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        cur = None
    if not cur:
        path.write_text(saved)
        return
    used = {i.get("topic") for i in cur.get("ideas", []) + old.get("ideas", []) if i.get("used")}
    for i in cur.get("ideas", []):
        if i.get("topic") in used and not i.get("used"):
            i["used"] = "merged"
    cur["marketing_taken"] = list(dict.fromkeys((old.get("marketing_taken") or []) + (cur.get("marketing_taken") or [])))
    path.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n")


def load() -> dict | None:
    if not enabled():
        return None
    raw = fetch_file(BRANCH, "checkpoint.json")
    if not raw:
        return None
    try:
        cp = json.loads(raw)
        if datetime.now(timezone.utc) - datetime.fromisoformat(cp["saved_at"]) > MAX_AGE:
            print("[checkpoint] saved work is too old; starting fresh")
            return None
    except (ValueError, KeyError):
        return None
    if cp.get("plan"):
        _merge_plan(cp["plan"])
    if cp.get("stage") == "media":
        voice = fetch_file(BRANCH, "voice.wav")
        if not voice:
            cp["stage"] = "script"   # voice missing: redo voice only
        else:
            cp["voice_bytes"] = base64.b64encode(voice).decode()
    print(f"[checkpoint] continuing the last unfinished video from '{cp.get('stage')}' "
          f"({(cp.get('script') or {}).get('title') or (cp.get('idea') or {}).get('topic', '')})")
    return cp


def info() -> dict | None:
    """The saved work's record (stage, slots it already failed in) without restoring anything."""
    if not enabled():
        return None
    raw = fetch_file(BRANCH, "checkpoint.json")
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def mark_slot_failed() -> int:
    """This saved video used up a slot's tries: note it (the next slot gives it 2 more, then it is dropped)."""
    cp = info()
    if not cp:
        return 0
    cp["slots_failed"] = int(cp.get("slots_failed") or 0) + 1
    files = {"checkpoint.json": json.dumps(cp, ensure_ascii=False).encode()}
    voice = fetch_file(BRANCH, "voice.wav")
    if voice:
        files["voice.wav"] = voice
    push_files(BRANCH, files, f"checkpoint: failed in {cp['slots_failed']} slot(s)")
    return cp["slots_failed"]


def clear() -> None:
    if enabled():
        from .reserve import delete_branch
        delete_branch(BRANCH)
