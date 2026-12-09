"""Step 1 of a 3D video: script (Gemini, with the bot's own audit), a 3D shot for every line, voice + music.

    python scripts/blender/plan3d.py OUT_DIR '{"title": ..., "topic": ..., "hook": ..., "angle": ...}'

Writes OUT_DIR/plan.json (fps, shots with frame counts that match the voice, captions, cards),
OUT_DIR/audio.wav (voice + sound design + music) and OUT_DIR/plan_data.json (the idea batch with this idea used).
Shorts-bot version: same 3D shots as the Reels bot, the Shorts bot's own ideas, script, audit and voice.
"""
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from reelbot import config  # noqa: E402
from reelbot import tts  # noqa: E402
from reelbot.agents import assets, audit, ideation  # noqa: E402
from reelbot.script_gen import _gemini  # noqa: E402

FPS = 24
SHOTS = """3D shots that can be rendered (each line gets ONE; pick the one that SHOWS what the line says):
- ship_slip: Synaptic stands on a spaceship above Saturn, slips and falls off
- planet_view: Saturn seen from space, Synaptic a tiny speck falling towards it [wind 0-1]
- freefall: falling through Saturn's sky; clouds and gas specks rush past [density 0-1: 0 = thin air, a few lone
  specks; 1 = thick air, a crowded swarm], [heat 0-1: 0 = pale gold, 1 = glowing orange], [wind 0-1: streaks,
  flapping], [pose flail|skydive|scared|arms_up]
- diamond_rain: falling while sparkling diamonds rain all around him [heat 0-1]
- metal_sea: he splashes into a shining silver sea of liquid metal
- core_glow: sinking towards a blinding white-orange core, glowing sparks everywhere
- float_tub: Saturn floating in a giant bathtub of water while Synaptic sinks
- world: the REALISTIC 3D maker, for anything that MOVES, races, climbs, or where forces/physics matter. Real-photo
  places + real-looking objects + glowing force arrows + a camera that follows the action.
  params: {"place": "tunnel|road|track|kitchen|studio",
           "actors": [{"name": "snake_case noun", "desc": "what the real thing looks like", "size": its real length
                       in metres (an F1 car 5.6), "action": "drive|race|climb_ceiling|appear|spin|fall|still"}],
           "host": {"where": "ride|side|none", "poses": [1-2 poses]},      (ride = Synaptic sits in/on actor 0)
           "effects": [{"kind": "forces", "actor": 0, "forces": [{"label": "GRAVITY", "dir": "down|up|back|forward|
                         left|right", "size": 0.5-2 (stronger = bigger), "color": "red|cyan|yellow|green|orange|purple"}]},
                       {"kind": "speed_lines"}],
           "camera": "chase|side|front|low|wide"}
  Forces: gravity/weight dir "down" (always toward the ground); downforce dir "down" (presses the object into what
  it drives on, even upside down); drag "back"; thrust/engine "forward"; lift "up". Show ONLY the forces the line
  talks about, and make the winning force bigger. climb_ceiling = drives up the tunnel wall onto the ceiling.
- scene: ANY other line, on any topic. A 3D set + Synaptic acting + up to 3 REAL 3D objects doing what the line says.
  params: {"set": "space|city|lab|ocean|desert|kitchen|studio|forest|sky|body",
           "poses": [1-3 of stand, point, present, think, shrug, scared, cheer, facepalm, arms_up, wave, hold, eat],
           "camera": "wide|close|low|top|orbit",
           "objects": [{"name": "snake_case noun", "desc": "what it looks like, colours", "size": metres (its real
                        size; giant things up to 6), "place": "left|right|center|behind|above",
                        "action": "appear|grow|shrink|fall|float|approach|spin|hold|eat|stack|none"}]}
  hold = in Synaptic's hand; eat = he eats it (bites); stack = layers drop onto a pile (bread, lettuce, cheese...)
  Every concrete thing the line names gets an object (a line about a drum -> a 3D drum; a volcano -> a volcano;
  a car on the ceiling -> a car placed "above"). Numbers and abstract words do not need objects."""

DIRECTOR = """You are the director of a 3D animated explainer. For EVERY line below pick the 3D shot that literally
shows what the line says, and set its parameters so the picture changes WITH the words (thin air -> density 0.1,
air getting thicker -> 0.6-1.0, hotter -> heat up, windy -> wind up). Consecutive lines should not repeat the
exact same shot and parameters.

{shots}

Lines:
{lines}

The Saturn-fall shots only fit lines about falling into a gas planet. Lines with vehicles, motion, speed or forces
use "world"; everything else uses "scene".
Use the same object name every time the same thing comes back, so it looks the same across lines.

Return ONLY JSON: {{"shots": [{{"line": 0, "template": "...", "params": {{...}}}}]}} (one per line, in order)."""


def _fallback(line: str) -> dict:
    t = line.lower()
    if "diamond" in t:
        return {"template": "diamond_rain", "params": {"heat": 0.5}}
    if "metal" in t or "liquid" in t:
        return {"template": "metal_sea", "params": {}}
    if "core" in t or "sun" in t:
        return {"template": "core_glow", "params": {}}
    if "float" in t or "water" in t or "bath" in t:
        return {"template": "float_tub", "params": {}}
    if "ship" in t or "slip" in t:
        return {"template": "ship_slip", "params": {}}
    if any(w in t for w in ("car", "ceiling", "tunnel", "downforce", "race", "drive", "speed")):
        return {"template": "world", "params": {"place": "tunnel", "camera": "chase",
                "actors": [{"name": "f1_car", "size": 5.6, "action": "climb_ceiling" if "ceiling" in t else "race"}],
                "host": {"where": "ride", "poses": ["cheer"]}, "effects": [{"kind": "speed_lines"}]}}
    if "saturn" not in t and "fall" not in t and "air" not in t:
        return {"template": "scene", "params": {"set": "studio", "poses": ["stand", "present"], "camera": "wide"}}
    thick = any(w in t for w in ("thick", "dense", "pressure", "crush", "hot", "heat"))
    return {"template": "freefall", "params": {"density": 0.8 if thick else 0.2, "heat": 0.6 if thick else 0.1,
                                               "wind": 0.8 if "wind" in t else 0.3}}


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    req = json.loads(sys.argv[2])
    from datetime import datetime, timedelta, timezone
    from reelbot.main import _latest_remote_history, load_history, slot_has_video
    target = datetime.now(timezone.utc) + timedelta(hours=3)   # the slot this 3D run is for (it starts 3 h ahead)
    if req.get("slot") and slot_has_video(_latest_remote_history(), target):
        print("[plan3d] this slot already has its video; nothing to do")
        (out / "skip").write_text("slot already has its video")
        return 0
    titles = [h["title"] for h in load_history() if h.get("title")]
    fixed_shots = {}
    if req.get("script_file"):   # pipeline test with a fixed script (no AI writing)
        from reelbot.spec import normalize_script
        raw = json.loads((config.ROOT / req["script_file"]).read_text())
        # read the hand-planned shots first: normalize_script drops keys it does not know
        fixed_shots = {i: sc["shot3d"] for i, sc in enumerate(raw.get("scenes", [])) if sc.get("shot3d")}
        script, idea = normalize_script(raw), {"topic": raw.get("topic"), "title": raw.get("title")}
    else:
        idea = ideation.next_idea(titles) if req.get("next_idea") else {"format": "classic", **req}
        print(f"[plan3d] idea: {idea.get('title') or idea.get('topic')}")
        idea.setdefault("hook", "")
        idea["angle"] = (str(idea.get("angle") or "") + " VISUALS: this video is fully 3D animation. Every line must "
                         "name concrete, visible things (objects, animals, places, actions) a 3D scene can SHOW.").strip()
        script = ideation.write(idea, titles)
        for attempt in range(3):
            report = audit.audit(script)
            if report["approved"] or attempt == 2:
                if not report["approved"] and report["fatal"]:
                    raise SystemExit("the audit rejected the script's premise 3 times")
                break
            script = ideation.rewrite(script, report["notes"])
    print(f"[plan3d] script: {script['title']} ({len(script['scenes'])} lines)")
    lines = [sc["narration"] for sc in script["scenes"]]
    picked = {}
    if len(fixed_shots) < len(lines):
        try:
            res = _gemini(DIRECTOR.format(shots=SHOTS, lines="\n".join(f"{i}: {t}" for i, t in enumerate(lines))),
                          0.4, tag="director")
            picked = {int(s.get("line", i)): s for i, s in enumerate(res.get("shots") or []) if isinstance(s, dict)}
        except Exception as e:  # noqa: BLE001
            print(f"[plan3d] director AI unavailable ({e}); using the keyword fallback")
    work = out / "work"
    work.mkdir(exist_ok=True)
    voice, words, durations = tts.narrate(script["scenes"], work)
    media = assets.finish(script, work, str(voice), words, durations)
    shutil.copy(media["spec"].get("audio") or str(voice), out / "audio.wav")
    shots, t = [], 0.0
    for i, (sc, d) in enumerate(zip(script["scenes"], durations)):
        s = fixed_shots.get(i) or picked.get(i) or {}
        if s.get("template") not in ("ship_slip", "planet_view", "freefall", "diamond_rain", "metal_sea",
                                     "core_glow", "float_tub", "scene", "world"):
            s = _fallback(sc["narration"])
        frames = max(24, round((d + (0.6 if i == len(durations) - 1 else 0)) * FPS))
        card = sc.get("card") or {}
        nums = " ".join(str(x) for x in [card.get("subtitle"), card.get("left"), card.get("right")] +   # the title is shown above it
                        [f"{it.get('label', '')} {it.get('value', '')}" for it in card.get("items") or []] if x)
        shots.append({"line": i, "text": sc["narration"], "template": s["template"], "params": s.get("params") or {},
                      "frames": frames, "start": round(t, 3), "end": round(t + d, 3),
                      "card": {"title": card.get("title", ""), "value": nums} if re.search(r"\d", nums) else None})
        t += d
    plan = {"fps": FPS, "title": script["title"], "shots": shots, "words": words, "duration": round(t + 0.6, 3),
            "idea": {k: idea.get(k) for k in ("topic", "title", "format") if idea.get(k)},
            "slot": target.isoformat()}
    (out / "plan.json").write_text(json.dumps(plan, indent=1, ensure_ascii=False))
    (out / "script.json").write_text(json.dumps(script, indent=1, ensure_ascii=False, default=str))
    if (config.ROOT / "data" / "plan.json").exists():
        shutil.copy(config.ROOT / "data" / "plan.json", out / "plan_data.json")
    for s in shots:
        print(f"[plan3d] {s['start']:6.2f}s {s['template']:13s} {json.dumps(s['params'])}  {s['text']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
