"""Fast offline checks run on every push (no API keys needed)."""
import json

from reelbot.script_gen import CHECK_PROMPT, SCHEMA_HINT, WRITER_PROMPT
from reelbot.spec import normalize_script, prompt_catalog
from reelbot import config

# prompts must format without KeyError (literal braces must be doubled)
WRITER_PROMPT.format(category="x", previous="- a", catalog=prompt_catalog(), schema=SCHEMA_HINT)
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
