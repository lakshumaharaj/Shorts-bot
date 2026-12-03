"""After a failed slot run: if Google was only busy, wait 22 minutes and start the same video again (at most twice).

Reads output/fail.json written by reelbot.main. Uses the `gh` CLI and GITHUB_TOKEN that GitHub provides.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

WAIT_MIN = 22


def main() -> int:
    f = Path("output/fail.json")
    done = int(os.environ.get("RETRY") or 0)
    if f.exists():
        info = json.loads(f.read_text())
    else:   # the step was cut off (e.g. its time limit) before the bot could say why: treat as busy
        print("[retry] no failure record (the step was cut off); treating it as Google being busy")
        info = {"reason": "cut off", "retry": done, "again": done < 2}
    if not info.get("again"):
        print(f"[retry] not retrying ({info.get('reason')}, retry {info.get('retry')}); leaving this slot")
        if not f.exists() and os.environ.get("SPARE") != "true":
            # the step was cut off, so the bot couldn't note it: mark the saved video as having used up this slot
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
            from reelbot import checkpoint
            n_slots = checkpoint.mark_slot_failed()
            from reelbot.main import _close_slot
            _close_slot("left after its tries (cut off)")
            if n_slots:
                print(f"[retry] the saved video has now used up {n_slots} slot(s); the next slot continues it"
                      + (" (last chance, then a spare short)" if n_slots >= 1 else ""))
        return 0
    n = int(info.get("retry", 0)) + 1
    if os.environ.get("SPARE") == "true":   # the spare short must finish inside 12:15-1:35 PM IST (1h20m)
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from reelbot.reserve import NEEDS_MIN, minutes_left
        if minutes_left() < WAIT_MIN + NEEDS_MIN:
            print(f"[retry] only {minutes_left():.0f} min left of the spare's window; no retry, trying again tomorrow")
            return 0
    print(f"[retry] Google was busy; waiting {WAIT_MIN} min, then trying the same video again (retry {n} of 2)")
    time.sleep(WAIT_MIN * 60)
    spare = os.environ.get("SPARE") == "true"   # the spare video follows the same 22-min x2 rule
    args = ["-f", "mode=reserve", "-f", "upload=false"] if spare else ["-f", "upload=true", "-f", "mode=reel", "-f", "slot=true"]
    r = subprocess.run(["gh", "workflow", "run", "reels.yml", "-R", os.environ["GITHUB_REPOSITORY"], "--ref", "main",
                        *args, "-f", f"retry={n}"], capture_output=True, text=True)
    print(f"[retry] started retry {n}: {r.returncode} {r.stdout.strip()} {r.stderr.strip()[:300]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
