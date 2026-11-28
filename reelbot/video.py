"""Assembles images + voice + karaoke captions into a 1080x1920 MP4 with ffmpeg."""
import random
import re
import subprocess
from pathlib import Path

from . import config


def _run(cmd: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cmd], check=True)


def _motion(i: int, frames: int) -> str:
    """Slow zoom/pan (Ken Burns), alternating per scene so cuts feel alive."""
    z_in = f"1.0+0.18*on/{frames}"
    z_out = f"1.18-0.18*on/{frames}"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    moves = [
        (z_in, cx, cy),
        (z_out, cx, cy),
        ("1.12", f"(iw-iw/zoom)*on/{frames}", cy),        # pan right
        (z_in, cx, f"(ih-ih/zoom)*(1-on/{frames})"),        # zoom + drift up
        ("1.12", f"(iw-iw/zoom)*(1-on/{frames})", cy),    # pan left
    ]
    z, x, y = moves[i % len(moves)]
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={config.W}x{config.H}:fps={config.FPS}"


def scene_clip(img: Path, seconds: float, i: int, out: Path) -> None:
    frames = max(1, round(seconds * config.FPS))
    # Upscale first so zoompan doesn't jitter.
    vf = (f"scale={config.W * 2}:{config.H * 2}:force_original_aspect_ratio=increase,"
          f"crop={config.W * 2}:{config.H * 2},{_motion(i, frames)},"
          f"eq=saturation=1.08:contrast=1.04,format=yuv420p")
    _run(["-loop", "1", "-i", str(img), "-vf", vf, "-frames:v", str(frames),
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)])


def _ass_time(t: float) -> str:
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _clean(w: str) -> str:
    return re.sub(r"[{}\\]", "", w).upper()


def captions(words: list[dict], path: Path, max_words: int = 3) -> None:
    """Big centred captions, 1-3 words at a time, current word highlighted yellow."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.W}
PlayResY: {config.H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{config.CAPTION_FONT},108,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,7,3,2,60,60,620,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or re.search(r"[.,!?;:]$", w["word"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)

    lines = []
    for ci, chunk in enumerate(chunks):
        chunk_end = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else chunk[-1]["end"] + 0.4
        for wi, w in enumerate(chunk):
            start = w["start"]
            end = chunk[wi + 1]["start"] if wi + 1 < len(chunk) else chunk_end
            text = " ".join(
                ("{\\c&H00E5FF&\\fscx110\\fscy110}" + _clean(x["word"]) + "{\\r}") if j == wi else _clean(x["word"])
                for j, x in enumerate(chunk))
            pop = "{\\t(0,80,\\fscx104\\fscy104)}" if wi == 0 else ""
            lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,{pop}{text}")
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


def _music() -> Path | None:
    tracks = [p for p in config.MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
    return random.choice(tracks) if tracks else None


def assemble(images: list[Path], durations: list[float], voice: Path, words: list[dict],
             workdir: Path, out: Path) -> Path:
    clips = []
    for i, (img, d) in enumerate(zip(images, durations)):
        c = workdir / f"scene_{i}.mp4"
        scene_clip(img, d, i, c)
        clips.append(c)
    listfile = workdir / "clips.txt"
    listfile.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    silent = workdir / "silent.mp4"
    _run(["-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", str(silent)])

    ass = workdir / "captions.ass"
    captions(words, ass)
    ass_arg = str(ass).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

    music = _music()
    inputs = ["-i", str(silent), "-i", str(voice)]
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        afilter = (f"[2:a]volume={config.MUSIC_VOLUME}[m];"
                   "[1:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]")
    else:
        afilter = "[1:a]anull[a]"
    _run([*inputs, "-filter_complex", f"[0:v]ass='{ass_arg}'[v];{afilter}",
          "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
          "-movflags", "+faststart", str(out)])
    return out
