"""Make one reel end-to-end:  python -m reelbot.main [--no-upload] [--offline]"""
import argparse
import json
import sys
from datetime import datetime, timezone

from . import config, images, tts, video

SAMPLE_SCRIPT = {
    "title": "What happens if you stop blinking?",
    "topic": "blinking",
    "category": "human body & biology",
    "scenes": [
        {"narration": "What happens if you just stop blinking?",
         "image_prompt": "close-up of a man's wide open eye"},
        {"narration": "Within seconds, the thin film of tears on your eye starts to evaporate.",
         "image_prompt": "microscopic view of a tear film drying"},
        {"narration": "Your cornea has no blood vessels, so it depends on that film for moisture.",
         "image_prompt": "cross-section of a human eye"},
        {"narration": "Nerves fire a burning sting, and your brain screams at you to blink.",
         "image_prompt": "glowing nerves around the eye"},
        {"narration": "That's why you blink around fifteen times a minute without noticing.",
         "image_prompt": "a man blinking calmly in a park"},
    ],
    "description": "Your eyes rely on a constant tear film. Here's what blinking actually does.",
    "tags": ["science", "human body", "eyes", "facts", "education"],
}


def load_history() -> list[dict]:
    try:
        return json.loads(config.HISTORY_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(items: list[dict]) -> None:
    config.DATA_DIR.mkdir(exist_ok=True)
    config.HISTORY_FILE.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n")


def run(upload: bool, offline: bool) -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    work = config.OUT_DIR / stamp
    work.mkdir(parents=True, exist_ok=True)
    history = load_history()

    if offline:
        script = SAMPLE_SCRIPT
    else:
        from .script_gen import write_script
        script = write_script([h["title"] for h in history])
    (work / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    print(f"[main] script: {script['title']} ({len(script['scenes'])} scenes)")

    imgs = []
    for i, sc in enumerate(script["scenes"]):
        p = work / f"img_{i}.jpg"
        src = images.make_image(sc["image_prompt"], p, i, offline=offline)
        print(f"[main] image {i + 1}: {src}")
        imgs.append(p)

    voice, words, durations = tts.narrate(script["scenes"], work, offline=offline)
    print(f"[main] voice: {sum(durations):.1f}s, {len(words)} words")

    final = config.OUT_DIR / f"reel-{stamp}.mp4"
    video.assemble(imgs, durations, voice, words, work, final)
    print(f"[main] video: {final}")

    entry = {"date": stamp, "title": script["title"], "category": script.get("category", ""),
             "video_id": None}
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
    ap.add_argument("--offline", action="store_true", help="test the video pipeline without any network")
    a = ap.parse_args()
    sys.exit(run(upload=not a.no_upload, offline=a.offline))


if __name__ == "__main__":
    main()
