"""Visual review (between assembly and QA): does every frame show what the narrator is saying at that moment?

A contact sheet is made from one frame per line (taken just after the line's key word), and Gemini looks at it next to
the lines. Lines whose picture doesn't show their words get exact "what must be on screen" notes; the pictures (never
the narration) are fixed once and the video is re-rendered. Uses one light request (+ one for the fix).
"""
import base64
import json
import subprocess
from pathlib import Path

from ..script_gen import ScriptError, _validate, call_gemini, lessons, screen_text
from ..spec import prompt_catalog

REVIEW_PROMPT = """You are the visual editor of a hit animated YouTube Shorts channel. The image is a contact sheet of
a finished Short: one frame per narration line, in reading order (left to right, top to bottom), numbered.
For each frame, judge: does this frame CLEARLY show what the narrator is saying at that moment (the literal thing,
action or number)? Also flag: text overlapping text or the subject, labels that contradict the words, cropped
subjects, empty or near-empty frames, the same picture repeated for different ideas.

Lines (frame number: narration):
{lines}

Return ONLY JSON: {{"frames": [{{"index": 0, "ok": true, "problem": "", "fix": "exactly what must be on screen instead"}}]}}
Be strict but fair: ok=false only when a viewer would not see what is being said, or the frame is broken."""

FIX_PROMPT = """Fix the PICTURES of these lines of a short video. Keep every "narration" EXACTLY as it is (same words,
same number of scenes, same order) - only change visual fields (background, props and their state/on/state_on,
card, popup, effect, shot, character pose/expression/action, light). Use the catalog only.

Editor notes:
{notes}

Script JSON:
{script}

Catalog:
{catalog}

Return ONLY the full script JSON (same keys, with "scenes")."""


def contact_sheet(video: Path, spec: dict, out: Path) -> Path:
    tmp = out.parent / "frames"
    tmp.mkdir(exist_ok=True)
    words = spec.get("words") or []
    frames = []
    for i, sc in enumerate(spec["scenes"]):
        ws = [w for w in words if sc["start"] <= w["start"] < sc["end"]]
        t = (ws[len(ws) // 2]["end"] if ws else (sc["start"] + sc["end"]) / 2) + 0.3
        f = tmp / f"{i:02d}.png"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{min(t, sc['end'] - 0.05):.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", f"scale=270:480,drawtext=text='{i}':x=10:y=10:fontsize=36:fontcolor=yellow:box=1:boxcolor=black@0.6",
                        str(f)], check=False)
        if f.exists():
            frames.append(f)
    cols = 4
    inputs = sum([["-i", str(f)] for f in frames], [])
    layout = "|".join(f"{(k % cols) * 270}_{(k // cols) * 480}" for k in range(len(frames)))
    flt = "".join(f"[{k}:v]" for k in range(len(frames))) + f"xstack=inputs={len(frames)}:layout={layout}:fill=black"
    if len(frames) == 1:
        flt = "[0:v]null"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", flt, "-frames:v", "1", str(out)], check=True)
    return out


def review(video: Path, spec: dict, work: Path) -> list[dict]:
    sheet = contact_sheet(video, spec, work / "contact_sheet.png")
    lines = "\n".join(f"{i}: {s['narration']}   [planned on screen: {screen_text(s)}; shows {', '.join(p['name'] for p in s.get('props') or []) or 'host only'}]"
                      for i, s in enumerate(spec["scenes"]))
    img = base64.b64encode(sheet.read_bytes()).decode()
    res = call_gemini([{"text": REVIEW_PROMPT.format(lines=lines) + "\n\nJudge against these owner rules too:\n" + lessons()}, {"inline_data": {"mime_type": "image/png", "data": img}}],
                      0.1, tag="review", light=True)
    bad = [f for f in (res.get("frames") or []) if isinstance(f, dict) and f.get("ok") is False]
    print(f"[review] {len(spec['scenes']) - len(bad)}/{len(spec['scenes'])} frames show their line"
          + "".join(f"\n[review]  - line {f.get('index')}: {f.get('problem')} -> {f.get('fix')}" for f in bad))
    return bad


def fix_pictures(script: dict, bad: list[dict]) -> dict | None:
    notes = "\n".join(f"- line {f.get('index')}: {f.get('problem')}. On screen: {f.get('fix')}" for f in bad)
    core = {k: script[k] for k in ("title", "star", "scenes", "cast", "objects", "costume", "music") if k in script}
    try:
        new = _validate(call_gemini([{"text": FIX_PROMPT.format(notes=notes, script=json.dumps(core, ensure_ascii=False),
                                                                catalog=prompt_catalog()) + "\n\nOwner rules:\n" + lessons()}],
                                    0.5, tag="review-fix"))
    except (ScriptError, ValueError, KeyError) as e:
        print(f"[review] fix failed: {e}")
        return None
    if [s["narration"] for s in new["scenes"]] != [s["narration"] for s in script["scenes"]]:
        print("[review] the fix changed the narration; keeping the original pictures")
        return None
    for k in ("category", "format", "idea", "drawn", "fact_check", "description", "tags", "claims", "title"):
        if k in script:
            new[k] = script[k]
    return new
