# deepPPT v0.2.0

deepPPT moves from a workflow-only Skill to a lightweight Agent framework while
keeping the existing academic style and QA system.

## Added

- durable local runs with atomic `run.json` state and an append-only event log;
- explicit inspect, plan, build, check, render, review, and complete stages;
- revision loops after deterministic or visual QA failures;
- source manifests with hashes and ordered PPTX text extraction;
- validated deck-plan and visual-review JSON contracts;
- capability discovery for lite/full profiles, host vision/image generation,
  renderers, and optional providers;
- a portable `deepppt` JSON CLI and an optional MCP adapter over the same core;
- a single-planner contract: the host Agent plans once, deepPPT starts no inner
  model and stores no chat transcript, identical plan writes are idempotent,
  and different plans require an explicit replacement revision;
- compact lifecycle handoffs that keep full run metadata behind an explicit
  status request instead of repeating it on every Agent turn;
- task-scoped ImageGen intent that defaults off and enables at most one
  introduction concept image only after an explicit user request on Codex;
- an opt-in Baidu OCR provider with per-task grant, view, and revoke controls;
- plan and rendered-deck gates that require justified, globally scarce red
  key-finding boxes;
- PowerPoint repair detection for dangling content-type overrides and shared
  slide/notes-master theme parts, plus automatic package normalization;
- architecture and example contract documentation;
- Linux, macOS, and Windows CI coverage plus an explicit native/WSL platform
  matrix;
- isolated LibreOffice user profiles, native PowerPoint adapter cleanup, and
  a documented interactive-desktop-only Office boundary;
- PPTX integrity fingerprints across check, render, review, and delivery;
- serialized legacy-script imports, longer render-safe run locks, and atomic
  OCR permission ordering;
- deterministic validation that the 60-piece template rule actually progresses
  from dark navy to near-white.
- refreshed Chinese and English reference decks, each rebuilt from the current
  builder and reviewed through native PowerPoint rendering before release.

## Unchanged guarantees

- no bundled language model, local OCR model, Docker daemon, or WSL requirement;
- editable PPTX remains the primary artifact;
- red key-finding boxes require a plan reason and occupy at most one third of
  the deck;
- final completion requires deterministic QA and a review of every rendered
  slide;
- source decks are read as evidence and never patched in place;
- configured credentials never imply upload permission, and provider secrets
  are never persisted in run state or events.

## Upgrade

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -e ".[full]"
npm ci
```

## Upstream constraint

PptxGenJS 4.0.1 currently depends on `image-size`, for which npm reports
unpatched denial-of-service advisories in the
[ICNS](https://github.com/advisories/GHSA-w3rx-r6r6-pgpr) and
[JXL/HEIF](https://github.com/advisories/GHSA-5p2g-fcmc-qvqq) parsers.
deepPPT therefore permits only PNG, JPEG, and SVG inputs to its PptxGenJS
builders and requires conversion of other image containers before generation.
Its Node wrapper also disables every other `image-size` parser before importing
PptxGenJS, so the vulnerable ICNS, JXL, and HEIF code paths are not reachable in
the supported workflow. `npm audit` will continue to report the transitive
package until upstream publishes a patched dependency.
