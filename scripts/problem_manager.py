"""Agent - Problem Manager (owner, 7 Dec 2026): finds and fixes the Shorts bot's problems on its own, every hour.

Reads the last day's video runs (failed runs' logs) and uploads, recognises each problem and applies the known fix:
- a model Google retired (404 "no longer available") -> never asked again (data/retired_models.json);
- a code error while continuing a saved half-made video -> the saved video is cleared, the next try starts fresh;
- a run stuck far past its time limit                 -> cancelled, so the queue moves again.
Missed slots are already restarted by the watchdog (scripts/watchdog.py) and busy-Google retries by retry.py.
It also checks the owner's rules: never more than 4 uploads a day, no topic uploaded twice.
What only the owner can fix (YouTube login expired) or a new kind of code error goes to data/incidents.json, with
an AI diagnosis (TEST key, at most 2 requests a run, only for problems not seen before).
data/health.json: the last 24 h at a glance. It never uploads, never changes code or secrets, never uses the main key.

    python scripts/problem_manager.py
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REPO = os.environ.get("GITHUB_REPOSITORY", "lakshumaharaj/Shorts-bot")
DATA = Path(__file__).resolve().parent.parent / "data"
INCIDENTS, HEALTH, RETIRED = DATA / "incidents.json", DATA / "health.json", DATA / "retired_models.json"
NOW = datetime.now(timezone.utc)
DRY = os.environ.get("DRY_RUN") == "1"
PER_DAY = 4   # owner, 8 Dec 2026: 4 shorts a day

RULES = [
    ("owner", r"YOUTUBE LOGIN EXPIRED[^\n]{0,120}|invalid_grant[^\n]{0,80}|Token has been expired or revoked",
     "YouTube login expired: run scripts/get_youtube_token.py again and update YT_REFRESH_TOKEN (only the owner can)"),
    ("youtube_quota", r"uploadLimitExceeded|quotaExceeded[^\n]{0,80}", "YouTube's daily upload quota was used up"),
    ("retired", r"models/([\w.-]+) is no longer available", "Google retired this model"),
    ("code_bug", r"(?:KeyError|TypeError|AttributeError|IndexError|NameError|UnboundLocalError|ZeroDivisionError|"
                 r"JSONDecodeError)[:(][^\n\"']{0,140}", "a code error"),
    ("quota", r"HTTP 429 \(per-day[^\n]{0,60}", "Google's daily free limit ran out"),
    ("busy", r"HTTP 50[0234]|Google (?:stayed )?busy", "Google's servers were overloaded"),
]


def _load(path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return default


def _save(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def sh(*a, timeout=120) -> subprocess.CompletedProcess:
    return subprocess.run(list(a), capture_output=True, text=True, timeout=timeout)


def _t(stamp: str):
    for fmt in ("%Y%m%d-%H%M%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(stamp, fmt).replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            pass
    return None


def classify(text: str) -> list[tuple[str, str, str]]:
    found = []
    for kind, rx, meaning in RULES:
        m = re.search(rx, text)
        if m:
            found.append((kind, (m.group(1) if m.groups() else m.group(0)).strip()[:200], meaning))
    return found


def _diagnose(kind: str, detail: str, context: str) -> str:
    try:
        from reelbot.script_gen import _gemini
        res = _gemini("You maintain an automated Python bot that makes YouTube Shorts with Gemini and uploads them. "
                      f"It hit this problem ({kind}): {detail}\nContext from the run log:\n{context[-3000:]}\n\n"
                      'In plain words, give the likely cause and the fix. Return ONLY JSON: '
                      '{"cause": "one sentence", "fix": "one or two sentences"}', 0.2, tag="problems", light=True)
        return f"{res.get('cause', '')} Fix: {res.get('fix', '')}".strip() if isinstance(res, dict) else ""
    except Exception as e:  # noqa: BLE001
        print(f"[problems] no AI diagnosis: {str(e)[:120]}")
        return ""


def _traceback(log: str, detail: str) -> str:
    """The traceback that ends in this error (for the auto-fix), or ''."""
    clean = re.sub(r"^.*?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", log, flags=re.M)  # drop GitHub's log prefixes
    at = clean.find(detail[:60])
    start = clean.rfind("Traceback (most recent call last)", 0, at if at >= 0 else len(clean))
    return clean[start:at + 400][-4000:] if start >= 0 and at >= 0 else ""


def _dispatch_fix(mode: str, sha: str = "") -> str:
    if DRY:
        print(f"[problems] (dry run) would start the auto-fix: {mode} {sha}")
        return "dry"
    r = sh("gh", "workflow", "run", "auto-fix.yml", "-R", REPO, "--ref", "main", "-f", f"mode={mode}", "-f", f"sha={sha}")
    return "ok" if r.returncode == 0 else r.stderr.strip()[:120]


def _runs() -> list[dict]:
    r = sh("gh", "run", "list", "-R", REPO, "--workflow", "reels.yml", "--branch", "main", "-L", "40", "--json",
           "databaseId,status,conclusion,createdAt,startedAt")
    try:
        return json.loads(r.stdout or "[]")
    except ValueError:
        return []


def main() -> int:
    actions: list[str] = []
    incidents = _load(INCIDENTS, [])
    history = _load(DATA / "history.json", [])
    day_ago = NOW - timedelta(hours=24)
    uploads = [h for h in history if h.get("video_id") and (_t(h.get("date")) or day_ago) > day_ago]

    # 1. problems in the last day's failed video runs
    runs = _runs()
    active = [r for r in runs if r.get("status") in ("queued", "in_progress", "waiting", "pending", "requested")]
    seen: dict[tuple, dict] = {}
    for r in runs:
        created = _t(r.get("createdAt", ""))
        if r.get("conclusion") != "failure" or not created or created < day_ago:
            continue
        log = sh("gh", "run", "view", str(r["databaseId"]), "-R", REPO, "--log-failed").stdout[-60000:]
        for kind, detail, meaning in classify(log):
            p = seen.setdefault((kind, detail), {"kind": kind, "detail": detail, "meaning": meaning, "count": 0,
                                                 "context": _traceback(log, detail) or log[-3000:]})
            p["count"] += 1
            p["latest"] = max(filter(None, [p.get("latest"), created]))

    # 2. the owner's rules: at most 4 uploads a day, never the same topic twice
    if len(uploads) > PER_DAY:
        seen[("too_many", "uploads in 24 h")] = {"kind": "too_many", "detail": "uploads in 24 h",
                                                 "meaning": f"{len(uploads)} uploads in 24 h (the limit is {PER_DAY})",
                                                 "count": len(uploads), "context": ""}
    from reelbot.agents.ideation import same_topic
    vids = [h for h in history[-40:] if h.get("video_id")]
    for i, a in enumerate(vids):
        for b in vids[i + 1:]:
            if same_topic(a.get("title", ""), b.get("title", "")):
                seen[("duplicate", b.get("title", ""))] = {
                    "kind": "duplicate", "detail": b.get("title", ""), "count": 2, "context": "", "status": "info",
                    "meaning": f"the same topic was uploaded twice ('{a.get('title')}' and '{b.get('title')}')"}

    # 3. fixes for what we know how to fix
    retired = set(_load(RETIRED, []))
    for (kind, detail), p in seen.items():
        if kind == "retired":
            if detail not in retired:
                retired.add(detail)
                _save(RETIRED, sorted(retired))
                actions.append(f"retired model {detail}: never asked again")
            p["status"] = "fixed"   # already on the list: nothing left to do
        elif kind == "code_bug" and not active:
            from reelbot import checkpoint
            os.environ.setdefault("GITHUB_ACTIONS", "true")
            ck = checkpoint.info()
            saved = _t((ck or {}).get("saved_at", "")[:19].replace("-", "").replace(":", "").replace("T", "-"))
            if ck and p.get("latest") and (not saved or saved <= p["latest"] + timedelta(minutes=5)):
                if not DRY:
                    checkpoint.clear()
                actions.append(f"code error '{detail[:60]}': cleared the saved half-made video so the next try starts fresh")  # stays open: the auto-fix still fixes the code
    for r in active:
        started = _t(r.get("startedAt") or r.get("createdAt") or "")
        if started and NOW - started > timedelta(minutes=150):
            if not DRY:
                sh("gh", "run", "cancel", str(r["databaseId"]), "-R", REPO)
            actions.append(f"run {r['databaseId']} was stuck for {(NOW - started).total_seconds() / 3600:.1f} h: cancelled")

    # 4. incident log (AI diagnosis for new code errors, max 2 a run); not seen for 48 h -> resolved
    incidents = [i for i in incidents if not (i.get("kind") == "too_many" and i.get("detail") != "uploads in 24 h")]
    known = {(i["kind"], i["detail"]): i for i in incidents}
    asked = 0
    for key, p in seen.items():
        inc = known.get(key)
        if not inc:
            inc = {"kind": p["kind"], "detail": p["detail"], "meaning": p["meaning"],
                   "first": NOW.strftime("%Y%m%d-%H%M%S"), "count": 0}
            if p["kind"] == "code_bug" and asked < 2 and not DRY:
                asked += 1
                inc["diagnosis"] = _diagnose(p["kind"], p["detail"], p["context"])
            incidents.append(inc)
        if p["kind"] == "code_bug" and "Traceback" not in inc.get("context", ""):
            inc["context"] = p["context"]
        inc["last"], inc["count"] = NOW.strftime("%Y%m%d-%H%M%S"), max(int(inc.get("count", 0)), p["count"])
        inc["status"] = p.get("status") or ("owner" if p["kind"] == "owner" else
                                            "info" if p["kind"] in ("busy", "quota", "youtube_quota") else "open")
    for inc in incidents:
        last = _t(inc.get("last", ""))
        if inc.get("status") in ("open", "owner", "info") and last and NOW - last > timedelta(hours=48):
            inc["status"] = "resolved"
    _save(INCIDENTS, incidents[-100:])

    # 4b. auto-fix: a new code error with a traceback -> the auto-fix workflow writes, tests and merges a fix;
    #     an auto-fix followed by NEW code errors within 24 h is reverted
    for f in _load(DATA / "autofix.json", []):
        applied = _t(f.get("date", ""))
        if f.get("ok") and f.get("commit") and not f.get("reverted") and applied and NOW - applied < timedelta(hours=24):
            if [i for i in incidents if i.get("kind") == "code_bug" and (_t(i.get("first", "")) or applied) > applied]:
                actions.append(f"new code errors after auto-fix {f['commit'][:7]}: reverting it ({_dispatch_fix('revert', f['commit'])})")
                break
    else:
        if any(i.get("kind") == "code_bug" and i.get("status") == "open" and not i.get("fix_tried")
               and 'File "' in i.get("context", "") for i in incidents):
            actions.append(f"a new code error: started the auto-fix (writes, tests and merges a fix) ({_dispatch_fix('fix')})")

    # 5. health report
    try:
        from reelbot import reserve
        spares = len(reserve.stock())
    except Exception:  # noqa: BLE001
        spares = -1
    try:   # 3D safety switch: 3 failed 3D runs in a row -> 2D only for 24 h, then 3D tries again by itself
        import guard3d
        did = guard3d.check("shorts")
        if did:
            actions.append(did)
    except Exception as e:  # noqa: BLE001
        print(f"[problems] 3D check skipped: {str(e)[:120]}")
    health = _load(HEALTH, {})
    health.update({
        "updated": NOW.strftime("%Y%m%d-%H%M%S"),
        "last_24h": {"planned": PER_DAY, "uploaded": len(uploads), "titles": [h.get("title") for h in uploads]},
        "spare_shorts": spares,
        "needs_owner": [i["meaning"] for i in incidents if i.get("status") == "owner"],
        "open_problems": [f"{i['kind']}: {i['detail'][:100]}" + (f" -> {i['diagnosis']}" if i.get("diagnosis") else "")
                          for i in incidents if i.get("status") == "open"],
        "actions": (health.get("actions", []) + [f"{NOW:%d %b %H:%M} UTC: {a}" for a in actions])[-30:],
    })
    try:
        import guard3d
        health["3d"] = dict(guard3d.LAST_REPORT)
    except Exception:  # noqa: BLE001
        pass
    _save(HEALTH, health)
    print(f"[problems] last 24 h: {len(uploads)}/{PER_DAY} uploaded, {spares} spare(s); {len(seen)} problem kind(s); "
          f"actions: {actions or 'none needed'}")
    for need in health["needs_owner"]:
        print(f"[problems] NEEDS THE OWNER: {need}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
