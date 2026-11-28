"""Free image generation: Cloudflare Workers AI (optional key) -> Pollinations (no key) -> fallback card."""
import base64
import io
import random
import time
import urllib.parse
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter

from . import config


def _cloudflare(prompt: str) -> bytes | None:
    if not (config.CF_ACCOUNT_ID and config.CF_API_TOKEN):
        return None
    url = (f"https://api.cloudflare.com/client/v4/accounts/{config.CF_ACCOUNT_ID}"
           "/ai/run/@cf/black-forest-labs/flux-1-schnell")
    r = requests.post(url, json={"prompt": prompt, "steps": 8}, timeout=120,
                      headers={"Authorization": f"Bearer {config.CF_API_TOKEN}"})
    if r.status_code != 200:
        print(f"[images] cloudflare HTTP {r.status_code}: {r.text[:200]}")
        return None
    return base64.b64decode(r.json()["result"]["image"])


_gemini_image_models: list[str] | None = None


def _gemini_image(prompt: str) -> bytes | None:
    """Uses the same free GEMINI_API_KEY, if this key has a free image model."""
    global _gemini_image_models
    key = config.GEMINI_API_KEY
    if not key:
        return None
    hdr = {"x-goog-api-key": key}
    if _gemini_image_models is None:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                         headers=hdr, timeout=60)
        r.raise_for_status()
        _gemini_image_models = sorted(
            (m["name"].removeprefix("models/") for m in r.json().get("models", [])
             if "image" in m["name"] and "generateContent" in m.get("supportedGenerationMethods", [])),
            reverse=True)
        print(f"[images] gemini image models: {_gemini_image_models}")
    for model in list(_gemini_image_models):
        body = {"contents": [{"parts": [{"text": f"Generate an image: {prompt}"}]}],
                "generationConfig": {"responseModalities": ["TEXT", "IMAGE"],
                                     "imageConfig": {"aspectRatio": "9:16"}}}
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          json=body, headers=hdr, timeout=90)
        if r.status_code == 400 and "imageConfig" in r.text:  # older model: no aspect ratio option
            body["generationConfig"].pop("imageConfig")
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              json=body, headers=hdr, timeout=90)
        if r.status_code != 200:
            print(f"[images] gemini {model} HTTP {r.status_code}: {r.text[:150]}")
            _gemini_image_models.remove(model)
            continue
        for part in r.json().get("candidates", [{}])[0].get("content", {}).get("parts", []):
            if "inlineData" in part:
                return base64.b64decode(part["inlineData"]["data"])
    raise RuntimeError("no gemini image model worked")


_last_pollinations = 0.0
POLLINATIONS_GAP = 47  # free tier: 1 image per 45 s
POLLINATIONS_BUDGET = 9 * 60  # never spend more than ~9 minutes on this service per video
_pollinations_started: float | None = None


def _pollinations(prompt: str, seed: int) -> bytes | None:
    """Free, no key, but only 1 image every 45 s, so we politely wait our turn."""
    global _last_pollinations, _pollinations_started
    _pollinations_started = _pollinations_started or time.time()
    q = urllib.parse.quote(prompt[:900])
    url = (f"https://image.pollinations.ai/prompt/{q}"
           f"?width={config.W}&height={config.H}&seed={seed}&nologo=true&model=flux")
    last = "no attempt"
    for attempt in range(3):
        if time.time() - _pollinations_started > POLLINATIONS_BUDGET:
            _failures["pollinations"] = 99
            raise RuntimeError("time budget used up for this video")
        wait = _last_pollinations + POLLINATIONS_GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_pollinations = time.time()
        r = requests.get(url, timeout=(15, 90))
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            return r.content
        last = f"HTTP {r.status_code} {r.text[:120]}"
        print(f"[images] pollinations busy ({last[:60]}), waiting...")
        if r.status_code not in (402, 429, 500, 502, 503, 504):
            break
    raise RuntimeError(last)


# A provider that fails twice is skipped for the rest of the run, so one slow
# service can't stall the whole video.
_failures: dict[str, int] = {}


def fallback_card(text: str, path: Path, idx: int) -> None:
    """Gradient card so a run never fails just because image APIs are down."""
    rng = random.Random(idx * 7919 + len(text))
    c1 = tuple(rng.randint(10, 90) for _ in range(3))
    c2 = tuple(rng.randint(90, 200) for _ in range(3))
    img = Image.new("RGB", (config.W, config.H))
    d = ImageDraw.Draw(img)
    for y in range(config.H):
        t = y / config.H
        d.line([(0, y), (config.W, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    for _ in range(25):
        x, y, r = rng.randint(0, config.W), rng.randint(0, config.H), rng.randint(40, 260)
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(min(255, v + 40) for v in c2))
    img.filter(ImageFilter.GaussianBlur(40)).save(path, quality=92)


def _to_vertical(data: bytes, path: Path) -> None:
    img = Image.open(io.BytesIO(data)).convert("RGB")
    scale = max(config.W / img.width, config.H / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    left, top = (img.width - config.W) // 2, (img.height - config.H) // 2
    img.crop((left, top, left + config.W, top + config.H)).save(path, quality=92)


def make_image(scene_prompt: str, path: Path, idx: int, offline: bool = False) -> str:
    prompt = f"{scene_prompt}. {config.IMAGE_STYLE}, vertical 9:16 composition"
    if not offline:
        for name, fn in (("cloudflare", lambda: _cloudflare(prompt)),
                         ("gemini", lambda: _gemini_image(prompt)),
                         ("pollinations", lambda: _pollinations(prompt, random.randint(1, 10**6)))):
            if _failures.get(name, 0) >= 2:
                continue
            t0 = time.time()
            try:
                data = fn()
                if data:
                    _to_vertical(data, path)
                    return f"{name} ({time.time() - t0:.0f}s)"
            except Exception as e:  # noqa: BLE001 - any provider failure falls through
                _failures[name] = _failures.get(name, 0) + 1
                print(f"[images] {name} failed after {time.time() - t0:.0f}s: {str(e)[:200]}")
    fallback_card(scene_prompt, path, idx)
    return "fallback"
