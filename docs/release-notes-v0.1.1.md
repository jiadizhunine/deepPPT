# deepPPT v0.1.1

This patch release repairs the example decks and narrows the repository to its
own research-slide workflow.

- Rebuilds the Chinese and English examples against the locked palette and the
  current layout rules.
- Adds safe PPTX ZIP handling, package-order normalization, CI, and focused
  regression tests.
- Replaces the bundled generic Office toolkit and schema validator with
  `scripts/check_pptx.py`, a deepPPT-specific checker for ZIP integrity, core
  presentation parts, slide references, relationship targets, and the known
  notes-master ordering issue.
- Removes in-place PPTX editing guidance.  Existing decks are now content
  sources: extract what is needed, then build a separate presentation.
- Uses a minimal LibreOffice runtime helper without preload shims.
- Corrects Codex and Claude Code installation paths and pins the documented
  PptxGenJS version.

Both checked-in examples pass the focused package checker and deterministic
layout QA.  Every slide was also reviewed through LibreOffice-rendered
previews; native PowerPoint fidelity should still be checked when that renderer
is available.
