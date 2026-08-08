"""Run a Node script with deepPPT's local packages and global packages as fallback.

This keeps generated PPT build scripts portable when they are written in a
deck-specific output directory rather than inside a folder with node_modules.

Usage:
    python scripts/run_node_with_deps.py build_pptx_deep.js
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", help="Node script to run")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="Arguments passed to the Node script")
    args = parser.parse_args()

    script = Path(args.script)
    if not script.exists():
        print(f"Error: Node script not found: {script}", file=sys.stderr)
        return 2

    node = shutil.which("node")
    if not node:
        print("Error: node not found", file=sys.stderr)
        return 1

    env = os.environ.copy()
    entries = []
    local_modules = Path(__file__).resolve().parents[1] / "node_modules"
    if local_modules.is_dir():
        entries.append(str(local_modules))
    global_root = npm_global_root()
    if global_root:
        entries.append(str(global_root))
    existing = env.get("NODE_PATH", "")
    if existing:
        entries.append(existing)
    if entries:
        env["NODE_PATH"] = os.pathsep.join(entries)
    env.setdefault("DEEPPPT_PYTHON", sys.executable)
    env["DEEPPPT_NODE_SCRIPT"] = str(script.resolve())

    image_policy = Path(__file__).with_name("image_size_policy.cjs")
    if not image_policy.is_file():
        print(f"Error: deepPPT image policy not found: {image_policy}", file=sys.stderr)
        return 1

    return subprocess.run(
        [node, "--require", str(image_policy), str(script), *args.args],
        env=env,
    ).returncode


def npm_global_root() -> Path | None:
    npm = shutil.which("npm")
    if not npm:
        return None
    try:
        result = subprocess.run(
            [npm, "root", "-g"],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    path = Path(result.stdout.strip())
    return path if path.exists() else None


if __name__ == "__main__":
    raise SystemExit(main())
