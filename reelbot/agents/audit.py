"""Agent 2 - Script & Statement Audit.

Inspects every line, the on-screen text and every bold factual statement BEFORE anything is rendered:
- free code checks: pacing (words per line, total length), hook length, hook card matches line 1, repetition,
  rhythm (same emotion/opening too many times), hard words, music mood;
- one AI review: facts, exaggerations, flow and clarity, with exact fixes.
It applies safe fixes itself; anything that needs rewriting goes back to the ideation agent as targeted notes.
The caller allows at most 2 rewrites, so this can never loop forever.
"""
import json
import re
from collections import Counter

from ..script_gen import HARD_WORDS, _gemini, lessons, screen_text

MOODS = ("mysterious", "epic", "warm", "tense")
STOP = set("""a an the and or but so of to in on at for with by from as is are was were be been it its this that these
those you your we our they their he she his her them i me my not no yes do does did can could would should will just
than then there here what when why how who which into out up down over very really more most much many some any all
one two three about like""".split())

AUDIT_PROMPT = """You are the script auditor of a hit YouTube Shorts channel. Nothing is rendered until you approve.
Review this 35-50 second script line by line.

Title: {title}
Lines (index: narration   [on screen: card / popup / label]):
{lines}
Factual claims listed by the writer:
{claims}

Check:
1. FACTS: every bold statement, number, card and popup must be accurate and well established. No made-up
   multipliers, no exaggerations, no unfair comparisons (compare like with like).
2. FLOW & RHYTHM: each line follows from the one before; no line repeats an earlier idea; the energy builds;
   a reason to keep watching every ~10 seconds; the last line flows back into line 1 for a loop.
3. CLARITY: a 13-year-old understands every line instantly; no jargon.
4. HOOK: line 1 is gripping in under 2 seconds and the on-screen card says the same idea.
5. PICTURE MATCHES THE WORDS (very important): for every line, the things on screen must show what it says.
   A named person must be on screen and dressed as described ("only emperors wore purple" -> an emperor/king
   character in a PURPLE robe, made in "cast" with that colour). People doing something must be shown doing it
   ("workers boiled shells in huge vats" -> workers + a big vat with steam/fire + shells). Smells, sounds and
   feelings are shown as effects, never as a random object ("smelled like rotting fish" -> the "smell" effect,
   not a fish). Nothing on screen that the line doesn't mention (no random sand, rain or animals).
   A line that compares two things must show BOTH side by side (equation card); a line about a hidden mechanism
   (air trapped inside, sound bouncing) must show the inside (cross-section, bubbles, waves).
   On-screen labels use the narration's own words ("absorbed", not "trapped") and its exact numbers.
   The same close-up object should not carry more than 2 different lines; each line shows ITS literal thing.
   Any mismatch -> rewrite_needed = true with a note naming the line and exactly what must be on screen.

Return ONLY JSON:
{{
  "pass": true,
  "fixes": [{{"scene": 0, "narration": "corrected line, same length and style"}}],
  "card_fixes": [{{"scene": 0, "title": "corrected card title"}}],
  "popup_fixes": [{{"scene": 0, "text": "corrected popup or empty string to remove"}}],
  "title_fix": "",
  "rewrite_needed": false,
  "notes": ["ONLY if rewrite_needed: problems your fixes above could NOT solve, each a precise instruction for the writer, e.g. 'lines 4-6 repeat the same idea: replace line 5 with a new consequence'. Never list fixes you already made."],
  "verdicts": [{{"claim": "...", "ok": true, "note": "..."}}]
}}
"pass" = false only if the core premise is false or misleading. Prefer exact "fixes" over "notes"."""


def _content(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z']+", text.lower()) if w not in STOP and len(w) > 3]


_UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if w != "_"}


def _digits(text: str) -> str:
    """'over sixty percent' -> 'over 60 percent', so spoken numbers can be compared with on-screen ones."""
    out, words = [], re.findall(r"[A-Za-z]+|\S", text.lower())
    i = 0
    while i < len(words):
        w = words[i]
        if w in _TENS:
            v = _TENS[w]
            if i + 1 < len(words) and words[i + 1] in _UNITS and _UNITS[words[i + 1]] < 10:
                v += _UNITS[words[i + 1]]; i += 1
            out.append(str(v))
        elif w in _UNITS:
            out.append(str(_UNITS[w]))
        elif w == "hundred" and out and out[-1].isdigit():
            out[-1] = str(int(out[-1]) * 100)
        elif w in ("thousand", "million", "billion") and out and out[-1].isdigit():
            out[-1] = str(int(out[-1]) * {"thousand": 1000, "million": 10**6, "billion": 10**9}[w]); out.append(w)
        else:
            out.append(w)
        i += 1
    return " ".join(out) + " " + text


def code_checks(d: dict) -> list[str]:
    """Free checks. Returns rewrite notes (empty = fine). Auto-fixes the music mood."""
    notes, sc = [], d["scenes"]
    lines = [s["narration"] for s in sc]
    n = sum(len(l.split()) for l in lines)
    if not 85 <= n <= 135:
        notes.append(f"total narration is {n} words; it must be 100-125 (35-50 seconds)")
    for i, l in enumerate(lines):
        w = len(l.split())
        if w > 15:
            notes.append(f"line {i} has {w} words; split or cut it to at most 13")
    if len(lines[0].split()) > 12:
        notes.append("line 1 (the hook) is too long; max 10 words, straight into the surprise or the question")
    card = (sc[0].get("card") or {}).get("title") or ""
    if card and not set(_content(card)) & set(_content(lines[0] + " " + (d.get("idea") or {}).get("hook_card", ""))):
        notes.append(f"the hook card '{card}' says something different from line 1; make the card the same idea in 1-4 words")
    seen = Counter()
    for l in lines:
        seen.update(set(_content(l)))
    over = [w for w, c in seen.items() if c >= 4 and len(lines) <= 16]
    if over:
        notes.append(f"the word(s) {over} repeat in 4+ lines; vary the wording")
    for i in range(1, len(lines)):
        if lines[i].strip().lower() == lines[i - 1].strip().lower():
            notes.append(f"line {i} repeats line {i - 1}")
    openers = [" ".join(l.lower().split()[:2]) for l in lines]
    for i in range(2, len(openers)):
        if openers[i] == openers[i - 1] == openers[i - 2]:
            notes.append(f"lines {i - 2}-{i} all start with '{openers[i]}'; vary the rhythm")
            break
    emo = [s.get("emotion") for s in sc]
    for i in range(3, len(emo)):
        if emo[i] and emo[i] == emo[i - 1] == emo[i - 2] == emo[i - 3]:
            notes.append(f"lines {i - 3}-{i} all have emotion '{emo[i]}'; vary the delivery so the voice doesn't drone")
            break
    star = d.get("star")
    if star:
        sig = [json.dumps([[p.get("name"), p.get("state"), p.get("size")] for p in s.get("props") or []] + [s.get("card")],
                          sort_keys=True) for s in sc]
        run = 1
        for i in range(1, len(sig)):
            run = run + 1 if sig[i] == sig[i - 1] else 1
            if run == 4:
                notes.append(f"lines {i - 3}-{i} show the star '{star}' exactly the same; make every line change it "
                             f"visibly (state: glow/off/dying/broken/frozen/burning/grow/shrink/stretch/shake/spin, size, "
                             f"a new card with its new number)")
                break
    # on-screen numbers must be said in the narration (same line or its neighbours), with the same meaning
    def nums(x):
        return set(re.findall(r"\d+(?:[.,]\d+)?", str(x).replace(",", "")))
    said = [nums(_digits(l)) for l in lines]
    for i, s_ in enumerate(sc):
        shown = nums(screen_text(s_))
        near = set().union(*said[max(0, i - 1):i + 2])
        bad = sorted(n for n in shown if n not in near and len(n) <= 6)
        if bad:
            notes.append(f"line {i}: on-screen number(s) {bad} are not said in the narration; on-screen numbers must match "
                         f"the words exactly (same number, same wording)")
    # comparisons must be shown side by side
    for i, s_ in enumerate(sc):
        if re.search(r"\b(turns?|turned|becomes?|acts? (as|like)|works? like|is like|as \w+ as|versus|vs|compared (to|with)|same as)\b", lines[i].lower()) \
                and (s_.get("card") or {}).get("type") != "equation" and len(s_.get("props") or []) < 2:
            notes.append(f"line {i} compares two things; show BOTH side by side with an equation card (left = right with labels)")
    # monotony: the same background for 4+ visuals in a row
    bgs = [s_.get("background") for s_ in sc]
    for i in range(3, len(bgs)):
        if bgs[i] and bgs[i] == bgs[i - 1] == bgs[i - 2] == bgs[i - 3] and len({json.dumps(sc[j].get("props"), default=str) for j in range(i - 3, i + 1)}) > 2:
            notes.append(f"lines {i - 3}-{i} all use background '{bgs[i]}'; change the place/background every 2-3 visuals")
            break
    hard = sorted({w for l in lines for w in HARD_WORDS if re.search(rf"\b{re.escape(w)}", l.lower())})
    if hard:
        notes.append(f"replace hard words {hard} with everyday words")
    if d.get("music") not in MOODS:  # music: pick from the story's emotions (no rewrite needed)
        e = " ".join(str(x) for x in emo)
        d["music"] = "tense" if re.search(r"dramatic|shocked|scared", e) else "warm" if "funny" in e else "mysterious"
    return notes


def _apply(d: dict, r: dict) -> None:
    for fx in r.get("fixes") or []:
        try:
            i = int(fx["scene"])
            if 0 <= i < len(d["scenes"]) and fx.get("narration"):
                print(f"[audit] fix line {i}: {fx['narration'][:80]}")
                d["scenes"][i]["narration"] = str(fx["narration"]).strip()[:400]
        except (KeyError, ValueError, TypeError):
            pass
    for fx in r.get("card_fixes") or []:
        try:
            card = d["scenes"][int(fx["scene"])]["card"]
            if fx.get("title") and "title" in card:
                card["title"] = str(fx["title"]).upper()[:40]
        except (KeyError, ValueError, TypeError, IndexError):
            pass
    for fx in r.get("popup_fixes") or []:
        try:
            i, txt = int(fx["scene"]), str(fx.get("text") or "").strip()[:24]
            d["scenes"][i]["popup"] = {**(d["scenes"][i].get("popup") or {}), "text": txt} if txt else None
        except (KeyError, ValueError, TypeError, IndexError):
            pass
    if str(r.get("title_fix") or "").strip():
        d["title"] = str(r["title_fix"]).strip()[:90]


# set by the 3D pipeline (plan3d): pictures are planned by the 3D director, so the audit checks only the words
THREE_D = False

def audit(d: dict) -> dict:
    """Returns {"approved": bool, "fatal": bool, "notes": [...]} and applies safe fixes in place."""
    notes = code_checks(d)
    def shown(s):
        ps = ", ".join(f"{p['name']}" + (f" ({p['state']})" if p.get("state") else "") + (f" x{p['count']}" if p.get("count", 1) > 1 else "")
                       for p in s.get("props") or [])
        eff = s.get("effect") if isinstance(s.get("effect"), str) else (s.get("effect") or {}).get("type")
        return f"[text: {screen_text(s)}] [shows: {ps or 'nothing'}; background {s.get('background')}" + (f"; effect {eff}" if eff else "") + "]"
    if THREE_D:   # 3D videos: the director plans every picture, so only the words are checked here
        shown = lambda s: f"[text: {screen_text(s)}]"   # noqa: E731
    cast = "; ".join(f"{k}: {v}" for k, v in (d.get("cast") or {}).items())
    lines = "\n".join(f"{i}: {s['narration']}   {shown(s)}" for i, s in enumerate(d["scenes"])) + (f"\nCast: {cast}" if cast else "")
    prompt = AUDIT_PROMPT
    if THREE_D:
        a, b = prompt.index("5. PICTURE MATCHES"), prompt.index("Return ONLY JSON")
        prompt = prompt[:a] + ("5. PICTURES: this video is 3D animation planned separately by a 3D director. Do NOT judge "
                               "backgrounds, props, cards or visuals; never ask for a rewrite because of them.\n\n") + prompt[b:]
    r = _gemini(prompt.format(title=d["title"], lines=lines,
                              claims=json.dumps(d.get("claims", []), ensure_ascii=False))
                + "\n\nAlso enforce these rules learned from the channel owner (a broken rule -> rewrite_needed with a note):\n"
                + lessons(), 0.1, tag="audit")
    _apply(d, r)
    d["fact_check"] = r.get("verdicts", [])
    if r.get("rewrite_needed"):  # notes describing fixes already applied are not problems
        notes += [str(n) for n in (r.get("notes") or []) if str(n).strip()][:6]
    fatal = not r.get("pass", False)
    if fatal:
        notes.insert(0, "the core premise was judged false or misleading; fix the premise with well-established facts")
    print(f"[audit] {'APPROVED' if not notes else f'{len(notes)} note(s)'}" + "".join(f"\n[audit]  - {n}" for n in notes))
    return {"approved": not notes, "fatal": fatal, "notes": notes}
