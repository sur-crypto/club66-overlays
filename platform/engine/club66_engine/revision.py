"""The commit the engine is running, for /state (rehearsal and soak evidence verify it, rather than assume it)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path


def running_revision(here: Path | None = None) -> str | None:
    """The commit this engine runs. Read from the checkout's files: on the servers the service user may not be
    allowed to run git on a root-owned checkout."""
    try:
        rev = subprocess.run(["git", "-C", str(here or Path(__file__).resolve().parent), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=5).stdout.strip()
        if re.fullmatch(r"[0-9a-f]{40}", rev):
            return rev
    except (OSError, subprocess.SubprocessError):
        pass
    for d in (here or Path(__file__).resolve()).parents:
        git = d / ".git"
        if git.is_dir():
            try:
                head = (git / "HEAD").read_text().strip()
                if head.startswith("ref: "):
                    ref = head[5:]
                    f = git / ref
                    if f.exists():
                        return f.read_text().strip()
                    packed = (git / "packed-refs").read_text() if (git / "packed-refs").exists() else ""
                    return next((ln.split()[0] for ln in packed.splitlines() if ln.endswith(" " + ref)), None)
                return head if re.fullmatch(r"[0-9a-f]{40}", head) else None
            except OSError:
                return None
    return None
