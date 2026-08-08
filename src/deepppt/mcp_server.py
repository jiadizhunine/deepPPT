"""Optional MCP transport over the same framework used by the portable CLI."""

from __future__ import annotations

from .framework import AgentFramework

try:
    from mcp.server import MCPServer
except ImportError as exc:  # pragma: no cover - exercised only without the optional extra
    MCPServer = None
    MCP_IMPORT_ERROR = exc
else:
    MCP_IMPORT_ERROR = None


if MCPServer is not None:
    mcp = MCPServer(
        "deepPPT",
        instructions=(
            "The host Agent is the only planner. Use the durable run sequence: create, "
            "inspect, record one plan, record build, check, render, record visual review, "
            "complete. Replacing a different plan must be explicit. Image generation "
            "requires a recorded user request. OCR requires run-scoped permission."
        ),
    )

    @mcp.tool()
    def deepppt_capabilities(
        workspace: str,
        runtime: str = "unknown",
        host_vision: bool = False,
        host_imagegen: bool = False,
    ) -> dict:
        """Discover local generation, QA, render, host, and optional OCR capabilities."""

        return AgentFramework(workspace).capabilities(
            runtime=runtime,
            host_vision=host_vision,
            host_imagegen=host_imagegen,
        )

    @mcp.tool()
    def deepppt_create_run(
        workspace: str,
        sources: list[str],
        output: str,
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
        """Create a resumable deepPPT run before reading or generating files."""

        framework = AgentFramework(workspace)
        run = framework.create_run(
            sources=sources,
            output=output,
            title=title,
            audience=audience,
            language=language,
            target_slides=target_slides,
            runtime=runtime,
            host_vision=host_vision,
            host_imagegen=host_imagegen,
            request_intro_image=request_intro_image,
            allow_baidu_ocr=allow_baidu_ocr,
        )
        return framework.resume_run(run["id"])

    @mcp.tool()
    def deepppt_inspect_run(workspace: str, run_id: str) -> dict:
        """Extract source structure and persist a source manifest."""

        framework = AgentFramework(workspace)
        run = framework.inspect_run(run_id)
        return framework.resume_run(run["id"])

    @mcp.tool()
    def deepppt_record_plan(
        workspace: str, run_id: str, plan: dict, replace: bool = False
    ) -> dict:
        """Validate and persist the host Agent's evidence-led deck plan."""

        framework = AgentFramework(workspace)
        run = framework.record_plan(run_id, plan, replace=replace)
        return framework.resume_run(run["id"])

    @mcp.tool()
    def deepppt_record_build(workspace: str, run_id: str, pptx: str) -> dict:
        """Record a newly generated editable PPTX revision."""

        framework = AgentFramework(workspace)
        run = framework.record_build(run_id, pptx)
        return framework.resume_run(run["id"])

    @mcp.tool()
    def deepppt_check_run(workspace: str, run_id: str) -> dict:
        """Run normalization, package checks, layout QA, and plan alignment."""

        framework = AgentFramework(workspace)
        result = framework.check_run(run_id)
        result["run"] = framework.resume_run(result["run"]["id"])
        return result

    @mcp.tool()
    def deepppt_render_run(workspace: str, run_id: str, dpi: int = 150) -> dict:
        """Render a checked deck to PDF, slide PNGs, and a contact sheet."""

        framework = AgentFramework(workspace)
        result = framework.render_run(run_id, dpi=dpi)
        result["run"] = framework.resume_run(result["run"]["id"])
        return result

    @mcp.tool()
    def deepppt_record_review(workspace: str, run_id: str, review: dict) -> dict:
        """Persist a complete human or host-vision review of every rendered slide."""

        framework = AgentFramework(workspace)
        run = framework.record_review(run_id, review)
        return framework.resume_run(run["id"])

    @mcp.tool()
    def deepppt_complete_run(workspace: str, run_id: str) -> dict:
        """Complete a run only after deterministic and visual gates pass."""

        framework = AgentFramework(workspace)
        run = framework.complete_run(run_id)
        return framework.resume_run(run["id"])

    @mcp.tool()
    def deepppt_get_run(workspace: str, run_id: str, compact: bool = True) -> dict:
        """Resume an existing run from durable local state."""

        framework = AgentFramework(workspace)
        return framework.resume_run(run_id) if compact else framework.get_run(run_id)

    @mcp.tool()
    def deepppt_cancel_run(workspace: str, run_id: str) -> dict:
        """Cancel an unfinished durable run."""

        framework = AgentFramework(workspace)
        run = framework.cancel_run(run_id)
        return framework.resume_run(run["id"])

    @mcp.tool()
    def deepppt_configure_run(
        workspace: str,
        run_id: str,
        intro_concept_image_requested: bool | None = None,
        baidu_ocr_allowed: bool | None = None,
    ) -> dict:
        """View, grant, or revoke task-scoped image intent and OCR permission."""

        return AgentFramework(workspace).configure_run(
            run_id,
            intro_concept_image_requested=intro_concept_image_requested,
            baidu_ocr_allowed=baidu_ocr_allowed,
        )

    @mcp.tool()
    def deepppt_ocr_image(
        workspace: str,
        run_id: str,
        image: str,
        provider: str = "auto",
        endpoint: str = "general_basic",
        language_type: str = "CHN_ENG",
    ) -> dict:
        """Call OCR only after the task has explicit Baidu network permission."""

        return AgentFramework(workspace).ocr_image(
            run_id,
            image,
            provider=provider,
            endpoint=endpoint,
            language_type=language_type,
        )


def main() -> None:
    if MCPServer is None:
        raise SystemExit(
            "The optional MCP runtime is not installed. Run: pip install -e '.[mcp]'\n"
            f"Import error: {MCP_IMPORT_ERROR}"
        )
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
