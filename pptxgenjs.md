# pptxgenjs for deepPPT

The core `pptxgenjs` API is identical to the generic `pptx` skill. This file
covers only deepPPT-specific usage; resolve any bundled helper paths relative
to the current `deepPPT` skill directory.

## Minimum boilerplate

```javascript
const pptxgen = require("pptxgenjs");
const path = require("path");
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";            // 13.333 × 7.5
pres.title   = "…";
pres.author  = "…";

// Paste helpers from slide_patterns.md here (C, F, titleBar, chevron, keyFinding, figureCaption)

// Build slides …

pres.writeFile({ fileName: "output.pptx" });
```

## deepPPT-specific gotchas

1. **No rounded rectangles.** Always use `pres.shapes.RECTANGLE` (or the string `"rect"`). Rounded corners are not in the reference aesthetic.
2. **No shadows, no decorative gradients, no transparency.** The only gradient-like elements are the reference segmented template rules from `coverGradientRule()` and `contentGradientRule()`.
3. **Chevron character**: use the literal `▸` (U+25B8) in strings, not `>`. Save the file as UTF-8.
4. **CJK font**: set `fontFace: "Microsoft YaHei"` for Chinese + Latin mixed decks. Fall back to `"Arial"` for pure English. Never mix.
5. **Red box border width**: `line: { color: C.RED, width: 1.75 }`. Thinner looks wimpy, thicker looks like a warning sticker.
6. **Images use formal audience-facing captions only** — see `figureCaption()` in slide_patterns.md. Use `图N · 主题`, `表N · 主题`, or `概念图 · 主题`; do not show `AI-generated`, `Source figure extracted`, model names, tool names, or original-deck provenance on the slide.
7. **Don't stretch images** — always use `sizing: { type: "contain", w, h }` so scientific figures keep their aspect ratio.
8. **Do not wrap images in extra frames.** Use the image boundary, cropping, captions, and whitespace for structure. Blue rectangles are for callouts/tables/metrics, not picture containers.
9. **Codex-only intro concept image** — only embed `assets/intro-concept.png` when the current operator is Codex and a Codex image generation tool (`image2` / built-in image generation) actually produced the file. For non-Codex users or unknown runtimes, omit the image and use native shapes/text; never leave a broken placeholder image path.
10. **Cover has no bottom keyword strip** unless the user explicitly requests one.

## Running the build

Use the Python executable from the deepPPT `.venv` for these commands
(`.venv/bin/python` on macOS, `.venv\Scripts\python` on Windows):

```bash
python <deepPPT>/scripts/check_env.py              # must show Full-power status: PASS
python <deepPPT>/scripts/run_node_with_deps.py build_pptx_deep.js
python <deepPPT>/scripts/extract_pptx_text.py output.pptx
python <deepPPT>/scripts/qa_layout.py output.pptx
python <deepPPT>/scripts/render_preview.py output.pptx --out preview
```

`qa_layout.py` passing is necessary but not sufficient. Final delivery still
requires visual inspection of the rendered slide PNGs/contact sheet by a
vision-capable agent or a human reviewer. A text-only model may build and run
deterministic QA, but cannot sign off final visual quality alone.

## Common pitfalls (same as pptx skill)

- **NEVER use `#` with hex colors** (`"#1F3864"` corrupts the file — use `"1F3864"`).
- **Never encode opacity in 8-char hex strings.** Use the `opacity` property.
- **Bullets**: set `bullet: true` on the run. Do not type `•` manually.
- **Fresh instance per presentation.** Call `new pptxgen()` inside the script.
- **Don't reuse option objects** across `addShape`/`addText` calls — they get mutated.
