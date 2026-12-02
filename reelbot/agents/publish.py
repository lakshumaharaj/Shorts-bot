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


class LoginExpired(RuntimeError):
    """The YouTube login (refresh token) no longer works: only the owner can fix it, retrying won't help."""


AUTH_ERRORS = ("invalid_grant", "unauthorized_client", "invalid_client", "Token has been expired", "revoked")
NO_RETRY = ("quotaExceeded", "uploadLimitExceeded", "forbidden")


def upload(video: Path, script: dict, tries: int = 3, wait: float = 45) -> str:
    """Upload with retries: a network hiccup or a busy YouTube server never costs the slot its video."""
    import time
    from ..youtube import upload as yt_upload
    meta = metadata(script)
    print(f"[publish] title: {meta['title']} | tags: {', '.join(meta['tags'][:6])}")
    for attempt in range(1, tries + 1):
        try:
            return yt_upload(video, {**script, **meta})
        except Exception as e:  # noqa: BLE001
            msg = f"{type(e).__name__}: {e}"
            if any(a in msg for a in AUTH_ERRORS):
                raise LoginExpired("YOUTUBE LOGIN EXPIRED - the YT_REFRESH_TOKEN secret must be renewed: " + msg[:200]) from e
            if any(a in msg for a in NO_RETRY) or attempt == tries:
                raise
            print(f"[publish] upload try {attempt} failed ({msg[:160]}); retrying in {wait * attempt:.0f}s")
            time.sleep(wait * attempt)
