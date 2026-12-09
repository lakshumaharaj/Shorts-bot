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
assert slot_start(U("20261201-1245")) == U("20261201-1107")  # 4 slots: 11:07, 13:37, 16:07, 18:37 UTC
assert slot_start(U("20261201-1000")) == U("20261130-1837")
assert slot_start(U("20261201-1337")) == U("20261201-1337")
assert slot_start(U("20261201-1333")) == U("20261201-1337")   # GitHub started it 4 min early
hist = [{"date": "20261201-111130", "video_id": "a"}]
assert slot_has_video(hist, U("20261201-1247"))          # late GitHub run after replacement -> skip
assert not slot_has_video(hist, U("20261201-1340"))      # next slot still gets its video
late_prev = [{"date": "20261201-1330" + "00", "video_id": "b"}]
assert not slot_has_video(late_prev, U("20261201-1337")) # a late previous video never blocks the next slot
assert not slot_has_video([{"date": "20261201-113000", "video_id": None}], U("20261201-1140"))
ahead = [{"date": "20261201-183700", "video_id": "c"}]   # a 3D video made ahead for the 18:37 slot
assert not slot_has_video(ahead, U("20261201-1610")) and slot_has_video(ahead, U("20261201-1840"))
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
# busy: one try per model, at most 2 models per round, then a pause (no 10 s hammering that eats the daily limit)
assert _run([503, 503, 200]) == ["m-3.8-flash", "m-3.6-flash", "m-3.8-flash"]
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
assert all(f in _cfg.FORMATS for f in _cfg.FORMAT_MIX) and len(_cfg.FORMAT_MIX) == 4
assert _cfg.FORMAT_MIX.count("what_if") == 1 and _cfg.FORMAT_MIX.count("animal_power") == 1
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
assert _spec.library_for([{"narration": "A zz goldfish swims.", "props": [{"name": "zz_goldfish"}], "symbols": [],
                           "card": {"type": "none"}}]) == {"zz_goldfish": "<circle r='3'/>"}
# only when the script names it: a library drawing the narration never mentions is not used
assert _spec.library_for([{"narration": "Water is wet.", "props": [{"name": "zz_goldfish"}], "symbols": [],
                           "card": {"type": "none"}}]) == {}
assert _spec.named_in("sea_turtle", "Sea turtles swim far") and _spec.named_in("goldfish", "the goldfish forgot")
assert not _spec.named_in("lion", "a line of people") and not _spec.named_in("crab", "he crashed")
assert _spec._prop_name("zz_goldfish") == "zz_goldfish"
del _spec.LIBRARY["zz_goldfish"]
import sys  # noqa: E402
sys.path.insert(0, "scripts")
import build_library  # noqa: E402
assert len(build_library.wanted(None)) >= 500 and len(build_library.wanted()) == 250   # owner: 250 Shorts + 250 Reels
_wf = open(".github/workflows/reels.yml").read()
assert "build_library.py" in _wf and "secrets.GEMINI_TEST_API_KEY }}   # no fallback" in _wf
print("library ok")

# 2 Dec quota incident: busy/limit answers must never burn the main key's daily quota
import reelbot.script_gen as _sg  # noqa: E402
class _R:  # fake HTTP response
    def __init__(self, code, text=""):
        self.status_code, self.text = code, text
    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": '{"ok": 1}'}]}}]}
_orig_post, _orig_sleep, _orig_models, _orig_key = _sg.requests.post, _sg.time.sleep, _sg._models, _sg.config.GEMINI_API_KEY
_sg.time.sleep = lambda s: None
_sg._models = lambda: ["m1", "m2", "m3", "m4", "m5"]
_sg.config.GEMINI_API_KEY = "test"
import os  # noqa: E402
_saved_fb = {k: os.environ.pop(k, None) for k in ("GROQ_API_KEY", "OPENROUTER_API_KEY")}
def _run(code):
    _sg.USAGE.update(attempts=0, ok=0); _sg._limited.clear()
    _sg.requests.post = lambda *a, **k: _R(code)
    try:
        _sg.call_gemini([{"text": "x"}], 0.5, tag="t")
    except _sg.ScriptError:
        pass
    return _sg.USAGE["attempts"]
assert _run(503) <= _sg.MAX_TRIES_PER_CALL, _sg.USAGE          # Google busy: capped, no hammering
assert _run(429) <= 6, _sg.USAGE                               # daily limit: one quick look at each model, then stop
_sg.USAGE.update(attempts=0, ok=0); _sg._limited.clear()
_sg.requests.post = lambda *a, **k: _R(200)
assert _sg.call_gemini([{"text": "x"}], 0.5) == {"ok": 1} and _sg.USAGE == {"attempts": 1, "ok": 1}
# 6 videos x budget must fit comfortably in the key's daily limit (observed ~45-60 requests incl. busy answers)
assert 6 * _sg.RUN_BUDGET <= 54, _sg.RUN_BUDGET
_sg.USAGE.update(attempts=_sg.RUN_BUDGET - 1); assert _sg.spare() == 1   # extras are skipped when spare() is low
_sg.USAGE.update(attempts=0, ok=0)
_sg.requests.post, _sg.time.sleep, _sg._models, _sg.config.GEMINI_API_KEY = _orig_post, _orig_sleep, _orig_models, _orig_key
for k, v in _saved_fb.items():
    if v is not None:
        os.environ[k] = v
print("quota guard ok")

# backup key: used ONLY when every model on the main key says "limit reached"; never for busy servers
_sg.time.sleep = lambda s: None
_sg._models = lambda: ["m1", "m2", "m3", "m4", "m5"]
_sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY = "MAIN", "BACKUP"
_seen = []
def _post(url, **k):
    key = k["headers"]["x-goog-api-key"]; _seen.append(key)
    return _R(429) if key == "MAIN" else _R(200)
_sg.requests.post = _post
_sg.USAGE.update(attempts=0, ok=0); _sg._limited.clear(); _sg._ON_BACKUP["on"] = False
assert _sg.call_gemini([{"text": "x"}], 0.5) == {"ok": 1}
assert _seen[:5] == ["MAIN"] * 5 and _seen[5:] == ["BACKUP"] and _sg.USAGE.get("backup"), _seen
# busy main key never switches to the backup
_sg.config.GEMINI_API_KEY = "MAIN"; _sg._ON_BACKUP["on"] = False; _sg.USAGE.pop("backup", None); _seen.clear()
_sg.requests.post = lambda url, **k: (_seen.append(k["headers"]["x-goog-api-key"]), _R(503))[1]
_sg._limited.clear()
try:
    _sg.call_gemini([{"text": "x"}], 0.5)
except _sg.ScriptError:
    pass
assert set(_seen) == {"MAIN"} and len(_seen) <= _sg.MAX_TRIES_PER_CALL, _seen
# no backup configured -> main key only, fails cleanly
_sg.config.GEMINI_BACKUP_API_KEY = ""
# daily budget: shared fairly among the videos left before the 08:00 UTC reset
from datetime import datetime as _dt, timezone as _tz  # noqa: E402
_h = [{"date": "20261202-081000", "gemini": {"attempts": 20}}, {"date": "20261202-121000", "gemini": {"attempts": 10}},
      {"date": "20261202-051000", "gemini": {"attempts": 99}}]
assert _sg.plan_budget(_h, _dt(2026, 12, 2, 16, 7, tzinfo=_tz.utc)) == 8       # (54-30)//3 (4 videos a day)
# learning: the main key ran out at 40 requests on 2 Dec -> from then on the bot plans for 36, not 54
_hl = [{"date": "20261202-081000", "gemini": {"attempts": 20}}, {"date": "20261202-121000", "gemini": {"attempts": 12}},
       {"date": "20261202-161000", "gemini": {"attempts": 11, "backup": True, "main_attempts": 8}}]
assert _sg.plan_budget(_hl, _dt(2026, 12, 3, 8, 7, tzinfo=_tz.utc)) == 9       # 36//4
assert _sg.plan_budget([], _dt(2026, 12, 3, 8, 7, tzinfo=_tz.utc)) == 12        # fresh day: 54//4, capped at 12
assert _sg.plan_budget([], _dt(2026, 12, 3, 4, 7, tzinfo=_tz.utc)) == 12        # last video of the day, all left
assert _sg.plan_budget(_h * 3, _dt(2026, 12, 2, 20, 7, tzinfo=_tz.utc)) == 5    # overspent: plain video, no extras
# upload: retries a hiccup, stops at once on an expired YouTube login
import types as _types  # noqa: E402
_yt = sys.modules.setdefault("reelbot.youtube", _types.ModuleType("reelbot.youtube"))   # CI has no Google libs
_yt.upload = getattr(_yt, "upload", None)
from reelbot.agents import publish as _pub  # noqa: E402
_calls = []
def _flaky(v, s):
    _calls.append(1)
    if len(_calls) < 2:
        raise ConnectionError("reset")
    return "VID"
_yt_orig, _yt.upload = _yt.upload, _flaky
assert _pub.upload("x.mp4", {"title": "T", "scenes": [{"narration": "a"}]}, wait=0) == "VID" and len(_calls) == 2
_calls.clear()
_yt.upload = lambda v, s: (_calls.append(1), (_ for _ in ()).throw(RuntimeError("invalid_grant: Token has been expired")))[1]
try:
    _pub.upload("x.mp4", {"title": "T", "scenes": [{"narration": "a"}]}, wait=0)
    raise AssertionError("should have stopped")
except _pub.LoginExpired:
    assert len(_calls) == 1
_yt.upload = _yt_orig
_sg.RUN_BUDGET = 9
_sg.requests.post, _sg.time.sleep, _sg._models, _sg.config.GEMINI_API_KEY = _orig_post, _orig_sleep, _orig_models, _orig_key
_sg.USAGE.clear(); _sg.USAGE.update(attempts=0, ok=0); _sg._ON_BACKUP["on"] = False; _sg._limited.clear()
_wf = open(".github/workflows/reels.yml").read()
assert "GEMINI_BACKUP_API_KEY: ${{ (github.ref_name == 'main' &&" in _wf and "secrets.GEMINI_TEST_API_KEY || secrets.GEMINI_API_KEY" not in _wf
print("backup key + daily budget ok")

# spare video: a slot run that can't make its own video posts the spare instead (never more than one per slot)
import reelbot.main as _mn  # noqa: E402
import reelbot.reserve as _rsv  # noqa: E402
_saved, _posted = [], []
_bk = (_mn._make, _mn.slot_has_video, _mn._latest_remote_history, _mn.load_history, _mn.save_history, _mn._is_slot_run,
       _rsv.take, _rsv.clear, _pub.upload)
def _boom(*a, **k):
    raise RuntimeError("Gemini failed: HTTP 429")   # every key used up -> spare posted at once
_claim_bk = _mn._claim_slot
_mn._make, _mn._is_slot_run, _mn._claim_slot = _boom, (lambda: True), (lambda: True)
_mn._latest_remote_history, _mn.load_history = lambda: [], lambda: []
_mn.slot_has_video = lambda h, now=None: False
_mn.save_history = lambda items: _saved.append(items[-1])
_rsv.take = lambda work: (work / "reserve.mp4", {"title": "Spare", "scenes": [{"narration": "a"}]}, "20261203")
_rsv.clear = lambda day: _posted.append("cleared")
_pub.upload = lambda v, s, **k: (_posted.append(s["title"]), "SPAREVID")[1]
assert _mn.run(upload=True, offline=False) == 0
assert _posted == ["Spare", "cleared"] and _saved[-1]["video_id"] == "SPAREVID" and _saved[-1]["from_reserve"], (_posted, _saved)
_posted.clear()
_mn.slot_has_video = lambda h, now=None: True          # slot already has a video -> the spare is NOT posted
assert _mn.run(upload=True, offline=False) == 0 and _posted == []
_mn.slot_has_video = lambda h, now=None: False
_rsv.take = lambda work: None                             # no spare available -> the original error is reported
try:
    _mn.run(upload=True, offline=False)
    raise AssertionError("should have raised")
except RuntimeError as e:
    assert "429" in str(e)
(_mn._make, _mn.slot_has_video, _mn._latest_remote_history, _mn.load_history, _mn.save_history, _mn._is_slot_run,
 _rsv.take, _rsv.clear, _pub.upload) = _bk
_mn._claim_slot = _claim_bk
print("spare video ok")

# self-sufficient without Claude: watchdog run + GitHub issue on failure (owner notified by GitHub itself)
import notify as _nt  # noqa: E402
from datetime import datetime as _d2, timezone as _tz2  # noqa: E402
assert _nt.slot_label(_d2(2026, 12, 2, 20, 9, tzinfo=_tz2.utc)) == "2:07 AM, 3 Dec"
assert _nt.slot_label(_d2(2026, 12, 2, 22, 47, tzinfo=_tz2.utc)) == "2:07 AM, 3 Dec"     # watchdog: same slot
assert _nt.slot_label(_d2(2026, 12, 2, 14, 9, tzinfo=_tz2.utc)) == "8:07 PM, 2 Dec"
assert "LOGIN" in _nt.cause("x YOUTUBE LOGIN EXPIRED y").upper() and "limit" in _nt.cause("HTTP 429")
_wf2 = open(".github/workflows/reels.yml").read()
assert "notify.py" not in _wf2   # owner wants no GitHub emails/issues
print("watchdog + notify ok")

# library drawings must move (tail, wheels, fins...) or they never pass
import build_library as _bl  # noqa: E402
assert _bl.moves('<g class="part-move"><path d="M0 0"/></g>') and _bl.moves('<g class="part-spin"/>')
assert not _bl.moves('<g class="part-glow"><circle r="4"/></g>')
print("library animation + mention rule ok")

# owner's rule: when Google is busy, the bot keeps waiting/retrying for the full 15 minutes before giving up,
# even when some models also said "limit reached" (2:07 AM, 3 Dec: a retry cap made it quit after 6 minutes)
_slept = []
_sg.time.sleep = lambda s: _slept.append(s)
_sg._models = lambda: ["m1", "m2", "m3", "m4", "m5"]
_sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY = "MAIN", ""
_codes = {"m1": 429, "m2": 429}
_sg.requests.post = lambda url, **k: _R(_codes.get(url.split("/models/")[1].split(":")[0], 503))
_sg._limited.clear(); _sg.USAGE.update(attempts=0, ok=0)
_clock = [0.0]
_real_time = _sg.time.time
_sg.time.time = lambda: _clock[0]
_sg.time.sleep = lambda s: (_slept.append(s), _clock.__setitem__(0, _clock[0] + s))[0]
try:
    _sg.call_gemini([{"text": "x"}], 0.5)
except _sg.ScriptError:
    pass
_sg.time.time = _real_time
assert sum(_slept) >= 12 * 60, f"gave up after {sum(_slept) / 60:.0f} min of waiting; the owner's rule is 15 minutes"
_sg.requests.post, _sg.time.sleep, _sg._models, _sg.config.GEMINI_API_KEY = _orig_post, _orig_sleep, _orig_models, _orig_key
_sg._limited.clear(); _sg.USAGE.clear(); _sg.USAGE.update(attempts=0, ok=0)
print("15-minute patience ok")

# checkpoints: a failed run's finished work (idea, script, voice) is picked up by the next run, never redone
import reelbot.checkpoint as _cp  # noqa: E402
import tempfile as _tf  # noqa: E402
_store = {}
_cp_bk = (_cp.push_files, _cp.fetch_file, _cp.enabled)
_cp.push_files = lambda branch, files, msg: (_store.update({(branch, k): v for k, v in files.items()}), True)[1]
_cp.fetch_file = lambda branch, name: _store.get((branch, name))
_cp.enabled = lambda: True
_wav = __import__("pathlib").Path(_tf.mkdtemp()) / "v.wav"
_wav.write_bytes(b"RIFF-fake-voice")
_cp.save("media", script={"title": "Saved", "scenes": []}, audit_notes=["n"], words=[{"word": "a"}], durations=[1.0],
         voice_path=str(_wav))
_got = _cp.load()
assert _got["stage"] == "media" and _got["script"]["title"] == "Saved" and _got["durations"] == [1.0]
assert __import__("base64").b64decode(_got["voice_bytes"]) == b"RIFF-fake-voice"
_old = _json.loads(_store[("checkpoint", "checkpoint.json")])
_old["saved_at"] = "2020-01-01T00:00:00+00:00"
_store[("checkpoint", "checkpoint.json")] = _json.dumps(_old).encode()
assert _cp.load() is None                                         # too old: start fresh
_cp.push_files, _cp.fetch_file, _cp.enabled = _cp_bk
assert not _cp.enabled() or __import__("os").environ.get("GITHUB_ACTIONS")   # off outside GitHub Actions runs
print("checkpoints ok")

# owner's rule (3 Dec): Google busy -> same video again 22 min later, at most 2 times, then leave the slot;
# both keys used up -> leave at once; other automatic runs don't jump into a slot that is being handled
from reelbot import main as _m2  # noqa: E402
assert _m2.fail_reason(RuntimeError("Gemini failed after 760s: gemini-3.7-flash: HTTP 503")) == "busy"
assert _m2.fail_reason(RuntimeError("Gemini failed after 11s: gemini-3-flash-preview: HTTP 429")) == "quota"
assert _m2.MAX_RETRIES == 2
import retry as _rt  # noqa: E402
assert _rt.WAIT_MIN == 22
_wf3 = open(".github/workflows/reels.yml").read()
assert "actions: write" in _wf3 and "scripts/retry.py" in _wf3 and "timeout-minutes: 110" in _wf3
_mb = (_m2._make, _m2._is_slot_run, _m2._post_reserve, _m2._claim_slot)
_m2._is_slot_run, _m2._post_reserve, _m2._claim_slot = (lambda: True), (lambda st: False), (lambda: True)
import os as _os2  # noqa: E402
for _n, _err, _again in ((0, "HTTP 503", True), (1, "HTTP 503", True), (2, "HTTP 503", False), (0, "HTTP 429", False)):
    _os2.environ["RETRY"] = str(_n)
    _m2._make = lambda *a, _e=_err: (_ for _ in ()).throw(RuntimeError(f"Gemini failed: {_e}"))
    try:
        _m2.run(upload=True, offline=False)
    except RuntimeError:
        pass
    _f = _json.loads((_m2.config.OUT_DIR / "fail.json").read_text())
    assert _f["again"] is _again and _f["retry"] == _n, (_n, _err, _f)
_os2.environ.pop("RETRY", None)
(_m2._make, _m2._is_slot_run, _m2._post_reserve, _m2._claim_slot) = _mb
(_m2.config.OUT_DIR / "fail.json").unlink()
print("busy retries ok")

# 3 Dec owner's answers: spare made at 11:00 IST from leftovers; quality steps never skipped; library runs on GitHub
_wf4 = open(".github/workflows/reels.yml").read()
assert '"45 6 * * *"' in _wf4 and '"41 8 * * *"' not in _wf4
_lw = open(".github/workflows/library.yml").read()
assert "secrets.GEMINI_TEST_API_KEY }}   # no fallback" in _lw and "GEMINI_BACKUP" not in _lw and "group: library" in _lw
assert "spare() <" not in open("reelbot/main.py").read()
print("owner answers ok")

# 3 Dec: spare video may use main -> backup -> test keys; every video (slot or spare) follows the 22-min x2 rule;
# the library never runs while the spare video is being made
_sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY, _sg.config.GEMINI_SPARE_EXTRA_KEY = "MAIN", "BACKUP", "TEST"
_sg._ON_BACKUP.clear(); _sg._ON_BACKUP["on"] = False
assert _sg._use_backup("t") and _sg.config.GEMINI_API_KEY == "BACKUP"
assert _sg._use_backup("t") and _sg.config.GEMINI_API_KEY == "TEST"
assert not _sg._use_backup("t")                                    # nothing left: fail cleanly
_sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY, _sg.config.GEMINI_SPARE_EXTRA_KEY = _orig_key, "", ""
_sg._ON_BACKUP.clear(); _sg._ON_BACKUP["on"] = False; _sg.USAGE.clear(); _sg.USAGE.update(attempts=0, ok=0)
from datetime import datetime as _d3, timezone as _tz3  # noqa: E402
assert _bl.spare_window(_d3(2026, 12, 3, 5, 30, tzinfo=_tz3.utc)) and not _bl.spare_window(_d3(2026, 12, 3, 8, 23, tzinfo=_tz3.utc))
_wf5 = open(".github/workflows/reels.yml").read()
assert "GEMINI_SPARE_EXTRA_KEY: ${{ (github.ref_name == 'main' && (github.event.schedule == '45 6" in _wf5
assert "inputs.mode == 'reserve')\n        env:\n          GH_TOKEN" in _wf5        # retry step also covers the spare
# spare-video run that fails because Google is busy -> retried like any video
_mb2 = (_m2._make,)
_os2.environ["RETRY"] = "0"
_m2._make = lambda *a: (_ for _ in ()).throw(RuntimeError("Gemini failed: HTTP 503"))
try:
    _m2.run(upload=False, offline=False, reserve=True)
except RuntimeError:
    pass
_f2 = _json.loads((_m2.config.OUT_DIR / "fail.json").read_text())
assert _f2["again"] is True, _f2
(_m2.config.OUT_DIR / "fail.json").unlink(); _os2.environ.pop("RETRY", None)
_m2._make = _mb2[0]
print("spare keys + spare retries ok")

# 3 Dec: busy slot A (after its 2 retries) -> finished video carries to slot B; slot B fails too (after 2 retries)
# -> video dropped and a spare short posted; spare stock = 12 shorts from 12 different days
import reelbot.checkpoint as _ck  # noqa: E402
_ckb = (_ck.info, _ck.mark_slot_failed, _ck.clear)
_log = []
_state = {"stage": "media", "slots_failed": 0}
_ck.info = lambda: dict(_state)
_ck.mark_slot_failed = lambda: (_log.append("carried"), _state.update(slots_failed=_state["slots_failed"] + 1))[0]
_ck.clear = lambda: _log.append("dropped")
_mb3 = (_m2._make, _m2._is_slot_run, _m2._post_reserve, _m2._claim_slot)
_m2._is_slot_run, _m2._claim_slot = (lambda: True), (lambda: True)
_m2._post_reserve = lambda st: (_log.append("spare"), True)[1]
_m2._make = lambda *a: (_ for _ in ()).throw(RuntimeError("Gemini failed: HTTP 503"))
_os2.environ["RETRY"] = "2"   # the slot's last retry
try:
    _m2.run(upload=True, offline=False)          # slot A, last try
except RuntimeError:
    pass
assert _log == ["carried"], _log                 # no spare yet: the video moves to slot B
assert _m2.run(upload=True, offline=False) == 0  # slot B, last try fails too
assert _log == ["carried", "dropped", "spare"], _log
(_m2._make, _m2._is_slot_run, _m2._post_reserve, _m2._claim_slot) = _mb3
(_ck.info, _ck.mark_slot_failed, _ck.clear) = _ckb
_os2.environ.pop("RETRY", None)
_fj = _m2.config.OUT_DIR / "fail.json"
if _fj.exists():
    _fj.unlink()
assert _rsv.STOCK == 12
_rsb = _rsv.stock
_rsv.stock = lambda: ["20261201", "20261202"]
assert _rsv.need_new(_d3(2026, 12, 3, 5, 30, tzinfo=_tz3.utc))          # 3 Dec: room and none made today
assert not _rsv.need_new(_d3(2026, 12, 2, 5, 30, tzinfo=_tz3.utc))      # 2 Dec already has one
_rsv.stock = lambda: [f"202612{d:02d}" for d in range(1, 13)]
assert not _rsv.need_new(_d3(2026, 12, 20, 5, 30, tzinfo=_tz3.utc))     # stock full (12)
_rsv.stock = _rsb
print("carry-over + 12 spare shorts ok")

# 3 Dec timetable: no backup/watchdog crons in the video queue (they could push out a waiting retry); a 1-minute
# watchdog in its own queue 45 min after each slot; spare at 12:15/13:00 IST in its own queue; library <= 80% of test key
_wf6 = open(".github/workflows/reels.yml").read()
assert "27 1,5,9" not in _wf6 and "47 2,6,10" not in _wf6 and "format('spare-{0}'" in _wf6
_wd = open(".github/workflows/watchdog.yml").read()
assert '"52 11 * * *"' in _wd and '"22 19 * * *"' in _wd and "group: watchdog" in _wd
import watchdog as _wdg  # noqa: E402
_k, _st = _wdg.slot_key(_d3(2026, 12, 3, 11, 52, tzinfo=_tz3.utc))
assert _k == "20261203-1107"
assert _wdg.has_video([{"date": "20261203-113000", "video_id": "x"}], _st)
assert not _wdg.has_video([{"date": "20261203-103000", "video_id": "x"}], _st)
assert _bl.library_cap({"capacity": 100}) == 80 and _bl.library_cap({"capacity": None}) is None
print("timetable ok")

# spare short must fit its 1h20m window (12:15 - 1:35 PM IST = 06:45 - 08:05 UTC)
assert _rsv.minutes_left(_d3(2026, 12, 3, 6, 45, tzinfo=_tz3.utc)) == 80
assert _rsv.minutes_left(_d3(2026, 12, 3, 7, 40, tzinfo=_tz3.utc)) == 25 < _rsv.NEEDS_MIN   # too late: wait for tomorrow
print("spare window ok")

# 3 Dec 10:07 AM bug: every main model said "limit reached" but the LAST model tried was a retired one (HTTP 404),
# so the bot never switched to the backup key. Any mix of quota + retired models (no busy) must switch.
_mm = (_sg._models, _sg._try_model, _sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY)
_sg._models = lambda: ["m-new", "m-old"]
_sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY = "MAIN", "BACKUP"
_sg._ON_BACKUP.clear(); _sg._ON_BACKUP["on"] = False; _sg._limited.clear()
def _fake_try(model, *a):
    if _sg.config.GEMINI_API_KEY == "BACKUP" and model == "m-new":
        return {"ok": 1}, None, "ok"
    return (None, "HTTP 429", "quota") if model == "m-new" else (None, "HTTP 404 no longer available", "skip")
_sg._try_model = _fake_try
assert _sg.call_gemini([{"text": "x"}], 0.5, tag="t") == {"ok": 1} and _sg.config.GEMINI_API_KEY == "BACKUP"
(_sg._models, _sg._try_model, _sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY) = _mm
_sg._ON_BACKUP.clear(); _sg._ON_BACKUP["on"] = False; _sg._limited.clear(); _sg.USAGE.clear(); _sg.USAGE.update(attempts=0, ok=0)
print("backup switch with retired model ok")

# 3 Dec owner's rule: when main AND backup are used up, the test key may run ONLY the quality steps; afterwards the
# run goes back to its own key, and outside a quality step the test key is never used for a daily video
_qq = (_sg._models, _sg._try_model, _sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY, _sg.config.GEMINI_QUALITY_EXTRA_KEY)
_sg._models = lambda: ["m1"]
_sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY, _sg.config.GEMINI_QUALITY_EXTRA_KEY = "MAIN", "BACKUP", "TEST"
_sg._ON_BACKUP.clear(); _sg._ON_BACKUP["on"] = False; _sg._limited.clear()
_sg._try_model = lambda m, *a: ({"ok": 1}, None, "ok") if _sg.config.GEMINI_API_KEY == "TEST" else (None, "HTTP 429", "quota")
try:
    _sg.call_gemini([{"text": "x"}], 0.5, tag="t")                   # not a quality step: main -> backup -> fail
    raise AssertionError("test key used outside a quality step")
except _sg.ScriptError:
    pass
assert _sg.config.GEMINI_API_KEY == "BACKUP"
with _sg.quality_step():
    assert _sg.call_gemini([{"text": "x"}], 0.5, tag="audit") == {"ok": 1} and _sg.config.GEMINI_API_KEY == "TEST"
assert _sg.config.GEMINI_API_KEY == "BACKUP" and not _sg._QUALITY["on"]   # back to the video's own key
_wf6 = open(".github/workflows/reels.yml").read()
assert "GEMINI_QUALITY_EXTRA_KEY: ${{ (github.ref_name == 'main' && !(github.event_name == 'workflow_dispatch' && inputs.upload != true" in _wf6
assert open("reelbot/main.py").read().count("with quality_step():") == 2
(_sg._models, _sg._try_model, _sg.config.GEMINI_API_KEY, _sg.config.GEMINI_BACKUP_API_KEY, _sg.config.GEMINI_QUALITY_EXTRA_KEY) = _qq
_sg._ON_BACKUP.clear(); _sg._ON_BACKUP["on"] = False; _sg._limited.clear(); _sg.USAGE.clear(); _sg.USAGE.update(attempts=0, ok=0)
print("quality steps on test key (last resort only) ok")

# 3 Dec owner's split: 250 Shorts + 250 Reels drawings, no overlap; Reels hand-over keeps only passing, moving drawings
_split = _json.loads(open("scripts/library_split.json").read())
assert len(_split["shorts"]) == 250 and len(_split["reels"]) == 250 and not set(_split["shorts"]) & set(_split["reels"])
import scripts.import_library as _il  # noqa: E402
_saved_lib = (_il.load, _il.save)
_box = {}
_il.load, _il.save = (lambda: {}), (lambda d: _box.update(d))
_r0 = _split["reels"][0]
_a, _s = _il.merge({_r0: {"svg": '<g class="part-move"/>', "score": 9}, _split["reels"][1]: {"svg": "<g/>", "score": 9},
                    _split["shorts"][0]: {"svg": '<g class="part-move"/>', "score": 9}})
assert (_a, _s) == (1, 2) and list(_box) == [_r0] and _box[_r0]["from"] == "reels"
_il.load, _il.save = _saved_lib
print("library split + reels hand-over ok")

# 3 Dec "fully automated": the watchdog revives a claimed slot whose run died without ending its tries, never a slot
# whose tries ended on purpose, and never while a run is active
import scripts.watchdog as _wd  # noqa: E402
from datetime import datetime as _d4, timezone as _tz4  # noqa: E402
def _wd_try(state, active=False):
    calls = []
    def _sh(*a):
        calls.append(a)
        class R:  # noqa: N801
            returncode, stderr = 0, ""
            stdout = ""
        r = R()
        if a[:3] == ("git", "ls-remote", "--heads"):
            r.stdout = "x refs/heads/slotstate"
        elif a[:2] == ("git", "show"):
            r.stdout = _json.dumps(state)
        elif a[:3] == ("gh", "run", "list"):
            r.stdout = "123" if active else ""
        return r
    _wd.sh = _sh
    _os2.environ["GITHUB_REPOSITORY"] = "o/r"
    _wd.main()
    return [c for c in calls if c[:3] == ("gh", "workflow", "run")]
_k = _wd.slot_key(_d4.now(_tz4.utc))[0]
_hp = _wd.Path("data/history.json")
assert _wd_try({"slot": _k, "closed": "left after its tries"}) == [] or _wd.has_video(_json.loads(_hp.read_text()), _wd.slot_key(_d4.now(_tz4.utc))[1])
if not _wd.has_video(_json.loads(_hp.read_text()) if _hp.exists() else [], _wd.slot_key(_d4.now(_tz4.utc))[1]):
    assert _wd_try({"slot": _k, "closed": "posted"}) == []
    assert _wd_try({"slot": _k}, active=True) == []
    _rv = _wd_try({"slot": _k})
    assert len(_rv) == 1 and "retry=1" in _rv[0]                     # died mid-run: revived as a retry
    _nv = _wd_try({"slot": "other"})
    assert len(_nv) == 1 and "retry=1" not in _nv[0]                 # never started: normal start
assert '"7 21 * * *"' in open(".github/workflows/watchdog.yml").read()   # second look 2.5 h after each slot
assert "-c constraints.txt" in open(".github/workflows/reels.yml").read() and "kokoro==" in open("constraints.txt").read()
_mm2 = open("reelbot/main.py").read()
assert _mm2.count("_close_slot(") >= 4 and "except publish.LoginExpired:" in _mm2
print("watchdog revival + pinned packages + slot closing ok")

# ---- Problem Manager + Marketing Manager (7 Dec 2026) ----
import sys as _sys7  # noqa: E402
import tempfile as _tf7  # noqa: E402
from pathlib import Path as _P7  # noqa: E402
_sys7.path.insert(0, "scripts")
import problem_manager as _pm  # noqa: E402
assert [k for k, _, _ in _pm.classify("YOUTUBE LOGIN EXPIRED x\nKeyError: 'scenes'\nHTTP 503")] == ["owner", "code_bug", "busy"]
assert _pm.classify("models/gemini-2.5-flash is no longer available")[0][:2] == ("retired", "gemini-2.5-flash")
from reelbot.agents import marketing as _mkt, ideation as _idn  # noqa: E402
from datetime import datetime as _dt7, timezone as _tz7  # noqa: E402
_mkt.FILE = _P7(_tf7.mkdtemp()) / "m.json"
_n7 = _dt7.now(_tz7.utc).strftime("%Y%m%d-%H%M%S")
_mkt.FILE.write_text(json.dumps({"date": _n7, "brief_date": _n7, "brief": {"working": ["space"], "ideas": [
    {"title": "What If the Moon Had Rings?", "format": "what_if", "hook": "Picture rings over the moon.", "why": "x"},
    {"title": "The Comet Everyone Saw Twice", "format": "rare_history", "hook": "It came back.", "why": "y"},
    {"title": "The Comet Nobody Saw Again Ever", "format": "rare_history", "hook": "Gone.", "why": "z"}]}}))
_pl = {"ideas": []}
assert _idn._add_marketing_ideas(_pl, []) == 1 and _pl["ideas"][0]["source"] == "marketing"
assert _idn._add_marketing_ideas(_pl, []) == 1
assert _idn._add_marketing_ideas(_pl, []) == 0   # at most 2 a day
import reelbot.script_gen as _sg7  # noqa: E402
_sg7.RETIRED = _P7(_tf7.mkdtemp()) / "r.json"
_sg7.RETIRED.write_text('["old-model"]')
assert "old-model" in _sg7._retired()
print("managers ok")

# ---- auto-fix safety (7 Dec 2026) ----
import auto_fix as _af  # noqa: E402
_af.ROOT = _P7(_tf7.mkdtemp())
(_af.ROOT / "reelbot").mkdir()
(_af.ROOT / "reelbot" / "x.py").write_text("def f(d):\n    return d['scenes']\n")
assert _af._check_and_apply([{"file": "reelbot/x.py", "old": "d['scenes']", "new": "d.get('scenes', [])"}]) == ""
assert "outside" in _af._check_and_apply([{"file": ".github/workflows/reels.yml", "old": "a", "new": "b"}])
assert "protected" in _af._check_and_apply([{"file": "reelbot/x.py", "old": "def f(d):", "new": "def f(d):  # YT_PRIVACY public"}])
assert "breaks" in _af._check_and_apply([{"file": "reelbot/x.py", "old": "def f(d):", "new": "def f(d"}])
_tb = _pm._traceback("2026-12-07T10:00:00.1Z Traceback (most recent call last):\n2026-12-07T10:00:00.3Z KeyError: 'x'\n", "KeyError: 'x'")
assert _tb.startswith("Traceback"), _tb
print("auto-fix safety ok")

# ---- no repeated topics (8 Dec 2026) ----
from reelbot.agents.ideation import same_topic as _same  # noqa: E402
assert _same("What If Driver Licenses Disappeared?", "What If Driver Licenses Vanished Tomorrow?")
assert _same("The 12-Cent Spite Buy That Built an Empire", "How a 12-Cent Insult Built a Trillion-Dollar Empire")
assert not _same("Why This Skyscraper Has a 660-Ton Steel Ball Inside", "Your Toaster Has No Clock Inside")
assert not _same("What If the Moon Vanished?", "What If Gravity Doubled Right Now?")
import reelbot.checkpoint as _ck8  # noqa: E402
_pd8 = _P7(_tf7.mkdtemp())
_ck8.config.DATA_DIR, _old_dd = _pd8, _ck8.config.DATA_DIR
(_pd8 / "plan.json").write_text(json.dumps({"ideas": [{"topic": "a", "used": "x"}, {"topic": "b"}], "marketing_taken": ["T"]}))
_ck8._merge_plan(json.dumps({"ideas": [{"topic": "a"}, {"topic": "b", "used": "y"}], "marketing_taken": []}))
_m8 = json.loads((_pd8 / "plan.json").read_text())
assert all(i.get("used") for i in _m8["ideas"]) and _m8["marketing_taken"] == ["T"], _m8
_ck8.config.DATA_DIR = _old_dd
print("no repeated topics ok")
