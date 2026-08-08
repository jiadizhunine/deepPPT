"""Durable orchestration for host-agent-driven deepPPT workflows."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .capabilities import discover_capabilities, legacy_scripts_path, resolve_run_routing
from .contracts import (
    compact_findings,
    next_action,
    stage_at_least,
    validate_plan,
    validate_review,
)
from .ocr import recognize_image
from .paths import find_deepppt_home, resolve_workspace
from .store import RunStore


class DeepPPTError(RuntimeError):
    """A user-actionable workflow or capability error."""


class AgentFramework:
    """Coordinate deterministic stages while the host Agent supplies reasoning."""

    def __init__(self, workspace: str | Path | None = None, home: str | Path | None = None):
        self.workspace = resolve_workspace(workspace)
        self.home = Path(home).expanduser().resolve() if home else find_deepppt_home()
        self.store = RunStore(self.workspace)

    def capabilities(
        self,
        *,
        runtime: str = "unknown",
        host_vision: bool = False,
        host_imagegen: bool = False,
    ) -> dict:
        return discover_capabilities(
            runtime=runtime,
            host_vision=host_vision,
            host_imagegen=host_imagegen,
            start=self.home,
        )

    def create_run(
        self,
        *,
        sources: list[str | Path],
        output: str | Path,
        title: str,
        audience: str,
        language: str,
        target_slides: int | None = None,
        runtime: str = "unknown",
        host_vision: bool = False,
        host_imagegen: bool = False,
        request_intro_image: bool = False,
        allow_baidu_ocr: bool = False,
    ) -> dict:
        if not title.strip():
            raise DeepPPTError("title is required")
        if not audience.strip():
            raise DeepPPTError("audience is required")
        if not language.strip():
            raise DeepPPTError("language is required")
        if target_slides is not None and target_slides < 1:
            raise DeepPPTError("target_slides must be positive")
        resolved_sources = []
        for source in sources:
            path = Path(source).expanduser().resolve()
            if not path.is_file():
                raise DeepPPTError(f"source file does not exist: {path}")
            resolved_sources.append(str(path))
        if not resolved_sources:
            raise DeepPPTError("at least one source file is required")
        output_path = Path(output).expanduser()
        if not output_path.is_absolute():
            output_path = self.workspace / output_path
        output_path = output_path.resolve()
        if output_path.suffix.casefold() != ".pptx":
            raise DeepPPTError("output must end with .pptx")
        if str(output_path) in resolved_sources:
            raise DeepPPTError("output must differ from every source file")

        capabilities = self.capabilities(
            runtime=runtime,
            host_vision=host_vision,
            host_imagegen=host_imagegen,
        )
        preferences = {
            "intro_concept_image_requested": bool(request_intro_image),
        }
        permissions = {
            "baidu_ocr_allowed": bool(allow_baidu_ocr),
        }
        run = self.store.create(
            {
                "status": "active",
                "stage": "created",
                "revision": 0,
                "workspace": str(self.workspace),
                "home": str(self.home),
                "brief": {
                    "title": title.strip(),
                    "audience": audience.strip(),
                    "language": language.strip(),
                    "target_slides": target_slides,
                },
                "runtime": {
                    "name": runtime,
                    "host_vision": bool(host_vision),
                    "host_imagegen": bool(host_imagegen),
                },
                "orchestration": {
                    "mode": "host_orchestrated",
                    "planner": "host_agent",
                    "inner_agent": False,
                    "conversation_persisted": False,
                },
                "sources": resolved_sources,
                "requested_output": str(output_path),
                "capabilities": capabilities,
                "preferences": preferences,
                "permissions": permissions,
                "routing": resolve_run_routing(
                    capabilities,
                    intro_concept_image_requested=preferences[
                        "intro_concept_image_requested"
                    ],
                    baidu_ocr_allowed=permissions["baidu_ocr_allowed"],
                ),
                "artifacts": {},
                "stage_results": {},
                "next_action": "inspect_source",
            }
        )
        return run

    def configure_run(
        self,
        run_ref: str | Path,
        *,
        intro_concept_image_requested: bool | None = None,
        baidu_ocr_allowed: bool | None = None,
    ) -> dict:
        """View or change task-scoped preferences and network permissions."""

        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            terminal = run["status"] in {"complete", "cancelled"}
            if terminal and intro_concept_image_requested is not None:
                raise DeepPPTError(
                    f"a {run['status']} run cannot change the introduction image request"
                )
            if terminal and baidu_ocr_allowed is True:
                raise DeepPPTError(
                    f"a {run['status']} run cannot grant Baidu OCR permission"
                )

            changed: dict[str, bool] = {}
            preferences = run.setdefault(
                "preferences", {"intro_concept_image_requested": False}
            )
            permissions = run.setdefault("permissions", {"baidu_ocr_allowed": False})

            if intro_concept_image_requested is not None:
                requested = bool(intro_concept_image_requested)
                if preferences.get("intro_concept_image_requested") != requested:
                    preferences["intro_concept_image_requested"] = requested
                    changed["intro_concept_image_requested"] = requested
                    if stage_at_least(run["stage"], "built"):
                        self._clear_after(run, "build")
                        self._set_state(run, stage=run["stage"], status="needs_revision")

            if baidu_ocr_allowed is not None:
                allowed = bool(baidu_ocr_allowed)
                if permissions.get("baidu_ocr_allowed") != allowed:
                    permissions["baidu_ocr_allowed"] = allowed
                    changed["baidu_ocr_allowed"] = allowed

            runtime = run.get("runtime", {})
            refresh_error = None
            try:
                refreshed_capabilities = (
                    run.get("capabilities", {})
                    if terminal
                    else self.capabilities(
                        runtime=runtime.get("name", "unknown"),
                        host_vision=bool(runtime.get("host_vision")),
                        host_imagegen=bool(runtime.get("host_imagegen")),
                    )
                )
            except Exception as exc:  # noqa: BLE001 - revocation must remain available
                refreshed_capabilities = run.get("capabilities", {})
                refresh_error = f"{exc.__class__.__name__}: {exc}"
            capabilities_changed = refreshed_capabilities != run.get("capabilities")
            run["capabilities"] = refreshed_capabilities

            run["routing"] = resolve_run_routing(
                run["capabilities"],
                intro_concept_image_requested=preferences[
                    "intro_concept_image_requested"
                ],
                baidu_ocr_allowed=permissions["baidu_ocr_allowed"],
            )
            if changed or capabilities_changed:
                self.store.save(run)
            if changed:
                self.store.append_event(run["id"], "run.configuration_changed", changed)
            if capabilities_changed:
                self.store.append_event(run["id"], "run.capabilities_refreshed")
            result = {
                "run_id": run["id"],
                "changed": changed,
                "preferences": preferences,
                "permissions": permissions,
                "routing": run["routing"],
            }
            if refresh_error:
                result["capability_refresh_error"] = refresh_error
            return result

    def inspect_run(self, run_ref: str | Path) -> dict:
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            self._require_active(run)
            if stage_at_least(run["stage"], "planned"):
                raise DeepPPTError("source inspection cannot overwrite an accepted deck plan")

            manifest: list[dict] = []
            extracts: list[str] = []
            for source in run["sources"]:
                item, text = self._inspect_source(Path(source), run)
                manifest.append(item)
                if text.strip():
                    extracts.append(f"# Source: {Path(source).name}\n\n{text.strip()}\n")

            manifest_path = self.store.write_json_artifact(
                run["id"], "source-manifest.json", {"sources": manifest}
            )
            extract_path = self.store.artifact_path(run["id"], "source-extract.md")
            extract_path.write_text("\n\n".join(extracts), encoding="utf-8")
            run["artifacts"]["source_manifest"] = str(manifest_path)
            run["artifacts"]["source_extract"] = str(extract_path)
            run["stage_results"]["inspection"] = {
                "source_count": len(manifest),
                "extractable_count": sum(bool(item.get("text_extracted")) for item in manifest),
                "ocr_candidates": [
                    item["path"] for item in manifest if item.get("ocr_candidate")
                ],
            }
            self._set_state(run, stage="inspected", status="awaiting_agent")
            self.store.save(run)
            self.store.append_event(
                run["id"], "run.inspected", run["stage_results"]["inspection"]
            )
            return run

    def record_plan(
        self, run_ref: str | Path, plan: dict, *, replace: bool = False
    ) -> dict:
        errors = validate_plan(plan)
        if errors:
            raise DeepPPTError("invalid deck plan: " + "; ".join(errors))
        plan_sha256 = sha256_json(plan)
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            self._require_active(run, allow_needs_revision=True)
            if not stage_at_least(run["stage"], "inspected"):
                raise DeepPPTError("inspect sources before recording a deck plan")
            if stage_at_least(run["stage"], "planned"):
                if self._current_plan_sha256(run) == plan_sha256:
                    artifact = run.get("artifacts", {}).get("deck_plan")
                    if artifact and Path(artifact).is_file():
                        return run
                    if not replace:
                        raise DeepPPTError(
                            "the accepted deck-plan artifact is missing; submit the same "
                            "plan with explicit replacement to repair the run"
                        )
                if not replace:
                    raise DeepPPTError(
                        "a different deck plan is already recorded; explicitly replace it "
                        "only when revising the plan"
                    )
                self._clear_after(run, "plan")
            plan_revision = run.get("stage_results", {}).get("plan", {}).get(
                "revision", 0
            ) + 1
            path = self.store.write_json_artifact(
                run["id"], f"plans/deck-plan-{plan_revision:04d}.json", plan
            )
            run["artifacts"]["deck_plan"] = str(path)
            run["stage_results"]["plan"] = {
                "revision": plan_revision,
                "sha256": plan_sha256,
                "slide_count": len(plan["slides"]),
                "key_finding_slides": [
                    index
                    for index, slide in enumerate(plan["slides"], start=1)
                    if slide.get("key_finding")
                ],
            }
            self._set_state(run, stage="planned", status="awaiting_agent")
            self.store.save(run)
            self.store.append_event(run["id"], "run.plan_recorded", run["stage_results"]["plan"])
            return run

    def record_plan_file(
        self, run_ref: str | Path, plan_file: str | Path, *, replace: bool = False
    ) -> dict:
        path = Path(plan_file).expanduser().resolve()
        if not path.is_file():
            raise DeepPPTError(f"deck plan does not exist: {path}")
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DeepPPTError(f"cannot read deck plan: {exc}") from exc
        return self.record_plan(run_ref, plan, replace=replace)

    def record_build(self, run_ref: str | Path, pptx: str | Path) -> dict:
        pptx_path = Path(pptx).expanduser().resolve()
        if not pptx_path.is_file() or pptx_path.suffix.casefold() != ".pptx":
            raise DeepPPTError(f"built PPTX does not exist: {pptx_path}")
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            self._require_active(run, allow_needs_revision=True, allow_blocked=True)
            if not stage_at_least(run["stage"], "planned"):
                raise DeepPPTError("record a valid deck plan before recording a build")
            if str(pptx_path) in run["sources"]:
                raise DeepPPTError("a source PPTX cannot be recorded as a generated revision")
            run["revision"] += 1
            self._clear_after(run, "build")
            revision_path = self.store.artifact_path(
                run["id"], f"revisions/revision-{run['revision']:04d}.pptx"
            )
            shutil.copy2(pptx_path, revision_path)
            run["artifacts"]["pptx"] = str(revision_path)
            run["stage_results"]["build"] = {
                "source_path": str(pptx_path),
                "artifact_path": str(revision_path),
                "bytes": revision_path.stat().st_size,
                "sha256": sha256_file(revision_path),
                "revision": run["revision"],
            }
            self._set_state(run, stage="built", status="active")
            run.pop("last_error", None)
            self.store.save(run)
            self.store.append_event(run["id"], "run.build_recorded", run["stage_results"]["build"])
            return run

    def check_run(self, run_ref: str | Path) -> dict:
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            self._require_active(run, allow_needs_revision=True, allow_blocked=True)
            if run["stage"] != "built":
                raise DeepPPTError("deterministic checks require a newly recorded build")
            pptx = self._pptx_path(run)
            try:
                report = self._run_deterministic_checks(run, pptx)
            except Exception as exc:  # noqa: BLE001 - preserve arbitrary QA tool failures
                report = {
                    "passed": False,
                    "execution_error": f"{exc.__class__.__name__}: {exc}",
                    "findings": [],
                }
                run["stage_results"]["checks"] = report
                self._set_state(run, stage="built", status="blocked")
                run["last_error"] = report["execution_error"]
            else:
                run["stage_results"]["checks"] = report
                run.pop("last_error", None)
                if report["passed"]:
                    self._set_state(run, stage="checked", status="active")
                else:
                    self._set_state(run, stage="built", status="needs_revision")
            report_path = self.store.write_json_artifact(run["id"], "qa-report.json", report)
            run["artifacts"]["qa_report"] = str(report_path)
            self.store.save(run)
            self.store.append_event(
                run["id"], "run.checked", {"passed": report["passed"], "stage": run["stage"]}
            )
            return {"run": run, "report": report}

    def render_run(self, run_ref: str | Path, *, dpi: int = 150) -> dict:
        if dpi < 72 or dpi > 300:
            raise DeepPPTError("render DPI must be between 72 and 300")
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            self._require_active(run, allow_blocked=True)
            if run["stage"] != "checked":
                raise DeepPPTError("rendering requires a passing deterministic QA report")
            pptx = self._pptx_path(run)
            try:
                pptx_sha256 = self._require_unchanged_pptx(run, "checks")
                report = self._render_preview(run, pptx, dpi)
                report["pptx_sha256"] = pptx_sha256
            except Exception as exc:  # noqa: BLE001 - preserve arbitrary renderer failures
                report = {
                    "passed": False,
                    "execution_error": f"{exc.__class__.__name__}: {exc}",
                }
                run["stage_results"]["render"] = report
                self._set_state(run, stage="checked", status="blocked")
                run["last_error"] = report["execution_error"]
            else:
                run["stage_results"]["render"] = report
                run["artifacts"]["preview"] = report["preview_dir"]
                self._set_state(run, stage="rendered", status="awaiting_review")
                run.pop("last_error", None)
            report_path = self.store.write_json_artifact(run["id"], "render-report.json", report)
            run["artifacts"]["render_report"] = str(report_path)
            self.store.save(run)
            self.store.append_event(
                run["id"], "run.rendered", {"passed": report["passed"], "stage": run["stage"]}
            )
            return {"run": run, "report": report}

    def record_review(self, run_ref: str | Path, review: dict) -> dict:
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            self._require_active(run, allow_needs_revision=True)
            if run["stage"] != "rendered":
                raise DeepPPTError("visual review requires rendered slide images")
            self._require_unchanged_pptx(run, "render")
            slide_count = run["stage_results"].get("checks", {}).get("slide_count")
            errors = validate_review(review, slide_count)
            if errors:
                raise DeepPPTError("invalid visual review: " + "; ".join(errors))
            path = self.store.write_json_artifact(run["id"], "visual-review.json", review)
            run["artifacts"]["visual_review"] = str(path)
            run["stage_results"]["review"] = review
            if review["passed"]:
                self._set_state(run, stage="reviewed", status="active")
            else:
                self._set_state(run, stage="rendered", status="needs_revision")
            self.store.save(run)
            self.store.append_event(
                run["id"], "run.visual_review_recorded", {"passed": review["passed"]}
            )
            return run

    def record_review_file(self, run_ref: str | Path, review_file: str | Path) -> dict:
        path = Path(review_file).expanduser().resolve()
        if not path.is_file():
            raise DeepPPTError(f"visual review does not exist: {path}")
        try:
            review = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DeepPPTError(f"cannot read visual review: {exc}") from exc
        return self.record_review(run_ref, review)

    def complete_run(self, run_ref: str | Path) -> dict:
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            self._require_active(run)
            if run["stage"] != "reviewed":
                raise DeepPPTError("run cannot complete before a passing visual review")
            if not run["stage_results"].get("checks", {}).get("passed"):
                raise DeepPPTError("run cannot complete without passing deterministic checks")
            if not run["stage_results"].get("review", {}).get("passed"):
                raise DeepPPTError("run cannot complete without passing visual review")
            self._require_unchanged_pptx(run, "render")
            delivered = self._deliver_pptx(run)
            run["artifacts"]["delivered_pptx"] = str(delivered)
            run["stage_results"]["delivery"] = {
                "path": str(delivered),
                "bytes": delivered.stat().st_size,
                "sha256": sha256_file(delivered),
            }
            self._set_state(run, stage="complete", status="complete")
            self._revoke_network_permissions(run)
            self.store.save(run)
            self.store.append_event(run["id"], "run.completed", {"revision": run["revision"]})
            return run

    def get_run(self, run_ref: str | Path) -> dict:
        return self.store.load(run_ref)

    def resume_run(self, run_ref: str | Path) -> dict:
        run = self.store.load(run_ref)
        plan = run.get("stage_results", {}).get("plan", {})
        return {
            "id": run["id"],
            "status": run["status"],
            "stage": run["stage"],
            "revision": run["revision"],
            "next_action": run.get("next_action"),
            "artifacts": run.get("artifacts", {}),
            "last_error": run.get("last_error"),
            "preferences": run.get("preferences", {}),
            "permissions": run.get("permissions", {}),
            "routing": run.get("routing", {}),
            "orchestration": run.get("orchestration", {}),
            "plan": {
                key: plan[key]
                for key in ("revision", "sha256", "slide_count")
                if key in plan
            },
        }

    def cancel_run(self, run_ref: str | Path) -> dict:
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            if run["status"] == "complete":
                raise DeepPPTError("a completed run cannot be cancelled")
            self._set_state(run, stage=run["stage"], status="cancelled")
            self._revoke_network_permissions(run)
            self.store.save(run)
            self.store.append_event(run["id"], "run.cancelled")
            return run

    def ocr_image(self, run_ref: str | Path, image: str | Path, **kwargs) -> dict:
        with self.store.lock(run_ref):
            run = self.store.load(run_ref)
            if run.get("status") in {"complete", "cancelled"}:
                raise DeepPPTError(f"a {run['status']} run cannot invoke OCR")
            if not run.get("permissions", {}).get("baidu_ocr_allowed", False):
                raise DeepPPTError(
                    "Baidu OCR network upload is not authorized for this run; "
                    "grant it with the configure operation before invoking OCR"
                )
            result = recognize_image(image, **kwargs)
            self.store.append_event(
                run["id"],
                "run.ocr_invoked",
                {
                    "provider": result.get("provider"),
                    "endpoint": result.get("endpoint"),
                    "line_count": result.get("line_count"),
                },
            )
            return result

    def _inspect_source(self, path: Path, run: dict) -> tuple[dict, str]:
        item = {
            "path": str(path),
            "name": path.name,
            "suffix": path.suffix.casefold(),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "text_extracted": False,
            "ocr_candidate": False,
            "warnings": [],
        }
        suffix = path.suffix.casefold()
        text = ""
        if suffix == ".pptx":
            with self._legacy_scripts():
                from check_pptx import check_pptx
                from extract_pptx_text import extract_slides

                item["package_findings"] = check_pptx(path)
                slides = extract_slides(path)
            item["slide_count"] = len(slides)
            item["hidden_slides"] = [
                index for index, slide in enumerate(slides, start=1) if slide["hidden"]
            ]
            blocks = []
            for index, slide in enumerate(slides, start=1):
                blocks.append(f"## Slide {index}\n\n" + "\n\n".join(slide["paragraphs"]))
            text = "\n\n".join(blocks)
        elif suffix in {".md", ".txt", ".csv", ".tsv", ".json", ".yaml", ".yml"}:
            text = path.read_text(encoding="utf-8", errors="replace")
        elif suffix in {".pdf", ".docx", ".xlsx"}:
            try:
                from markitdown import MarkItDown

                text = MarkItDown().convert(str(path)).text_content
            except Exception as exc:  # noqa: BLE001 - isolate optional extractor failures
                item["warnings"].append(
                    f"structured extraction unavailable: {exc.__class__.__name__}: {exc}"
                )
        elif suffix in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}:
            item["ocr_candidate"] = True
            host_vision = run.get("runtime", {}).get("host_vision")
            baidu_route = run.get("routing", {}).get("baidu_ocr", {}).get("route")
            if host_vision:
                item["recommended_route"] = "host_vision"
            elif baidu_route == "baidu":
                item["recommended_route"] = "baidu_ocr_authorized"
            elif baidu_route == "permission_required":
                item["recommended_route"] = "baidu_ocr_requires_permission"
            elif baidu_route == "credentials_required":
                item["recommended_route"] = "baidu_ocr_requires_credentials"
            else:
                item["recommended_route"] = "human_review"
        else:
            item["warnings"].append("no native extractor is registered for this file type")
        item["text_extracted"] = bool(text.strip())
        if not item["text_extracted"] and suffix not in {
            ".png",
            ".jpg",
            ".jpeg",
            ".bmp",
            ".tif",
            ".tiff",
            ".webp",
        }:
            item["ocr_candidate"] = suffix in {".pdf"}
        return item, text

    def _run_deterministic_checks(self, run: dict, pptx: Path) -> dict:
        with self._legacy_scripts():
            from check_pptx import check_pptx
            from extract_pptx_text import extract_slides
            from normalize_pptx import normalize_package
            from qa_layout import check_deck

            normalized = normalize_package(pptx, pptx)
            package_findings = check_pptx(pptx)
            slides = extract_slides(pptx)
            layout_findings = check_deck(pptx, 0.20)

        plan = json.loads(Path(run["artifacts"]["deck_plan"]).read_text(encoding="utf-8"))
        alignment_findings = []
        if len(plan["slides"]) != len(slides):
            alignment_findings.append(
                f"plan has {len(plan['slides'])} slides but PPTX contains {len(slides)}"
            )
        findings = compact_findings(
            (
                ("package", package_findings),
                ("layout", layout_findings),
                ("plan_alignment", alignment_findings),
            )
        )
        text_path = self.store.artifact_path(run["id"], "built-deck-text.md")
        text_path.write_text(
            "\n\n".join(
                f"# Slide {index}\n\n" + "\n\n".join(slide["paragraphs"])
                for index, slide in enumerate(slides, start=1)
            ),
            encoding="utf-8",
        )
        run["artifacts"]["built_deck_text"] = str(text_path)
        run["stage_results"]["build"]["normalized"] = normalized
        current_bytes = pptx.stat().st_size
        current_sha256 = sha256_file(pptx)
        build = run["stage_results"]["build"]
        if normalized and build.get("sha256") != current_sha256:
            build["pre_normalization_sha256"] = build.get("sha256")
        build["bytes"] = current_bytes
        build["sha256"] = current_sha256
        build["normalized_bytes"] = current_bytes
        build["normalized_sha256"] = current_sha256
        return {
            "passed": not findings,
            "normalized": normalized,
            "pptx_sha256": current_sha256,
            "slide_count": len(slides),
            "findings": findings,
            "checks": {
                "package": {"passed": not package_findings, "findings": package_findings},
                "layout": {"passed": not layout_findings, "findings": layout_findings},
                "plan_alignment": {
                    "passed": not alignment_findings,
                    "findings": alignment_findings,
                },
            },
        }

    def _render_preview(self, run: dict, pptx: Path, dpi: int) -> dict:
        with self._legacy_scripts():
            from render_preview import (
                build_contact_sheet,
                clear_previous_render,
                convert_pptx_to_pdf,
                render_pdf_to_pngs,
            )

            preview_dir = self.store.artifact_path(run["id"], "preview")
            preview_dir.mkdir(parents=True, exist_ok=True)
            slides_dir = preview_dir / "slides"
            slides_dir.mkdir(exist_ok=True)
            pdf_path = preview_dir / f"{pptx.stem}.pdf"
            clear_previous_render(pdf_path, slides_dir)
            pdf_backend = convert_pptx_to_pdf(pptx, pdf_path)
            png_backend, slide_paths = render_pdf_to_pngs(pdf_path, slides_dir, dpi)
            contact_sheet = build_contact_sheet(slide_paths, preview_dir, 4)
        expected = run["stage_results"]["checks"]["slide_count"]
        if len(slide_paths) != expected:
            raise DeepPPTError(
                f"renderer produced {len(slide_paths)} pages for a {expected}-slide deck"
            )
        return {
            "passed": True,
            "preview_dir": str(preview_dir),
            "pdf": str(pdf_path),
            "slides": [str(path) for path in slide_paths],
            "contact_sheet": str(contact_sheet) if contact_sheet else None,
            "pptx_to_pdf_backend": pdf_backend,
            "pdf_to_png_backend": png_backend,
            "dpi": dpi,
        }

    def _pptx_path(self, run: dict) -> Path:
        value = run.get("artifacts", {}).get("pptx")
        if not value:
            raise DeepPPTError("run has no recorded PPTX")
        path = Path(value)
        if not path.is_file():
            raise DeepPPTError(f"recorded PPTX no longer exists: {path}")
        return path

    def _require_unchanged_pptx(self, run: dict, stage_result: str) -> str:
        pptx = self._pptx_path(run)
        expected = run.get("stage_results", {}).get(stage_result, {}).get(
            "pptx_sha256"
        )
        if not expected:
            raise DeepPPTError(
                f"{stage_result} report has no PPTX integrity fingerprint; rerun that gate"
            )
        actual = sha256_file(pptx)
        if actual != expected:
            raise DeepPPTError(
                "recorded PPTX changed after quality assurance; record a new build and "
                "repeat check, render, and review"
            )
        return actual

    def _deliver_pptx(self, run: dict) -> Path:
        source = self._pptx_path(run)
        destination = Path(run["requested_output"]).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(
            f".{destination.stem}-{run['id']}-{os.getpid()}.tmp{destination.suffix}"
        )
        try:
            shutil.copy2(source, temporary)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
        return destination

    def _set_state(self, run: dict, *, stage: str, status: str) -> None:
        run["stage"] = stage
        run["status"] = status
        run["next_action"] = next_action(stage, status)

    def _require_active(
        self,
        run: dict,
        *,
        allow_needs_revision: bool = False,
        allow_blocked: bool = False,
    ) -> None:
        allowed = {"active", "awaiting_agent", "awaiting_review"}
        if allow_needs_revision:
            allowed.add("needs_revision")
        if allow_blocked:
            allowed.add("blocked")
        if run["status"] not in allowed:
            raise DeepPPTError(f"run is not active: status={run['status']}")

    def _clear_after(self, run: dict, boundary: str) -> None:
        if boundary == "plan":
            artifact_keys = {
                "pptx",
                "qa_report",
                "built_deck_text",
                "preview",
                "render_report",
                "visual_review",
                "delivered_pptx",
            }
            result_keys = {"build", "checks", "render", "review", "delivery"}
        else:
            artifact_keys = {
                "qa_report",
                "built_deck_text",
                "preview",
                "render_report",
                "visual_review",
                "delivered_pptx",
            }
            result_keys = {"checks", "render", "review", "delivery"}
        for key in artifact_keys:
            run.get("artifacts", {}).pop(key, None)
        for key in result_keys:
            run.get("stage_results", {}).pop(key, None)

    def _current_plan_sha256(self, run: dict) -> str | None:
        recorded = run.get("stage_results", {}).get("plan", {}).get("sha256")
        if recorded:
            return str(recorded)
        artifact = run.get("artifacts", {}).get("deck_plan")
        if not artifact:
            return None
        path = Path(artifact)
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return sha256_json(value)

    def _revoke_network_permissions(self, run: dict) -> None:
        permissions = run.setdefault("permissions", {"baidu_ocr_allowed": False})
        permissions["baidu_ocr_allowed"] = False
        preferences = run.setdefault(
            "preferences", {"intro_concept_image_requested": False}
        )
        run["routing"] = resolve_run_routing(
            run.get("capabilities", {}),
            intro_concept_image_requested=preferences[
                "intro_concept_image_requested"
            ],
            baidu_ocr_allowed=False,
        )

    @contextmanager
    def _legacy_scripts(self) -> Iterator[None]:
        with legacy_scripts_path(self.home):
            yield


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
