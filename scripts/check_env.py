"""Check whether deepPPT can run at full power on the current machine.

Usage:
    python scripts/check_env.py
    python scripts/check_env.py --allow-degraded

Exit codes:
    0 full-power requirements are available
    1 any full-power requirement is missing, unless --allow-degraded is used
"""

from __future__ import annotations

import argparse
import importlib.util
from importlib import metadata as importlib_metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

from libreoffice_runtime import find_libreoffice, running_in_wsl

PYTHON_MIN = (3, 11)
PYTHON_MIN_LABEL = "Python >= 3.11"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--allow-degraded",
        action="store_true",
        help="Return success with generation-only requirements. For diagnostics only; do not use for final delivery.",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    args = parser.parse_args()

    report = build_report()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_report(report)

    full_power_ok = all(item["ok"] for item in report["full_power"])
    generation_ok = all(item["ok"] for item in report["generation_core"])
    return 0 if full_power_ok or (args.allow_degraded and generation_ok) else 1


def build_report() -> dict:
    python_ok = sys.version_info >= PYTHON_MIN
    node_path = shutil.which("node")
    system = platform.system()
    wsl = running_in_wsl() if system == "Linux" else False
    platform_renderer = platform_native_powerpoint_available(system, wsl=wsl)
    libreoffice = libreoffice_executable()
    poppler = shutil.which("pdftoppm")
    markitdown = markitdown_available()
    pypdfium2 = python_module_status("pypdfium2")
    pillow = python_module_status("PIL", "Pillow")
    defusedxml = python_module_status("defusedxml")
    lxml = python_module_status("lxml")

    generation_core = [
        {
            "name": PYTHON_MIN_LABEL,
            "ok": python_ok,
            "detail": f"{platform.python_version()} at {sys.executable}",
        },
        {
            "name": "Node.js",
            "ok": bool(node_path),
            "detail": node_path or "not found",
        },
        {
            "name": "pptxgenjs",
            "ok": bool(node_path) and node_can_resolve("pptxgenjs"),
            "detail": node_package_detail("pptxgenjs") if node_path else "node not found",
        },
    ]

    python_qa_packages = [
        {
            "name": "pypdfium2",
            "ok": pypdfium2["ok"],
            "detail": pypdfium2["detail"],
        },
        {
            "name": "Pillow",
            "ok": pillow["ok"],
            "detail": pillow["detail"],
        },
        {
            "name": "markitdown[pdf,docx,xlsx,pptx]",
            "ok": markitdown["ok"],
            "detail": markitdown["detail"],
        },
        {
            "name": "defusedxml",
            "ok": defusedxml["ok"],
            "detail": defusedxml["detail"],
        },
        {
            "name": "lxml",
            "ok": lxml["ok"],
            "detail": lxml["detail"],
        },
    ]

    rendering_resilience = [
        {
            "name": "LibreOffice/soffice",
            "ok": bool(libreoffice),
            "detail": str(libreoffice) if libreoffice else "not found",
        },
        {
            "name": "Poppler/pdftoppm",
            "ok": bool(poppler),
            "detail": poppler or "not found",
        },
    ]

    platform_native = [
        {
            "name": platform_renderer["name"],
            "ok": platform_renderer["ok"],
            "detail": platform_renderer["detail"],
        }
    ]

    full_power = generation_core + platform_native + python_qa_packages + rendering_resilience
    native_powerpoint_fidelity_ok = (
        system in {"Darwin", "Windows"}
        and platform_renderer["ok"]
        and all(item["ok"] for item in full_power)
    )

    return {
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "python": platform.python_version(),
            "environment": "wsl" if wsl else "native",
            "wsl": wsl,
        },
        "generation_core": generation_core,
        "platform_native_renderer": platform_native,
        "python_qa_packages": python_qa_packages,
        "rendering_resilience": rendering_resilience,
        "full_power": full_power,
        "full_power_ok": all(item["ok"] for item in full_power),
        "native_powerpoint_fidelity_ok": native_powerpoint_fidelity_ok,
        "notes": [
            "deepPPT should be run only when full_power_ok is true for final PPT generation.",
            "Final visual sign-off also requires a vision-capable reviewer in the current agent loop, or explicit human review of the rendered PNG/contact sheet.",
            "Text-only models can run deterministic QA but must not claim final visual quality control by themselves.",
            "Claude Code and other non-Codex runtimes should skip generated intro images and use native shapes/text.",
            "PowerPoint is the fidelity renderer on macOS/Windows; LibreOffice and Poppler are required as resilient QA fallbacks.",
            "WSL supports generation and deterministic QA, but uses Linux LibreOffice for rendering; run from native Windows PowerShell for PowerPoint fidelity QA.",
        ],
    }


def node_can_resolve(package: str) -> bool:
    node_path = shutil.which("node")
    if not node_path:
        return False
    env = os.environ.copy()
    search_paths = []
    local_modules = Path(__file__).resolve().parents[1] / "node_modules"
    if local_modules.is_dir():
        search_paths.append(str(local_modules))
    global_root = npm_global_root()
    if global_root:
        search_paths.append(str(global_root))
    if env.get("NODE_PATH"):
        search_paths.append(env["NODE_PATH"])
    if search_paths:
        env["NODE_PATH"] = os.pathsep.join(search_paths)
    try:
        result = subprocess.run(
            [node_path, "-e", f"require.resolve({json.dumps(package)})"],
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def node_package_detail(package: str) -> str:
    return (
        "resolvable by node from project, environment, or global modules"
        if node_can_resolve(package)
        else "not resolvable by node; run npm install in the deepPPT repository"
    )


def npm_global_root() -> Path | None:
    npm = shutil.which("npm")
    if not npm:
        return None
    try:
        result = subprocess.run(
            [npm, "root", "-g"], capture_output=True, text=True, timeout=15
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    path = Path(result.stdout.strip())
    return path if path.exists() else None


def has_macos_powerpoint() -> bool:
    return macos_powerpoint_path() is not None


def macos_powerpoint_path() -> Path | None:
    if platform.system() != "Darwin":
        return None
    return next(
        (
            path
            for path in (
                Path("/Applications/Microsoft PowerPoint.app"),
                Path.home() / "Applications" / "Microsoft PowerPoint.app",
            )
            if path.exists()
        ),
        None,
    )


def has_windows_powerpoint_com() -> bool:
    if platform.system() != "Windows":
        return False
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return False
    command = '''
$ErrorActionPreference = "Stop"
$pp = $null
$exitCode = 1
try {
    $pp = New-Object -ComObject PowerPoint.Application
    $exitCode = 0
} catch {
    $exitCode = 1
} finally {
    if ($pp -ne $null) {
        try { $pp.Quit() | Out-Null } finally {
            [System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($pp) | Out-Null
        }
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
exit $exitCode
'''
    try:
        result = subprocess.run(
            [
                powershell,
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                command,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def module_available(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def python_module_status(module_name: str, package_name: str | None = None) -> dict:
    package_name = package_name or module_name
    if not module_available(module_name):
        return {"ok": False, "detail": "not importable"}
    try:
        version = importlib_metadata.version(package_name)
    except importlib_metadata.PackageNotFoundError:
        version = "importable"
    return {"ok": True, "detail": version}


def markitdown_available() -> dict:
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message="Couldn't find ffmpeg or avconv.*",
                category=RuntimeWarning,
            )
            from markitdown import MarkItDown  # noqa: F401
    except Exception as exc:
        return {
            "ok": False,
            "detail": f"MarkItDown API unavailable: {exc.__class__.__name__}: {exc}",
        }
    try:
        version = importlib_metadata.version("markitdown")
    except importlib_metadata.PackageNotFoundError:
        version = "importable"
    return {"ok": True, "detail": f"{version}; MarkItDown API import OK"}


def libreoffice_executable() -> Path | None:
    return find_libreoffice()


def platform_native_powerpoint_available(system: str, *, wsl: bool = False) -> dict:
    if system == "Darwin":
        powerpoint = macos_powerpoint_path()
        return {
            "name": "macOS Microsoft PowerPoint",
            "ok": bool(powerpoint),
            "detail": (
                f"installed at {powerpoint}; automation is verified during rendering"
                if powerpoint
                else "Microsoft PowerPoint.app not found"
            ),
        }
    if system == "Windows":
        return {
            "name": "Windows Microsoft PowerPoint COM",
            "ok": has_windows_powerpoint_com(),
            "detail": "PowerPoint desktop automation via PowerShell COM",
        }
    if system == "Linux" and wsl:
        return {
            "name": "WSL LibreOffice renderer",
            "ok": bool(libreoffice_executable()),
            "detail": (
                "Linux LibreOffice inside WSL; use native Windows PowerShell "
                "for Microsoft PowerPoint fidelity QA"
            ),
        }
    return {
        "name": "LibreOffice/soffice",
        "ok": bool(libreoffice_executable()),
        "detail": "non-macOS/non-Windows fallback",
    }


def print_report(report: dict) -> None:
    print(f"Platform: {report['platform']['system']} {report['platform']['release']}")
    print(f"Python: {report['platform']['python']}")
    print()
    print("Generation core:")
    for item in report["generation_core"]:
        print(format_status(item["ok"], item["name"], item.get("detail", "")))
    print()
    print("Platform-native renderer:")
    for item in report["platform_native_renderer"]:
        print(format_status(item["ok"], item["name"], item.get("detail", "")))
    print()
    print("Python QA packages:")
    for item in report["python_qa_packages"]:
        print(format_status(item["ok"], item["name"], item.get("detail", "")))
    print()
    print("Rendering resilience:")
    for item in report["rendering_resilience"]:
        print(format_status(item["ok"], item["name"], item.get("detail", "")))
    print()
    print(f"Full-power status: {'PASS' if report['full_power_ok'] else 'FAIL'}")
    print(
        "Native PowerPoint fidelity status: "
        f"{'PASS' if report['native_powerpoint_fidelity_ok'] else 'NOT AVAILABLE'}"
    )
    print()
    for note in report["notes"]:
        print(f"Note: {note}")


def format_status(ok: bool, name: str, detail: str) -> str:
    marker = "OK" if ok else "MISSING"
    return f"[{marker}] {name}{': ' + detail if detail else ''}"


if __name__ == "__main__":
    raise SystemExit(main())
