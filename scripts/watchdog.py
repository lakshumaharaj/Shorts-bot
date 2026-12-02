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


def slot_key(now: datetime) -> tuple[str, datetime]:
    t = now - timedelta(minutes=7)
    start = t.replace(hour=(t.hour // 4) * 4, minute=7, second=0, microsecond=0)
    return start.strftime("%Y%m%d-%H%M"), start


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
    claim = sh("git", "ls-remote", "--heads", "origin", "slotstate").stdout.strip()
    if claim:
        sh("git", "fetch", "-q", "origin", "slotstate")
        try:
            if json.loads(sh("git", "show", "FETCH_HEAD:slot.json").stdout or "{}").get("slot") == key:
                print(f"[watchdog] slot {key}: already being handled (its own tries/retries); not touching it")
                return 0
        except ValueError:
            pass
    repo = os.environ["GITHUB_REPOSITORY"]
    for status in ("in_progress", "queued", "waiting"):
        if sh("gh", "run", "list", "-R", repo, "--workflow", "reels.yml", "--branch", "main", "--status", status,
              "--json", "databaseId", "--jq", ".[].databaseId").stdout.strip():
            print(f"[watchdog] slot {key}: a video run is {status}; not starting another")
            return 0
    r = sh("gh", "workflow", "run", "reels.yml", "-R", repo, "--ref", "main",
           "-f", "upload=true", "-f", "mode=reel", "-f", "slot=true")
    print(f"[watchdog] slot {key}: GitHub never started it - started it now ({r.returncode} {r.stderr.strip()[:200]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
