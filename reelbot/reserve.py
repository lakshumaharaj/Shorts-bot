"""Spare shorts: a stock of up to 12 finished videos, at most one made per day (so they come from 12 different days).

Made at 11:00 IST from the day's leftover quota (main -> backup -> test key). Used when a video can't be made:
 - every key's quota is used up -> a spare is posted at once;
 - Google stays busy: the same video is retried 22 min later twice, carried to the next slot and retried there twice;
   if that also fails, the video is dropped and a spare is posted instead.
The stock lives as assets of a DRAFT GitHub release (only the repo owner can see it), oldest posted first.
A spare only ever replaces a missing video, so the channel never gets more than 4 a day.
"""
import json
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

BRANCH = "reserve"   # legacy name (older single-spare storage)
RELEASE = "spare-shorts"
STOCK = 12


def _git(*args, cwd=None, check=True):
    return subprocess.run(["git", *args], cwd=cwd or config.ROOT, capture_output=True, check=check, timeout=300)


def _gh(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=600, cwd=config.ROOT)


def _day(now=None) -> str:
    return ((now or datetime.now(timezone.utc)) + timedelta(hours=5, minutes=30)).strftime("%Y%m%d")   # IST date


def stock() -> list[str]:
    """Days (YYYYMMDD) of the spare shorts in stock, oldest first."""
    r = _gh("release", "view", RELEASE, "--json", "assets", "--jq", ".assets[].name")
    names = r.stdout.split() if r.returncode == 0 else []
    return sorted({n.split("-")[1].split(".")[0] for n in names if n.startswith("spare-") and n.endswith(".mp4")})


def exists() -> bool:
    return bool(stock())


WINDOW_END_UTC = (8, 5)   # the spare's whole window: 12:15 PM - 1:35 PM IST (06:45 - 08:05 UTC), 1h20m
NEEDS_MIN = 30            # a spare run needs about this long (with saved work it is often faster)


def minutes_left(now=None) -> float:
    """Minutes until the spare window closes today (negative once it has closed)."""
    now = now or datetime.now(timezone.utc)
    end = now.replace(hour=WINDOW_END_UTC[0], minute=WINDOW_END_UTC[1], second=0, microsecond=0)
    return (end - now).total_seconds() / 60


def slot_busy() -> bool:
    """Is a slot's video run still going (or waiting)? The spare must not take quota a slot's retries still need."""
    import os
    me = os.environ.get("GITHUB_RUN_ID", "")
    for status in ("in_progress", "queued", "waiting"):
        r = _gh("run", "list", "--workflow", "reels.yml", "--branch", "main", "--status", status,
                "--json", "databaseId,displayTitle", "--jq", ".[].databaseId")
        if any(x and x != me for x in r.stdout.split()):
            return True
    return False


def need_new(now=None) -> bool:
    """Make a spare today? Only if none was made today and the stock has room (12 from 12 different days)."""
    days = stock()
    return len(days) < STOCK and _day(now) not in days


def push_files(branch: str, files: dict, message: str) -> bool:
    """Replace `branch` with a single commit holding `files` ({name: bytes})."""
    try:
        url = _git("remote", "get-url", "origin").stdout.decode().strip()
        hdr = _git("config", "--get", "http.https://github.com/.extraheader", check=False).stdout.decode().strip()
        cfg = ["-c", f"http.https://github.com/.extraheader={hdr}"] if hdr else []
        with tempfile.TemporaryDirectory() as d:
            for name, data in files.items():
                (Path(d) / name).write_bytes(data)
            g = lambda *a: subprocess.run(["git", *cfg, *a], cwd=d, capture_output=True, check=True, timeout=300)  # noqa: E731
            g("init", "-q", "-b", branch)
            g("add", "-A")
            g("-c", "user.name=reel-bot", "-c", "user.email=reel-bot@users.noreply.github.com", "commit", "-qm", message)
            g("push", "-q", "-f", url, f"{branch}:{branch}")
        return True
    except Exception as e:  # noqa: BLE001
        err = getattr(e, "stderr", b"") or b""
        print(f"[git] couldn't save to '{branch}': {e} {err[-300:]!r}")
        return False


def fetch_file(branch: str, name: str) -> bytes | None:
    try:
        if not _git("ls-remote", "--heads", "origin", branch, check=False).stdout.strip():
            return None
        _git("fetch", "-q", "origin", branch)
        return _git("show", f"FETCH_HEAD:{name}").stdout
    except Exception:  # noqa: BLE001
        return None


def delete_branch(branch: str) -> None:
    _git("push", "-q", "origin", "--delete", branch, check=False)


def store(video: Path, script: dict) -> bool:
    """Add today's finished video to the spare stock."""
    keep = {k: script[k] for k in ("title", "description", "tags", "scenes", "category", "format") if k in script}
    day = _day()
    if _gh("release", "view", RELEASE).returncode != 0:
        _gh("release", "create", RELEASE, "--draft", "--title", "Spare shorts (private)",
            "--notes", "Finished spare videos the bot posts when a slot's own video can't be made. Do not publish.")
    with tempfile.TemporaryDirectory() as d:
        v, j = Path(d) / f"spare-{day}.mp4", Path(d) / f"spare-{day}.json"
        v.write_bytes(Path(video).read_bytes())
        j.write_text(json.dumps(keep, ensure_ascii=False))
        r = _gh("release", "upload", RELEASE, str(v), str(j), "--clobber")
    if r.returncode != 0:
        print(f"[reserve] couldn't store the spare short: {r.stderr[-300:]}")
        return False
    print(f"[reserve] spare short stored for {day}: {keep.get('title')} (stock: {len(stock())}/{STOCK})")
    return True


def take(work: Path) -> tuple[Path, dict, str] | None:
    """Download the oldest spare short. Returns (video, script, day) or None."""
    days = stock()
    if not days:
        return None
    day = days[0]
    r = _gh("release", "download", RELEASE, "-p", f"spare-{day}.*", "-D", str(work), "--clobber")
    vid, js = work / f"spare-{day}.mp4", work / f"spare-{day}.json"
    if r.returncode != 0 or not vid.exists() or vid.stat().st_size < 100_000:
        print(f"[reserve] couldn't fetch the spare short: {r.stderr[-300:]}")
        return None
    return vid, json.loads(js.read_text()), day


def clear(day: str) -> None:
    """The spare from `day` was posted: remove it from the stock."""
    for ext in ("mp4", "json"):
        _gh("release", "delete-asset", RELEASE, f"spare-{day}.{ext}", "-y")
