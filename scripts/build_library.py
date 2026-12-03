"""Builds the drawing library (data/library/drawings.json) from scripts/library_list.txt, a batch at a time.

Runs ONLY on the test key (the workflow passes GEMINI_TEST_API_KEY): the main key is reserved for the 6 daily videos.
Every drawing passes a vision check: a batch is laid out on one picture, Gemini scores each 1-10 on "does this clearly
look like a <name>?", and only drawings scoring 8+ are used by the videos (spec.LIBRARY). Low scores are redrawn
(up to 3 tries). Resumable: progress is saved after every batch; it stops cleanly when the daily quota runs out.
Hand-made library art (sun, black hole, cars...) is kept and not redrawn; animals are redrawn as the exact species.
"""
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reelbot import draw  # noqa: E402
from reelbot.script_gen import call_gemini  # noqa: E402
from reelbot.spec import CINE_PEOPLE, FURNITURE_NAMES, OBJECT_NAMES, PROPS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "scripts" / "library_list.txt"
OUT = ROOT / "data" / "library" / "drawings.json"
BATCH = 4          # fewer per request = more detail per drawing
PASS = 8           # minimum score for a drawing to be used in videos
TRIES = 3
BUDGET_MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 45

SCORE_PROMPT = """These are drawings for an animated explainer channel, each labelled with what it is meant to be.
For each, score 1-10: would a viewer instantly recognise it as exactly that thing (right shape, proportions, colours,
key features), and does it look polished rather than blocky or broken (no boxes for bodies, no all-black blobs)?
7 = clearly recognisable and decent; 9-10 = excellent. Be strict.
Return ONLY JSON: {{"scores": {{"<name>": <1-10>, ...}}, "notes": {{"<name>": "what is wrong (only if below 7)"}}}}
Names: {names}"""


USAGE_FILE = ROOT / "data" / "library" / "usage.json"
SHARE = 0.8   # the library uses at most 80% of the test key's day; the rest is left for the spare short


def _qday(now=None) -> str:
    from datetime import datetime, timedelta, timezone
    return ((now or datetime.now(timezone.utc)) - timedelta(hours=8)).strftime("%Y%m%d")   # quota day (resets 08:00 UTC)


def load_usage() -> dict:
    try:
        return json.loads(USAGE_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {"days": {}, "capacity": None}


def library_cap(u: dict) -> int | None:
    """Requests the library may use per quota day: 80% of the test key's learned daily capacity (None = not learned
    yet; the first full day runs until the key says 'limit reached' and records how many requests that took)."""
    return int(u["capacity"] * SHARE) if u.get("capacity") else None


def spare_window(now=None) -> bool:
    """10:30 AM - 1:30 PM IST (05:00-08:00 UTC): the spare video is made then and may use the test key's leftovers."""
    from datetime import datetime, timezone
    h = (now or datetime.now(timezone.utc)).hour
    return 5 <= h < 8


def moves(svg: str) -> bool:
    """Every library drawing needs at least one moving part (tail, wheels, fins, flames...)."""
    return "part-move" in svg or "part-spin" in svg


def wanted(part: str | None = "shorts") -> dict:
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
    if part:   # owner's split (3 Dec): this bot draws only its own 250; the Reels bot draws the other 250
        mine = set(json.loads(SPLIT.read_text())[part])
        out = {n: v for n, v in out.items() if n in mine}
    return out


SPLIT = ROOT / "scripts" / "library_split.json"


def load() -> dict:
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(lib: dict) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(lib, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")


def score(items: dict) -> dict:
    """{name: entry} -> {name: score}; one vision request for the whole batch. {} if it can't be checked."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "lib.json").write_text(json.dumps({k: {"svg": v["svg"], "cat": ""} for k, v in items.items()}))
        r = subprocess.run(["node", "scripts/library_sheet.mjs", d, "60"], cwd=ROOT, capture_output=True, text=True,
                           env={**__import__("os").environ, "LIB_FILE": str(Path(d) / "lib.json")}, timeout=120)
        png = Path(d) / "library-1.png"
        if r.returncode or not png.exists():
            print(f"[library] sheet failed: {r.stderr[-300:]}")
            return {}
        img = base64.b64encode(png.read_bytes()).decode()
    try:
        res = call_gemini([{"text": SCORE_PROMPT.format(names=", ".join(items))},
                           {"inline_data": {"mime_type": "image/png", "data": img}}], 0.2, tag="score", light=True)
    except Exception as e:  # noqa: BLE001
        print(f"[library] scoring failed: {e}")
        return {}
    sc = res.get("scores") if isinstance(res, dict) else None
    notes = res.get("notes") or {} if isinstance(res, dict) else {}
    out = {}
    for k in items:
        try:
            out[k] = max(1, min(10, int((sc or {}).get(k))))
        except (TypeError, ValueError):
            continue
        if out[k] < PASS and notes.get(k):
            NOTES[k] = str(notes[k])[:160]
            print(f"[library]   {k}: {out[k]}/10 - {NOTES[k][:120]}")
    return out


NOTES: dict = {}   # why a drawing failed the check (fed into its redraw)


def main() -> int:
    want, lib = wanted(), load()
    from reelbot.script_gen import USAGE
    u, day = load_usage(), _qday()
    u["days"] = {k: v for k, v in u.get("days", {}).items() if k >= _qday() [:6]}   # keep this month only
    start_used = int(u["days"].get(day, 0))
    cap = library_cap(u)

    def record():
        u["days"][day] = start_used + USAGE["attempts"]
        USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
        USAGE_FILE.write_text(json.dumps(u, indent=1) + "\n")

    def capped() -> bool:
        if cap and start_used + USAGE["attempts"] >= cap:
            print(f"[library] used {start_used + USAGE['attempts']} of the test key's ~{u['capacity']} today "
                  f"(80% cap); the rest is kept for the spare short")
            return True
        return False
    if capped():
        return 0
    t0, empty = time.time(), 0
    over = lambda: (time.time() - t0) / 60 > BUDGET_MIN or spare_window() or capped()  # noqa: E731
    if spare_window():
        print("[library] 10:30 AM - 1:30 PM IST is kept free for the spare video; not drawing now")
        return 0
    # 1) score drawings that were never checked (12 per vision request)
    unscored = [n for n in lib if "score" not in lib[n]]
    for i in range(0, len(unscored), 12):
        if over():
            break
        got = score({n: lib[n] for n in unscored[i:i + 12]})
        for n, v in got.items():
            lib[n]["score"] = v
            if n in NOTES:
                lib[n]["note"] = NOTES[n]
        save(lib)
    # 2) draw what is missing or failed the check (best model, 4 per request), then check the new ones
    todo = [n for n in want if n not in lib or (lib[n].get("score", 10) < PASS and lib[n].get("tries", 1) < TRIES)]
    print(f"[library] {sum(v.get('score', 0) >= PASS for v in lib.values())} passed, {len(todo)} to draw")
    for i in range(0, len(todo), BATCH):
        if over():
            print("[library] time budget used; continue next run")
            break
        names = todo[i:i + BATCH]
        def brief(n):   # the failed attempt's problem goes into the redraw, so the same mistake isn't made twice
            note = NOTES.get(n) or lib.get(n, {}).get("note")
            return want[n]["desc"] + (f". FIX THE LAST ATTEMPT'S PROBLEM: {note}" if note else "")
        got = draw.draw_objects({n: brief(n) for n in names}, retry=False, best=True)
        new = {}
        for n, svg in got.items():
            new[n] = {"svg": svg, "cat": want[n]["cat"], "desc": want[n]["desc"],
                      "tries": lib.get(n, {}).get("tries", 1) + (1 if n in lib else 0)}
        if new:
            for n, v in score(new).items():
                new[n]["score"] = v
                if n in NOTES:
                    new[n]["note"] = NOTES[n]
            for n, e in new.items():   # a drawing with nothing that moves can't pass, however good it looks
                if not moves(e["svg"]):
                    print(f"[library]   {n}: nothing moves in it; it will be redrawn")
                    e["score"] = min(e.get("score", 0), PASS - 1)
            for n, e in new.items():   # keep the better of the old and new drawing
                if n not in lib or e.get("score", 0) >= lib[n].get("score", 0):
                    lib[n] = e
                else:
                    lib[n]["tries"] = e["tries"]
            save(lib)
        record()
        empty = 0 if got else empty + 1
        if empty >= 2:
            print("[library] two empty batches in a row (daily quota likely used up); continue next run")
            if not u.get("capacity") or start_used + USAGE["attempts"] > u["capacity"]:
                u["capacity"] = start_used + USAGE["attempts"]   # learn the test key's daily capacity
                print(f"[library] learned: the test key allows about {u['capacity']} requests a day")
            record()
            break
    record()
    ok = sum(v.get("score", 0) >= PASS for v in lib.values())
    print(f"[library] now {ok}/{len(want)} passed ({len(lib)} drawn)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
