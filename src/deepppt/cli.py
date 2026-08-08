"""Command-line contract for Codex, Claude Code, OpenClaw, and humans."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .framework import AgentFramework, DeepPPTError
from .ocr import OcrError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deepppt",
        description="Durable, host-agent-native academic PowerPoint workflow",
    )
    parser.add_argument(
        "--workspace",
        default=str(Path.cwd()),
        help="Workspace containing .deepppt/runs (default: current directory)",
    )
    parser.add_argument(
        "--home",
        default=None,
        help="deepPPT repository path (or set DEEPPPT_HOME)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    capabilities = subparsers.add_parser(
        "capabilities",
        aliases=["doctor"],
        help="Discover local, host, render, and optional provider capabilities",
    )
    add_runtime_arguments(capabilities)

    init = subparsers.add_parser("init", help="Create a durable deepPPT run")
    init.add_argument("--source", action="append", required=True, help="Source file; repeatable")
    init.add_argument("--output", required=True, help="Requested output PPTX")
    init.add_argument("--title", required=True)
    init.add_argument("--audience", required=True)
    init.add_argument("--language", required=True)
    init.add_argument("--slides", type=int, default=None, help="Target slide count")
    init.add_argument(
        "--request-intro-image",
        action="store_true",
        help="Record that the user explicitly requested one introduction concept image",
    )
    init.add_argument(
        "--allow-baidu-ocr",
        action="store_true",
        help="Grant this task permission to upload selected images to Baidu OCR",
    )
    add_runtime_arguments(init)

    for command, help_text in (
        ("inspect", "Inspect and extract source material"),
        ("status", "Read the complete run manifest"),
        ("resume", "Read the compact resume handoff"),
        ("complete", "Close a run after every quality gate passes"),
        ("cancel", "Cancel an unfinished run"),
    ):
        subparser = subparsers.add_parser(command, help=help_text)
        subparser.add_argument("run")

    plan = subparsers.add_parser("plan", help="Record a validated deck-plan JSON artifact")
    plan.add_argument("run")
    plan.add_argument("--file", required=True)
    plan.add_argument(
        "--replace",
        action="store_true",
        help="Intentionally replace a different accepted plan during revision",
    )

    build = subparsers.add_parser("build", help="Record a newly generated PPTX revision")
    build.add_argument("run")
    build.add_argument("--pptx", required=True)

    check = subparsers.add_parser("check", help="Run normalization and deterministic QA")
    check.add_argument("run")

    render = subparsers.add_parser("render", help="Render the checked PPTX for visual review")
    render.add_argument("run")
    render.add_argument("--dpi", type=int, default=150)

    review = subparsers.add_parser("review", help="Record a complete visual-review JSON artifact")
    review.add_argument("run")
    review.add_argument("--file", required=True)

    configure = subparsers.add_parser(
        "configure",
        help="View, grant, or revoke task-scoped preferences and permissions",
    )
    configure.add_argument("run")
    configure.add_argument(
        "--intro-image",
        choices=("request", "disable"),
        help="Record or withdraw the user's request for an introduction concept image",
    )
    configure.add_argument(
        "--baidu-ocr",
        choices=("allow", "revoke"),
        help="Grant or revoke Baidu OCR network-upload permission for this task",
    )

    ocr = subparsers.add_parser(
        "ocr", help="Invoke an authorized optional OCR provider for one task"
    )
    ocr.add_argument("run")
    ocr.add_argument("image")
    ocr.add_argument("--provider", choices=("auto", "baidu"), default="auto")
    ocr.add_argument("--endpoint", choices=("general_basic", "general"), default="general_basic")
    ocr.add_argument("--language-type", default="CHN_ENG")
    ocr.add_argument("--timeout", type=float, default=30.0)
    return parser


def add_runtime_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--runtime",
        choices=("codex", "claude-code", "openclaw", "unknown"),
        default="unknown",
    )
    parser.add_argument("--host-vision", action="store_true")
    parser.add_argument("--host-imagegen", action="store_true")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        framework = AgentFramework(args.workspace, args.home)
        result, passed = dispatch(framework, args)
    except (DeepPPTError, OcrError, FileNotFoundError, ValueError, TimeoutError) as exc:
        emit({"ok": False, "error": f"{exc.__class__.__name__}: {exc}"}, stream=sys.stderr)
        return 2
    emit(result)
    return 0 if passed else 1


def dispatch(framework: AgentFramework, args: argparse.Namespace) -> tuple[dict, bool]:
    command = args.command
    if command in {"capabilities", "doctor"}:
        return (
            framework.capabilities(
                runtime=args.runtime,
                host_vision=args.host_vision,
                host_imagegen=args.host_imagegen,
            ),
            True,
        )
    if command == "init":
        run = framework.create_run(
            sources=args.source,
            output=args.output,
            title=args.title,
            audience=args.audience,
            language=args.language,
            target_slides=args.slides,
            runtime=args.runtime,
            host_vision=args.host_vision,
            host_imagegen=args.host_imagegen,
            request_intro_image=args.request_intro_image,
            allow_baidu_ocr=args.allow_baidu_ocr,
        )
        return framework.resume_run(run["id"]), True
    if command == "inspect":
        run = framework.inspect_run(args.run)
        return framework.resume_run(run["id"]), True
    if command == "plan":
        run = framework.record_plan_file(args.run, args.file, replace=args.replace)
        return framework.resume_run(run["id"]), True
    if command == "build":
        run = framework.record_build(args.run, args.pptx)
        return framework.resume_run(run["id"]), True
    if command == "check":
        result = framework.check_run(args.run)
        result["run"] = framework.resume_run(result["run"]["id"])
        return result, bool(result["report"]["passed"])
    if command == "render":
        result = framework.render_run(args.run, dpi=args.dpi)
        result["run"] = framework.resume_run(result["run"]["id"])
        return result, bool(result["report"]["passed"])
    if command == "review":
        run = framework.record_review_file(args.run, args.file)
        return framework.resume_run(run["id"]), run["status"] != "needs_revision"
    if command == "complete":
        run = framework.complete_run(args.run)
        return framework.resume_run(run["id"]), True
    if command == "status":
        return framework.get_run(args.run), True
    if command == "resume":
        return framework.resume_run(args.run), True
    if command == "cancel":
        run = framework.cancel_run(args.run)
        return framework.resume_run(run["id"]), True
    if command == "configure":
        return (
            framework.configure_run(
                args.run,
                intro_concept_image_requested=(
                    None if args.intro_image is None else args.intro_image == "request"
                ),
                baidu_ocr_allowed=(
                    None if args.baidu_ocr is None else args.baidu_ocr == "allow"
                ),
            ),
            True,
        )
    if command == "ocr":
        return (
            framework.ocr_image(
                args.run,
                args.image,
                provider=args.provider,
                endpoint=args.endpoint,
                language_type=args.language_type,
                timeout=args.timeout,
            ),
            True,
        )
    raise DeepPPTError(f"unsupported command: {command}")


def emit(value: object, *, stream=None) -> None:
    stream = stream or sys.stdout
    json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
    stream.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
