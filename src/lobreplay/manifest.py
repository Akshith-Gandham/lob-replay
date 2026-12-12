"""Run manifests: git state, data checksums, seeds, timing."""

from __future__ import annotations

import hashlib
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def _git(args: list[str], cwd: Path) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    return out.stdout.strip()


CODE_PATHS = ["src", "scripts", "tests", "heldout", "specs", "pyproject.toml", "setup.py"]


def git_state(cwd: Path = ROOT) -> dict[str, Any]:
    """Short SHA and whether code paths have uncommitted changes (docs and results are ignored)."""
    paths = [p for p in CODE_PATHS if (cwd / p).exists()] or ["."]
    return {
        "git_sha": _git(["rev-parse", "--short", "HEAD"], cwd),
        "dirty": bool(_git(["status", "--porcelain", "--untracked-files=no", "--", *paths], cwd)),
    }


def data_sha256(day: str, checksums: Path = ROOT / "docs" / "data_checksums.txt") -> str:
    """SHA-256 of the raw ITCH file for `day` (MMDDYYYY) from the recorded checksum list."""
    for line in checksums.read_text().splitlines():
        digest, _, name = line.partition("  ")
        if name.startswith(day):
            return digest
    return ""


def file_sha256(path: str | Path) -> str:
    """SHA-256 of a file, streamed."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def manifest(run_id: str, config: dict[str, Any], data: dict[str, str], seeds: list[int],
             wall_seconds: float) -> dict[str, Any]:
    """Assemble the manifest dict stored next to every result."""
    sib = ROOT.parent / "lob-simulator"
    return {
        "run_id": run_id,
        **git_state(),
        "lobsim": git_state(sib) if sib.exists() else {},
        "config": config,
        "data_sha256": data,
        "seeds": seeds,
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "wall_seconds": round(wall_seconds, 1),
    }
