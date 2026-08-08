# deepPPT Agent Framework Architecture

deepPPT is a domain Agent framework that runs inside an existing host such as
Codex, Claude Code, or OpenClaw.  The host supplies language or vision
reasoning.  deepPPT owns the durable workflow, presentation contracts,
deterministic QA, renderer selection, and final delivery gate.

It deliberately does not bundle a language model, a Docker daemon, a generic
browser Agent, or a large tool catalog.

## Design sources

The architecture is an independent deepPPT implementation informed by several
Agent and presentation projects. No source code, prompt bundle, templates, or
assets are copied from those repositories.

- [PPTAgent / DeepPresenter](https://github.com/icip-cas/PPTAgent): staged
  planning and generation, reference-led creation, reflective revision, and
  separate content/design/coherence evaluation.
- [Codex Slides](https://github.com/nexu-io/codex-slides): durable local
  projects, explicit run lifecycle, resumable work, capability discovery, and
  equivalent CLI/MCP transports.
- [Hermes Agent](https://github.com/NousResearch/hermes-agent): host-aware
  toolsets, composable capabilities, and persisted task state. deepPPT keeps
  the capability declaration but omits general memory, messaging, cron, and the
  broad default tool catalog.
- [OpenClaw](https://docs.openclaw.ai/gateway/sandbox-vs-tool-policy-vs-elevated):
  availability, permission, and execution location are distinct controls. In
  deepPPT this becomes host capability, task-scoped authorization, and a local
  or isolated deployment adapter.
- [Presenton](https://github.com/presenton/presenton): provider switches and
  BYOK configuration. deepPPT keeps optional providers disabled until selected
  and does not import the Electron/server stack.
- [DeerFlow](https://github.com/bytedance/deer-flow): progressive capability
  loading and filesystem-backed task artifacts. deepPPT does not add LangGraph,
  generic subagents, long-term memory, or a Docker requirement.

deepPPT keeps its existing differentiators: evidence-led academic narrative,
native editable PPTX output, locked visual rules, package-level checks, and
rendered slide review through PowerPoint or LibreOffice.

Codex Slides' image-native PPTX export is intentionally not adopted because
deepPPT promises editable PowerPoint objects. DeepPresenter's recommended 9B
model, 20-plus tools, sandbox images, and WSL path are also outside the default
desktop boundary. These are valid server or research choices, but not required
for a portable presentation task.

## System boundary

```text
Codex / Claude Code / OpenClaw / human reviewer
                         |
               Skill or optional MCP
                         |
                  deepPPT runtime
        +----------------+----------------+
        |                |                |
   durable runs     stage contracts   capability router
        |                |                |
   deck plan IR      deterministic QA     optional providers
        |                |                |
     builder       PowerPoint/LO render   Baidu OCR (opt-in)
        +----------------+----------------+
                         |
              PPTX + previews + reports
```

The portable JSON CLI is the canonical transport.  The optional MCP server is a
thin adapter over the same Python methods; it does not implement a separate
workflow.

## Single planner, single context

Codex, Claude Code, or OpenClaw is the sole semantic planner. deepPPT does not
start an inner Agent, invoke a second LLM, retain the host conversation, or
independently re-plan the deck. This prevents two planning loops from consuming
the same sources, producing conflicting outlines, and carrying duplicate token
context.

Subagent orchestration remains a host concern. A host may parallelize bounded
source reading, research, or visual review, but those branches must converge
before the plan is recorded. The run has one accepted deck plan at a time.
Recording the same normalized plan twice is idempotent; a different plan is
rejected unless the caller explicitly marks it as a replacement revision.

The filesystem, rather than a duplicated conversation, is the handoff boundary:

| Context | Canonical artifact | Owner |
| --- | --- | --- |
| Source facts | `source-manifest.json`, `source-extract.md` | deepPPT runtime |
| Narrative decision | versioned `deck-plan-*.json` | host Agent |
| Visual implementation | `revision-*.pptx` | host Agent / builder |
| Quality evidence | QA, render, and visual-review reports | deepPPT + reviewer |

Ordinary CLI and MCP operations return a compact handoff: run ID, stage,
revision, plan fingerprint, artifact paths, effective routes, and next action.
The complete brief, source list, and capability snapshot are returned only by
an explicit full-status query. This keeps resumption deterministic without
injecting the entire run state into every Agent turn.

## Durable state machine

Every run is stored below `<workspace>/.deepppt/runs/<run-id>/`.

```text
created
  -> inspected
  -> planned
  -> built
  -> checked
  -> rendered
  -> reviewed
  -> complete
```

The runtime writes `run.json` atomically and appends an `events.jsonl` audit
trail. A run is one presentation task. It records its brief, source hashes,
capability snapshot, task preferences, task-scoped provider permissions,
effective routing, current revision, stage artifacts, check reports, renderer,
and next action.

Per-run state transitions use a cross-platform lock. The stale threshold is
longer than the bounded check/render subprocess budget, and lock ownership is
verified before release. Optional OCR keeps the run lock from authorization
through the network call so revocation and invocation have a deterministic
order. Shared legacy-script imports are serialized because `sys.path` is
process-global.

Failed deterministic or visual checks are not terminal failures.  They set
`status=needs_revision`; the host Agent revises the builder or plan, records a
new PPTX revision, and repeats the gates.  Missing runtime capability sets
`status=blocked`, preserving all prior work for resume.

Check and render reports contain the current PPTX SHA-256. Render, review, and
delivery refuse to reuse a report if the revision artifact has changed since
the preceding gate.

## Agent contracts

The host Agent performs the semantic work:

1. inspect real source material;
2. create an evidence-led deck plan conforming to
   `schemas/deck-plan.schema.json`;
3. build a new, editable PPTX from that plan;
4. respond to deterministic and rendered findings;
5. inspect every rendered page or obtain an explicit human review;
6. complete the run only after both gates pass.

The deck-plan intermediate representation records each slide's type, action
title, claim, evidence, source references, visual strategy, and explicit
key-finding decision.  This keeps planning separate from rendering and lets the
runtime reject unjustified, consecutive, or globally overused red key-finding
boxes before generation. A deck may use at most
`max(1, floor(slide_count / 3))` bottom boxes.

## Capability, intent, and permission

`deepppt capabilities` reports generation, QA, render, host, and optional
provider capabilities without downloading a model or making a network call.

Capability is not consent. Effective routes combine three separate inputs:

1. **Availability:** for example, whether the active Codex host exposes
   ImageGen or whether Baidu credentials are configured.
2. **User intent:** whether the user explicitly requested an introduction
   concept image for this presentation task.
3. **Permission:** whether this task may upload selected image bytes to Baidu
   OCR.

The task defaults are `intro_concept_image_requested=false` and
`baidu_ocr_allowed=false`. `deepppt configure <RUN_ID>` displays the effective
state. The same operation can record or withdraw the image request and grant or
revoke OCR permission. Only booleans are persisted; credentials remain in the
environment.

ImageGen routing is fail-closed:

- no explicit request: `disabled_not_requested`, even when ImageGen is present;
- explicit request plus Codex host ImageGen: `host_imagegen`, maximum one image;
- explicit request without that capability: `unavailable`, never a silent
  substitute or remote provider.

Routing order is deterministic:

1. native PPTX or text extraction;
2. MarkItDown when installed for supported documents;
3. host vision when the caller declares it available;
4. task-authorized Baidu OCR when credentials are configured;
5. human review.

Baidu OCR is never selected merely because credentials exist or because an
Agent invokes the OCR tool. The task must first contain an explicit permission
grant. Revocation blocks the next call before a network request is created.
Credentials are read from environment variables only:

- `BAIDU_OCR_ACCESS_TOKEN`; or
- `BAIDU_OCR_API_KEY` and `BAIDU_OCR_SECRET_KEY`.

Permission is scoped to one task and is not copied into later tasks. API keys,
tokens, source bytes, and OCR text are not written to permission events. Task
completion or cancellation automatically revokes network-provider permission;
terminal tasks cannot call OCR or grant it again.

## Deployment profiles

| Profile | Generation and package/layout QA | PPTX-to-PDF backend | Native PowerPoint fidelity |
| --- | --- | --- | --- |
| Native macOS | Yes | PowerPoint, then LibreOffice | Yes, after a successful PowerPoint render |
| Native Windows | Yes | PowerPoint COM, then LibreOffice | Yes, after a successful PowerPoint render |
| WSL2 | Yes | Linux LibreOffice | No; repeat final rendering in native Windows |
| Native Linux | Yes | LibreOffice | No |

WSL can invoke Windows executables, but deepPPT intentionally does not use that
interop for Office automation. PowerPoint COM and AppleScript are interactive
desktop adapters, not server renderers. The `workflow_ready` capability reports
that the local route is operational; `native_powerpoint_fidelity_ready` reports
the stricter native Office route.

The local Skill does not need Docker because it executes only project-owned,
allowlisted scripts.  ZIP member limits, safe extraction, fixed subprocess
arguments, timeouts, temporary directories, and no implicit network provider
form the lightweight local boundary.

A future public upload service must run document parsing, browser conversion,
and LibreOffice in isolated workers.  That server-side sandbox is a deployment
adapter and must not become a desktop prerequisite.

## Transport parity

The CLI and MCP expose the same lifecycle operations:

- discover capabilities;
- create and resume a run;
- view or change task preferences and provider permissions;
- inspect sources;
- record a plan and PPTX revision;
- check and render;
- record visual review;
- complete the run;
- explicitly invoke optional OCR.

New behavior belongs in `AgentFramework`; transports should remain thin.
