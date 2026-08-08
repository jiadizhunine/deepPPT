<div align="center">

**English** | [简体中文](./README.md)

</div>

<p align="center">
  <img src="assets/icon.svg" width="150" alt="deepPPT icon">
</p>

<h1 align="center">deepPPT</h1>

<p align="center">
  <b>A lightweight Agent framework for research PowerPoint</b><br>
  <i>Durable orchestration, editable PPTX, deterministic QA, and rendered review.</i>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-v0.2.0-blue" alt="Version">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/host-Codex%20%7C%20Claude_Code%20%7C%20OpenClaw-purple" alt="Host">
  <img src="https://img.shields.io/badge/output-editable_PPTX-orange" alt="Output">
</p>

## What deepPPT is now

deepPPT has evolved from a prompt-oriented Skill into a host-agent-native framework for academic slides. Codex, Claude Code, or OpenClaw handles source understanding, narrative reasoning, and generation. deepPPT owns durable run state, deck-plan contracts, capability routing, PPTX revision snapshots, deterministic QA, rendered previews, and the final completion gate.

It does not bundle an LLM, local OCR model, Docker, or WSL. The desktop runtime remains lightweight, while the workflow no longer depends on an Agent remembering which checks it performed.

## Architectural influences

v0.2.0 independently implements ideas studied in several projects. It does not copy their code, prompts, templates, or assets:

- [PPTAgent / DeepPresenter](https://github.com/icip-cas/PPTAgent): plan-before-generation, reference-driven creation, rendered reflection, and separate content/design/coherence evaluation.
- [Codex Slides](https://github.com/nexu-io/codex-slides): durable projects, explicit run lifecycles, resume support, capability discovery, and CLI/MCP parity over one core.
- [Hermes Agent](https://github.com/NousResearch/hermes-agent): separate host capability declarations, composable toolsets, and durable task state.
- [OpenClaw](https://docs.openclaw.ai/gateway/sandbox-vs-tool-policy-vs-elevated): separate controls for capability availability, tool permission, and execution location, with an explainable effective policy.
- [Presenton](https://github.com/presenton/presenton): switchable image providers, BYOK, and cross-platform desktop entrypoints; deepPPT borrows the provider switch, not the server stack.

deepPPT retains its academic focus: evidence-led narratives, editable PPTX, the segmented navy-to-light rule, two-block title marker, selective red key findings, package-level validation, and real PowerPoint/LibreOffice rendering.

It deliberately omits Hermes/OpenClaw messaging, general memory, scheduling, and broad tool catalogs, as well as DeepPresenter's recommended 9B local model, Docker sandbox, and WSL dependency. Community reports of tool-schema bloat reinforce the task-scoped, presentation-only surface.

## Core capabilities

- Durable `created -> inspected -> planned -> built -> checked -> rendered -> reviewed -> complete` state machine.
- Single-planner execution: the host Agent plans once; deepPPT starts no inner
  model and stores no chat transcript. Identical plan submissions are
  idempotent, while a different plan requires explicit replacement.
- Workspace-local runs under `.deepppt/runs/<run-id>/`, including state, events, source extracts, plans, every PPTX revision, reports, and previews.
- A deck-plan intermediate representation requiring claims, evidence, source references, visual strategy, and an explicit key-finding decision.
- Revision loops after deterministic or visual QA failures.
- A portable JSON CLI as the canonical interface, with an optional thin MCP adapter over the same `AgentFramework`.
- ImageGen availability and user intent are recorded separately. One introduction concept image is allowed only when the user explicitly requests it and the task runs in Codex with host ImageGen; otherwise none is generated.
- Optional Baidu OCR with task-scoped grant, view, and revoke controls. Configured credentials are never treated as permission.

## Examples

| Language | PPTX | Preview |
| --- | --- | --- |
| Chinese | [deepPPT_intro_zh.pptx](./references/example_pptx/deepPPT_intro_zh.pptx) | <img src="./assets/previews/deepPPT_intro_zh_contact_sheet.png" width="420" alt="Chinese example preview"> |
| English | [deepPPT_intro_en.pptx](./references/example_pptx/deepPPT_intro_en.pptx) | <img src="./assets/previews/deepPPT_intro_en_contact_sheet.png" width="420" alt="English example preview"> |

## Full installation

For complete desktop generation and rendered QA, install Python 3.11+, Node.js, PptxGenJS 4.0.1, PowerPoint, LibreOffice, and Poppler.

| Environment | Generation and structural QA | Render route | Supported conclusion |
| --- | --- | --- | --- |
| Native macOS desktop | Complete | PowerPoint first, LibreOffice fallback | Recommended for highest-fidelity sign-off |
| Native Windows desktop | Complete | PowerPoint COM first, LibreOffice fallback | Recommended for highest-fidelity sign-off |
| WSL2 | Complete | Linux LibreOffice inside WSL | Generation and preflight only; finish in native Windows PowerPoint |
| Linux | Complete | LibreOffice | Generation and preflight only; no native PowerPoint fidelity claim |

GitHub Actions runs the same generation, structural QA, and example rebuild tests on Linux, macOS, and Windows. Desktop Office automation is intentionally excluded from non-interactive CI; native PowerPoint remains a release-time desktop gate.

### macOS

```bash
git clone https://github.com/jiadizhunine/deepPPT.git deep-ppt
cd deep-ppt
python3.11 -m venv .venv
.venv/bin/python -m pip install -U pip
.venv/bin/python -m pip install -e ".[full]"
npm ci
brew install poppler
brew install --cask libreoffice
```

Install Microsoft PowerPoint desktop separately. The first render may show a macOS automation prompt that the signed-in desktop user must approve. When installed as a Skill, keep the directory name `deep-ppt` and place it in the host's Skills directory.

### Windows

```powershell
git clone https://github.com/jiadizhunine/deepPPT.git deep-ppt
Set-Location deep-ppt
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -U pip
.venv\Scripts\python -m pip install -e ".[full]"
npm ci
```

Install Microsoft PowerPoint desktop, LibreOffice, and Poppler, then expose their commands on `PATH`. PowerPoint COM is used only in an interactive, signed-in desktop session. [Microsoft does not recommend or support unattended Office automation](https://learn.microsoft.com/en-us/office/client-developer/integration/considerations-unattended-automation-office-microsoft-365-for-unattended-rpa), so do not run it in a Windows service, server, or CI worker. Native Windows is supported; WSL is not required.

For a non-standard LibreOffice installation, set `DEEPPPT_LIBREOFFICE` to the full path of `soffice` or `soffice.exe`.

### WSL2

WSL2 is a compatibility route, not the highest-fidelity route. Install Python, Node.js, LibreOffice, and `poppler-utils` inside WSL and use Linux paths. Although [WSL supports invoking Windows executables](https://learn.microsoft.com/en-us/windows/dev-environment/wsl-interop), deepPPT intentionally does not bridge into Windows PowerPoint. After generation, structural QA, and a LibreOffice preview, run the final native PowerPoint render from Windows PowerShell against the same PPTX.

```bash
sudo apt update
sudo apt install python3 python3-venv nodejs npm libreoffice poppler-utils
python3 -m venv .venv
.venv/bin/python -m pip install -U pip
.venv/bin/python -m pip install -e ".[full]"
npm ci
```

`requirements.txt` remains for the legacy installation route. v0.2.0 uses `pyproject.toml` extras by default.

## Quick start

Discover the host and local capability matrix:

The multiline examples below use Bash continuations. In Windows PowerShell,
use backticks or keep the command on one line, with
`.venv\Scripts\deepppt.exe` as the entrypoint. For example:

```powershell
.venv\Scripts\deepppt.exe --workspace C:\path\to\work capabilities --runtime codex --host-vision --host-imagegen
```

```bash
.venv/bin/deepppt --workspace /path/to/work capabilities \
  --runtime codex --host-vision --host-imagegen
```

Create and inspect a durable run:

```bash
.venv/bin/deepppt --workspace /path/to/work init \
  --source paper.pdf \
  --output result.pptx \
  --title "Research update" \
  --audience "Lab meeting" \
  --language English \
  --slides 12 \
  --runtime codex

.venv/bin/deepppt --workspace /path/to/work inspect <RUN_ID>
```

Add `--request-intro-image` to `init` only when the user explicitly asked for
that image. The request can also be recorded later with
`configure <RUN_ID> --intro-image request`; `configure <RUN_ID>` shows the
current preference, permission, and effective routes.

After the host Agent creates the plan and editable PPTX:

```bash
.venv/bin/deepppt --workspace /path/to/work plan <RUN_ID> --file deck-plan.json
.venv/bin/deepppt --workspace /path/to/work build <RUN_ID> --pptx generated.pptx
.venv/bin/deepppt --workspace /path/to/work check <RUN_ID>
.venv/bin/deepppt --workspace /path/to/work render <RUN_ID> --dpi 150
.venv/bin/deepppt --workspace /path/to/work review <RUN_ID> --file visual-review.json
.venv/bin/deepppt --workspace /path/to/work complete <RUN_ID>
```

Ordinary lifecycle commands return compact handoffs so the complete sources and
capability snapshot are not injected into every host turn. Use `status <RUN_ID>`
only when full task metadata is required. Repeating the same plan is
idempotent; use `plan <RUN_ID> --file revised-plan.json --replace` only for an
intentional QA-driven revision.

`resume <RUN_ID>` returns the current stage, revision, artifacts, and next action. See the [architecture](./docs/architecture.md), [deck-plan example](./examples/deck-plan.example.json), and [visual-review example](./examples/visual-review.example.json).

## Optional Baidu OCR

Set an access token, or an API key and secret key pair:

```bash
export BAIDU_OCR_ACCESS_TOKEN="..."
# Or set both BAIDU_OCR_API_KEY and BAIDU_OCR_SECRET_KEY.

.venv/bin/deepppt configure <RUN_ID> --baidu-ocr allow
.venv/bin/deepppt ocr <RUN_ID> scanned-page.png --provider baidu
.venv/bin/deepppt configure <RUN_ID> --baidu-ocr revoke
```

In PowerShell, set the token with
`$env:BAIDU_OCR_ACCESS_TOKEN = "..."`; use the same form for the API key and
secret key variables.

A run is one presentation task stored under `.deepppt/runs/<RUN_ID>/`. OCR
permission applies only to that task and stores a boolean, never a token or API
key. Configured credentials and an `ocr` call cannot bypass a denied state.
Completion or cancellation automatically revokes network-provider permission.
Prefer host vision and use OCR only when image-only text needs structured extraction.

## Optional MCP

The `full` extra includes the stdio MCP adapter:

```bash
DEEPPPT_HOME=/absolute/path/to/deepPPT .venv/bin/deepppt-mcp
```

MCP and CLI share the same Python core. Hosts with shell or Skill support can use the JSON CLI directly.

## Visual contract

- Every standard content slide uses the same 60-piece navy-to-light segmented rule.
- Evidence images sit directly on white without decorative outer frames.
- Bottom red key-finding boxes are off by default and reserved for decisive results, synthesis, recommendations, or final take-homes.
- Each use needs a reason in the deck plan, and the total cannot exceed `max(1, floor(slide_count / 3))`.
- Cover, outline/agenda, routine background, method, workflow, references, and thank-you slides do not use the bottom red box.
- A visual review passes only after every rendered slide has been inspected.
- QA records the PPTX fingerprint at check and render time; a subsequently modified file cannot reuse an older report or visual review.

## Repository layout

```text
src/deepppt/                    # framework, state, routing, CLI, optional MCP/OCR
scripts/deepppt.py              # repository-checkout CLI wrapper
schemas/                        # deck plan, visual review, and run contracts
examples/                       # minimum valid contract examples
SKILL.md                        # Codex / Claude Code / OpenClaw workflow entrypoint
style_guide.md                  # deepPPT visual specification
slide_patterns.md               # slide patterns and coordinates
scripts/check_*.py              # environment and deterministic PPTX checks
scripts/qa_layout.py            # layout and visual-rule QA
scripts/render_preview.py       # PowerPoint/LibreOffice preview rendering
references/example_pptx/        # public examples and maintained builder
```

## License

The original deepPPT implementation is licensed under [MIT](./LICENSE). Third-party projects are architecture research sources only; their code, prompts, templates, and assets are not copied here.
