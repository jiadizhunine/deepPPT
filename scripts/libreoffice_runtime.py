"""Locate LibreOffice and prepare a minimal headless runtime environment."""

from __future__ import annotations

import os
import platform
import shutil
from collections.abc import Mapping
from pathlib import Path


def find_libreoffice() -> Path | None:
    """Return an available LibreOffice executable without changing the system."""

    configured = os.environ.get("DEEPPPT_LIBREOFFICE")
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return path

    for command in ("soffice", "libreoffice"):
        resolved = shutil.which(command)
        if resolved:
            return Path(resolved)

    candidates: list[Path] = []
    system = platform.system()
    if system == "Darwin":
        candidates.extend(
            [
                Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
                Path.home()
                / "Applications"
                / "LibreOffice.app"
                / "Contents"
                / "MacOS"
                / "soffice",
            ]
        )
    elif system == "Windows":
        for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
            root = os.environ.get(variable)
            if root:
                candidates.append(
                    Path(root) / "LibreOffice" / "program" / "soffice.exe"
                )
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(
                Path(local_app_data)
                / "Programs"
                / "LibreOffice"
                / "program"
                / "soffice.exe"
            )

    return next((path for path in candidates if path.is_file()), None)


def libreoffice_environment() -> dict[str, str]:
    """Return a subprocess environment suitable for headless rendering."""

    env = os.environ.copy()
    env["SAL_USE_VCLPLUGIN"] = "svp"
    return env


def running_in_wsl(
    env: Mapping[str, str] | None = None,
    release: str | None = None,
) -> bool:
    """Return whether the current Linux process is running under WSL."""

    env = os.environ if env is None else env
    if env.get("WSL_INTEROP") or env.get("WSL_DISTRO_NAME"):
        return True
    release = platform.release() if release is None else release
    return "microsoft" in release.casefold()
