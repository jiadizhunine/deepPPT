"""Locate LibreOffice and prepare a minimal headless runtime environment."""

from __future__ import annotations

import os
import platform
import shutil
from pathlib import Path


def find_libreoffice() -> Path | None:
    """Return an available LibreOffice executable without changing the system."""

    for command in ("soffice", "libreoffice"):
        resolved = shutil.which(command)
        if resolved:
            return Path(resolved)

    candidates: list[Path] = []
    system = platform.system()
    if system == "Darwin":
        candidates.append(
            Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        )
    elif system == "Windows":
        for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
            root = os.environ.get(variable)
            if root:
                candidates.append(
                    Path(root) / "LibreOffice" / "program" / "soffice.exe"
                )

    return next((path for path in candidates if path.is_file()), None)


def libreoffice_environment() -> dict[str, str]:
    """Return a subprocess environment suitable for headless rendering."""

    env = os.environ.copy()
    env.setdefault("SAL_USE_VCLPLUGIN", "svp")
    return env
