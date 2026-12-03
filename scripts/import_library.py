"""Hand-over of the Reels bot's half of the library (owner's split, 3 Dec): merge its drawings into ours.

Usage: python scripts/import_library.py <reels drawings.json>
Takes only names from the Reels half (scripts/library_split.json), only drawings that passed the same check
(score 8+ and at least one moving part), and keeps our drawing when ours scores higher.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.build_library import PASS, SPLIT, load, moves, save, wanted  # noqa: E402


def merge(theirs: dict) -> tuple[int, int]:
    lib, reels, all_items = load(), set(json.loads(SPLIT.read_text())["reels"]), wanted(None)
    added = skipped = 0
    for name, e in theirs.items():
        ok = (name in reels and isinstance(e, dict) and isinstance(e.get("svg"), str)
              and e.get("score", 0) >= PASS and moves(e["svg"]))
        if not ok or (name in lib and lib[name].get("score", 0) > e["score"]):
            skipped += 1
            continue
        lib[name] = {"svg": e["svg"], "cat": all_items.get(name, {}).get("cat", e.get("cat", "")),
                     "desc": all_items.get(name, {}).get("desc", e.get("desc", "")), "score": e["score"],
                     "tries": e.get("tries", 1), "from": "reels"}
        added += 1
    save(lib)
    return added, skipped


if __name__ == "__main__":
    a, s = merge(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print(f"[library] imported {a} Reels drawing(s); skipped {s} (not in the Reels half, below 8/10, or nothing moves)")
