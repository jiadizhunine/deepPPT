# Editing for deepPPT

For the base template-editing workflow (unpack → manipulate → pack), use the
generic pptx editing workflow if it is available in the current runtime. This
file only lists deepPPT-specific adjustments.

## When to edit vs build from scratch

- **Build from scratch (`pptxgenjs`)** when starting a new deck or when the existing deck is *not* in deepPPT style — you want pixel-level control over the title bar, chevron, and red box.
- **Edit existing XML** only when the existing deck is already in deepPPT style (e.g. a previous deepPPT output the user wants to tweak), and you just need to swap text or swap an image.

## Template analysis

Use the Python executable from the deepPPT `.venv` for these commands.

```bash
python <deepPPT>/scripts/check_env.py
python <deepPPT>/scripts/extract_pptx_text.py existing.pptx
python <deepPPT>/scripts/render_preview.py existing.pptx --out preview
```

`check_env.py` must show `Full-power status: PASS` before final edits. Inspect the generated contact sheet or slide PNGs to verify the deck already has the two-square title bar and red key-finding boxes on substantive content slides. Outline / agenda / table-of-contents slides should not have the red bottom box. If the deck is not already in deepPPT style, rebuild from scratch.

## Slide XML patterns to preserve

When editing slide XML in an existing deepPPT deck, leave these elements alone unless you intend to change the style:

- Two NAVY rectangles at `x ≈ 0.35"` and `x ≈ 0.62"`, width 0.18" / 0.08"
- The segmented gradient title divider at `y ≈ 1.15"`; do not collapse it into one flat line, and remove inherited old flat hairlines so the slide has only one template rule. If a layout/master hairline is visible in render but absent from the slide XML, hide it with a white no-line mask or move the slide to a blank layout.
- The RED-bordered rectangle at `y ≈ 6.55"` with `line = 1.75 pt color=C00000` on substantive content slides only; remove it from outline / agenda / table-of-contents slides.
- Chevron `▸ ` prefix characters
- Image areas should not have extra decorative blue frames; remove only the frame shape, not the image or evidence caption. For direct XML edits, set picture outlines to `a:ln/a:noFill`.
- Figure/subfigure titles must start at least `0.20"` below full-width chevron headers; if a chart image has an internal title, lower or shrink the picture before repacking.

## Text edits

Use the `Edit` tool on `slide{N}.xml`. Rules:

- Preserve `<a:pPr>` paragraph properties (line spacing, alignment).
- Bold all chevron subheaders and key-finding text (`b="1"` on `<a:rPr>`).
- Keep CJK font name `Microsoft YaHei` — don't let smart substitution rewrite it to SimSun or Calibri.
- Escape smart quotes with XML entities (`&#x201C;`, `&#x201D;`, `&#x2018;`, `&#x2019;`).

## Repack and validate

```bash
python <deepPPT>/scripts/clean.py unpacked/
python <deepPPT>/scripts/office/pack.py unpacked/ output.pptx --original existing.pptx
```

Then run the normal deepPPT QA loop:

```bash
python <deepPPT>/scripts/qa_layout.py output.pptx
python <deepPPT>/scripts/render_preview.py output.pptx --out preview
```

If the current agent/model cannot inspect the rendered PNGs, stop after these
commands and hand the preview folder to a vision-capable reviewer or a human.
Do not mark the edited deck visually QA-complete from deterministic checks
alone.
