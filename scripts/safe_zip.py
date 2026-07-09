"""Safely extract Office ZIP packages supplied by users.

The standard library currently sanitizes traversal components during
``ZipFile.extractall()``, but relying on that implicit behaviour makes the
security boundary easy to regress.  This helper validates every member before
writing anything and applies conservative limits against decompression bombs.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile


@dataclass(frozen=True)
class ArchiveLimits:
    max_members: int = 5_000
    max_member_size: int = 256 * 1024 * 1024
    max_total_size: int = 1024 * 1024 * 1024


DEFAULT_LIMITS = ArchiveLimits()
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")


def validate_members(
    archive: zipfile.ZipFile,
    limits: ArchiveLimits = DEFAULT_LIMITS,
) -> list[tuple[zipfile.ZipInfo, PurePosixPath]]:
    """Return validated members or raise ``ValueError`` before extraction."""

    members = archive.infolist()
    if len(members) > limits.max_members:
        raise ValueError(
            f"archive has {len(members)} members; limit is {limits.max_members}"
        )

    total_size = 0
    seen: set[str] = set()
    validated = []

    for info in members:
        path = _validated_path(info)
        collision_key = path.as_posix().casefold()
        if collision_key in seen:
            raise ValueError(f"archive contains a duplicate path: {info.filename!r}")
        seen.add(collision_key)

        if info.file_size > limits.max_member_size:
            raise ValueError(
                f"archive member {info.filename!r} is {info.file_size} bytes; "
                f"per-member limit is {limits.max_member_size}"
            )
        total_size += info.file_size
        if total_size > limits.max_total_size:
            raise ValueError(
                f"archive expands to more than {limits.max_total_size} bytes"
            )
        validated.append((info, path))

    return validated


def safe_extractall(
    archive: zipfile.ZipFile,
    destination: str | os.PathLike[str],
    limits: ArchiveLimits = DEFAULT_LIMITS,
) -> None:
    """Extract an Office archive after validating paths, types, and sizes."""

    destination_path = Path(destination).resolve()
    destination_path.mkdir(parents=True, exist_ok=True)
    members = validate_members(archive, limits)

    total_written = 0
    for info, relative_path in members:
        target = (destination_path / Path(*relative_path.parts)).resolve()
        try:
            target.relative_to(destination_path)
        except ValueError as exc:
            raise ValueError(
                f"archive member escapes extraction directory: {info.filename!r}"
            ) from exc

        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue

        target.parent.mkdir(parents=True, exist_ok=True)
        member_written = 0
        with archive.open(info, "r") as source, target.open("wb") as output:
            while chunk := source.read(1024 * 1024):
                member_written += len(chunk)
                total_written += len(chunk)
                if member_written > limits.max_member_size:
                    raise ValueError(
                        f"archive member {info.filename!r} exceeded the "
                        "per-member extraction limit"
                    )
                if total_written > limits.max_total_size:
                    raise ValueError("archive exceeded the total extraction limit")
                output.write(chunk)


def _validated_path(info: zipfile.ZipInfo) -> PurePosixPath:
    raw_name = info.filename.replace("\\", "/")
    if not raw_name or "\x00" in raw_name:
        raise ValueError("archive contains an empty or NUL-containing member name")

    path = PurePosixPath(raw_name)
    parts = path.parts
    if path.is_absolute() or any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"unsafe archive member path: {info.filename!r}")
    if parts and _WINDOWS_DRIVE.match(parts[0]):
        raise ValueError(f"unsafe archive member path: {info.filename!r}")

    unix_mode = (info.external_attr >> 16) & 0xFFFF
    if unix_mode and stat.S_ISLNK(unix_mode):
        raise ValueError(f"symbolic links are not allowed: {info.filename!r}")

    return path
