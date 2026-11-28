"""Free voiceover via edge-tts with word-level timings for captions."""
import asyncio
import subprocess
from pathlib import Path

import edge_tts

from . import config


async def _speak(text: str, mp3: Path) -> list[dict]:
    comm = edge_tts.Communicate(text, config.TTS_VOICE, rate=config.TTS_RATE, boundary="WordBoundary")
    words = []
    with open(mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"word": chunk["text"],
                              "start": chunk["offset"] / 1e7,
                              "end": (chunk["offset"] + chunk["duration"]) / 1e7})
    return words


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def _offline(text: str, wav: Path) -> list[dict]:
    """No network: a quiet tone with fake timings, just to test the video pipeline."""
    words = text.split()
    dur = max(1.5, 0.33 * len(words))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=220:duration={dur}", "-af", "volume=0.05", str(wav)], check=True)
    step = dur / len(words)
    return [{"word": w, "start": i * step, "end": (i + 1) * step - 0.03} for i, w in enumerate(words)]


def narrate(scenes: list[dict], workdir: Path, offline: bool = False, gap: float = 0.15):
    """Voices each scene separately, so scene cuts line up exactly with the narration.
    Returns (audio_path, all_words, scene_durations)."""
    parts, all_words, durations, t = [], [], [], 0.0
    for i, sc in enumerate(scenes):
        clip = workdir / f"voice_{i}.{'wav' if offline else 'mp3'}"
        words = (_offline(sc["narration"], clip) if offline
                 else asyncio.run(asyncio.wait_for(_speak(sc["narration"], clip), timeout=90)))
        d = duration(clip) + gap
        all_words += [{**w, "start": w["start"] + t, "end": w["end"] + t} for w in words]
        parts.append(clip)
        durations.append(d)
        t += d
    out = workdir / "voice.wav"
    inputs, filt = [], ""
    for i, p in enumerate(parts):
        inputs += ["-i", str(p)]
        filt += f"[{i}:a]aresample=44100,apad=pad_dur={gap}[a{i}];"
    filt += "".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", filt,
                    "-map", "[out]", "-ac", "2", str(out)], check=True)
    return out, all_words, durations
