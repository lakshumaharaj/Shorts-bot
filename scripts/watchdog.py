"""45 minutes after each slot's start: if GitHub never started that slot's video, start it now.

Never touches a slot that is already being handled (claimed), already has its video, or has a run going - so it can
never push a waiting 22-min retry out of the queue. Uses only the standard library + the `gh` CLI on GitHub's runners.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


SLOT_HOURS = (2, 8, 14, 20)   # UTC, same as reelbot/main.py (4 shorts a day)


def slot_key(now: datetime) -> tuple[str, datetime]:
    t = now - timedelta(minutes=7)
    hrs = [h for h in SLOT_HOURS if h <= t.hour]
    base = t.replace(hour=max(hrs), minute=7, second=0, microsecond=0) if hrs else \
        (t - timedelta(days=1)).replace(hour=max(SLOT_HOURS), minute=7, second=0, microsecond=0)
    return base.strftime("%Y%m%d-%H%M"), base


def has_video(history: list, start: datetime) -> bool:
    for h in history:
        try:
            t = datetime.strptime(h["date"], "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        if h.get("video_id") and t >= start - timedelta(minutes=5):
            return True
    return False


def sh(*a) -> subprocess.CompletedProcess:
    return subprocess.run(list(a), capture_output=True, text=True)


def main() -> int:
    key, start = slot_key(datetime.now(timezone.utc))
    history = json.loads(Path("data/history.json").read_text()) if Path("data/history.json").exists() else []
    if has_video(history, start):
        print(f"[watchdog] slot {key}: video is up")
        return 0
    state = {}
    if sh("git", "ls-remote", "--heads", "origin", "slotstate").stdout.strip():
        sh("git", "fetch", "-q", "origin", "slotstate")
        try:
            state = json.loads(sh("git", "show", "FETCH_HEAD:slot.json").stdout or "{}")
        except ValueError:
            state = {}
    claimed = state.get("slot") == key
    if claimed and state.get("closed"):
        print(f"[watchdog] slot {key}: its tries ended ({state['closed']}); not touching it")
        return 0
    repo = os.environ["GITHUB_REPOSITORY"]
    for status in ("in_progress", "queued", "waiting", "requested", "pending"):
        if sh("gh", "run", "list", "-R", repo, "--workflow", "reels.yml", "--branch", "main", "--status", status,
              "--json", "databaseId", "--jq", ".[].databaseId").stdout.strip():
            print(f"[watchdog] slot {key}: a video run is {status}; not starting another")
            return 0
    extra = ["-f", "retry=1"] if claimed else []   # claimed but nothing running and never ended: its run died
    r = sh("gh", "workflow", "run", "reels.yml", "-R", repo, "--ref", "main",
           "-f", "upload=true", "-f", "mode=reel", "-f", "slot=true", *extra)
    why = "its run died before finishing (runner lost/cancelled)" if claimed else "GitHub never started it"
    print(f"[watchdog] slot {key}: {why} - started it now ({r.returncode} {r.stderr.strip()[:200]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
