"""Agent 3 - Asset & Voice.

Turns the approved lines into raw media: drawn objects for anything the library lacks, the voice-over track
(with exact word timings), the shot plan, and the sound design / music bed. Logs every line's exact timestamps.
"""
import time
from pathlib import Path

from .. import config, tts
from ..spec import build_render_spec, prune_undrawn


def make(script: dict, work: Path, offline: bool = False) -> dict:
    if not offline and script.get("objects"):
        from ..draw import draw_objects
        t = time.time()
        script["drawn"] = draw_objects(script["objects"])
        prune_undrawn(script, script["drawn"])
        print(f"[assets] drew objects ({time.time() - t:.0f}s)")
    t = time.time()
    voice, words, durations = tts.narrate(script["scenes"], work, offline=offline)
    print(f"[assets] voice ({time.time() - t:.0f}s): {sum(durations):.1f}s, {len(words)} words")
    return finish(script, work, str(voice), words, durations)


def finish(script: dict, work: Path, voice: str, words: list, durations: list) -> dict:
    """Shot plan + sound for a voiced script (also used to rebuild after the visual review changes the pictures)."""
    spec = build_render_spec(script, words, durations, voice)
    spec["music"] = script.get("music")
    if config.SOUND_DESIGN:
        try:
            from .. import sfx
            t = time.time()
            spec["audio"] = str(sfx.mix(voice, sfx.build(spec, work / "sfx.wav"), work / "mix.wav"))
            print(f"[assets] sound design + {spec.get('music') or 'auto'} music ({time.time() - t:.0f}s)")
        except Exception as e:  # noqa: BLE001 - never lose a video over background sound
            print(f"[assets] sound design skipped: {type(e).__name__}: {e}")
    timeline = [{"line": i, "text": s["narration"], "start": s["start"], "end": s["end"]}
                for i, s in enumerate(spec["scenes"])]
    for x in timeline:
        print(f"[assets] {x['start']:6.2f}-{x['end']:6.2f}  {x['text']}")
    return {"spec": spec, "timeline": timeline, "voice": voice, "words": words, "durations": durations}
