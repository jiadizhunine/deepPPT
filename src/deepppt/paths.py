"""Resolve the deepPPT repository and durable workspace paths."""

from __future__ import annotations

import os
import sysconfig
from pathlib import Path


def find_deepppt_home(start: Path | None = None) -> Path:
    """Find a checkout containing the Skill entrypoint and QA scripts."""

    candidates: list[Path] = []
    configured = os.environ.get("DEEPPPT_HOME")
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates.append(Path(__file__).resolve().parents[2])
    candidates.append(installed_data_home())
    if start is not None:
        resolved = start.expanduser().resolve()
        candidates.extend([resolved, *resolved.parents])
    candidates.extend([Path.cwd(), *Path.cwd().parents])

    seen: set[Path] = set()
    for candidate in candidates:
        candidate = candidate.resolve()
        if candidate in seen:
            continue
        seen.add(candidate)
        if (candidate / "SKILL.md").is_file() and (
            candidate / "scripts" / "check_pptx.py"
        ).is_file():
            return candidate
    raise FileNotFoundError(
        "deepPPT home was not found. Run inside the repository or set DEEPPPT_HOME."
    )


def installed_data_home() -> Path:
    """Return the wheel-installed runtime data directory for this interpreter."""

    return Path(sysconfig.get_path("data")) / "share" / "deepppt"


def resolve_workspace(path: str | Path | None) -> Path:
    workspace = Path(path or Path.cwd()).expanduser().resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    return workspace
