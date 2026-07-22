# deepPPT collaboration rules

## Source and licensing

- Add only project-owned implementations or material with a verified,
  compatible redistribution license.
- Do not copy or adapt code or documentation from
  `anthropics/skills/skills/pptx`, `anthropics/skills/pptx`, or another source
  whose license does not permit this repository's use and distribution.
- Before bundling third-party code, schemas, templates, or assets, verify the
  license and add every required attribution, notice, and license text.
- Existing PPTX files are content sources only. Extract approved content and
  rebuild a separate deck; do not add a generic package-editing toolkit.

## Visual contract

The bottom red key-finding box is opt-in, not a content-slide default.  Use it
only for a decisive, non-duplicative takeaway, and keep the example decks free
of runs of three or more consecutive red boxes.

Deck-wide sequence checks must follow the slide order declared in
`ppt/presentation.xml`; never infer presentation order from `slideN.xml` file
names. Resolve relationship targets with the shared OPC resolver; root-absolute
targets such as `/ppt/slides/slide1.xml` are valid package paths and must not be
assembled with string concatenation. Validate only relationships referenced by
the declared slide order; unused relationship records must not block extraction
or layout QA.

Before merging or releasing, wait for the configured GitHub automated review on
the final PR head. A fixed delay is not a review gate: verify the final commit
has been reviewed and that no actionable review threads remain unresolved.

## Required verification

Run these checks for changes to code, guidance, or examples:

```bash
.venv/bin/python -m compileall -q scripts tests
.venv/bin/python -m unittest discover -s tests -v
uvx ruff check scripts tests
node --check references/example_pptx/build_deepppt_examples.js
.venv/bin/python scripts/check_pptx.py references/example_pptx/deepPPT_intro_zh.pptx
.venv/bin/python scripts/check_pptx.py references/example_pptx/deepPPT_intro_en.pptx
.venv/bin/python scripts/qa_layout.py references/example_pptx/deepPPT_intro_zh.pptx
.venv/bin/python scripts/qa_layout.py references/example_pptx/deepPPT_intro_en.pptx
git diff --check
```

For builder changes, also rebuild both examples in a temporary directory,
extract their text, and inspect rendered previews before publishing.
