"""Agent 6 - Metadata & Upload.

Builds clean metadata from the approved script (punchy title, a description that opens with the hook, tidy tags
and a few hashtags) and uploads the video privately through the YouTube Data API.
"""
import re
from pathlib import Path


def metadata(script: dict) -> dict:
    title = re.sub(r"\s+", " ", str(script.get("title") or script["scenes"][0]["narration"])).strip()
    if len(title) > 60:
        title = title[:60].rsplit(" ", 1)[0].rstrip(",;:-") + ("?" if title.endswith("?") else "")
    if sum(c.isupper() for c in title) > 0.6 * sum(c.isalpha() for c in title):
        title = title.title()  # no all-caps titles
    hook = script["scenes"][0]["narration"].strip()
    tags, seen = [], set()
    for t in script.get("tags") or []:
        t = re.sub(r"[^a-z0-9 ]", "", str(t).lower()).strip()
        if t and t not in seen and len(t) <= 30:
            seen.add(t)
            tags.append(t)
    tags = tags[:12]
    desc = str(script.get("description") or "").strip()
    if hook.lower()[:20] not in desc.lower():
        desc = f"{hook}\n\n{desc}"
    return {"title": title, "description": desc[:4500], "tags": tags}


def upload(video: Path, script: dict) -> str:
    from ..youtube import upload as yt_upload
    meta = metadata(script)
    print(f"[publish] title: {meta['title']} | tags: {', '.join(meta['tags'][:6])}")
    return yt_upload(video, {**script, **meta})
