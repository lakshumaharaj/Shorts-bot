"""Tells the owner about a missing video through a GitHub issue (GitHub emails / notifies them), with no Claude needed.

  python scripts/notify.py failed /tmp/run.log   -> open (or update) the issue for this slot, with the likely cause
  python scripts/notify.py ok /tmp/run.log       -> close this slot's issue once its video is up
Uses only the standard library and the `gh` CLI that GitHub's runners already have.
"""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def slot_label(now: datetime) -> str:
    """'2:07 AM, 3 Dec' style label of the slot this run belongs to (IST posting time)."""
    t = now - timedelta(minutes=7)
    hrs = [h for h in (2, 8, 14, 20) if h <= t.hour]
    start = t.replace(hour=max(hrs), minute=7, second=0, microsecond=0) if hrs else \
        (t - timedelta(days=1)).replace(hour=20, minute=7, second=0, microsecond=0)
    post = start + timedelta(hours=6)  # run start + 30 min, in IST (+5:30)
    return post.strftime("%-I:%M %p, %-d %b")


def cause(log: str) -> str:
    if "YOUTUBE LOGIN EXPIRED" in log:
        return ("**The YouTube login has expired.** Only you can fix this: create a new refresh token and update the "
                "`YT_REFRESH_TOKEN` secret. The bot can't post until then.")
    if "no spare video available" in log and "429" in log:
        return ("Gemini's daily limit was used up on the main key (and the backup key), and there was no spare video "
                "left. The quota resets at 1:30 PM IST.")
    if "429" in log:
        return "Gemini's daily limit was used up. The bot tries the backup key and the spare video automatically."
    if "503" in log or "busy" in log:
        return "Google's servers were overloaded for a long time. The bot will try again automatically."
    if "quality check" in log:
        return "The video failed the pre-upload quality check, so it was not posted."
    return "Unexpected error - see the log lines below."


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=False).stdout.strip()


def main() -> int:
    mode = sys.argv[1]
    log_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/tmp/run.log")
    log = log_path.read_text(errors="replace") if log_path.exists() else "(the run stopped before the bot started)"
    title = f"Video missing: {slot_label(datetime.now(timezone.utc))} slot"
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    found = gh("issue", "list", "-R", repo, "--state", "open", "--search", f'"{title}" in:title', "--json", "number",
               "--jq", ".[0].number")
    if mode == "ok":
        if found and ("uploaded" in log or "already has its video" in log):
            gh("issue", "close", found, "-R", repo, "-c", "The video for this slot is now up. Closing.")
            print(f"[notify] closed issue #{found}")
        return 0
    run_url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    tail = "\n".join(log.strip().splitlines()[-30:])
    body = (f"{cause(log)}\n\nThe bot retries by itself (backup run ~1h later, watchdog ~2h40m after the slot's start, "
            f"and the spare video). This issue closes itself when the slot gets its video.\n\nRun: {run_url}\n\n"
            f"```\n{tail[-3500:]}\n```")
    if found:
        gh("issue", "comment", found, "-R", repo, "-b", body)
        print(f"[notify] updated issue #{found}")
    else:
        print("[notify] " + gh("issue", "create", "-R", repo, "-t", title, "-b", body))
    return 0


if __name__ == "__main__":
    sys.exit(main())
