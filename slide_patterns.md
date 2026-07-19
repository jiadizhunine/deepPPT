# deepPPT Slide Patterns

Patterns for each slide type. Use together with [style_guide.md](style_guide.md) and [pptxgenjs.md](pptxgenjs.md).

All coordinates are for `LAYOUT_WIDE` (13.333 × 7.5 inches). Import the helpers (`C`, `F`, `titleBar`, `chevron`, `keyFindingIfNeeded`, `figureCaption`) from your build script — see the example at the end.

Plan each slide with `keyFinding: null` by default.  Supply a sentence only for
a decisive result, synthesis, recommendation, or final take-home that is not
already expressed by the action title.  The patterns below deliberately omit
the box from routine background, intro, and mechanism pages.

---

## 1. Cover slide

```javascript
const s = pres.addSlide();
s.background = { color: C.BODYBG };
coverGradientRule(s);
// Occasion label — RED bold
s.addText("Journal Club · 2026", {
  x: 0.5, y: 1.7, w: 12.3, h: 0.6,
  fontSize: 28, bold: true, color: C.RED, align: "center", fontFace: F.face
});
// Main title — NAVY bold, big
s.addText("Cellular Survivorship Bias as a Mechanistic\nDriver of Muscle Stem Cell Aging", {
  x: 0.5, y: 2.5, w: 12.3, h: 2.0,
  fontSize: 54, bold: true, color: C.NAVY, align: "center", valign: "top", fontFace: F.face
});
// Author — NAVY bold
s.addText("Jengmin Kang et al.", {
  x: 0.5, y: 4.7, w: 12.3, h: 0.7,
  fontSize: 32, bold: true, color: C.NAVY, align: "center", fontFace: F.face
});
// Affiliation + date — BLACK bold
s.addText("Science 391, 517–521 (29 Jan 2026)", {
  x: 0.5, y: 5.5, w: 12.3, h: 0.5,
  fontSize: 22, bold: true, color: C.BLACK, align: "center", fontFace: F.face
});
s.addText("DOI: 10.1126/science.ads9175", {
  x: 0.5, y: 5.95, w: 12.3, h: 0.5,
  fontSize: 22, bold: true, color: C.BLACK, align: "center", fontFace: F.face
});
```

Do not add a bottom keyword strip or decorative footer ribbon on the cover.
Do not replace `coverGradientRule()` with a flat light-blue line; the segmented
dark-navy-to-white rule is part of the reference template.

---

## 2. Background / motivation slide

Top-title-bar + one or two blue chevron subheaders + left body / right figure (or full-width figure).

```javascript
titleBar(s, "Research background");
chevron(s, "肌肉干细胞(MuSC)衰老的核心表型：活化迟缓", 1.35);

// Left bullets
s.addText([
  { text: "骨骼肌再生依赖MuSC", options: { bullet: true, breakLine: true } },
  { text: "损伤后由静息态 → 激活 → 增殖 → 分化", options: { bullet: true, indentLevel: 1, breakLine: true } },
  { text: "老年MuSC表现出三个表型：", options: { bullet: true, breakLine: true } },
  { text: "活化延迟 (Conboy 2005)", options: { bullet: true, indentLevel: 1, breakLine: true } },
  { text: "再生速度减慢 (Brett 2020)", options: { bullet: true, indentLevel: 1, breakLine: true } },
  { text: "存活与静息池缩小 (Kang 2024)", options: { bullet: true, indentLevel: 1 } },
], { x: 0.5, y: 2.1, w: 5.9, h: 3.8, fontSize: 18, color: C.BLACK, fontFace: F.face, paraSpaceAfter: 4 });

// Right figure
s.addImage({ path: "assets/fig1.jpg", x: 6.7, y: 2.1, w: 6.2, h: 3.8, sizing: {type: "contain", w: 6.2, h: 3.8} });
figureCaption(s, "图1 · 研究背景示意图", 6.7, 5.95, 6.2);

// No key-finding box by default: this page establishes context rather than a
// decision-worthy result.
```

---

## 3. Codex-only intro concept slide

Use this only when the current operator is Codex and a Codex image generation
tool is available (`image2` / built-in image generation). For non-Codex users
or unknown runtimes, do not create a generated intro image; use the background
or outline patterns instead.

The concept image is for orientation, not evidence. Prompt it as a clean
scientific schematic with no text, fake axes, logos, watermarks, invented
numbers, or paper-like figure labels. Save the selected asset under the deck's
local `assets/` directory, for example `assets/intro-concept.png`.
Do not write visible captions such as `AI-generated`, model names, tool names,
or `Source figure extracted`. Use no caption, or a neutral caption such as
`概念图 · PD-1/PD-L1 免疫治疗与肠-肺免疫轴`.

```javascript
titleBar(s, "Research background");
chevron(s, "概念框架：从临床分层到微生态机制假设", 1.35);

// Left narrative: explain the real research question with sourced claims.
s.addText([
  { text: "临床分层：PD-L1 TPS 将患者分为阴性、低表达和高表达", options: { bullet: true, breakLine: true } },
  { text: "微生态假设：肠道菌群可能通过免疫调控影响 PD-1 疗效", options: { bullet: true, breakLine: true } },
  { text: "本研究问题：三组患者的菌群组成、功能与 ARG 谱是否存在系统差异？", options: { bullet: true } },
], { x: 0.55, y: 2.05, w: 5.35, h: 3.65, fontSize: 18, color: C.BLACK, fontFace: F.face, paraSpaceAfter: 7 });

// Right concept image: Codex-generated orientation schematic only. No outer frame.
s.addImage({
  path: "assets/intro-concept.png",
  x: 6.45, y: 2.05, w: 6.05, h: 3.65,
  sizing: { type: "contain", w: 6.05, h: 3.65 }
});
figureCaption(s, "概念图 · PD-1/PD-L1 免疫治疗与肠-肺免疫轴", 6.45, 5.75, 6.05);

// No key-finding box by default: the action title and concept image already
// orient the audience.
```

---

## 4. Outline slide

Numbered rows with a NAVY left square + title. Do not add a red bottom
key-finding box to outline / agenda / table-of-contents slides.

```javascript
titleBar(s, "Outline");
chevron(s, "从现象到机制，一步步揭示『存活偏倚』逻辑链", 1.35);

const rows = [
  ["Fig. 1", "NDRG1 在老年MuSC中显著上调", "转录 + 蛋白层面确认"],
  ["Fig. 2", "敲除NDRG1可恢复老年MuSC的活化与再生", "表型挽救"],
  ["Fig. 3", "敲除NDRG1损伤MuSC存活 → 暗示权衡", "揭示 trade-off"],
  ["Fig. 4", "NDRG1↓ → PI3K-AKT-mTOR↑ → GAlert态", "Rapamycin 模拟/逆转"],
];
rows.forEach((r, i) => {
  const y = 2.15 + i*1.05;
  s.addShape("rect", { x: 0.5, y, w: 1.4, h: 0.85, fill: {color: C.NAVY}, line: {color: C.NAVY} });
  s.addText(r[0], { x: 0.5, y, w: 1.4, h: 0.85, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: F.face });
  s.addShape("rect", { x: 1.95, y, w: 10.9, h: 0.85, fill: {color: C.BODYBG}, line: {color: C.BLUE, width: 1} });
  s.addText(r[1], { x: 2.1, y: y+0.05, w: 10.6, h: 0.45, fontSize: 18, bold: true, color: C.BLACK, fontFace: F.face });
  s.addText(r[2], { x: 2.1, y: y+0.48, w: 10.6, h: 0.35, fontSize: 13, italic: true, color: C.MUTED, fontFace: F.face });
});
```

---

## 5. Results slide (figure + right-hand takeaway, optional key-finding)

Single figure left and interpretive bullets right.  Add the red box only when
this is a decision-worthy result and its synthesis is not already the title.

```javascript
titleBar(s, "Fig. 1 | NDRG1 在老年MuSC中显著上调");
chevron(s, "转录组 + 蛋白水平双重验证", 1.35);

// Figure on left
s.addImage({ path: "assets/fig1.jpg", x: 0.5, y: 2.05, w: 7.8, h: 3.8, sizing:{type:"contain", w:7.8, h:3.8} });
figureCaption(s, "图1 · NDRG1 在老年 MuSC 中显著上调", 0.5, 5.93, 7.8);

// Right takeaways
s.addText("Key observations", { x: 8.6, y: 2.05, w: 4.3, h: 0.45, fontSize: 20, bold: true, color: C.NAVY, fontFace: F.face });
s.addText([
  { text: "PCA: Young 与 Old 分离明显", options: { bullet: true, breakLine: true } },
  { text: "Volcano: NDRG1 上调幅度最大", options: { bullet: true, breakLine: true } },
  { text: "DESeq counts: Old ≈ 3.5× (***)", options: { bullet: true, breakLine: true } },
  { text: "IF: Old MuSC NDRG1 CTCF 显著↑", options: { bullet: true } },
], { x: 8.6, y: 2.55, w: 4.3, h: 3.4, fontSize: 17, color: C.BLACK, fontFace: F.face, paraSpaceAfter: 6 });

keyFindingIfNeeded(s, "NDRG1 是老年MuSC中与活化/增殖相关基因里变化最大的因子");
```

---

## 6. Mechanism / pathway slide

Figure full-width + 2–3 short chevron subheaders below.

```javascript
titleBar(s, "Fig. 4 | 机制 — NDRG1 ↓ → PI3K-AKT-mTOR ↑ → GAlert");
s.addImage({ path: "assets/fig4.jpg", x: 0.5, y: 1.35, w: 12.333, h: 3.2, sizing:{type:"contain", w:12.333, h:3.2} });
figureCaption(s, "图4 · NDRG1 调控 PI3K-AKT-mTOR 通路", 0.5, 4.55, 12.333);

chevron(s, "转录组 + 蛋白证实 mTOR 通路激活", 4.95, 22);
s.addText("cKO MuSC 中 p-mTOR/mTOR、p-AKT/AKT 比值升高；GSEA 在 MTORC1 与 PI3K-AKT-mTOR signature 正富集", {
  x: 0.6, y: 5.4, w: 12.1, h: 0.6, fontSize: 16, color: C.BLACK, fontFace: F.face
});

chevron(s, "Rapamycin 同时逆转活化与存活表型", 6.0, 22);

// No key-finding box: the action title already states the mechanism.
```

---

## 7. Pro/con or comparison slide

Two columns with blue-bordered callout boxes.

```javascript
titleBar(s, "优点 vs. 局限");

// Left column — strengths
s.addShape("rect", { x: 0.5, y: 1.45, w: 6.2, h: 0.55, fill:{color: C.NAVY}, line:{color: C.NAVY} });
s.addText("优点 Strengths", { x: 0.5, y: 1.45, w: 6.2, h: 0.55, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: F.face });
s.addText([
  { text: "提出『细胞存活偏倚』新框架", options: { bullet: true, breakLine: true } },
  { text: "条件基因敲除 + 多时间点严谨", options: { bullet: true, breakLine: true } },
  { text: "与 GAlert 在 mTOR 轴完美镜像", options: { bullet: true, breakLine: true } },
  { text: "Rapamycin 抗衰老效应有细胞机制注脚", options: { bullet: true } },
], { x: 0.7, y: 2.15, w: 6.0, h: 4.2, fontSize: 16, color: C.BLACK, fontFace: F.face, paraSpaceAfter: 6 });

// Right column — limitations
s.addShape("rect", { x: 7.15, y: 1.45, w: 5.65, h: 0.55, fill:{color: C.RED}, line:{color: C.RED} });
s.addText("局限 Limitations", { x: 7.15, y: 1.45, w: 5.65, h: 0.55, fontSize: 20, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: F.face });
s.addText([
  { text: "仅用小鼠 (C57BL/6)，缺乏人源验证", options: { bullet: true, breakLine: true } },
  { text: "NDRG1 上游触发机制未阐明", options: { bullet: true, breakLine: true } },
  { text: "BaCl2 连续损伤模型的生理相关性存疑", options: { bullet: true, breakLine: true } },
  { text: "是否适用于其他组织干细胞待验证", options: { bullet: true } },
], { x: 7.35, y: 2.15, w: 5.45, h: 4.2, fontSize: 16, color: C.BLACK, fontFace: F.face, paraSpaceAfter: 6 });

keyFindingIfNeeded(s, "概念上锐利、机制清晰；跨物种 / 跨组织边界待后续验证");
```

---

## 8. Take-home / conclusions slide

White background and blue chevron take-homes, with an optional final red box
when one sentence deserves to anchor the entire deck.

```javascript
titleBar(s, "Take-home Message");

// Three chevron-prefixed takeaways
const takeaways = [
  "老年MuSC的NDRG1累积 = 细胞层面的存活偏倚",
  "以牺牲快速活化/再生为代价，换取长期存活与静息池维持",
  "为组织衰老提供不同于拮抗多效性的解释角度",
  "Rapamycin 等 mTOR 抑制剂抗衰老效应获得细胞机制注脚",
];
takeaways.forEach((t, i) => {
  const y = 1.65 + i*0.85;
  chevron(s, t, y, 22);
});

keyFindingIfNeeded(s, "Survivorship bias：干细胞池是被筛选出来的，而不是整体『老化』");
```

---

## 9. References slide

Simple white slide, no red box.

```javascript
titleBar(s, "References");
const refs = [
  "Kang J. et al. Science 391, 517–521 (2026). DOI: 10.1126/science.ads9175 (this paper)",
  "Rodgers JT. et al. Nature 510, 393–396 (2014). — GAlert state",
  "Haller S. et al. Cell Stem Cell 21, 806–818 (2017). — mTOR and MuSC survival",
  "Conboy IM. et al. Nature 433, 760–764 (2005). — Aged MuSC activation deficit",
  "Brett JO. et al. Nat Metab 2, 307–317 (2020); Benjamin DI. et al. Cell Metab 35 (2023); Kang J. et al. Nat Metab 6 (2024).",
  "Williams GC. Evolution 11, 398–411 (1957). — Antagonistic pleiotropy",
];
const runs = refs.flatMap((r, i) => [
  { text: r, options: { breakLine: true } },
  ...(i < refs.length-1 ? [{ text: "", options: { breakLine: true } }] : []),
]);
s.addText(runs, { x: 0.5, y: 1.4, w: 12.333, h: 5.7, fontSize: 15, color: C.BLACK, fontFace: F.face, paraSpaceAfter: 4 });
```

---

## Helpers (paste at top of every build script)

```javascript
const C = {
  NAVY: "1F3864", BLUE: "2E5EAA", BLUE_LT: "DCE6F4",
  RED: "C00000", BLACK: "1A1A1A", BODYBG: "FFFFFF",
  PANEL: "F4F7FB", MUTED: "7A7A7A",
  RULE_START: "1F3864", RULE_END: "FFFFFF",
  CHART_BLUE: "5B9BD5", CHART_ORANGE: "ED7D31",
  CHART_GREEN: "70AD47", CHART_GRAY: "A5A5A5",
};
const F = { face: "Microsoft YaHei" };   // or "Arial" for English-only

const TEMPLATE_GRADIENT_COLORS = [
  "1F3864","233B67","273F69","2A426C","2E456F","324971",
  "364C74","3A5076","3D5379","41567C","455A7E","495D81",
  "4D6084","506486","546789","586B8B","5C6E8E","607191",
  "637593","677896","6B7B99","6F7F9B","73829E","7686A0",
  "7A89A3","7E8CA6","8290A8","8693AB","8996AE","8D9AB0",
  "919DB3","95A1B5","98A4B8","9CA7BB","A0ABBD","A4AEC0",
  "A8B1C3","ABB5C5","AFB8C8","B3BCCA","B7BFCD","BBC2D0",
  "BEC6D2","C2C9D5","C6CCD8","CAD0DA","CED3DD","D1D7DF",
  "D5DAE2","D9DDE5","DDE1E7","E1E4EA","E4E7ED","E8EBEF",
  "ECEEF2","F0F2F4","F4F5F7","F7F8FA","FBFCFC","FFFFFF",
];

function segmentedTemplateRule(slide, x, y, w, h, step) {
  const colors = [
    ...TEMPLATE_GRADIENT_COLORS,
  ];
  colors.forEach((color, i) => {
    slide.addShape("rect", {
      x: x + i * step, y, w, h,
      objectName: `Segmented Template Rule ${String(i + 1).padStart(2, "0")}`,
      fill: { color }, line: { color, width: 0.25 },
    });
  });
}

function coverGradientRule(slide) {
  // Matches the reference cover: 60 narrow rectangles, navy fading to white.
  segmentedTemplateRule(slide, 0, 1.30, 0.234, 0.05, 0.222);
}

function contentGradientRule(slide) {
  // Same segmented template family under content-slide titles.
  // Build on a blank slide so no inherited flat rule competes with this one.
  segmentedTemplateRule(slide, 0.35, 1.15, 0.215, 0.05, 0.211);
}

function titleBar(slide, title) {
  slide.addShape("rect", { x: 0.35, y: 0.40, w: 0.18, h: 0.42, fill: {color: C.NAVY}, line: {color: C.NAVY} });
  slide.addShape("rect", { x: 0.62, y: 0.40, w: 0.08, h: 0.42, fill: {color: C.BLUE}, line: {color: C.BLUE} });
  slide.addText(title, {
    x: 0.95, y: 0.25, w: 11.9, h: 0.85,
    fontFace: F.face, fontSize: 32, bold: true, color: C.BLACK, valign: "middle"
  });
  contentGradientRule(slide);
}

function chevron(slide, text, y, fontSize) {
  slide.addText("▸ " + text, {
    x: 0.45, y, w: 12.5, h: 0.55,
    fontFace: F.face, fontSize: fontSize || 24, bold: true, color: C.NAVY
  });
}

function topFigureTitleY(chevronY = 1.34, chevronH = 0.45) {
  // Keeps top figure titles out of the chevron line; qa_layout.py enforces this.
  return chevronY + chevronH + 0.20;
}

function keyFindingIfNeeded(slide, text) {
  if (!text) return false;
  const y = 6.55, h = 0.65;
  slide.addShape("rect", {
    x: 0.5, y, w: 12.333, h,
    fill: {color: C.BODYBG}, line: {color: C.RED, width: 1.75}
  });
  slide.addText(text, {
    x: 0.6, y, w: 12.133, h,
    fontFace: F.face, fontSize: 22, bold: true, color: C.RED,
    align: "center", valign: "middle"
  });
  return true;
}

function figureCaption(slide, text, x, y, w) {
  slide.addText(text, {
    x, y, w, h: 0.3,
    fontSize: 12, italic: true, color: C.MUTED, align: "center", fontFace: F.face
  });
}
```

---

## Quick-check per slide

```
□ Title bar present and standard (two NAVY rects + black title + segmented gradient rule)
□ Exactly one horizontal template rule; no inherited flat hairline remains visible
□ ≥ 1 blue ▸ chevron subheader
□ Red key-finding defaults to off; when present, it adds a non-duplicative decisive takeaway
□ No red bottom key-finding box on outline / agenda / table-of-contents slides
□ No run of three or more consecutive slides with bottom red key-finding boxes
□ Figures centered or in left-figure / right-text layout, without decorative outer frames
□ Figure/subfigure titles start at least 0.20" below full-width chevron headers
□ Figure captions are audience-facing only: `图N · 主题` / `表N · 主题` / `概念图 · 主题`
□ No visible build/provenance labels such as `AI-generated` or `Source figure extracted`
□ Main body text ≥ 16 pt and left-aligned; compact card labels may be 13–15 pt only when readable at 150 dpi
```
