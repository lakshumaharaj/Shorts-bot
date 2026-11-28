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


_kokoro = {}
EMOTION_SPEED = {"calm": 1.0, "excited": 1.1, "funny": 1.06, "shocked": 1.05,
                 "dramatic": 0.93, "mysterious": 0.92, "sad": 0.88}
EMOTION_PAUSE = {"dramatic": 0.35, "sad": 0.3, "mysterious": 0.3, "shocked": 0.2}


def _kokoro_speak(text: str, wav: Path, emotion: str = "calm") -> list[dict]:
    """Kokoro: free open-source neural voice with word timestamps (runs on the GitHub machine)."""
    import numpy as np
    from kokoro import KPipeline

    voice = config.KOKORO_VOICE
    lang = voice[0] if voice[0] in "ab" else "a"
    if lang not in _kokoro:
        print(f"[tts] loading kokoro ({voice})")
        _kokoro[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    pipe = _kokoro[lang]
    speed = config.KOKORO_SPEED * EMOTION_SPEED.get(emotion, 1.0)
    rate, pcm, words, t = 24000, [], [], 0.0
    for res in pipe(text, voice=voice, speed=speed, split_pattern=r"\n+"):
        audio = getattr(res, "audio", None)
        if audio is None:
            continue
        audio = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio)
        dur = len(audio) / rate
        toks = getattr(res, "tokens", None) or []
        chunk_words = []
        for tok in toks:
            txt = (getattr(tok, "text", "") or "").strip()
            st, en = getattr(tok, "start_ts", None), getattr(tok, "end_ts", None)
            if not txt:
                continue
            if chunk_words and re.fullmatch(r"[^\w]+", txt):  # punctuation joins previous word
                chunk_words[-1]["word"] += txt
                continue
            chunk_words.append({"word": txt, "start": st, "end": en})
        if chunk_words and all(w["start"] is not None and w["end"] is not None for w in chunk_words):
            for w in chunk_words:
                words.append({"word": w["word"], "start": t + float(w["start"]), "end": t + float(w["end"])})
        else:  # no timestamps: spread words over the audio by length
            toks2 = (getattr(res, "graphemes", None) or text).split()
            weights = [len(x) + 2 for x in toks2]
            total, acc = sum(weights) or 1, 0.0
            for x, wt in zip(toks2, weights):
                st = t + dur * acc / total
                acc += wt
                words.append({"word": x, "start": st, "end": t + dur * acc / total})
        pcm.append(audio)
        t += dur
    if not pcm:
        raise RuntimeError("kokoro produced no audio")
    pause = np.zeros(int(rate * (0.12 + EMOTION_PAUSE.get(emotion, 0))), dtype=pcm[0].dtype)
    data = (np.clip(np.concatenate(pcm + [pause]), -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(data)
    return words




_failed: set[str] = set()


def _voice_scene(text: str, base: Path, emotion: str = "calm") -> tuple[Path, list[dict]]:
    """Tries the configured engine, then falls back (kokoro -> piper; edge -> piper)."""
    order = [config.VOICE_ENGINE] + [e for e in ("kokoro", "piper") if e != config.VOICE_ENGINE]
    last = None
    for eng in order:
        if eng in _failed:
            continue
        try:
            if eng == "kokoro":
                wav = base.with_suffix(".wav")
                return wav, _kokoro_speak(text, wav, emotion)
            if eng == "edge":
                mp3 = base.with_suffix(".mp3")
                return mp3, asyncio.run(asyncio.wait_for(_speak(text, mp3), timeout=60))
            if eng == "piper":
                wav = base.with_suffix(".wav")
                return wav, _piper(text, wav)
        except Exception as e:  # noqa: BLE001
            last = e
            _failed.add(eng)
            print(f"[tts] {eng} failed ({type(e).__name__}: {str(e)[:200]}); trying next engine")
    raise RuntimeError(f"all voice engines failed: {last}")


def _offline(text: str, wav: Path) -> list[dict]:
    """No network: a quiet tone with fake timings, just to test the video pipeline."""
    words = text.split()
    dur = max(1.5, 0.33 * len(words))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=220:duration={dur}", "-af", "volume=0.05", str(wav)], check=True)
    step = dur / len(words)
    return [{"word": w, "start": i * step, "end": (i + 1) * step - 0.03} for i, w in enumerate(words)]


def narrate(scenes: list[dict], workdir: Path, offline: bool = False, gap: float = 0.05):
    """Voices each scene separately, so scene cuts line up exactly with the narration.
    Returns (audio_path, all_words, scene_durations)."""
    parts, all_words, durations, t = [], [], [], 0.0
    for i, sc in enumerate(scenes):
        if offline:
            clip = workdir / f"voice_{i}.wav"
            words = _offline(sc["narration"], clip)
        else:
            clip, words = _voice_scene(sc["narration"], workdir / f"voice_{i}", sc.get("emotion", "calm"))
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
