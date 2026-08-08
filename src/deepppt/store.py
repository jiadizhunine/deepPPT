"""Atomic, local persistence for resumable deepPPT runs."""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
LOCK_STALE_AFTER_SECONDS = 15 * 60


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def make_run_id() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"run-{stamp}-{uuid4().hex[:8]}"


class RunStore:
    """Store each run below ``<workspace>/.deepppt/runs/<run-id>``."""

    def __init__(self, workspace: Path):
        self.workspace = workspace.resolve()
        self.root = self.workspace / ".deepppt" / "runs"
        self.root.mkdir(parents=True, exist_ok=True)

    def run_dir(self, run_ref: str | Path) -> Path:
        candidate = Path(run_ref).expanduser()
        if candidate.exists():
            if candidate.is_file() and candidate.name == "run.json":
                candidate = candidate.parent
            directory = candidate.resolve()
        else:
            run_id = str(run_ref)
            if not RUN_ID_RE.fullmatch(run_id):
                raise ValueError(f"invalid run id: {run_id!r}")
            directory = (self.root / run_id).resolve()
        if directory != self.root and self.root not in directory.parents:
            raise ValueError("run path must remain inside the workspace run store")
        return directory

    def create(self, payload: dict) -> dict:
        run_id = payload.get("id") or make_run_id()
        if not RUN_ID_RE.fullmatch(run_id):
            raise ValueError(f"invalid run id: {run_id!r}")
        directory = self.root / run_id
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "artifacts").mkdir()
        now = utc_now()
        payload = {
            "schema_version": 1,
            "id": run_id,
            "created_at": now,
            "updated_at": now,
            **payload,
        }
        self.save(payload)
        self.append_event(run_id, "run.created", {"stage": payload.get("stage")})
        return payload

    def load(self, run_ref: str | Path) -> dict:
        path = self.run_dir(run_ref) / "run.json"
        if not path.is_file():
            raise FileNotFoundError(f"deepPPT run not found: {run_ref}")
        with path.open(encoding="utf-8") as handle:
            value = json.load(handle)
        if value.get("id") != path.parent.name:
            raise ValueError(f"run id does not match its directory: {path}")
        return value

    def save(self, run: dict) -> None:
        run_id = run["id"]
        directory = self.run_dir(run_id)
        directory.mkdir(parents=True, exist_ok=True)
        run["updated_at"] = utc_now()
        path = directory / "run.json"
        temporary = directory / f".run-{os.getpid()}-{uuid4().hex}.tmp"
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(run, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)

    def append_event(self, run_ref: str | Path, event: str, data: dict | None = None) -> None:
        directory = self.run_dir(run_ref)
        record = {"at": utc_now(), "event": event, "data": data or {}}
        with (directory / "events.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")

    def artifact_path(self, run_ref: str | Path, name: str) -> Path:
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError(f"unsafe artifact name: {name!r}")
        root = (self.run_dir(run_ref) / "artifacts").resolve()
        path = (root / name).resolve()
        if path != root and root not in path.parents:
            raise ValueError(f"artifact escapes run directory: {name!r}")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def write_json_artifact(self, run_ref: str | Path, name: str, value: object) -> Path:
        path = self.artifact_path(run_ref, name)
        temporary = path.with_name(f".{path.name}-{uuid4().hex}.tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary, path)
        return path

    @contextmanager
    def lock(self, run_ref: str | Path, timeout: float = 10.0) -> Iterator[None]:
        """Use a small cross-platform lock file around state transitions."""

        directory = self.run_dir(run_ref)
        lock_path = directory / ".lock"
        owner = f"{os.getpid()}:{uuid4().hex}\n"
        deadline = time.monotonic() + timeout
        while True:
            try:
                descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                try:
                    os.write(descriptor, owner.encode())
                finally:
                    os.close(descriptor)
                break
            except FileExistsError:
                try:
                    stale = (
                        time.time() - lock_path.stat().st_mtime
                        > LOCK_STALE_AFTER_SECONDS
                    )
                except FileNotFoundError:
                    continue
                if stale:
                    lock_path.unlink(missing_ok=True)
                    continue
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"timed out waiting for run lock: {directory.name}")
                time.sleep(0.05)
        try:
            yield
        finally:
            try:
                still_owned = lock_path.read_text(encoding="utf-8") == owner
            except FileNotFoundError:
                still_owned = False
            if still_owned:
                lock_path.unlink(missing_ok=True)
