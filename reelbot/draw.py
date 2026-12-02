"""Draws objects the library doesn't have, as flat vector art in the house style (via Gemini),
so videos never fall back to emoji. Output is sanitized SVG markup."""
import re
import xml.etree.ElementTree as ET

from . import script_gen

ALLOWED = {"g", "path", "rect", "circle", "ellipse", "polygon", "polyline", "line", "defs", "linearGradient",
           "radialGradient", "stop", "clipPath"}
PARTS = ("liquid", "glow", "move", "spin", "bubbles", "pulse")  # animated layers the renderer brings to life
ATTRS = {"d", "x", "y", "width", "height", "rx", "ry", "cx", "cy", "r", "points", "x1", "y1", "x2", "y2", "fill",
         "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "opacity", "fill-opacity", "stroke-opacity",
         "transform", "id", "offset", "stop-color", "stop-opacity", "fill-rule", "stroke-dasharray", "gradientUnits", "fx", "fy", "class", "clip-path"}

PROMPT = """You are the lead illustrator of a hit animated explainer channel (dark, cinematic, glowing 2D style).
Draw each object below as a RICH, believable 2D illustration in SVG - not a generic icon. It must look like the real
thing at a glance (a stomach is a real stomach shape with folds, a tooth has roots, an engine has parts):
- 15-40 shapes: a base shape, shading (a darker shape on one side), highlights (light shapes/arcs), and details.
- Gradients are encouraged (define them in <defs>, give them ids). Colours that glow on a dark navy background.
- No text, no letters, outlines at most 6 wide. Objects get no faces; ANIMALS get their real eyes (dark eye + white
  highlight), never cartoon smiles.
- ANIMALS are the EXACT species named, side view facing right, semi-realistic (believable proportions, fur/scale/feather
  texture strokes, shading) with the features that make it recognisable at a glance, e.g. goldfish: round orange-gold
  body with scales, big flowing double tail and fins, large eyes; lion: tawny body, thick dark-brown mane framing the
  face, tufted tail tip; shark: grey torpedo body, tall dorsal fin, gill slits, white belly. Put the tail/fins/wings
  in class="move" so they swim/flap.
- ANIMATED LAYERS: wrap the parts that should move in <g class="..."> so they come alive:
    class="liquid"  - fluids/contents that slosh (acid in a stomach, water in a glass, lava). Clip them inside the
                      container with a <clipPath> so they move INSIDE it. Add a lighter surface line on top.
    class="bubbles" - a few small circles that rise (in liquids, fizz, gas)
    class="glow"    - the part that matters most, which pulses with light (hot core, acid, energy, a key organ)
    class="move"    - parts that bob or wiggle (tentacles, flames, a heart beating, gears' arm)
    class="spin"    - parts that rotate (fans, wheels, gears, planets' rings)
    class="pulse"   - things that throb/scale (heart, warning light)
  Every object should have at least one animated layer, and its most important part in class="glow".
Coordinate system: the object sits on the ground at (0,0) (bottom centre), extends upward into negative y,
and fits inside x -200..200, y -400..0 (about 300 units tall for tall objects, smaller for small ones).

Objects:
{objects}

Return ONLY JSON: {{"name": "<svg elements only (defs, g, path, rect, circle, ellipse, polygon, line, clipPath), no <svg> wrapper>", ...}}"""


ANATOMY = """

QUALITY BAR (this drawing goes into a permanent library and is reused in many videos):
- 40-90 shapes. Build bodies from smooth curved <path>s (cubic beziers), NEVER rectangles, trapezoids or boxes.
- Four-legged animals: a curved torso (chest deeper than the hips), a neck, a head with muzzle/snout, ears, an eye
  with highlight, four legs with visible joints (thigh, knee, lower leg, paw/hoof) - the far legs a shade darker -
  and the tail. Get the proportions of THAT species right (cheetah slim and long-legged, bear heavy, lion with a mane
  that frames the whole face and neck).
- Fish/sea animals: correct fin positions, gill line, scales or skin pattern. Birds: beak shape, wing feathers, legs.
- People: a natural figure with clothes of their era; simple face (eyes, nose, mouth). Buildings and machines:
  real structure (windows, columns, wheels, rivets).
- Use colours you write as attributes (fill="#E8A040", stop-color="#..."), never style="...".
- IT MUST MOVE (required, or the drawing is rejected): put the part that naturally moves in class="move" or "spin":
  animals: tail (dog's tail wags, cat's tail sways), fins, wings, trunk, ears; fish: tail fin and fins;
  vehicles: wheels/propellers/rotors in class="spin" (cars and trains also get exhaust/steam puffs in class="move");
  machines: gears and fans in class="spin"; people: an arm or the head; fire/flags/water: flames, cloth, waves in
  class="move"; buildings/landmarks: a flag, smoke, birds, lit windows (class="glow") or clouds drifting (class="move").
"""


def _sanitize(markup: str, prefix: str = "o") -> str | None:
    markup = re.sub(r"<\?xml.*?\?>|<!--.*?-->", "", markup or "", flags=re.S).strip()
    markup = re.sub(r"^<svg[^>]*>|</svg>$", "", markup.strip()).strip()
    markup = re.sub(r"""url\(['"](#[\w-]+)['"]\)""", r"url(\1)", markup)
    if not markup or len(markup) > 60000:
        return None
    try:
        root = ET.fromstring(f"<g>{markup}</g>")
    except ET.ParseError:
        return None
    for parent in list(root.iter()):  # drop elements we don't allow (text, filters, images...) but keep the drawing
        for ch in list(parent):
            if ch.tag.split("}")[-1] not in ALLOWED:
                parent.remove(ch)
    for el in root.iter():
        style = el.attrib.pop("style", "")
        for decl in style.split(";"):   # style="stop-color:#f80;fill:red" -> real attributes
            if ":" in decl:
                k, v = (x.strip() for x in decl.split(":", 1))
                if k in ATTRS and k not in el.attrib and "url(" not in v.replace("url(#", ""):
                    el.attrib[k] = v
        for a in list(el.attrib):
            if a.split("}")[-1] not in ATTRS or "url(" in el.attrib[a] and not re.fullmatch(r"url\(#[\w-]+\)", el.attrib[a]):
                del el.attrib[a]
        if "class" in el.attrib:  # only our animation layers
            cls = [c for c in el.attrib["class"].split() if c in PARTS]
            if cls:
                el.attrib["class"] = "part-" + cls[0]
            else:
                del el.attrib["class"]
    out = ET.tostring(root, encoding="unicode")
    # ids must be unique on the page: prefix them with the object name
    out = re.sub(r'id="([\w-]+)"', lambda m: f'id="{prefix}-{m.group(1)}"', out)
    out = re.sub(r'url\(#([\w-]+)\)', lambda m: f'url(#{prefix}-{m.group(1)})', out)
    return out if out.count("<") >= 2 else None


def draw_objects(objects: dict, retry: bool = True, best: bool = False) -> dict:
    """objects: {name: description} -> {name: safe svg markup}. Never raises."""
    objects = {re.sub(r"[^a-z0-9_]", "", k.lower().replace(" ", "_"))[:30]: str(v)[:200]
               for k, v in list((objects or {}).items())[:10] if k}
    if not objects:
        return {}
    out = {}
    for attempt in range(2 if retry else 1):  # one retry for whatever didn't come back usable (a goldfish must not become a blob)
        todo = {k: v for k, v in objects.items() if k not in out}
        if not todo:
            break
        try:
            res = script_gen._gemini(PROMPT.format(objects="\n".join(f"- {k}: {v}" for k, v in todo.items()))
                                     + (ANATOMY if best else ""), 0.4, tag="draw", light=not best)
        except Exception as e:  # noqa: BLE001
            print(f"[draw] failed: {e}")
            break
        for k in todo:
            svg = _sanitize(res.get(k, "") if isinstance(res, dict) else "", prefix=k)
            if svg:
                out[k] = svg
            elif attempt == 0 and retry:
                print(f"[draw] {k}: unusable drawing, retrying once")
    print(f"[draw] drew {len(out)}/{len(objects)} objects: {list(out)}")
    return out
