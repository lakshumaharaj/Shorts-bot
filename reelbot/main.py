"""Make one reel end-to-end:  python -m reelbot.main [--no-upload] [--offline]"""
import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from . import config, tts
from .spec import build_render_spec, normalize_script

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


def render(spec_path, out_path) -> None:
    t0 = time.time()
    subprocess.run(["node", str(config.ROOT / "renderer" / "render.mjs"), str(spec_path), str(out_path)], check=True)
    print(f"[main] rendered in {time.time() - t0:.0f}s")


SLOT_HOURS = (0, 4, 8, 12, 16, 20)  # UTC; each slot starts at HH:37 (= 6:07, 10:07 ... IST)


def slot_start(now: datetime) -> datetime:
    """Start of the posting slot that `now` belongs to (a late run still belongs to its slot)."""
    t = now - timedelta(minutes=37)
    t = t.replace(hour=(t.hour // 4) * 4, minute=0, second=0, microsecond=0)
    return t + timedelta(minutes=37)


def slot_has_video(history: list[dict], now: datetime | None = None) -> bool:
    start = slot_start(now or datetime.now(timezone.utc))
    for h in history:
        if not h.get("video_id"):
            continue
        try:
            t = datetime.strptime(h["date"], "%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        if t >= start - timedelta(minutes=5):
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


def run(upload: bool, offline: bool) -> int:
    import os
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    if _is_slot_run() and upload and not offline and slot_has_video(load_history()):
        print(f"[main] this slot ({slot_start(datetime.now(timezone.utc)):%H:%M} UTC) already has its video; skipping")
        return 0
    work = config.OUT_DIR / stamp
    work.mkdir(parents=True, exist_ok=True)
    history = load_history()

    t0 = time.time()
    if offline:
        script = normalize_script(json.loads(json.dumps(SAMPLE_SCRIPT)))
    else:
        from .script_gen import write_script
        script = write_script([h["title"] for h in history],
                              previous_categories=[h.get("category", "") for h in history],
                              previous_formats=[h.get("format", "") for h in history])
    if not offline and script.get("objects"):
        from .draw import draw_objects
        from .spec import prune_undrawn
        t1 = time.time()
        script["drawn"] = draw_objects(script["objects"])
        prune_undrawn(script, script["drawn"])
        print(f"[main] drew objects ({time.time() - t1:.0f}s)")
    (work / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    print(f"[main] script ({time.time() - t0:.0f}s): {script['title']} ({len(script['scenes'])} scenes, costume={script.get('costume')})")

    t0 = time.time()
    voice, words, durations = tts.narrate(script["scenes"], work, offline=offline)
    print(f"[main] voice ({time.time() - t0:.0f}s): {sum(durations):.1f}s, {len(words)} words")

    spec = build_render_spec(script, words, durations, str(voice))
    if config.SOUND_DESIGN:
        try:
            from . import sfx
            t0 = time.time()
            sfx_path = sfx.build(spec, work / "sfx.wav")
            spec["audio"] = str(sfx.mix(voice, sfx_path, work / "mix.wav"))
            print(f"[main] sound design ({time.time() - t0:.0f}s)")
        except Exception as e:  # noqa: BLE001 - never lose a video over background sound
            print(f"[main] sound design skipped: {type(e).__name__}: {e}")
    spec_path = work / "render_spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False))
    final = config.OUT_DIR / f"reel-{stamp}.mp4"
    render(spec_path, final)
    print(f"[main] video: {final}")
    from .quality import check as quality_check
    qa = quality_check(final, min_s=max(15, config.MIN_SECONDS - 12), max_s=config.MAX_SECONDS + 8)

    entry = {"date": stamp, "title": script["title"], "category": script.get("category", ""),
             "format": script.get("format", ""), "video_id": None,
             **({"quality": qa["problems"]} if qa["problems"] else {})}
    if not qa["ok"] and not offline:
        print("[main] the video looks broken; not uploading it")
        save_history(history + [{**entry, "skipped_broken": True}])
        return 1
    if upload and not offline and _is_slot_run() and slot_has_video(_latest_remote_history()):
        print("[main] another run already posted this slot's video; not uploading a duplicate")
        upload = False
        entry["skipped_duplicate"] = True
    if upload and not offline:
        from .youtube import upload as yt_upload
        entry["video_id"] = yt_upload(final, script)
        print(f"[main] uploaded: https://youtube.com/shorts/{entry['video_id']}")
    if not offline:
        save_history(history + [entry])
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true", help="make the video but don't post it")
    ap.add_argument("--offline", action="store_true", help="test the pipeline without any network")
    a = ap.parse_args()
    sys.exit(run(upload=not a.no_upload, offline=a.offline))


if __name__ == "__main__":
    main()
