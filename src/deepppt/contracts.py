"""Typed workflow contracts shared by the CLI, Skill, and optional MCP server."""

from __future__ import annotations

from collections.abc import Iterable

STAGES = (
    "created",
    "inspected",
    "planned",
    "built",
    "checked",
    "rendered",
    "reviewed",
    "complete",
)

RUNTIMES = {"codex", "claude-code", "openclaw", "unknown"}

NO_KEY_FINDING_KINDS = {
    "cover",
    "outline",
    "agenda",
    "background",
    "definition",
    "method",
    "workflow",
    "architecture",
    "references",
    "thanks",
}


def require_stage(stage: str) -> None:
    if stage not in STAGES:
        raise ValueError(f"unknown deepPPT stage: {stage!r}")


def stage_at_least(stage: str, expected: str) -> bool:
    require_stage(stage)
    require_stage(expected)
    return STAGES.index(stage) >= STAGES.index(expected)


def next_action(stage: str, status: str) -> str | None:
    if status == "complete" or status == "cancelled":
        return None
    if status == "needs_revision":
        return "revise_plan_or_deck_then_record_build"
    if status == "blocked":
        return "resolve_reported_capability_gap_then_resume"
    return {
        "created": "inspect_source",
        "inspected": "record_plan",
        "planned": "build_deck",
        "built": "run_deterministic_checks",
        "checked": "render_preview",
        "rendered": "record_visual_review",
        "reviewed": "complete_run",
        "complete": None,
    }[stage]


def validate_plan(plan: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(plan, dict):
        return ["deck plan must be a JSON object"]
    if plan.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if not nonempty_string(plan.get("title")):
        errors.append("title must be a non-empty string")
    slides = plan.get("slides")
    if not isinstance(slides, list) or not slides:
        return [*errors, "slides must be a non-empty array"]

    seen_ids: set[str] = set()
    consecutive_key_findings = 0
    key_finding_count = 0
    for index, slide in enumerate(slides, start=1):
        prefix = f"slides[{index - 1}]"
        if not isinstance(slide, dict):
            errors.append(f"{prefix} must be an object")
            consecutive_key_findings = 0
            continue
        slide_id = slide.get("id")
        if not nonempty_string(slide_id):
            errors.append(f"{prefix}.id must be a non-empty string")
        elif slide_id in seen_ids:
            errors.append(f"{prefix}.id is duplicated: {slide_id!r}")
        else:
            seen_ids.add(slide_id)
        kind = slide.get("kind")
        if not nonempty_string(kind):
            errors.append(f"{prefix}.kind must be a non-empty string")
            kind = ""
        if not nonempty_string(slide.get("title")):
            errors.append(f"{prefix}.title must be a non-empty string")
        source_refs = slide.get("source_refs")
        if not isinstance(source_refs, list) or not source_refs:
            errors.append(f"{prefix}.source_refs must be a non-empty array")
        elif any(not nonempty_string(item) for item in source_refs):
            errors.append(f"{prefix}.source_refs entries must be non-empty strings")
        key_finding = slide.get("key_finding", False)
        if not isinstance(key_finding, bool):
            errors.append(f"{prefix}.key_finding must be boolean")
            key_finding = False
        if key_finding and str(kind).casefold() in NO_KEY_FINDING_KINDS:
            errors.append(f"{prefix}: {kind!r} slides cannot use a bottom key-finding box")
        if key_finding and not nonempty_string(slide.get("key_finding_reason")):
            errors.append(
                f"{prefix}.key_finding_reason is required when key_finding is true"
            )
        key_finding_count += int(key_finding)
        consecutive_key_findings = consecutive_key_findings + 1 if key_finding else 0
        if consecutive_key_findings >= 3:
            errors.append(
                f"{prefix}: deck plan contains three consecutive key-finding boxes"
            )
        if str(kind).casefold() not in {"cover", "outline", "agenda", "thanks"}:
            if not nonempty_string(slide.get("claim")):
                errors.append(f"{prefix}.claim is required for substantive slides")
            if not nonempty_string(slide.get("visual")):
                errors.append(f"{prefix}.visual is required for substantive slides")
            evidence = slide.get("evidence")
            if not isinstance(evidence, list) or not evidence:
                errors.append(f"{prefix}.evidence must be a non-empty array")
            elif any(not nonempty_string(item) for item in evidence):
                errors.append(f"{prefix}.evidence entries must be non-empty strings")
    key_finding_limit = max(1, len(slides) // 3)
    if key_finding_count > key_finding_limit:
        errors.append(
            "deck plan overuses bottom key-finding boxes: "
            f"{key_finding_count} planned for {len(slides)} slides; "
            f"maximum {key_finding_limit}"
        )
    return errors


def validate_review(review: object, expected_slides: int | None = None) -> list[str]:
    errors: list[str] = []
    if not isinstance(review, dict):
        return ["visual review must be a JSON object"]
    if review.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if not nonempty_string(review.get("reviewer")):
        errors.append("reviewer must be a non-empty string")
    if not isinstance(review.get("passed"), bool):
        errors.append("passed must be boolean")
    reviewed = review.get("slides_reviewed")
    if not isinstance(reviewed, list) or any(
        not isinstance(item, int) or isinstance(item, bool) or item < 1 for item in reviewed or []
    ):
        errors.append("slides_reviewed must be an array of positive integers")
        reviewed = []
    elif len(reviewed) != len(set(reviewed)):
        errors.append("slides_reviewed must not contain duplicates")
    if expected_slides and any(item > expected_slides for item in reviewed):
        errors.append(f"slides_reviewed contains a slide above {expected_slides}")
    if expected_slides and review.get("passed") is True:
        expected = set(range(1, expected_slides + 1))
        actual = set(reviewed)
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            errors.append(
                "a passing review must cover every slide"
                + (f"; missing={missing}" if missing else "")
                + (f"; unexpected={extra}" if extra else "")
            )
    findings = review.get("findings")
    if not isinstance(findings, list):
        errors.append("findings must be an array")
        findings = []
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            errors.append(f"findings[{index}] must be an object")
            continue
        if finding.get("severity") not in {"error", "warning", "note"}:
            errors.append(f"findings[{index}].severity must be error, warning, or note")
        if not nonempty_string(finding.get("message")):
            errors.append(f"findings[{index}].message must be a non-empty string")
        slide = finding.get("slide")
        if slide is not None and (
            not isinstance(slide, int)
            or isinstance(slide, bool)
            or slide < 1
            or (expected_slides is not None and slide > expected_slides)
        ):
            errors.append(f"findings[{index}].slide must reference a rendered slide")
    if review.get("passed") is True and any(
        isinstance(item, dict) and item.get("severity") == "error" for item in findings
    ):
        errors.append("a passing review cannot contain error findings")
    return errors


def compact_findings(groups: Iterable[tuple[str, list[str]]]) -> list[dict[str, str]]:
    return [
        {"check": check, "message": message}
        for check, findings in groups
        for message in findings
    ]


def nonempty_string(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())
