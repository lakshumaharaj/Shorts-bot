"""The spare video: one finished video kept ready on the `reserve` branch.

Made once a day right after the quota resets (14:11 IST). If a slot run can't make its own video for any reason
(Google down, quota gone, a bug, a failed quality check), it posts the spare instead, so the slot never stays empty.
The spare only ever replaces a missing video, so the channel never gets more than 6 a day.
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import config

BRANCH = "reserve"


def _git(*args, cwd=None, check=True):
    return subprocess.run(["git", *args], cwd=cwd or config.ROOT, capture_output=True, check=check, timeout=300)


def exists() -> bool:
    try:
        return bool(_git("ls-remote", "--heads", "origin", BRANCH, check=False).stdout.strip())
    except Exception:  # noqa: BLE001
        return False


def store(video: Path, script: dict) -> bool:
    """Push the finished video + its script to the reserve branch (replaces any older spare)."""
    try:
        url = _git("remote", "get-url", "origin").stdout.decode().strip()
        hdr = _git("config", "--get", "http.https://github.com/.extraheader", check=False).stdout.decode().strip()
        cfg = ["-c", f"http.https://github.com/.extraheader={hdr}"] if hdr else []
        keep = {k: script[k] for k in ("title", "description", "tags", "scenes", "category", "format") if k in script}
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(video, Path(d) / "reserve.mp4")
            (Path(d) / "script.json").write_text(json.dumps(keep, ensure_ascii=False))
            g = lambda *a: subprocess.run(["git", *cfg, *a], cwd=d, capture_output=True, check=True, timeout=300)  # noqa: E731
            g("init", "-q", "-b", BRANCH)
            g("add", "-A")
            g("-c", "user.name=reel-bot", "-c", "user.email=reel-bot@users.noreply.github.com", "commit", "-qm",
              f"spare video: {keep.get('title', '')}")
            g("push", "-q", "-f", url, f"{BRANCH}:{BRANCH}")
        print(f"[reserve] spare video stored: {keep.get('title')}")
        return True
    except Exception as e:  # noqa: BLE001
        err = getattr(e, "stderr", b"") or b""
        print(f"[reserve] couldn't store the spare video: {e} {err[-300:]!r}")
        return False


def take(work: Path) -> tuple[Path, dict] | None:
    """Download the spare video (if there is one) into the work folder."""
    try:
        if not exists():
            return None
        _git("fetch", "-q", "origin", BRANCH)
        vid = work / "reserve.mp4"
        vid.write_bytes(_git("show", "FETCH_HEAD:reserve.mp4").stdout)
        script = json.loads(_git("show", "FETCH_HEAD:script.json").stdout)
        return (vid, script) if vid.stat().st_size > 100_000 else None
    except Exception as e:  # noqa: BLE001
        print(f"[reserve] couldn't fetch the spare video: {e}")
        return None


def clear() -> None:
    """The spare was posted: remove it so tomorrow's reserve run makes a fresh one."""
    _git("push", "-q", "origin", "--delete", BRANCH, check=False)
