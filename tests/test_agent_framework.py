from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from deepppt.capabilities import resolve_run_routing  # noqa: E402
from deepppt.cli import build_parser, dispatch  # noqa: E402
from deepppt.contracts import validate_plan, validate_review  # noqa: E402
from deepppt.framework import AgentFramework, DeepPPTError, sha256_file  # noqa: E402
from deepppt.ocr import OcrError, recognize_image  # noqa: E402
from deepppt.store import LOCK_STALE_AFTER_SECONDS, RunStore  # noqa: E402

CAPABILITIES = {
    "schema_version": 1,
    "runtime": "codex",
    "groups": {
        "host": [
            {"name": "host.vision", "ok": True, "detail": "declared by caller"},
            {"name": "host.imagegen", "ok": True, "detail": "declared by caller"},
        ],
        "optional_providers": [
            {
                "name": "ocr.baidu",
                "ok": False,
                "detail": "disabled",
                "opt_in": True,
                "network": True,
            }
        ]
    },
}


def plan(title: str = "Test deck") -> dict:
    return {
        "schema_version": 1,
        "title": title,
        "slides": [
            {
                "id": "s01",
                "kind": "cover",
                "title": title,
                "source_refs": ["source.txt#title"],
                "key_finding": False,
            },
            {
                "id": "s02",
                "kind": "result",
                "title": "The comparison supports the primary claim",
                "claim": "The reported groups differ in the supplied analysis.",
                "evidence": ["Reported comparison and test statistic"],
                "source_refs": ["source.txt#result"],
                "visual": "Use one supplied result figure with a short interpretation.",
                "key_finding": True,
                "key_finding_reason": "This is the decisive result in the two-slide deck.",
            },
        ],
    }


class AgentFrameworkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary.name)
        self.source = self.workspace / "source.txt"
        self.source.write_text("# Title\n\nEvidence-led result.", encoding="utf-8")
        self.output = self.workspace / "deliverables" / "deck.pptx"
        self.framework = AgentFramework(self.workspace, ROOT)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def create_run(self) -> dict:
        with patch.object(self.framework, "capabilities", return_value=CAPABILITIES):
            return self.framework.create_run(
                sources=[self.source],
                output=self.output,
                title="Test deck",
                audience="Lab meeting",
                language="English",
                target_slides=2,
                runtime="codex",
                host_vision=True,
            )

    def test_run_declares_one_host_planner_and_no_persisted_conversation(self) -> None:
        run = self.create_run()

        self.assertEqual(run["orchestration"]["mode"], "host_orchestrated")
        self.assertEqual(run["orchestration"]["planner"], "host_agent")
        self.assertFalse(run["orchestration"]["inner_agent"])
        self.assertFalse(run["orchestration"]["conversation_persisted"])

    def create_planned_run(self) -> dict:
        run = self.create_run()
        run = self.framework.inspect_run(run["id"])
        self.assertEqual(run["stage"], "inspected")
        return self.framework.record_plan(run["id"], plan())

    def record_build(self, run_id: str, name: str, payload: bytes) -> dict:
        generated = self.workspace / name
        generated.write_bytes(payload)
        return self.framework.record_build(run_id, generated)

    def pass_checks(self, run_id: str) -> dict:
        run = self.framework.get_run(run_id)
        report = {
            "passed": True,
            "normalized": False,
            "slide_count": 2,
            "pptx_sha256": sha256_file(Path(run["artifacts"]["pptx"])),
            "findings": [],
            "checks": {},
        }
        with patch.object(self.framework, "_run_deterministic_checks", return_value=report):
            return self.framework.check_run(run_id)

    def pass_render(self, run_id: str) -> dict:
        preview = self.workspace / "preview"
        run = self.framework.get_run(run_id)
        report = {
            "passed": True,
            "preview_dir": str(preview),
            "pdf": str(preview / "deck.pdf"),
            "slides": [str(preview / "slide-1.png"), str(preview / "slide-2.png")],
            "contact_sheet": str(preview / "contact-sheet.png"),
            "pptx_to_pdf_backend": "test",
            "pdf_to_png_backend": "test",
            "dpi": 150,
            "pptx_sha256": sha256_file(Path(run["artifacts"]["pptx"])),
        }
        with patch.object(self.framework, "_render_preview", return_value=report):
            return self.framework.render_run(run_id)

    def test_complete_lifecycle_snapshots_revision_and_delivers_atomically(self) -> None:
        run = self.create_planned_run()
        run = self.record_build(run["id"], "generated.pptx", b"revision one")

        snapshot = Path(run["artifacts"]["pptx"])
        self.assertNotEqual(snapshot, self.workspace / "generated.pptx")
        self.assertEqual(snapshot.read_bytes(), b"revision one")
        self.assertEqual(run["revision"], 1)

        checked = self.pass_checks(run["id"])["run"]
        self.assertEqual(checked["stage"], "checked")
        rendered = self.pass_render(run["id"])["run"]
        self.assertEqual(rendered["status"], "awaiting_review")

        reviewed = self.framework.record_review(
            run["id"],
            {
                "schema_version": 1,
                "reviewer": "Test reviewer",
                "reviewer_type": "host-vision",
                "passed": True,
                "slides_reviewed": [1, 2],
                "renderer": "test",
                "findings": [],
            },
        )
        self.assertEqual(reviewed["stage"], "reviewed")
        self.framework.configure_run(run["id"], baidu_ocr_allowed=True)
        completed = self.framework.complete_run(run["id"])

        self.assertEqual(completed["status"], "complete")
        self.assertFalse(completed["permissions"]["baidu_ocr_allowed"])
        self.assertEqual(self.output.read_bytes(), b"revision one")
        self.assertEqual(completed["artifacts"]["delivered_pptx"], str(self.output.resolve()))
        self.assertEqual(
            completed["stage_results"]["delivery"]["sha256"],
            completed["stage_results"]["build"]["sha256"],
        )

        viewed = self.framework.configure_run(run["id"])
        self.assertFalse(viewed["permissions"]["baidu_ocr_allowed"])
        with self.assertRaisesRegex(DeepPPTError, "cannot grant"):
            self.framework.configure_run(run["id"], baidu_ocr_allowed=True)

    def test_cancel_revokes_network_permission_and_blocks_ocr(self) -> None:
        run = self.create_run()
        with patch.object(self.framework, "capabilities", return_value=CAPABILITIES):
            self.framework.configure_run(run["id"], baidu_ocr_allowed=True)
        cancelled = self.framework.cancel_run(run["id"])
        image = self.workspace / "scan.png"
        image.write_bytes(b"image")

        self.assertFalse(cancelled["permissions"]["baidu_ocr_allowed"])
        with self.assertRaisesRegex(DeepPPTError, "cancelled.*cannot invoke OCR"):
            self.framework.ocr_image(run["id"], image, provider="baidu")

    def test_imagegen_availability_does_not_imply_user_request(self) -> None:
        run = self.create_run()

        self.assertFalse(run["preferences"]["intro_concept_image_requested"])
        self.assertEqual(
            run["routing"]["intro_concept_image"]["route"],
            "disabled_not_requested",
        )
        self.assertEqual(run["routing"]["intro_concept_image"]["maximum_images"], 0)

    def test_explicit_intro_image_request_enables_one_codex_image(self) -> None:
        with patch.object(self.framework, "capabilities", return_value=CAPABILITIES):
            run = self.framework.create_run(
                sources=[self.source],
                output=self.output,
                title="Test deck",
                audience="Lab meeting",
                language="English",
                runtime="codex",
                host_imagegen=True,
                request_intro_image=True,
            )

        self.assertTrue(run["preferences"]["intro_concept_image_requested"])
        self.assertEqual(run["routing"]["intro_concept_image"]["route"], "host_imagegen")
        self.assertEqual(run["routing"]["intro_concept_image"]["maximum_images"], 1)

    def test_task_configuration_grants_views_and_revokes_baidu_ocr(self) -> None:
        run = self.create_run()
        viewed = self.framework.configure_run(run["id"])
        self.assertEqual(viewed["changed"], {})
        self.assertFalse(viewed["permissions"]["baidu_ocr_allowed"])

        granted = self.framework.configure_run(run["id"], baidu_ocr_allowed=True)
        self.assertEqual(granted["changed"], {"baidu_ocr_allowed": True})
        self.assertTrue(granted["permissions"]["baidu_ocr_allowed"])

        revoked = self.framework.configure_run(run["id"], baidu_ocr_allowed=False)
        self.assertEqual(revoked["changed"], {"baidu_ocr_allowed": False})
        self.assertFalse(revoked["permissions"]["baidu_ocr_allowed"])

    def test_configuration_view_refreshes_provider_availability(self) -> None:
        run = self.create_run()
        configured = json.loads(json.dumps(CAPABILITIES))
        configured["groups"]["optional_providers"][0]["ok"] = True
        configured["groups"]["optional_providers"][0]["detail"] = "configured"

        with patch.object(self.framework, "capabilities", return_value=configured):
            viewed = self.framework.configure_run(run["id"])
            granted = self.framework.configure_run(run["id"], baidu_ocr_allowed=True)

        self.assertTrue(viewed["routing"]["baidu_ocr"]["configured"])
        self.assertEqual(viewed["routing"]["baidu_ocr"]["route"], "permission_required")
        self.assertEqual(granted["routing"]["baidu_ocr"]["route"], "baidu")

    def test_permission_revocation_survives_capability_refresh_failure(self) -> None:
        run = self.create_run()
        with patch.object(self.framework, "capabilities", return_value=CAPABILITIES):
            self.framework.configure_run(run["id"], baidu_ocr_allowed=True)

        with patch.object(
            self.framework, "capabilities", side_effect=RuntimeError("probe failed")
        ):
            revoked = self.framework.configure_run(run["id"], baidu_ocr_allowed=False)

        self.assertFalse(revoked["permissions"]["baidu_ocr_allowed"])
        self.assertIn("probe failed", revoked["capability_refresh_error"])
        self.assertFalse(
            self.framework.get_run(run["id"])["permissions"]["baidu_ocr_allowed"]
        )

    def test_intro_image_change_after_build_requires_a_new_revision(self) -> None:
        run = self.create_planned_run()
        run = self.record_build(run["id"], "generated.pptx", b"revision one")

        configured = self.framework.configure_run(
            run["id"], intro_concept_image_requested=True
        )
        stored = self.framework.get_run(run["id"])

        self.assertEqual(configured["changed"], {"intro_concept_image_requested": True})
        self.assertEqual(stored["status"], "needs_revision")
        self.assertEqual(stored["next_action"], "revise_plan_or_deck_then_record_build")
        self.assertIn("pptx", stored["artifacts"])

    def test_ocr_requires_run_permission_even_when_credentials_exist(self) -> None:
        run = self.create_run()
        image = self.workspace / "scan.png"
        image.write_bytes(b"image")

        with patch.dict(
            "os.environ", {"BAIDU_OCR_ACCESS_TOKEN": "private-token"}, clear=True
        ), patch("deepppt.framework.recognize_image") as recognize, self.assertRaisesRegex(
            DeepPPTError, "not authorized"
        ):
            self.framework.ocr_image(run["id"], image, provider="baidu")
        recognize.assert_not_called()

    def test_authorized_ocr_can_run_and_revocation_blocks_the_next_call(self) -> None:
        run = self.create_run()
        image = self.workspace / "scan.png"
        image.write_bytes(b"image")
        self.framework.configure_run(run["id"], baidu_ocr_allowed=True)
        response = {
            "provider": "baidu",
            "endpoint": "general_basic",
            "line_count": 1,
            "text": "result",
            "lines": [{"words": "result"}],
        }

        with patch("deepppt.framework.recognize_image", return_value=response) as recognize:
            result = self.framework.ocr_image(run["id"], image, provider="baidu")
        self.assertEqual(result["text"], "result")
        recognize.assert_called_once()

        self.framework.configure_run(run["id"], baidu_ocr_allowed=False)
        with self.assertRaisesRegex(DeepPPTError, "not authorized"):
            self.framework.ocr_image(run["id"], image, provider="baidu")

    def test_authorized_ocr_holds_the_run_lock_through_the_network_call(self) -> None:
        run = self.create_run()
        image = self.workspace / "scan.png"
        image.write_bytes(b"image")
        self.framework.configure_run(run["id"], baidu_ocr_allowed=True)
        lock_active = False

        @contextmanager
        def tracked_lock(_run_ref: str):
            nonlocal lock_active
            lock_active = True
            try:
                yield
            finally:
                lock_active = False

        def recognize(*_args: object, **_kwargs: object) -> dict:
            self.assertTrue(lock_active)
            return {
                "provider": "baidu",
                "endpoint": "general_basic",
                "line_count": 0,
                "text": "",
                "lines": [],
            }

        with patch.object(self.framework.store, "lock", tracked_lock), patch(
            "deepppt.framework.recognize_image", side_effect=recognize
        ):
            self.framework.ocr_image(run["id"], image, provider="baidu")

        self.assertFalse(lock_active)

    def test_failed_checks_allow_plan_and_pptx_revision(self) -> None:
        run = self.create_planned_run()
        run = self.record_build(run["id"], "revision-1.pptx", b"revision one")
        first_snapshot = Path(run["artifacts"]["pptx"])
        failed_report = {
            "passed": False,
            "normalized": False,
            "slide_count": 2,
            "findings": [{"check": "layout", "message": "overlap"}],
            "checks": {},
        }
        with patch.object(
            self.framework, "_run_deterministic_checks", return_value=failed_report
        ):
            checked = self.framework.check_run(run["id"])["run"]
        self.assertEqual(checked["status"], "needs_revision")

        revised_plan = self.framework.record_plan(
            run["id"], plan("Revised test deck"), replace=True
        )
        self.assertEqual(revised_plan["stage"], "planned")
        self.assertEqual(revised_plan["revision"], 1)
        revised = self.record_build(run["id"], "revision-2.pptx", b"revision two")

        self.assertEqual(revised["revision"], 2)
        self.assertEqual(revised["status"], "active")
        self.assertEqual(Path(revised["artifacts"]["pptx"]).read_bytes(), b"revision two")
        self.assertTrue(first_snapshot.is_file())

    def test_repeated_identical_plan_is_idempotent(self) -> None:
        run = self.create_planned_run()
        first_path = run["artifacts"]["deck_plan"]

        repeated = self.framework.record_plan(run["id"], plan())

        self.assertEqual(repeated["stage_results"]["plan"]["revision"], 1)
        self.assertEqual(repeated["artifacts"]["deck_plan"], first_path)
        self.assertEqual(len(list(Path(first_path).parent.glob("deck-plan-*.json"))), 1)

    def test_missing_idempotent_plan_artifact_requires_explicit_repair(self) -> None:
        run = self.create_planned_run()
        Path(run["artifacts"]["deck_plan"]).unlink()

        with self.assertRaisesRegex(DeepPPTError, "artifact is missing"):
            self.framework.record_plan(run["id"], plan())

        repaired = self.framework.record_plan(run["id"], plan(), replace=True)
        self.assertEqual(repaired["stage_results"]["plan"]["revision"], 2)
        self.assertTrue(Path(repaired["artifacts"]["deck_plan"]).is_file())

    def test_different_plan_requires_explicit_replacement_and_keeps_history(self) -> None:
        run = self.create_planned_run()
        first_path = Path(run["artifacts"]["deck_plan"])

        with self.assertRaisesRegex(DeepPPTError, "explicitly replace"):
            self.framework.record_plan(run["id"], plan("Revised test deck"))

        replaced = self.framework.record_plan(
            run["id"], plan("Revised test deck"), replace=True
        )
        second_path = Path(replaced["artifacts"]["deck_plan"])
        self.assertEqual(replaced["stage_results"]["plan"]["revision"], 2)
        self.assertNotEqual(second_path, first_path)
        self.assertTrue(first_path.is_file())
        self.assertTrue(second_path.is_file())

    def test_cli_lifecycle_operations_return_compact_handoffs(self) -> None:
        args = build_parser().parse_args(
            [
                "init",
                "--source",
                str(self.source),
                "--output",
                str(self.output),
                "--title",
                "Test deck",
                "--audience",
                "Lab meeting",
                "--language",
                "English",
                "--runtime",
                "codex",
            ]
        )
        with patch.object(self.framework, "capabilities", return_value=CAPABILITIES):
            result, passed = dispatch(self.framework, args)

        self.assertTrue(passed)
        self.assertNotIn("brief", result)
        self.assertNotIn("sources", result)
        self.assertNotIn("capabilities", result)
        self.assertEqual(result["orchestration"]["planner"], "host_agent")
        self.assertEqual(result["plan"], {})

        full = self.framework.get_run(result["id"])
        self.assertIn("brief", full)
        self.assertIn("sources", full)
        self.assertIn("capabilities", full)

    def test_failed_visual_review_accepts_a_new_build(self) -> None:
        run = self.create_planned_run()
        run = self.record_build(run["id"], "revision-1.pptx", b"revision one")
        self.pass_checks(run["id"])
        self.pass_render(run["id"])
        failed = self.framework.record_review(
            run["id"],
            {
                "schema_version": 1,
                "reviewer": "Human reviewer",
                "reviewer_type": "human",
                "passed": False,
                "slides_reviewed": [1, 2],
                "renderer": "PowerPoint",
                "findings": [
                    {"slide": 2, "severity": "error", "message": "Text overlaps the chart."}
                ],
            },
        )
        self.assertEqual(failed["status"], "needs_revision")

        revised = self.record_build(run["id"], "revision-2.pptx", b"fixed")
        self.assertEqual(revised["stage"], "built")
        self.assertEqual(revised["revision"], 2)

    def test_changed_pptx_cannot_reuse_a_previous_render_or_review(self) -> None:
        run = self.create_planned_run()
        run = self.record_build(run["id"], "revision-1.pptx", b"revision one")
        self.pass_checks(run["id"])
        self.pass_render(run["id"])
        Path(run["artifacts"]["pptx"]).write_bytes(b"changed after render")

        with self.assertRaisesRegex(DeepPPTError, "changed after quality assurance"):
            self.framework.record_review(
                run["id"],
                {
                    "schema_version": 1,
                    "reviewer": "Test reviewer",
                    "passed": True,
                    "slides_reviewed": [1, 2],
                    "findings": [],
                },
            )

    def test_output_cannot_overwrite_a_source(self) -> None:
        source_pptx = self.workspace / "source.pptx"
        source_pptx.write_bytes(b"source")
        with patch.object(
            self.framework, "capabilities", return_value=CAPABILITIES
        ), self.assertRaisesRegex(DeepPPTError, "output must differ"):
            self.framework.create_run(
                sources=[source_pptx],
                output=source_pptx,
                title="Test",
                audience="Test",
                language="English",
            )

    def test_run_state_does_not_contain_runtime_secrets(self) -> None:
        with patch.dict(
            "os.environ",
            {
                "BAIDU_OCR_API_KEY": "private-key",
                "BAIDU_OCR_SECRET_KEY": "private-secret",
            },
            clear=True,
        ):
            run = self.framework.create_run(
                sources=[self.source],
                output=self.output,
                title="Test deck",
                audience="Lab meeting",
                language="English",
            )
        serialized = json.dumps(run)
        self.assertNotIn("private-key", serialized)
        self.assertNotIn("private-secret", serialized)

    def test_public_example_passes_real_framework_checks(self) -> None:
        example = ROOT / "references" / "example_pptx" / "deepPPT_intro_en.pptx"
        with patch.object(self.framework, "capabilities", return_value=CAPABILITIES):
            run = self.framework.create_run(
                sources=[example],
                output=self.output,
                title="deepPPT introduction",
                audience="Research teams",
                language="English",
        )
        inspected = self.framework.inspect_run(run["id"])
        manifest = json.loads(
            Path(inspected["artifacts"]["source_manifest"]).read_text(encoding="utf-8")
        )
        slide_count = manifest["sources"][0]["slide_count"]
        slides = []
        for index in range(1, slide_count + 1):
            kind = "cover" if index == 1 else "thanks" if index == slide_count else "result"
            slide = {
                "id": f"s{index:02d}",
                "kind": kind,
                "title": f"Slide {index}",
                "source_refs": [f"deepPPT_intro_en.pptx#slide-{index}"],
                "key_finding": False,
            }
            if kind == "result":
                slide["claim"] = "The slide presents one part of the framework."
                slide["evidence"] = ["The corresponding source slide"]
                slide["visual"] = "Recreate the corresponding source-slide composition."
            slides.append(slide)
        self.framework.record_plan(
            run["id"],
            {"schema_version": 1, "title": "deepPPT introduction", "slides": slides},
        )
        generated = self.workspace / "example-copy.pptx"
        shutil.copy2(example, generated)
        self.framework.record_build(run["id"], generated)

        result = self.framework.check_run(run["id"])
        self.assertTrue(result["report"]["passed"], result["report"]["findings"])


class ContractTests(unittest.TestCase):
    def test_intro_image_request_is_unavailable_outside_codex_imagegen(self) -> None:
        capabilities = {
            "runtime": "claude-code",
            "groups": {
                "host": [{"name": "host.imagegen", "ok": True}],
                "optional_providers": [{"name": "ocr.baidu", "ok": False}],
            },
        }
        routing = resolve_run_routing(
            capabilities,
            intro_concept_image_requested=True,
            baidu_ocr_allowed=False,
        )

        self.assertEqual(routing["intro_concept_image"]["route"], "unavailable")
        self.assertEqual(routing["intro_concept_image"]["maximum_images"], 0)

    def test_plan_requires_real_evidence_and_source_references(self) -> None:
        value = plan()
        value["slides"][1]["evidence"] = []
        value["slides"][1]["source_refs"] = []
        value["slides"][1]["visual"] = ""
        errors = validate_plan(value)
        self.assertTrue(any("evidence must be a non-empty array" in item for item in errors))
        self.assertTrue(any("source_refs must be a non-empty array" in item for item in errors))
        self.assertTrue(any("visual is required" in item for item in errors))

    def test_plan_requires_reason_and_rejects_nonconsecutive_key_finding_overuse(self) -> None:
        value = plan()
        value["slides"][1].pop("key_finding_reason")
        self.assertTrue(
            any("key_finding_reason is required" in item for item in validate_plan(value))
        )

        value = plan()
        for index in range(3, 6):
            value["slides"].append(
                {
                    "id": f"s0{index}",
                    "kind": "result",
                    "title": f"Result {index}",
                    "claim": f"Claim {index}",
                    "evidence": [f"Evidence {index}"],
                    "source_refs": [f"source.txt#result-{index}"],
                    "visual": "Use the supplied result evidence without decoration.",
                    "key_finding": index == 4,
                    "key_finding_reason": "Independent decisive result" if index == 4 else "",
                }
            )
        errors = validate_plan(value)
        self.assertTrue(any("overuses bottom key-finding boxes" in item for item in errors))

    def test_passing_review_must_cover_each_slide_once(self) -> None:
        errors = validate_review(
            {
                "schema_version": 1,
                "reviewer": "Reviewer",
                "passed": True,
                "slides_reviewed": [1, 1, 3],
                "findings": [],
            },
            expected_slides=2,
        )
        self.assertTrue(any("duplicates" in item for item in errors))
        self.assertTrue(any("above 2" in item for item in errors))
        self.assertTrue(any("cover every slide" in item for item in errors))


class CliContractTests(unittest.TestCase):
    def test_init_defaults_to_no_image_request_or_network_permission(self) -> None:
        args = build_parser().parse_args(
            [
                "init",
                "--source",
                "source.txt",
                "--output",
                "deck.pptx",
                "--title",
                "Deck",
                "--audience",
                "Lab",
                "--language",
                "English",
            ]
        )

        self.assertFalse(args.request_intro_image)
        self.assertFalse(args.allow_baidu_ocr)

    def test_configure_and_ocr_are_bound_to_a_task(self) -> None:
        configured = build_parser().parse_args(
            ["configure", "run-1", "--intro-image", "request", "--baidu-ocr", "allow"]
        )
        ocr = build_parser().parse_args(["ocr", "run-1", "scan.png", "--provider", "baidu"])

        self.assertEqual(configured.run, "run-1")
        self.assertEqual(configured.intro_image, "request")
        self.assertEqual(configured.baidu_ocr, "allow")
        self.assertEqual(ocr.run, "run-1")

    def test_plan_replacement_must_be_explicit(self) -> None:
        default = build_parser().parse_args(["plan", "run-1", "--file", "plan.json"])
        replacement = build_parser().parse_args(
            ["plan", "run-1", "--file", "plan.json", "--replace"]
        )

        self.assertFalse(default.replace)
        self.assertTrue(replacement.replace)


class OptionalOcrTests(unittest.TestCase):
    def test_empty_explicit_environment_does_not_read_process_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "image.png"
            image.write_bytes(b"image")
            with patch.dict(
                "os.environ",
                {"BAIDU_OCR_ACCESS_TOKEN": "process-token"},
                clear=True,
            ), self.assertRaisesRegex(OcrError, "no OCR provider"):
                recognize_image(image, provider="auto", env={})

    def test_baidu_ocr_is_explicit_and_does_not_return_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "image.jpg"
            image.write_bytes(b"image")
            response = {
                "log_id": 123,
                "words_result": [{"words": "first"}, {"words": "second"}],
            }
            with patch("deepppt.ocr._request_json", return_value=response):
                result = recognize_image(
                    image,
                    provider="baidu",
                    env={"BAIDU_OCR_ACCESS_TOKEN": "private-token"},
                )
        self.assertEqual(result["text"], "first\nsecond")
        self.assertNotIn("private-token", json.dumps(result))

    def test_baidu_rejects_undocumented_image_format(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "image.webp"
            image.write_bytes(b"image")
            with self.assertRaisesRegex(OcrError, "invalid OCR image"):
                recognize_image(
                    image,
                    provider="baidu",
                    env={"BAIDU_OCR_ACCESS_TOKEN": "token"},
                )

    def test_ocr_timeout_is_bounded(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "image.jpg"
            image.write_bytes(b"image")
            with self.assertRaisesRegex(OcrError, "between 0 and 120"):
                recognize_image(
                    image,
                    provider="baidu",
                    timeout=121,
                    env={"BAIDU_OCR_ACCESS_TOKEN": "token"},
                )


class RunStoreLockTests(unittest.TestCase):
    def test_two_minute_old_lock_is_not_stolen_from_a_long_render(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = RunStore(Path(temp))
            run = store.create({"id": "long-render"})
            lock_path = store.run_dir(run["id"]) / ".lock"
            lock_path.write_text("other-owner\n", encoding="utf-8")
            old = time.time() - 121
            os.utime(lock_path, (old, old))

            with self.assertRaises(TimeoutError), store.lock(run["id"], timeout=0):
                pass

            self.assertGreater(LOCK_STALE_AFTER_SECONDS, 2 * 120)
            self.assertEqual(lock_path.read_text(encoding="utf-8"), "other-owner\n")

    def test_releasing_lock_does_not_remove_a_replacement_owner(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = RunStore(Path(temp))
            run = store.create({"id": "replacement-owner"})
            lock_path = store.run_dir(run["id"]) / ".lock"

            with store.lock(run["id"]):
                lock_path.write_text("replacement\n", encoding="utf-8")

            self.assertEqual(lock_path.read_text(encoding="utf-8"), "replacement\n")


if __name__ == "__main__":
    unittest.main()
