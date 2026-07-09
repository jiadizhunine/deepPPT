# PptxGenJS conventions for deepPPT

This note covers only the conventions that connect a PptxGenJS builder to the
deepPPT checks.  The visual specification lives in
[`style_guide.md`](style_guide.md), and complete page compositions live in
[`slide_patterns.md`](slide_patterns.md).

## Runtime contract

Use PptxGenJS 4.0.1 and create a new presentation rather than modifying an
input package.  A minimal entry point is:

```javascript
const pptxgen = require("pptxgenjs");

async function main() {
  const deck = new pptxgen();
  deck.layout = "LAYOUT_WIDE";
  deck.author = "deepPPT";
  deck.subject = "Academic presentation";
  deck.title = "Replace with the deck title";
  deck.lang = "zh-CN"; // use en-US for an English-only deck

  const slide = deck.addSlide();
  slide.background = { color: "FFFFFF" };
  // Add deepPPT elements here.

  await deck.writeFile({ fileName: "output.pptx" });
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
```

Run a builder through the repository wrapper when `pptxgenjs` is installed
globally:

```bash
.venv/bin/python scripts/run_node_with_deps.py path/to/build.js
```

The wrapper exposes the current Python executable as `DEEPPPT_PYTHON`.  The
maintained example builder uses that value to call the normalizer after writing
the file.

## Names that support deterministic QA

Give each of the 60 rectangles in the segmented title rule an `objectName`
beginning with `Segmented Template Rule`.  `qa_layout.py` counts those shapes
and rejects a missing or flattened rule.  Use descriptive object names for
other repeated components as well; they make package inspection easier without
placing diagnostic text on the slide.

Keep all coordinates inside the grid in `style_guide.md`.  Reserve the bottom
key-finding region before placing figures or body text.  When content cannot fit
at the documented type size, split the claim across slides instead of relying
on aggressive shrinking.

## Existing presentations

Do not open an existing PPTX as a package-editing target.  Extract its text with
`scripts/extract_pptx_text.py`, copy only the user-approved figures or data, and
build a new presentation with the source file left unchanged.

## Required post-build checks

Run these commands from the repository root:

```bash
.venv/bin/python scripts/normalize_pptx.py output.pptx
.venv/bin/python scripts/check_pptx.py output.pptx
.venv/bin/python scripts/extract_pptx_text.py output.pptx
.venv/bin/python scripts/qa_layout.py output.pptx
.venv/bin/python scripts/render_preview.py output.pptx --out preview
```

The package checker verifies ZIP integrity, required presentation parts,
relationship targets, slide references, and the notes-master element order.  A
passing package check does not replace rendered review.  Inspect each preview
page and regenerate from the JavaScript source when a visual defect appears.
