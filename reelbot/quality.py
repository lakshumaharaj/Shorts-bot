"""Quick technical check of the finished video before it is uploaded (free, no AI calls).

Finds frozen stretches (nothing moving) and black stretches with ffmpeg. Small issues are logged and saved in the
history; a clearly broken video (mostly black, or far too short/long) is not uploaded.
"""
import re
import subprocess
from pathlib import Path


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def check(path: Path, min_s: float = 20, max_s: float = 65) -> dict:
    dur = _duration(path)
    log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf",
                          "freezedetect=n=0.002:d=2.5,blackdetect=d=0.7:pix_th=0.06", "-an", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    frozen = [float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", log)]
    black = [float(x) for x in re.findall(r"black_duration:([\d.]+)", log)]
    problems = []
    if not (min_s <= dur <= max_s):
        problems.append(f"length {dur:.1f}s outside {min_s:.0f}-{max_s:.0f}s")
    if frozen:
        problems.append(f"{len(frozen)} still stretch(es) over 2.5s (longest {max(frozen):.1f}s)")
    if sum(black) > 0:
        problems.append(f"black for {sum(black):.1f}s")
    broken = dur < 10 or (dur and sum(black) / dur > 0.3) or (dur and sum(frozen) / dur > 0.6)
    res = {"duration": round(dur, 1), "problems": problems, "ok": not broken}
    print(f"[quality] {dur:.1f}s; " + ("; ".join(problems) if problems else "no problems") + ("" if res["ok"] else " -> NOT uploading"))
    return res
