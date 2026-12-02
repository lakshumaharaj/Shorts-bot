"""Fast offline checks run on every push (no API keys needed)."""
import json

from reelbot.script_gen import CHECK_PROMPT, SCHEMA_HINT, WRITER_PROMPT
from reelbot.spec import normalize_script, prompt_catalog
from reelbot import config

# prompts must format without KeyError (literal braces must be doubled)
WRITER_PROMPT.format(category="x", previous="- a", format="f", catalog=prompt_catalog(), schema=SCHEMA_HINT)
CHECK_PROMPT.format(title="t", narration="0: a", claims="[]")

# visuals -> lines flattening keeps the visual on screen
s = normalize_script({"title": "T", "visuals": [
    {"background": "desert", "card": {"type": "headline", "title": "1932"},
     "lines": [{"narration": "One two.", "emotion": "excited"}, {"narration": "Three four.", "emotion": "funny"}]}]})
assert len(s["scenes"]) == 2 and s["scenes"][1]["background"] == "desert", s
assert s["scenes"][1]["card"]["title"] == "1932"

# Synaptic opens and closes every video, but may be hidden in middle scenes
h = normalize_script({"scenes": [{"narration": "Hi.", "character": {"position": "hidden"}},
                                 {"narration": "Mid.", "character": {"position": "hidden"}},
                                 {"narration": "Bye.", "character": {"position": "hidden"}}]})
pos = [x["character"]["position"] for x in h["scenes"]]
assert pos == ["corner", "hidden", "corner"], pos

# the fact-checker's screen-text helper must handle every card type
from reelbot.script_gen import screen_text  # noqa: E402
from reelbot.spec import normalize_scene  # noqa: E402
cards = [{"type": "headline", "title": "1932", "subtitle": "x"}, {"type": "stat", "items": [{"label": "a", "value": "1"}]},
         {"type": "quote", "text": "q", "author": "a"}, {"type": "big_text", "title": "T", "lines": ["l"]},
         {"type": "pair", "left": "a", "right": "b"}, {"type": "pie", "value": 3, "title": "3%"},
         {"type": "calendar", "value": "100M", "unit": "years"}, {"type": "timeline", "items": [{"year": "1908", "label": "a"}, {"year": "2013", "label": "b"}]},
         {"type": "bars", "items": [{"label": "a", "value": "1"}, {"label": "b", "value": "2"}]},
         {"type": "icon_grid", "total": 10, "highlight": 2}, {"type": "equation", "left": "stone_block", "right": "car"}, {"type": "none"}]
for c in cards:
    sc = normalize_scene({"narration": "x y.", "card": c, "popup": {"text": "Wow"}, "symbols": ["gear"]}, 0)
    screen_text(sc)

# safe defaults
assert config.YT_PRIVACY in ("private", "unlisted", "public")
print("checks ok:", json.dumps({"scenes": len(s["scenes"]), "privacy_default": config.YT_PRIVACY}))

from reelbot.script_gen import _hard, SIMPLIFY_PROMPT  # noqa: E402
SIMPLIFY_PROMPT.format(lines="0: x")
assert _hard("Quantum particles move") == ["quantum", "particle"] and not _hard("tiny pieces move")
print("simple words ok")

# one video per slot: a late run belongs to its slot and skips if that slot already has a video
from datetime import datetime, timezone  # noqa: E402
from reelbot.main import slot_has_video, slot_start  # noqa: E402
U = lambda d: datetime.strptime(d, "%Y%m%d-%H%M").replace(tzinfo=timezone.utc)  # noqa: E731
assert slot_start(U("20261201-0245")) == U("20261201-0007")
assert slot_start(U("20261201-0005")) == U("20261130-2007")
assert slot_start(U("20261201-0407")) == U("20261201-0407")
hist = [{"date": "20261201-024130", "video_id": "a"}]
assert slot_has_video(hist, U("20261201-0247"))          # 2h-late GitHub run after replacement -> skip
assert not slot_has_video(hist, U("20261201-0410"))      # next slot still gets its video
late_prev = [{"date": "20261201-0230" + "00", "video_id": "b"}]
assert not slot_has_video(late_prev, U("20261201-0407")) # a late previous video never blocks the next slot
assert not slot_has_video([{"date": "20261201-030000", "video_id": None}], U("20261201-0310"))
print("slot guard ok")

# formats rotate: never the same as either of the last two
from reelbot.script_gen import pick_format  # noqa: E402
for _ in range(50):
    assert pick_format(["what_if", "rare_history"]) not in ("what_if", "rare_history")
print("formats ok")

# a new picture at least every ~2.4 s, and two shots in a row are never the same kind
from reelbot.spec import plan_shots  # noqa: E402
_sc = [{"start": 0, "end": 3.4, "props": [{"name": "cat"}], "background": "a"},
       {"start": 3.4, "end": 7.0, "props": [{"name": "cat"}], "background": "a"},
       {"start": 7.0, "end": 12.0, "shot": "closeup", "background": "b"}]
_sh = plan_shots(_sc)
assert all(x["end"] - x["start"] <= 2.6 for x in _sh), _sh
# two "base" shots in a row are fine: each new base shot gets a new camera framing + rack focus
assert all(a["kind"] != b["kind"] or a["kind"] == "base" for a, b in zip(_sh, _sh[1:])), _sh
_scn = [dict(x, narration="the cat stretched its paws") for x in _sc]
assert any(x["kind"] in ("hero", "detail") for x in plan_shots(_scn)), plan_shots(_scn)  # named subject still gets close-ups
print("shots ok")

# agent pipeline: ideation dedupe, audit code checks, metadata
from reelbot.agents.ideation import is_duplicate  # noqa: E402
from reelbot.agents.audit import code_checks  # noqa: E402
from reelbot.agents.publish import metadata  # noqa: E402
assert is_duplicate("What If the Moon Disappeared?", ["What if the moon disappeared"])
assert not is_duplicate("Why Do Onions Make You Cry?", ["What if the moon disappeared"])
_d = {"scenes": [{"narration": "What if the Moon vanished tonight?", "emotion": "dramatic", "card": {"type": "headline", "title": "NO MOON?"}}]
      + [{"narration": f"Line number {i} adds one more new idea here.", "emotion": "calm"} for i in range(11)]}
_n = code_checks(_d)
assert any("emotion" in n for n in _n) and _d["music"] in ("mysterious", "epic", "warm", "tense"), _n
_d2 = {"scenes": [{"narration": "Your stomach is full of acid.", "card": {"type": "headline", "title": "LIQUID FIRE"}}]}
assert any("hook card" in n for n in code_checks(_d2))
_m = metadata({"title": "WHAT IF THE MOON DISAPPEARED TONIGHT AND NEVER EVER CAME BACK AGAIN?", "tags": ["Moon", "moon", "space!"],
               "scenes": [{"narration": "What if the Moon vanished?"}], "description": "Facts."})
assert len(_m["title"]) <= 61 and not _m["title"].isupper() and _m["tags"] == ["moon", "space"], _m
print("agents ok")

# Gemini calls: best model first; limit-reached models go to the back; overload -> wait and retry; light jobs on older models
import json as _json  # noqa: E402
from reelbot import script_gen as _g  # noqa: E402
_g.config.GEMINI_API_KEY = _g.config.GEMINI_API_KEY or "test"
_g._models_cache, _g._limited = ["m-3.8-flash", "m-3.6-flash", "m-3-flash"], set()
_sleep, _post = _g.time.sleep, _g.requests.post
_g.time.sleep = lambda s: None
class _R:
    def __init__(s, c): s.status_code, s.text = c, ""
    def json(s): return {"candidates": [{"content": {"parts": [{"text": _json.dumps({"ok": 1})}]}}]}
def _run(codes, **kw):
    calls, it = [], iter(codes)
    _g.requests.post = lambda url, **k: (calls.append(url.split("/models/")[1].split(":")[0]), _R(next(it)))[1]
    assert _g.call_gemini([{"text": "x"}], 0.5, **kw) == {"ok": 1}
    return calls
assert _run([503] * 6 + [200]) == ["m-3.8-flash"] * 2 + ["m-3.6-flash"] * 2 + ["m-3-flash"] * 2 + ["m-3.8-flash"]
assert _run([200], light=True) == ["m-3-flash"]
assert _run([429, 200]) == ["m-3.8-flash", "m-3.6-flash"] and _run([200]) == ["m-3.6-flash"]
_g.time.sleep, _g.requests.post, _g._models_cache, _g._limited = _sleep, _post, None, set()
print("gemini calls ok")

# figures of speech never break things; real breaking still does; flips are detected
from reelbot.spec import normalize_script as _ns  # noqa: E402
_st = lambda t, n: next(p.get("state") for p in _ns({"scenes": [{"narration": t, "props": [{"name": n}]}]})["scenes"][0]["props"])  # noqa: E731
assert _st("Cats seem to break a basic law of physics.", "cat") is None
assert _st("The boat cracks apart in the storm.", "boat") == "broken"
assert _st("It twists in mid-air and lands on its feet.", "cat") == "flip"
print("states ok")

# word-keyed beats: props/cards/list items happen on their spoken word; explaining scenes are never cut away from
from reelbot.spec import build_render_spec as _brs, normalize_script as _ns2  # noqa: E402
_s = _ns2({"scenes": [{"narration": "The world suddenly mutes.", "props": [{"name": "speaker", "state": "muted", "state_on": "mutes"}],
                       "card": {"type": "list", "items": [{"label": "TRAFFIC", "on": "world", "strike_on": "mutes"}]}}]})
_w = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate("The world suddenly mutes.".split())]
_sp = _brs(_s, _w, [2.0], "x.wav")
assert _sp["scenes"][0]["props"][0]["state_t0"] == 1.5, _sp["scenes"][0]["props"]
_it = _sp["scenes"][0]["card"]["items"][0]
assert _it["at"] == 0.5 and _it["strike_at"] == 1.5, _it
assert all(x["kind"] == "base" for x in _sp["shots"]), _sp["shots"]
from reelbot.agents.audit import _digits  # noqa: E402
assert "60" in _digits("over sixty percent")
print("beats ok")

# the owner's lessons are fed to every writer/audit/review prompt
from reelbot.script_gen import lessons as _lessons  # noqa: E402
assert "SIDE BY SIDE" in _lessons() and "LITERAL" in _lessons()
print("lessons ok")

# 2 Dec: new topic mix, exact species, close-ups only of what the line names
from reelbot import config as _cfg  # noqa: E402
from reelbot.agents.ideation import OLD_FORMATS, BATCH_PROMPT  # noqa: E402
assert all(f in _cfg.FORMATS for f in _cfg.FORMAT_MIX) and len(_cfg.FORMAT_MIX) == 6
assert _cfg.FORMAT_MIX.count("what_if") == 2 and _cfg.FORMAT_MIX.count("rare_history") == 2
assert all(v in _cfg.FORMATS for v in OLD_FORMATS.values())
BATCH_PROMPT.format(n=6, previous="- a", themes="t", formats="f", mix="m")
from reelbot.spec import prune_undrawn  # noqa: E402
_s = {"objects": {"goldfish": "orange fish", "maze_x9": "a maze"},
      "scenes": [{"props": [{"name": "goldfish"}, {"name": "maze_x9"}], "symbols": [], "card": {"type": "none"}}]}
prune_undrawn(_s, {})
_names = [p["name"] for p in _s["scenes"][0]["props"]]
assert "maze_x9" not in _names and "goldfish" not in _names, _names
_sc2 = [{"start": 0, "end": 4.5, "narration": "Researchers played a sound before feeding them.", "background": "lab",
         "card": {"type": "none"}, "props": [{"name": "speaker"}], "character": {"expression": "neutral"}},
        {"start": 4.5, "end": 9, "narration": "The speaker blasted the sound again.", "background": "lab",
         "card": {"type": "none"}, "props": [{"name": "speaker"}], "character": {"expression": "neutral"}}]
_k = [(s["scene"], s["kind"]) for s in plan_shots(_sc2)]
assert all(k not in ("hero", "detail") for i, k in _k if i == 0), _k   # line doesn't name the speaker: no zoom
assert all(k != "detail" for i, k in _k), _k                          # no part named: whole speaker stays in frame
from reelbot.draw import _sanitize  # noqa: E402
assert _sanitize('<circle r="5"/><text>hi</text><ellipse rx="3" ry="2"/>') and "text" not in _sanitize('<circle r="5"/><text>hi</text>')
print("species/close-up/topics ok")

# drawing library: names used in scenes get their realistic drawing; list parses; builder only uses the test key
import reelbot.spec as _spec  # noqa: E402
_spec.LIBRARY["zz_goldfish"] = "<circle r='3'/>"
assert _spec.library_for([{"props": [{"name": "zz_goldfish"}], "symbols": [], "card": {"type": "none"}}]) == {"zz_goldfish": "<circle r='3'/>"}
assert _spec._prop_name("zz_goldfish") == "zz_goldfish"
del _spec.LIBRARY["zz_goldfish"]
import sys  # noqa: E402
sys.path.insert(0, "scripts")
import build_library  # noqa: E402
assert len(build_library.wanted()) >= 500
_wf = open(".github/workflows/reels.yml").read()
assert "build_library.py" in _wf and "secrets.GEMINI_TEST_API_KEY }}   # no fallback" in _wf
print("library ok")
