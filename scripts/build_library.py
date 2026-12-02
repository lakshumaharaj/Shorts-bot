"""Builds the drawing library (data/library/drawings.json) from scripts/library_list.txt, a batch at a time.

Runs ONLY on the test key (the workflow passes GEMINI_TEST_API_KEY): the main key is reserved for the 6 daily videos.
Resumable: already-drawn names are skipped, progress is saved after every batch, and it stops cleanly when the key's
daily quota runs out or the time budget is used up. Run it again the next day to continue.
Hand-made library art (sun, black hole, cars...) is kept and not redrawn; animals are redrawn as the exact species.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reelbot import draw  # noqa: E402
from reelbot.spec import CINE_PEOPLE, FURNITURE_NAMES, OBJECT_NAMES, PROPS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "scripts" / "library_list.txt"
OUT = ROOT / "data" / "library" / "drawings.json"
BATCH = 8
BUDGET_MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 45


def wanted() -> dict:
    fixed = set(OBJECT_NAMES) | set(FURNITURE_NAMES) | set(PROPS) | set(CINE_PEOPLE)
    out, cat = {}, ""
    for line in LIST.read_text(encoding="utf-8").splitlines():
        if line.startswith("##"):
            cat = line[2:].strip()
            continue
        if line.startswith("#") or "|" not in line:
            continue
        name, desc = (x.strip() for x in line.split("|", 1))
        if name not in fixed or "animal" in cat:
            out[name] = {"desc": desc, "cat": cat}
    return out


def load() -> dict:
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def main() -> int:
    want, lib = wanted(), load()
    todo = [n for n in want if n not in lib]
    print(f"[library] {len(lib)} drawn, {len(todo)} to go")
    t0, empty = time.time(), 0
    for i in range(0, len(todo), BATCH):
        if (time.time() - t0) / 60 > BUDGET_MIN:
            print("[library] time budget used; continue next run")
            break
        batch = {n: want[n]["desc"] for n in todo[i:i + BATCH]}
        got = draw.draw_objects(batch, retry=False)
        for n, svg in got.items():
            lib[n] = {"svg": svg, "cat": want[n]["cat"], "desc": want[n]["desc"]}
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(lib, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
        empty = 0 if got else empty + 1
        if empty >= 2:
            print("[library] two empty batches in a row (daily quota likely used up); continue next run")
            break
    print(f"[library] now {len(lib)}/{len(want)} drawings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
