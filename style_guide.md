# deepPPT Visual Style Guide

A deepPPT deck has one job: look like the reference decks in `references/example_pptx/`. Every design choice below is taken from those decks — do not invent variants.

## 1. Slide Dimensions

Always `LAYOUT_WIDE` (13.333" × 7.5"). The reference decks use 16:9 wide; anything else breaks the grid.

```javascript
pres.layout = "LAYOUT_WIDE";
```

## 2. Color Palette (locked)

```javascript
const C = {
  NAVY:    "1F3864",  // primary — title bar accents, big title text, section headers
  BLUE:    "2E5EAA",  // accent — chevron, thin rules, box borders
  BLUE_LT: "DCE6F4",  // very light blue — segmented divider tails only
  RED:     "C00000",  // selective key-finding box, occasion label on cover
  BLACK:   "1A1A1A",  // body text
  BODYBG:  "FFFFFF",  // slide background (always white on content slides)
  PANEL:   "F4F7FB",  // subtle fill for inline callout panels (use sparingly)
  MUTED:   "7A7A7A",  // small captions
  RULE_START: "1F3864", // segmented template divider starts here
  RULE_END:   "FFFFFF", // segmented template divider fades here
  CHART_BLUE:   "5B9BD5",  // data marks only
  CHART_ORANGE: "ED7D31",  // data marks only
  CHART_GREEN:  "70AD47",  // data marks only
  CHART_GRAY:   "A5A5A5",  // data marks only
};
```

Do **not** add other colors. The `CHART_*` colors are the only exception, and
they are for generated data marks only (bars, points, heatmap annotations,
network communities). Do not use chart colors for titles, text emphasis,
borders, section headers, or decoration. If you need emphasis beyond the core
palette, use **bold** or **italic**, not a new hue.

## 3. Typography

Single font face per deck.

| Language mix | Font |
|--------------|------|
| English-only | `"Arial"` |
| Chinese or CJK mix | `"Microsoft YaHei"` (fall back to `"Arial"` for Latin glyphs automatically) |

| Element | Size (LAYOUT_WIDE) | Weight | Color |
|---------|-------------------|--------|-------|
| Cover occasion label | 28 pt | bold | RED |
| Cover main title | 54 pt | bold | NAVY |
| Cover author | 32 pt | bold | NAVY |
| Cover affiliation/date | 22 pt | bold | BLACK |
| Slide title (black, in title bar) | 32 pt | bold | BLACK |
| Section chevron header (`▸ …`) | 24 pt | bold | NAVY |
| Figure caption above | 20 pt | bold | NAVY |
| Body text / bullets | 18 pt | regular | BLACK |
| Compact card label | 13–15 pt | regular | BLACK |
| Bold inline keyword | 18 pt | bold | BLACK (never colored mid-paragraph) |
| Formal figure caption | 12 pt | italic | MUTED |
| Key-finding (red box) | 22 pt | bold | RED |

Use compact card text only for short labels in dense overview/architecture
grids. Main narrative bullets remain at least 16 pt, and every compact label
must still be readable in the 150 dpi rendered preview.

## 4. Signature Elements

### 4.1 Title bar (every content slide)

```javascript
// Two small NAVY rectangles at the far left — ~0.15" wide, staggered
slide.addShape("rect", { x: 0.35, y: 0.40, w: 0.18, h: 0.42, fill: {color: C.NAVY},  line: {color: C.NAVY}  });
slide.addShape("rect", { x: 0.62, y: 0.40, w: 0.08, h: 0.42, fill: {color: C.BLUE},  line: {color: C.BLUE}  });
// Title (BLACK bold)
slide.addText(title, {
  x: 0.95, y: 0.25, w: 11.9, h: 0.85,
  fontFace: F.face, fontSize: 32, bold: true, color: C.BLACK, valign: "middle"
});
// Segmented horizontal rule under the title — same template family as the cover rule.
contentGradientRule(slide);
```

The divider is not a single hairline. The reference decks use narrow adjacent
rectangles that fade from the left accent color to white. Keep this segmented
construction on every slide, including content, outline, results, discussion,
and thank-you slides.

When rebuilding content from a prior deck, start with a blank generated slide
instead of carrying over an inherited horizontal hairline. A slide should never
show two template rules. Thank-you/closing slides keep one segmented rule and
otherwise stay sparse.

### 4.2 Blue chevron section header

Use at the start of any subtopic within a slide.

```javascript
slide.addText("▸ " + headerText, {
  x: 0.45, y: 1.40, w: 12.5, h: 0.55,
  fontFace: F.face, fontSize: 24, bold: true, color: C.NAVY
});
```

The ▸ character is `U+25B8` (BLACK RIGHT-POINTING SMALL TRIANGLE). **Do not use `>`** — it renders too thin.

### 4.3 Blue-bordered callout box (no fill)

For a short piece of text you want to "quote-box":

```javascript
slide.addShape("rect", {
  x, y, w, h,
  fill: {color: C.BODYBG},
  line: {color: C.BLUE, width: 1.25}
});
slide.addText(text, { x: x+0.15, y: y+0.08, w: w-0.3, h: h-0.16, fontSize: 18, bold: true, color: C.BLACK, fontFace: F.face, valign: "middle" });
```

### 4.4 Red key-finding box (selective, opt-in emphasis)

This is a high-salience device, so its value depends on scarcity.  The default
for a slide is **no red box**.  Decide whether to use it while planning the
outline instead of adding it automatically after layout.

```javascript
const kfY = 6.55, kfH = 0.65;
slide.addShape("rect", {
  x: 0.5, y: kfY, w: 12.333, h: kfH,
  fill: {color: C.BODYBG},
  line: {color: C.RED, width: 1.75}
});
slide.addText(keyFindingText, {
  x: 0.6, y: kfY, w: 12.1, h: kfH,
  fontFace: F.face, fontSize: 22, bold: true, color: C.RED,
  align: "center", valign: "middle"
});
```

Rules:
- Always red bold text on white, inside a 1.5–2 pt red rectangle border.
- Always centered horizontally across the content width.
- One sentence that fits on one line at a readable size; never shrink it into a
  second paragraph.
- Add it only when all three conditions are true: the page contains a decisive
  result, section synthesis, recommendation, or final take-home; the sentence
  adds interpretation not already stated by the action title, chevron, or
  caption; and the audience materially benefits from a stop-and-remember cue.
- Omit it on cover, outline / agenda / table-of-contents, routine background,
  definitions, methods, workflows, architecture, references, pure figure pages,
  and thank-you slides.
- Do not repeat the action title in the box.  If the title already carries the
  conclusion, let the evidence occupy the page and leave the red box off.
- Avoid two consecutive uses unless both pages carry independent major results.
  Three or more consecutive bottom key-finding boxes are a layout QA failure.
- Across the whole deck, use no more than `max(1, floor(slide_count / 3))`
  bottom key-finding boxes. Each use must have a written justification in the
  deck plan so alternating boxes cannot bypass the scarcity rule.

### 4.5 Figure and caption pattern

```javascript
// Blue bold caption above the image
slide.addText("Pilot-scale product line", {
  x, y: y-0.45, w, h: 0.4,
  fontSize: 20, bold: true, color: C.NAVY, align: "center", fontFace: F.face
});
// Image
slide.addImage({ path, x, y, w, h });
// Muted formal caption below. Keep it audience-facing only.
slide.addText("图2 · 主要结局的组间比较", {
  x, y: y+h+0.05, w, h: 0.3,
  fontSize: 12, italic: true, color: C.MUTED, align: "center", fontFace: F.face
});
```

Rules:
- Visible captions should be `图N · 主题`, `表N · 主题`, or `概念图 · 主题`.
- A figure/subfigure title above an image must begin at least `0.20"` below the
  bottom of the full-width chevron header. For the standard chevron at
  `y=1.34", h=0.45"`, top figure titles start at `y >= 1.99"`.
- Do not add a decorative rectangle around images. The reference decks let
  figures sit directly on the white slide background; use cropping and sizing
  for alignment, not a blue outer frame.
- Generated picture shapes should use no outline so PowerPoint does not add a
  default border.
- Do not put build traces or provenance such as `AI-generated`, `Source figure extracted`, `from original deck`, model names, or tool names on the visible slide.
- If provenance disclosure is needed, put it in speaker notes or the final handoff.

## 5. Grid

```
Slide 13.333" × 7.5"
├ Title bar area: y = 0.25 .. 1.15  (height 0.90)
├ Thin rule:     y = 1.15  (0.025 pt)
├ Content area with key-finding:    y = 1.30 .. 6.40
├ Content area without key-finding: y = 1.30 .. 7.05
├ Optional key-finding: y = 6.55 .. 7.20  (height 0.65)
└ Footer margin: y = 7.20 .. 7.50  (height 0.30, usually empty)

Left margin:  0.35"
Right margin: 0.35"
```

Use this grid consistently or slides will feel mismatched.

## 6. Cover Slide (different)

Cover is the one slide without a title bar. Layout:

```
y ≈ 1.30:  segmented top template rule, dark NAVY -> white from left to right
y ≈ 2.0:   RED bold occasion label    (e.g. "Journal Club · 2026")
y ≈ 2.7:   NAVY bold title (big, 2 lines max)
y ≈ 4.7:   NAVY bold author
y ≈ 5.5:   BLACK bold affiliation
y ≈ 5.95:  BLACK bold date
```

Do not add a bottom keyword strip, slogan ribbon, or decorative footer bar on
the cover unless the user explicitly asks for it.

The top rule is part of the template identity. Match the reference deck with
many thin adjacent rectangles, starting at `1F3864` and fading toward white.
Do not simplify it to a single `RULE` colored line.

## 7. Reference-Derived Format Rules

The example decks vary in topic, but their stable formatting pattern is:

- Horizontal rules are template elements, not generic borders. They are near
  full-width segmented strips fading left-to-right. In the maintained reference
  geometry, the cover uses 60 segments at `y ≈ 1.30"`, and content slides use 60
  segments under the title at `y ≈ 1.15"`.
- Copied or closing slides must not show both the inherited layout hairline and
  the generated segmented rule. If the inherited line cannot be deleted, add a
  white no-line mask over it and verify the rendered slide.
- The title area stays open and white: two vertical blue blocks, large black
  bold title, then the segmented divider. No filled header band.
- Images are unframed. The figure itself carries the visual boundary; add a
  formal caption only when it helps the audience identify the figure.
- Figure/subfigure titles must sit at least `0.20"` below the chevron header
  with clear vertical separation. If a source chart already contains an
  internal title, lower or shrink the image so the internal title does not
  collide with the slide's section header or added subcaption.
- Give maintained title, chevron, card-body, and key-finding text boxes the
  semantic object names documented in `pptxgenjs.md`. Size the text box for the
  authored font instead of relying on renderer-specific automatic shrinking.
- Blue-outlined boxes are for tables, metrics, callouts, and outline rows, not
  for wrapping source images.
- When selected, the red bottom takeaway box stays separate from evidence
  figures. It should not touch or frame the image area. Slides without it may
  use the released space for evidence or whitespace.

## 8. Common mistakes (don't do)

- ❌ Filled navy full-width header bar (too "corporate PPT template")
- ❌ Drop shadows on boxes (reference decks have none)
- ❌ Rounded rectangles (reference decks use sharp 90° corners only)
- ❌ Gradient fills
- ❌ Single-color horizontal hairlines in place of the segmented template rule
- ❌ Duplicate horizontal rules on thank-you or copied slides
- ❌ Leaving a master/layout hairline visible above the segmented rule
- ❌ Blue outer frames around pictures
- ❌ Figure titles overlapping chevron headers or source chart titles
- ❌ Decorative icons / clip art
- ❌ Mixing fonts (headlines in Impact, body in Arial, etc.)
- ❌ Centered body text — body is always left-aligned
- ❌ Adding a red key-finding box by default to routine background, method,
  workflow, architecture, or data-display slides
- ❌ Repeating the slide title or chevron inside the red key-finding box
- ❌ Using red key-finding boxes on three or more consecutive slides
- ❌ Using bottom red key-finding boxes on more than one third of the deck
- ❌ Adding a red key-finding box to outline / agenda / table-of-contents slides
- ❌ Colored keyword inside a sentence (use bold black instead; red is reserved for the key-finding box and the cover occasion label)
- ❌ Using chart colors as decorative UI colors
- ❌ Bottom keyword strips on the cover
- ❌ Replacing the cover's navy-to-white segmented top rule with a flat line
- ❌ Visible build/provenance captions such as "AI-generated" or "Source figure extracted"
