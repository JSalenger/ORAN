"""Thin wrappers over the host so the checks can be unit tested."""

import glob
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass


@dataclass
class Proc:
    rc: int
    out: str


class Host:
    """Real host. Tests substitute a FakeHost with the same methods."""

    def which(self, name: str) -> str | None:
        return shutil.which(name)

    def run(self, cmd: list[str], timeout: int = 30) -> Proc:
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return Proc(p.returncode, p.stdout + p.stderr)
        except (OSError, subprocess.TimeoutExpired) as e:
            return Proc(127, str(e))

    def read(self, path: str) -> str | None:
        try:
            with open(path) as f:
                return f.read()
        except OSError:
            return None

    def glob(self, pattern: str) -> list[str]:
        return sorted(glob.glob(pattern))

    def exists(self, path: str) -> bool:
        return os.path.exists(path)

    def write_temp(self, text: str, suffix: str = ".yml") -> str:
        """Writes text to a private temporary file and returns its path. The caller does not need to delete it."""
        fd, path = tempfile.mkstemp(prefix="oran-homelab-", suffix=suffix)
        with os.fdopen(fd, "w") as f:
            f.write(text)
        return path
