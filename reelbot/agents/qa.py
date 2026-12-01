"""Agent 5 - Pre-publish QA.

Catches broken renders before they reach the channel: the file exists and isn't empty, the duration is sane,
the video is 1080x1920, there is an audio track, the captions line up with the audio, and nothing is frozen or
black for long. A broken video is moved to output/quarantine/ instead of being uploaded.
"""
import json
import shutil
import subprocess
from pathlib import Path

from .. import config
from ..quality import check as motion_check


def _probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True).stdout
    try:
        return json.loads(out or "{}")
    except json.JSONDecodeError:
        return {}


def check(video: Path, spec: dict, quarantine: bool = True) -> dict:
    fatal, warn = [], []
    if not video.exists() or video.stat().st_size < 50_000:
        fatal.append("file missing or empty")
        return _verdict(video, fatal, warn, quarantine)
    info = _probe(video)
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v:
        fatal.append("no video stream")
    elif (v.get("width"), v.get("height")) != (1080, 1920):
        fatal.append(f"resolution {v.get('width')}x{v.get('height')}, expected 1080x1920")
    if not any(s.get("codec_type") == "audio" for s in streams):
        fatal.append("no audio track")
    dur = float((info.get("format") or {}).get("duration") or 0)
    if dur <= 0:
        fatal.append("zero duration")
    elif abs(dur - spec["duration"]) > 1.5:
        warn.append(f"length {dur:.1f}s differs from the plan ({spec['duration']:.1f}s)")
    words = spec.get("words") or []
    if words:
        starts = [w["start"] for w in words]
        if any(b < a - 0.05 for a, b in zip(starts, starts[1:])):
            fatal.append("caption timings go backwards")
        if words[-1]["end"] > dur + 0.5 or words[0]["start"] < 0:
            fatal.append("captions run past the end of the video")
        spoken = sum(w["end"] - w["start"] for w in words)
        if spoken < 0.4 * dur:
            warn.append(f"captions cover only {spoken:.0f}s of {dur:.0f}s")
    # the offline self-test video is short on purpose, so its length isn't judged
    m = motion_check(video, min_s=max(15, config.MIN_SECONDS - 12) if quarantine else 1, max_s=config.MAX_SECONDS + 8)
    (warn if m["ok"] else fatal).extend(m["problems"])
    return _verdict(video, fatal, warn, quarantine)


def _verdict(video: Path, fatal: list, warn: list, quarantine: bool = True) -> dict:
    ok = not fatal
    if not ok and video.exists() and quarantine:
        q = config.OUT_DIR / "quarantine"
        q.mkdir(parents=True, exist_ok=True)
        shutil.move(str(video), q / video.name)
        print(f"[qa] QUARANTINED {video.name}: {'; '.join(fatal)}")
    else:
        print(("[qa] FAILED: " + "; ".join(fatal)) if fatal else "[qa] passed", end="")
        print(f" (notes: {'; '.join(warn)})" if warn else "")
    return {"ok": ok, "fatal": fatal, "warnings": warn}
