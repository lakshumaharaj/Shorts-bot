"""The spare video: one finished video kept ready on the `reserve` branch.

Made once a day at 11:00 IST, just before the 1:30 PM quota reset, from the day's leftover quota. If a slot run can't make its own video for any reason
(Google down, quota gone, a bug, a failed quality check), it posts the spare instead, so the slot never stays empty.
The spare only ever replaces a missing video, so the channel never gets more than 6 a day.
"""
import json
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
    """Push the finished video + its script to the reserve branch (replaces any older spare)."""
    keep = {k: script[k] for k in ("title", "description", "tags", "scenes", "category", "format") if k in script}
    ok = push_files(BRANCH, {"reserve.mp4": Path(video).read_bytes(),
                             "script.json": json.dumps(keep, ensure_ascii=False).encode()},
                    f"spare video: {keep.get('title', '')}")
    if ok:
        print(f"[reserve] spare video stored: {keep.get('title')}")
    return ok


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
    delete_branch(BRANCH)
