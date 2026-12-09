"""Step 4 of a DAILY 3D short: checks the finished 3D video and uploads it in its slot (same rules as a 2D slot).

    python scripts/blender/post3d.py VIDEO.mp4 PLAN_DIR

- never uploads if the slot already has a video (another run, or the 2D slot run, got there first);
- never uploads a topic that was already posted;
- the bot's own quality check (file, length, sound) before uploading; a broken file is never uploaded;
- uploads PRIVATELY through the YouTube API, records it in data/history.json ("render": "3d"), keeps the idea
  batch with this idea used (data/plan.json).
Exit code 0 = uploaded or nothing to do; 1 = not uploaded (the normal 2D slot run makes the slot's video).
"""
import json
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from reelbot.agents import publish, qa
    from reelbot.agents.ideation import is_duplicate
    from reelbot.main import _latest_remote_history, load_history, save_history, slot_has_video, slot_start
    video, plan_dir = Path(sys.argv[1]), Path(sys.argv[2])
    plan = json.loads((plan_dir / "plan.json").read_text())
    script = json.loads((plan_dir / "script.json").read_text())
    # this run started 2.5 h before its slot: the slot is the one 2.5 h after the plan was made
    start = slot_start(datetime.fromisoformat(plan["slot"])) if plan.get("slot") else slot_start(datetime.now(timezone.utc))
    wait = (start - timedelta(minutes=2) - datetime.now(timezone.utc)).total_seconds()
    if wait > 0:   # upload in the slot itself, so the 2D slot run sees it and does not make a second one
        print(f"[post3d] waiting {wait / 60:.0f} min for the {start:%H:%M} UTC slot")
        time.sleep(wait)
    remote = _latest_remote_history()
    if slot_has_video(remote, start + timedelta(minutes=10)):
        print("[post3d] this slot already has its video; not uploading")
        return 0
    posted = [x for h in remote if h.get("video_id") for x in (h.get("title"), h.get("topic"))]
    topic = (plan.get("idea") or {}).get("topic", "")
    if is_duplicate(script["title"], posted[-240:]) or (topic and is_duplicate(topic, posted[-240:])):
        print(f"[post3d] '{script['title']}' repeats a posted topic; not uploading")
        return 1
    report = qa.check(video, {"duration": plan["duration"], "scenes": script["scenes"], "words": plan["words"]},
                      quarantine=False)
    if not report["ok"]:
        print(f"[post3d] the 3D video failed the quality check: {report['fatal']}")
        return 1
    stamp = max(datetime.now(timezone.utc), start - timedelta(minutes=1)).strftime("%Y%m%d-%H%M%S")
    entry = {"date": stamp, "title": script["title"], "topic": topic, "category": script.get("category", ""),
             "format": script.get("format", ""), "video_id": None, "render": "3d"}
    try:
        entry["video_id"] = publish.upload(video, script)
        print(f"[post3d] uploaded: https://youtube.com/shorts/{entry['video_id']}")
    except Exception as e:  # noqa: BLE001
        entry["upload_error"] = f"{type(e).__name__}: {str(e)[:300]}"
        print(f"[post3d] upload FAILED: {entry['upload_error']}")
    save_history(load_history() + [entry])
    if entry["video_id"] and (plan_dir / "plan_data.json").exists():
        shutil.copy(plan_dir / "plan_data.json", ROOT / "data" / "plan.json")   # this idea is now used
    return 0 if entry["video_id"] else 1


if __name__ == "__main__":
    sys.exit(main())
