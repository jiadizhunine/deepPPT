# deepPPT collaboration rules

## Source and licensing

- Add only project-owned implementations or material with a verified,
  compatible redistribution license.
- Do not copy or adapt code or documentation from
  `anthropics/skills/skills/pptx`, PPTAgent, Codex Slides, or another source
  unless its license permits this repository's use and every required notice is
  included. Architectural ideas must be independently implemented.
- Before bundling third-party code, schemas, templates, or assets, verify the
  license and add every required attribution, notice, and license text.
- Existing PPTX files are content sources only. Extract approved content and
  rebuild a separate deck; do not add a generic package-editing toolkit.

## Visual contract

The bottom red key-finding box is opt-in, not a content-slide default.  Use it
only for a decisive, non-duplicative takeaway, record the reason in the deck
plan, keep the total at or below one third of all slides, and keep the example
decks free of runs of three or more consecutive red boxes.

Deck-wide sequence checks must follow the slide order declared in
`ppt/presentation.xml`; never infer presentation order from `slideN.xml` file
names. Resolve relationship targets with the shared OPC resolver; root-absolute
targets such as `/ppt/slides/slide1.xml` are valid package paths and must not be
assembled with string concatenation. Validate only relationships referenced by
the declared slide order; unused relationship records must not block extraction
or layout QA.

Every `[Content_Types].xml` override must resolve to an existing package part.
Notes masters must not share a theme part with slide masters; PowerPoint repairs
that PptxGenJS package shape on open. Keep both cases in `normalize_pptx.py`,
`check_pptx.py`, and regression coverage.

Use one user-approved release PR and resolve actionable feedback on that same
branch. Do not create review-only PRs, follow-up PRs whose sole purpose is to
trigger another review, or recursive repair/review loops. Before merge or
release, run one review gate on the final intended head and verify that no
actionable thread remains unresolved; repeat only after a substantive code
change or an explicit user request.

## Agent framework contract

- The portable JSON CLI is the canonical runtime.  Skill and MCP entrypoints
  must call the same `AgentFramework` methods rather than implement parallel
  workflows.
- The host Agent is the only semantic planner. deepPPT must not start a nested
  Agent or model, persist a chat transcript, or ask a second planner to repeat
  source analysis. Source extracts, one accepted deck plan, PPTX revisions, and
  QA reports are the canonical task context.
- Recording the same plan twice is idempotent. Replacing a different accepted
  plan requires an explicit revision operation. Ordinary CLI and MCP lifecycle
  calls return compact handoffs; expose the full run only through an explicit
  status request.
- Preserve the durable stage order: `created -> inspected -> planned -> built ->
  checked -> rendered -> reviewed -> complete`.  Never mark a run complete
  without passing deterministic checks and a review that covers every rendered
  slide.
- Persist run updates atomically and keep credentials out of `run.json`, event
  logs, reports, examples, and visible slides.
- The default local profile must not require a bundled LLM, local OCR model,
  Docker, or WSL.  Public-service isolation belongs in a separate server worker.
- OCR and other network providers are opt-in.  Detecting credentials is not
  permission to send a file; each run must contain an explicit task-scoped
  grant that can be viewed and revoked before the provider is invoked.
- Host ImageGen availability is not user intent. Generate an introduction
  concept image only when the user explicitly requested it for the current run,
  the run records that request, and the runtime is Codex with ImageGen. Default
  to zero generated images and never inherit the request from another run.
- Keep the host-visible tool surface narrow.  Add orchestration behavior to the
  framework core and expose it through existing lifecycle operations before
  adding another MCP tool.

## Platform contract

- Native macOS and native Windows are the PowerPoint fidelity routes. macOS
  uses AppleScript and Windows uses PowerShell COM, with LibreOffice as the
  resilient fallback on both.
- WSL is a Linux execution route. Use LibreOffice installed inside WSL; do not
  bridge automatically into Windows PowerPoint or report WSL rendering as
  native Windows fidelity.
- Office automation is allowed only in an interactive, signed-in desktop
  session. Never move COM or AppleScript rendering into a service, unattended
  worker, or CI job.
- Keep every subprocess argument-list based, quote native shell literals, use
  isolated LibreOffice user profiles, and cover platform branches with tests.
- Bind check, render, review, and delivery to the same PPTX fingerprint. Any
  post-check mutation requires a new build and every downstream gate again.

## Required verification

Run these checks for changes to code, guidance, or examples:

```bash
.venv/bin/python -m compileall -q scripts tests
.venv/bin/python -m compileall -q src
.venv/bin/python -m unittest discover -s tests -v
uvx ruff check src scripts tests
node --check references/example_pptx/build_deepppt_examples.js
npm run check:image-policy
npm run build:examples
.venv/bin/python scripts/check_pptx.py references/example_pptx/deepPPT_intro_zh.pptx
.venv/bin/python scripts/check_pptx.py references/example_pptx/deepPPT_intro_en.pptx
.venv/bin/python scripts/qa_layout.py references/example_pptx/deepPPT_intro_zh.pptx
.venv/bin/python scripts/qa_layout.py references/example_pptx/deepPPT_intro_en.pptx
git diff --check
```

For builder changes, also rebuild both examples in a temporary directory,
extract their text, and inspect rendered previews before publishing.
