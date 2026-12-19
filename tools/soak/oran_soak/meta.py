"""Run metadata the dashboard uses to place a result in time and on a commit."""

import os
import re
import subprocess
from datetime import datetime, timezone


def git_commit() -> str | None:
    sha = os.environ.get("GITHUB_SHA")
    if not sha:
        try:
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    return sha if re.fullmatch(r"[0-9a-f]{7,40}", sha or "") else None


def stamp(d: dict, suite: str) -> dict:
    d.setdefault("generated_at", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    d["suite"] = suite
    d.setdefault("commit", git_commit())
    return d
