"""Make one reel end-to-end:  python -m reelbot.main [--no-upload] [--offline]"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from . import config
from .spec import normalize_script

SAMPLE_SCRIPT = {
    "title": "Australia Lost a War to Emus",
    "topic": "The Great Emu War", "category": "strange history", "costume": "bush_hat",
    "scenes": [
        {"narration": "In 1932, Australia sent its army to fight birds.", "emotion": "excited", "background": "desert",
         "label": "The Great Emu War", "card": {"type": "headline", "title": "NOVEMBER 1932", "subtitle": "Western Australia"},
         "props": [{"name": "soldier", "slot": "back_left", "count": 3, "anim": "march"}],
         "character": {"expression": "excited", "pose": "present"}, "highlight": ["army"]},
        {"narration": "About twenty thousand emus were eating the wheat.", "emotion": "shocked", "background": "farm",
         "label": "The Problem", "card": {"type": "headline", "title": "≈ 20,000 EMUS"},
         "props": [{"name": "big_bird", "slot": "back_center", "count": 8, "anim": "pop"}],
         "character": {"expression": "shocked", "pose": "arms_up", "position": "right"},
         "popup": {"text": "Wait, what?!", "color": "yellow"}},
        {"narration": "Then one machine gun jammed.", "emotion": "funny", "background": "desert",
         "label": "Battle", "card": {"type": "headline", "title": "IT DID NOT GO WELL"},
         "character": {"expression": "sad", "pose": "facepalm"}, "popup": {"text": "Jammed", "color": "red"}},
        {"narration": "The emus basically won.", "emotion": "funny", "background": "dark",
         "label": "The Result", "card": {"type": "stat", "title": "THE RESULT", "items": [{"label": "Winner", "value": "EMUS"}]},
         "character": {"expression": "laugh", "pose": "shrug"}},
    ],
    "description": "The Great Emu War of 1932.", "tags": ["history", "australia", "emu war"],
}


def load_history() -> list[dict]:
    try:
        return json.loads(config.HISTORY_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(items: list[dict]) -> None:
    config.DATA_DIR.mkdir(exist_ok=True)
    config.HISTORY_FILE.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n")


# UTC slot starts; 4 shorts a day, all after Google's 1:30 PM IST reset (owner, 9 Dec 2026):
# 4:37 PM, 7:07 PM, 9:37 PM, 12:07 AM IST. The 3D run makes each one 3 h ahead (blender3d.yml); the 2D run at the
# slot time is the fallback.
SLOTS = ("11:07", "13:37", "16:07", "18:37")


def slot_start(now: datetime) -> datetime:
    """Start of the posting slot that `now` belongs to (a late run still belongs to its slot; a run GitHub starts
    up to 5 minutes early belongs to the slot it was meant for)."""
    now = now + timedelta(minutes=5)
    cands = []
    for day in (now.date(), (now - timedelta(days=1)).date()):
        for s in SLOTS:
            h, m = (int(x) for x in s.split(":"))
            t = datetime(day.year, day.month, day.day, h, m, tzinfo=timezone.utc)
            if t <= now:
                cands.append(t)
    return max(cands)


def slot_has_video(history: list[dict], now: datetime | None = None) -> bool:
    start = slot_start(now or datetime.now(timezone.utc))
    for h in history:
        if not h.get("video_id"):
            continue
        try:
            t = datetime.strptime(h["date"], "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        # a 3D video made ahead is recorded under its own slot's time: it counts only for that slot
        if start - timedelta(minutes=5) <= t < start + timedelta(minutes=140):
            return True
    return False


def _is_slot_run() -> bool:
    """Scheduled runs (GitHub timer, backup timer, or the on-time dispatcher) make one video per slot."""
    import os
    return os.environ.get("EVENT") == "schedule" or os.environ.get("SLOT_RUN") == "true"


def _latest_remote_history() -> list[dict]:
    """History as it is on GitHub right now (another run may have uploaded since this one started)."""
    try:
        subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=config.ROOT, check=True, timeout=60)
        out = subprocess.run(["git", "show", "origin/main:data/history.json"], cwd=config.ROOT,
                             capture_output=True, text=True, check=True, timeout=30).stdout
        return json.loads(out)
    except Exception as e:  # noqa: BLE001
        print(f"[main] couldn't refresh history: {e}")
        return load_history()


REVIEW_BUDGET_MIN = 24  # the picture fix + re-render only happens if the run is younger than this (videos stay on time)


MAX_RETRIES = 2   # owner's rule: if Google is busy, retry the same video 2 times, 22 min apart, then leave the slot


def _retry_no() -> int:
    import os
    try:
        return int(os.environ.get("RETRY") or 0)
    except ValueError:
        return 0


def fail_reason(e: Exception) -> str:
    msg = f"{type(e).__name__}: {e}"
    if "429" in msg and "503" not in msg:
        return "quota"      # both keys used up: waiting 22 min won't help (resets 1:30 PM IST)
    return "busy" if ("503" in msg or "busy" in msg.lower() or "Timeout" in msg) else "other"


def run(upload: bool, offline: bool, reserve: bool = False) -> int:
    """Make (and post) this slot's video. If it fails because Google is busy: retry the same (saved) video 22 min
    later, twice; then carry it to the next slot for 2 more tries; then drop it and post a spare short.
    If every key's quota is used up: post a spare short at once."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    slot_run = upload and not offline and not reserve and _is_slot_run()
    if slot_run and not _claim_slot():
        return 0
    try:
        out = _make(upload, offline, reserve, stamp)
        if slot_run:
            _close_slot("posted")
        return out
    except Exception as e:  # noqa: BLE001
        from .agents.publish import LoginExpired
        if isinstance(e, LoginExpired) or not (slot_run or (reserve and not offline)):
            raise
        reason, n = fail_reason(e), _retry_no()
        what = "this slot's video" if slot_run else "the spare short"
        print(f"[main] couldn't make {what} ({type(e).__name__}: {str(e)[:200]}); reason: {reason}")
        again = reason != "quota" and n < MAX_RETRIES
        if slot_run and reason == "quota":
            print("[main] every key's quota is used up: posting a spare short instead")
            if _post_reserve(stamp):
                _close_slot("spare posted")
                return 0
        elif slot_run and not again:
            # this slot's 2 retries are used up: carry the finished video to the next slot once, then drop it
            from . import checkpoint
            checkpoint.BRANCH = "checkpoint"
            cp = checkpoint.info()
            ready = bool(cp) and cp.get("stage") in ("script", "media")
            if ready and int(cp.get("slots_failed") or 0) < 1:
                checkpoint.mark_slot_failed()
                print("[main] leaving this slot; its finished script + visuals carry over to the next slot "
                      "(2 more tries there, then a spare short)")
            else:
                if ready:
                    checkpoint.clear()
                    print("[main] this video failed in 2 slots: dropping it")
                print("[main] posting a spare short for this slot")
                if _post_reserve(stamp):
                    return 0
        (config.OUT_DIR).mkdir(parents=True, exist_ok=True)
        (config.OUT_DIR / "fail.json").write_text(json.dumps({"reason": reason, "retry": n, "again": again}))
        if slot_run and not again:
            _close_slot("left after its tries")
        if again:
            print(f"[main] the same video will be tried again in 22 min (retry {n + 1} of {MAX_RETRIES})")
        raise


def _claim_slot() -> bool:
    """One chain of attempts per slot: the first run claims the slot; later automatic runs (GitHub's own timer, backup,
    watchdog) only step in if nobody claimed it (e.g. the first run was dropped). Retries (RETRY=1,2) always go."""
    import os
    from .reserve import fetch_file, push_files
    key = slot_start(datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M")
    if _retry_no() > 0 or not os.environ.get("GITHUB_ACTIONS"):   # only real GitHub runs claim slots
        return True
    try:
        claimed = json.loads(fetch_file("slotstate", "slot.json") or b"{}").get("slot") == key
    except ValueError:
        claimed = False
    if claimed and not slot_has_video(_latest_remote_history()):
        print(f"[main] slot {key} UTC is already being handled (or was left after its retries); not starting another try")
        return False
    if not claimed:
        push_files("slotstate", {"slot.json": json.dumps({"slot": key}).encode()}, f"slot {key} claimed")
    return True


def _close_slot(why: str) -> None:
    """This slot's chain of tries has ended on purpose (posted, spare posted, or left after its retries). The watchdog
    only revives a slot whose chain died without ending (e.g. GitHub killed the runner mid-run)."""
    import os
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    from .reserve import push_files
    key = slot_start(datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M")
    try:
        push_files("slotstate", {"slot.json": json.dumps({"slot": key, "closed": why}).encode()}, f"slot {key}: {why}")
    except Exception as e:  # noqa: BLE001
        print(f"[main] couldn't mark the slot closed: {e}")


def _post_reserve(stamp: str) -> bool:
    from . import reserve
    from .agents import publish
    if slot_has_video(_latest_remote_history()):
        print("[main] this slot already has its video; the spare stays for another day")
        return True
    work = config.OUT_DIR / f"{stamp}-reserve"
    work.mkdir(parents=True, exist_ok=True)
    got = reserve.take(work)
    if not got:
        print("[main] no spare short available")
        return False
    video, script, day = got
    vid = publish.upload(video, script)
    print(f"[main] uploaded the spare short from {day}: https://youtube.com/shorts/{vid}")
    save_history(load_history() + [{"date": stamp, "title": script.get("title", ""), "category": script.get("category", ""),
                                    "format": script.get("format", ""), "video_id": vid, "from_reserve": day}])
    reserve.clear(day)
    return True


def _make(upload: bool, offline: bool, reserve: bool, stamp: str) -> int:
    t_run = time.time()
    if reserve:
        from . import reserve as _rs
        if not offline and not _rs.need_new():
            print(f"[main] spare stock: {len(_rs.stock())}/{_rs.STOCK} (one per day); nothing to make today")
            return 0
        if not offline and _rs.minutes_left() < _rs.NEEDS_MIN:
            print(f"[main] only {_rs.minutes_left():.0f} min left of the spare's 12:15-1:35 PM window; trying tomorrow")
            return 0
        if not offline and _rs.slot_busy():
            print("[main] a slot's video is still in progress; the spare waits (second chance at 1:00 PM IST)")
            return 0
        upload = False
    if not reserve and _is_slot_run() and upload and not offline and slot_has_video(load_history()):
        print(f"[main] this slot ({slot_start(datetime.now(timezone.utc)):%H:%M} UTC) already has its video; skipping")
        return 0
    work = config.OUT_DIR / stamp
    work.mkdir(parents=True, exist_ok=True)
    history = load_history()
    titles = [h["title"] for h in history]
    if not offline:
        from . import reserve as _rs
        from .script_gen import plan_budget
        plan_budget(history)   # the spare video is made from the day's leftovers at 11:00 IST, so it takes no share
    from .agents import assembly, assets, audit, ideation, publish, qa
    from .script_gen import quality_step

    # 1) Topic & Hook  +  2) Script & Statement Audit (max 2 rewrites, never loops)
    t0 = time.time()
    audit_notes: list[str] = []
    from . import checkpoint
    checkpoint.BRANCH = "checkpoint-spare" if reserve else "checkpoint"   # the spare video keeps its own saved work
    if reserve and not offline:   # the spare must fit its 1h20m window: shorter waits when Google is busy
        from . import reserve as _rs2, script_gen as _sg2
        _sg2.PATIENCE = max(4 * 60, min(_sg2.PATIENCE, int(_rs2.minutes_left() * 60 * 0.3)))
    use_cp = not offline and (upload or reserve)
    cp = checkpoint.load() if use_cp else None
    if cp and not offline:
        # never continue saved work whose topic was already posted (8 Dec 2026: a retried idea went up twice)
        from .agents.ideation import is_duplicate
        posted = [x for h in (_latest_remote_history() if upload else history) if h.get("video_id")
                  for x in (h.get("title"), h.get("topic"))]
        cp_topic = [(cp.get("script") or {}).get("title"), (cp.get("idea") or {}).get("topic"),
                    (cp.get("idea") or {}).get("title")]
        if any(t and is_duplicate(t, posted[-240:]) for t in cp_topic):
            print(f"[checkpoint] the saved video's topic was already posted ({[t for t in cp_topic if t][0]}); "
                  f"dropping it and taking a new idea")
            checkpoint.clear()
            cp = None
    stage = (cp or {}).get("stage")
    if offline:
        script = normalize_script(json.loads(json.dumps(SAMPLE_SCRIPT)))
        script["music"] = "warm"
    elif stage in ("script", "media"):
        script, audit_notes = cp["script"], cp.get("audit_notes") or []   # saved work: no requests spent again
    else:
        idea = cp["idea"] if stage == "idea" else ideation.next_idea(titles)
        print(f"[main] idea: {idea.get('title') or idea['topic']} ({idea['format']}) | hook: {idea['hook']}")
        if not cp and use_cp:
            checkpoint.save("idea", idea=idea)
        script = ideation.write(idea, titles)
        with quality_step():   # owner's rule: never skipped (test key as last resort)
            for attempt in range(3):
                report = audit.audit(script)
                audit_notes = report["notes"]
                if report["approved"]:
                    break
                if attempt == 2:
                    if report["fatal"]:
                        raise RuntimeError("the audit rejected the script's premise 3 times; not making this video")
                    print("[main] rewrite cap reached; going ahead with the audited script (notes kept in the manifest)")
                    break
                print(f"[main] audit sent {len(report['notes'])} note(s) back to ideation (rewrite {attempt + 1}/2)")
                try:
                    script = ideation.rewrite(script, report["notes"])
                except Exception as e:  # noqa: BLE001 - never lose the slot over a failed rewrite
                    if report["fatal"]:
                        raise
                    print(f"[main] rewrite failed ({type(e).__name__}: {str(e)[:120]}); going ahead with the audited script")
                    break
    (work / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    print(f"[main] script ({time.time() - t0:.0f}s): {script['title']} ({len(script['scenes'])} lines, music={script.get('music')})")
    if use_cp and stage not in ("script", "media"):
        checkpoint.save("script", script=script, audit_notes=audit_notes)

    # 3) Asset & Voice
    if stage == "media":
        import base64
        voice = work / "voice.wav"
        voice.write_bytes(base64.b64decode(cp["voice_bytes"]))
        media = assets.finish(script, work, str(voice), cp["words"], cp["durations"])
        media.update(voice=str(voice), words=cp["words"], durations=cp["durations"])
    else:
        media = assets.make(script, work, offline=offline)
        if use_cp:
            checkpoint.save("media", script=script, audit_notes=audit_notes, words=media["words"],
                            durations=media["durations"], voice_path=media["voice"])
    spec = media["spec"]
    (work / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))  # now with drawings

    # 4) Assembly & Captions
    final, manifest = assembly.build(spec, work, stamp, {"title": script["title"], "format": script.get("format"),
                                                         "audit_notes": audit_notes})
    print(f"[main] video: {final}")

    # 4b) Visual review: does every frame show what is being said? Fix the pictures once and re-render if not.
    from .script_gen import USAGE, spare
    if not offline:   # owner's rule: quality steps always run (test key as last resort when main + backup are out)
        try:
            with quality_step():
                from .agents import review
                bad = review.review(final, spec, work)
                mins = (time.time() - t_run) / 60
                if bad and mins < REVIEW_BUDGET_MIN:
                    fixed = review.fix_pictures(script, bad)
                    if fixed:
                        new_objs = {k: v for k, v in (fixed.get("objects") or {}).items() if k not in (script.get("drawn") or {})}
                        if new_objs:
                            from .draw import draw_objects
                            fixed["drawn"] = {**(script.get("drawn") or {}), **draw_objects(new_objs)}
                        from .spec import prune_undrawn
                        prune_undrawn(fixed, fixed.get("drawn") or {})
                        media2 = assets.finish(fixed, work, media["voice"], media["words"], media["durations"])
                        final2, _ = assembly.build(media2["spec"], work, stamp + "-v2", {"title": fixed["title"],
                                                                                       "format": fixed.get("format"),
                                                                                       "audit_notes": audit_notes})
                        if qa.check(final2, media2["spec"], quarantine=False)["ok"]:
                            print(f"[main] using the visually fixed video ({len(bad)} line(s) redrawn)")
                            script, spec, final = fixed, media2["spec"], final2
                            (work / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
                elif bad:
                    print(f"[main] {len(bad)} weak frame(s) noted; no time/request budget to redraw, posting as is")
        except Exception as e:  # noqa: BLE001 - the review must never cost the slot its video
            print(f"[main] visual review skipped: {type(e).__name__}: {str(e)[:160]}")

    # 5) Pre-publish QA (broken renders are quarantined, never uploaded)
    report = qa.check(final, spec, quarantine=not offline)
    entry = {"date": stamp, "title": script["title"], "topic": (script.get("idea") or {}).get("topic", ""),
             "category": script.get("category", ""),
             "format": script.get("format", ""), "video_id": None,
             "gemini": dict(USAGE), **({"quality": report["warnings"]} if report["warnings"] else {})}
    if not report["ok"]:
        if not offline:
            save_history(history + [{**entry, "quarantined": report["fatal"]}])
        if upload and not offline and not reserve:
            raise RuntimeError(f"the video failed the quality check: {report['fatal']}")
        return 0 if offline else 1
    if reserve:
        from . import reserve as _rs
        import os
        if not offline and os.environ.get("GITHUB_REF_NAME", "main") == "main":   # only main's spare can be posted
            if _rs.store(final, script):
                checkpoint.clear()   # the spare is stored: its saved work is done
            save_history(history + [{**entry, "reserve": True}])
        elif not offline:
            print("[main] test-branch spare video: made for checking only, not stored")
        print(f"[main] spare video made ({USAGE['attempts']} Gemini requests)")
        return 0

    # 6) Metadata & Upload
    if upload and not offline and _is_slot_run() and slot_has_video(_latest_remote_history()):
        print("[main] another run already posted this slot's video; not uploading a duplicate")
        upload = False
        entry["skipped_duplicate"] = True
    if upload and not offline:
        from .agents.ideation import is_duplicate
        posted = [x for h in _latest_remote_history() if h.get("video_id") for x in (h.get("title"), h.get("topic"))]
        if is_duplicate(script["title"], posted[-240:]) or is_duplicate(entry["topic"], posted[-240:]):
            print(f"[main] '{script['title']}' repeats a topic already posted; not uploading it")
            checkpoint.clear()
            raise RuntimeError("duplicate topic: this video repeats a posted topic (dropped; the retry takes a new idea)")
    from . import script_gen as _sg
    print(f"[main] Gemini requests this video: {USAGE['ok']} answered, {USAGE['attempts']} sent (budget {_sg.RUN_BUDGET})"
          + (" - main key was out, used the backup key" if USAGE.get("backup") else ""))
    if upload and not offline:
        try:
            entry["video_id"] = publish.upload(final, script)
        except publish.LoginExpired:
            if os.environ.get("GITHUB_REF_NAME") == "main":
                from . import reserve as _rs
                if _rs.store(final, script):
                    print("[main] YouTube login expired: the finished video is kept in the spare stock, so it is "
                          "posted once the login is renewed")
            raise
        print(f"[main] uploaded: https://youtube.com/shorts/{entry['video_id']}")
        checkpoint.clear()   # posted: the saved work is done
    if not offline:
        save_history(history + [entry])
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true", help="make the video but don't post it")
    ap.add_argument("--offline", action="store_true", help="test the pipeline without any network")
    ap.add_argument("--reserve", action="store_true", help="make the day's spare video (kept, not posted)")
    a = ap.parse_args()
    sys.exit(run(upload=not a.no_upload, offline=a.offline, reserve=a.reserve))


if __name__ == "__main__":
    main()
