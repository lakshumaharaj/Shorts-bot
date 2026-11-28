"""Free voiceover via edge-tts with word-level timings for captions."""
import asyncio
import os
import re
import subprocess
import wave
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


_piper_voice = None
PIPER_DIR = Path(os.environ.get("PIPER_DIR", Path.home() / ".cache" / "piper-voices"))


def _piper(text: str, wav: Path) -> list[dict]:
    """Free open-source voice that runs inside the bot, so no service can block it.
    Word timings are estimated per sentence (good enough for captions)."""
    global _piper_voice
    import numpy as np
    from piper import PiperVoice, SynthesisConfig
    from piper.download_voices import download_voice

    if _piper_voice is None:
        name = config.PIPER_VOICE
        model = PIPER_DIR / f"{name}.onnx"
        if not model.exists():
            PIPER_DIR.mkdir(parents=True, exist_ok=True)
            print(f"[tts] downloading piper voice {name}")
            download_voice(name, PIPER_DIR)
        _piper_voice = PiperVoice.load(str(model))
    syn = SynthesisConfig(length_scale=config.PIPER_LENGTH_SCALE)

    sentences = [x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x]
    rate, pcm, words, t = None, [], [], 0.0
    for sent in sentences:
        audio = np.concatenate([c.audio_float_array for c in _piper_voice.synthesize(sent, syn)])
        rate = rate or _piper_voice.config.sample_rate
        dur = len(audio) / rate
        toks = sent.split()
        weights = [len(re.sub(r"\W", "", w)) + 2 for w in toks]
        total, acc = sum(weights), 0.0
        lead, speak = min(0.08, dur * 0.05), dur * 0.92
        for w, wt in zip(toks, weights):
            start = t + lead + speak * acc / total
            acc += wt
            words.append({"word": w, "start": start, "end": t + lead + speak * acc / total})
        pcm.append(audio)
        gap = np.zeros(int(rate * 0.12), dtype=audio.dtype)
        pcm.append(gap)
        t += dur + len(gap) / rate
    data = (np.clip(np.concatenate(pcm), -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(data)
    return words


_edge_ok = True


def _voice_scene(text: str, base: Path) -> tuple[Path, list[dict]]:
    """Edge voices first (best quality + exact timings); Piper if Edge is blocked."""
    global _edge_ok
    if _edge_ok:
        mp3 = base.with_suffix(".mp3")
        for attempt in range(2):
            try:
                return mp3, asyncio.run(asyncio.wait_for(_speak(text, mp3), timeout=60))
            except Exception as e:  # noqa: BLE001
                print(f"[tts] edge attempt {attempt + 1} failed: {type(e).__name__}: {str(e)[:150]}")
        _edge_ok = False
        print("[tts] switching to Piper voice for the rest of this video")
    wav = base.with_suffix(".wav")
    return wav, _piper(text, wav)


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
        if offline:
            clip = workdir / f"voice_{i}.wav"
            words = _offline(sc["narration"], clip)
        else:
            clip, words = _voice_scene(sc["narration"], workdir / f"voice_{i}")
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
