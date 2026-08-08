"""Discover capabilities without downloading models or invoking network APIs."""

from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .paths import find_deepppt_home


_LEGACY_SCRIPTS_LOCK = threading.RLock()


def discover_capabilities(
    *,
    runtime: str = "unknown",
    host_vision: bool = False,
    host_imagegen: bool = False,
    start: Path | None = None,
) -> dict:
    home = find_deepppt_home(start)
    report = _legacy_environment_report(home)
    generation = report["generation_core"]
    renderers = report["platform_native_renderer"] + report["rendering_resilience"]
    qa = report["python_qa_packages"]
    baidu = baidu_ocr_configuration()
    return {
        "schema_version": 1,
        "runtime": runtime,
        "home": str(home),
        "platform": report["platform"],
        "profiles": {
            "lite_ready": all(item["ok"] for item in generation),
            "workflow_ready": report["full_power_ok"],
            "full_ready": report["native_powerpoint_fidelity_ok"],
            "native_powerpoint_fidelity_ready": report[
                "native_powerpoint_fidelity_ok"
            ],
        },
        "groups": {
            "generation": generation,
            "qa": qa,
            "render": renderers,
            "host": [
                {
                    "name": "host.vision",
                    "ok": bool(host_vision),
                    "detail": "declared by caller" if host_vision else "not declared",
                },
                {
                    "name": "host.imagegen",
                    "ok": bool(host_imagegen),
                    "detail": "declared by caller" if host_imagegen else "not declared",
                },
            ],
            "optional_providers": [
                {
                    "name": "ocr.baidu",
                    "ok": baidu["configured"],
                    "detail": baidu["detail"],
                    "opt_in": True,
                    "network": True,
                }
            ],
        },
        "routing": {
            "text": ["native_pptx", "native_text", "markitdown_when_available"],
            "image_only": [
                "host_vision_when_declared",
                "baidu_ocr_when_task_authorized_and_configured",
                "human_review",
            ],
            "intro_concept_image": "requires_explicit_user_request",
        },
    }


def resolve_run_routing(
    capabilities: dict,
    *,
    intro_concept_image_requested: bool,
    baidu_ocr_allowed: bool,
) -> dict:
    """Resolve effective routes from capability, user intent, and permission."""

    runtime = capabilities.get("runtime", "unknown")
    host_imagegen = _group_capability_ok(capabilities, "host", "host.imagegen")
    baidu_configured = _group_capability_ok(
        capabilities, "optional_providers", "ocr.baidu"
    )
    intro_available = runtime == "codex" and host_imagegen
    if not intro_concept_image_requested:
        intro_route = "disabled_not_requested"
    elif intro_available:
        intro_route = "host_imagegen"
    else:
        intro_route = "unavailable"

    if not baidu_ocr_allowed:
        ocr_route = "permission_required"
    elif baidu_configured:
        ocr_route = "baidu"
    else:
        ocr_route = "credentials_required"

    return {
        "intro_concept_image": {
            "requested": bool(intro_concept_image_requested),
            "available": intro_available,
            "route": intro_route,
            "maximum_images": 1 if intro_route == "host_imagegen" else 0,
        },
        "baidu_ocr": {
            "allowed": bool(baidu_ocr_allowed),
            "configured": baidu_configured,
            "route": ocr_route,
            "scope": "run",
        },
    }


def baidu_ocr_configuration(env: dict[str, str] | None = None) -> dict:
    if env is None:
        env = os.environ
    has_token = bool(env.get("BAIDU_OCR_ACCESS_TOKEN"))
    has_pair = bool(env.get("BAIDU_OCR_API_KEY") and env.get("BAIDU_OCR_SECRET_KEY"))
    if has_token:
        detail = "configured with BAIDU_OCR_ACCESS_TOKEN"
    elif has_pair:
        detail = "configured with BAIDU_OCR_API_KEY and BAIDU_OCR_SECRET_KEY"
    else:
        detail = "disabled; credentials are not configured"
    return {"configured": has_token or has_pair, "detail": detail}


def _legacy_environment_report(home: Path) -> dict:
    with legacy_scripts_path(home):
        import check_env

        return check_env.build_report()


@contextmanager
def legacy_scripts_path(home: Path) -> Iterator[None]:
    """Serialize temporary imports from the repository's legacy script directory."""

    scripts = str(home / "scripts")
    with _LEGACY_SCRIPTS_LOCK:
        added = scripts not in sys.path
        if added:
            sys.path.insert(0, scripts)
        try:
            yield
        finally:
            if added:
                try:
                    sys.path.remove(scripts)
                except ValueError:
                    pass


def python_module_available(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def binary_available(name: str) -> bool:
    return bool(shutil.which(name))


def platform_label() -> str:
    return f"{platform.system()} {platform.release()}"


def _group_capability_ok(capabilities: dict, group: str, name: str) -> bool:
    items = capabilities.get("groups", {}).get(group, [])
    return any(item.get("name") == name and item.get("ok") is True for item in items)
