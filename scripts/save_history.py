"""Merge this run's history entries into the latest data/history.json on GitHub and push (retries on races)."""
import json
import subprocess
import sys

PATH = "data/history.json"
PLAN = "data/plan.json"  # the ideation agent's current batch of 6 ideas (which ones are used)


def sh(*a, check=True):
    return subprocess.run(a, capture_output=True, text=True, check=check)


def main() -> int:
    mine = json.load(open(PATH))
    try:
        plan = open(PLAN).read()
    except FileNotFoundError:
        plan = None
    for attempt in range(5):
        sh("git", "fetch", "-q", "origin", "main")
        remote = json.loads(sh("git", "show", f"origin/main:{PATH}").stdout or "[]")
        seen = {(h.get("date"), h.get("title")) for h in remote}
        merged = remote + [h for h in mine if (h.get("date"), h.get("title")) not in seen]
        remote_plan = sh("git", "show", f"origin/main:{PLAN}", check=False).stdout
        if len(merged) == len(remote) and (plan is None or plan == remote_plan):
            print("history already up to date")
            return 0
        sh("git", "checkout", "-q", "-B", "hist", "origin/main")
        json.dump(merged, open(PATH, "w"), indent=2, ensure_ascii=False)
        open(PATH, "a").write("\n")
        sh("git", "add", PATH)
        if plan is not None:
            open(PLAN, "w").write(plan)
            sh("git", "add", PLAN)
        sh("git", "-c", "user.name=reel-bot", "-c", "user.email=reel-bot@users.noreply.github.com",
           "commit", "-qm", "reel: history [skip ci]")
        if sh("git", "push", "-q", "origin", "hist:main", check=False).returncode == 0:
            print(f"history saved ({len(merged) - len(remote)} new)")
            return 0
        print(f"push race, retrying ({attempt + 1})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
