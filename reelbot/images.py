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


def _pollinations(prompt: str, seed: int) -> bytes | None:
    q = urllib.parse.quote(prompt[:900])
    url = (f"https://image.pollinations.ai/prompt/{q}"
           f"?width={config.W}&height={config.H}&seed={seed}&nologo=true&model=flux")
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=180)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                return r.content
            print(f"[images] pollinations HTTP {r.status_code}")
        except requests.RequestException as e:
            print(f"[images] pollinations error: {e}")
        time.sleep(10 * (attempt + 1))
    return None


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
                         ("pollinations", lambda: _pollinations(prompt, random.randint(1, 10**6)))):
            try:
                data = fn()
                if data:
                    _to_vertical(data, path)
                    return name
            except Exception as e:  # noqa: BLE001 - any provider failure falls through
                print(f"[images] {name} failed: {e}")
    fallback_card(scene_prompt, path, idx)
    return "fallback"
