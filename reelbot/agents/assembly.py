"""Agent 4 - Assembly & Captions.

Renders the finished 1080x1920 Short: cuts aligned to the lines (shot plan), captions burned in word by word,
then balances loudness to the Shorts standard (-14 LUFS) and writes manifest.json next to the video.
"""
import json
import subprocess
import time
from pathlib import Path

from .. import config


def build(spec: dict, work: Path, stamp: str, meta: dict) -> tuple[Path, Path]:
    spec_path = work / "render_spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False))
    raw = work / "raw.mp4"
    t = time.time()
    subprocess.run(["node", str(config.ROOT / "renderer" / "render.mjs"), str(spec_path), str(raw)], check=True)
    print(f"[assembly] rendered in {time.time() - t:.0f}s")
    final = config.OUT_DIR / f"reel-{stamp}.mp4"
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(raw), "-c:v", "copy",
                        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", str(final)])
    if r.returncode != 0:  # keep the render rather than lose the video over a loudness pass
        print("[assembly] loudness pass failed; using the render as is")
        raw.replace(final)
    manifest = {
        "file": final.name, "title": meta.get("title"), "format": meta.get("format"), "music": spec.get("music"),
        "duration": spec["duration"], "resolution": "1080x1920", "fps": spec["fps"],
        "lines": [{"text": s["narration"], "start": s["start"], "end": s["end"]} for s in spec["scenes"]],
        "shots": spec.get("shots", []), "words": len(spec.get("words", [])),
        "audit_notes": meta.get("audit_notes", []),
    }
    mpath = work / "manifest.json"
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"[assembly] {final.name} + manifest.json ({len(manifest['shots'])} shots)")
    return final, mpath
