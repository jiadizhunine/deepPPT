const pptxgen = require("pptxgenjs");
const path = require("path");
const { spawnSync } = require("child_process");

const C = {
  NAVY: "1F3864",
  BLUE: "2E5EAA",
  BLUE_LT: "DCE6F4",
  RED: "C00000",
  BLACK: "1A1A1A",
  BODYBG: "FFFFFF",
  PANEL: "F4F7FB",
  MUTED: "7A7A7A",
};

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

function presBase(lang) {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.author = "deepPPT";
  pres.company = "deepPPT";
  pres.subject = lang === "zh" ? "deepPPT 中文介绍示例" : "deepPPT English introduction example";
  pres.title = pres.subject;
  pres.lang = lang === "zh" ? "zh-CN" : "en-US";
  pres.theme = {
    headFontFace: lang === "zh" ? "Microsoft YaHei" : "Arial",
    bodyFontFace: lang === "zh" ? "Microsoft YaHei" : "Arial",
    lang: pres.lang,
  };
  return pres;
}

function font(lang) {
  return lang === "zh" ? "Microsoft YaHei" : "Arial";
}

async function writeNormalized(pres, fileName) {
  await pres.writeFile({ fileName });
  const python = process.env.DEEPPPT_PYTHON || (process.platform === "win32" ? "python" : "python3");
  const normalizer = path.resolve(__dirname, "../../scripts/normalize_pptx.py");
  const result = spawnSync(python, [normalizer, path.resolve(process.cwd(), fileName)], {
    stdio: "inherit",
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`PPTX normalization failed for ${fileName} (exit ${result.status})`);
  }
}

function segmentedRule(slide, x, y, h, step, w) {
  TEMPLATE_GRADIENT_COLORS.forEach((color, i) => {
    slide.addShape("rect", {
      x: x + i * step,
      y,
      w,
      h,
      objectName: `Segmented Template Rule ${String(i + 1).padStart(2, "0")}`,
      fill: { color },
      line: { color, width: 0.25 },
    });
  });
}

function coverGradientRule(slide) {
  segmentedRule(slide, 0, 1.30, 0.05, 0.222, 0.234);
}

function contentGradientRule(slide) {
  segmentedRule(slide, 0.35, 1.15, 0.05, 0.211, 0.215);
}

function titleBar(slide, title, lang) {
  slide.background = { color: C.BODYBG };
  slide.addShape("rect", { x: 0.35, y: 0.40, w: 0.18, h: 0.42, fill: { color: C.NAVY }, line: { color: C.NAVY } });
  slide.addShape("rect", { x: 0.62, y: 0.40, w: 0.08, h: 0.42, fill: { color: C.BLUE }, line: { color: C.BLUE } });
  slide.addText(title, {
    x: 0.95, y: 0.25, w: 11.9, h: 0.85,
    fontFace: font(lang), fontSize: 32, bold: true, color: C.BLACK,
    margin: 0, breakLine: false, fit: "shrink", valign: "mid",
  });
  contentGradientRule(slide);
}

function footer(slide, n, total, lang) {
  slide.addText(`${n} / ${total}`, {
    x: 12.10, y: 7.18, w: 0.9, h: 0.18,
    fontFace: font(lang), fontSize: 8, color: C.MUTED, align: "right",
    margin: 0,
  });
}

function chevron(slide, text, y, lang, size = 24) {
  slide.addText(`▸ ${text}`, {
    x: 0.45, y, w: 12.45, h: 0.55,
    fontFace: font(lang), fontSize: size, bold: true, color: C.NAVY,
    margin: 0, fit: "shrink",
  });
}

function keyFinding(slide, text, lang) {
  slide.addShape("rect", {
    x: 0.50, y: 6.55, w: 12.333, h: 0.65,
    fill: { color: C.BODYBG }, line: { color: C.RED, width: 1.75 },
  });
  slide.addText(text, {
    x: 0.60, y: 6.58, w: 12.133, h: 0.58,
    fontFace: font(lang), fontSize: lang === "zh" ? 21 : 19,
    bold: true, color: C.RED, align: "center", valign: "mid",
    margin: 0.02, fit: "shrink",
  });
}

function card(slide, x, y, w, h, title, body, lang, opts = {}) {
  const fill = opts.fill || C.PANEL;
  const line = opts.line || C.BLUE;
  slide.addShape("rect", { x, y, w, h, fill: { color: fill }, line: { color: line, width: 1.1 } });
  slide.addText(title, {
    x: x + 0.12, y: y + 0.12, w: w - 0.24, h: 0.35,
    fontFace: font(lang), fontSize: opts.titleSize || 15, bold: true,
    color: opts.titleColor || C.NAVY, align: "center", margin: 0, fit: "shrink",
  });
  slide.addText(body, {
    x: x + 0.18, y: y + 0.55, w: w - 0.36, h: h - 0.70,
    fontFace: font(lang), fontSize: opts.bodySize || 15,
    color: opts.bodyColor || C.BLACK, align: opts.align || "left",
    valign: "mid", margin: 0.02, fit: "shrink",
  });
}

function bulletText(slide, runs, x, y, w, h, lang, size = 18) {
  const rich = [];
  runs.forEach((line, i) => {
    rich.push({ text: line, options: { bullet: true, breakLine: i < runs.length - 1 } });
  });
  slide.addText(rich, {
    x, y, w, h, fontFace: font(lang), fontSize: size,
    color: C.BLACK, paraSpaceAfterPt: 8, breakLine: false, fit: "shrink",
  });
}

function row(slide, y, idx, title, note, lang) {
  slide.addShape("rect", { x: 0.70, y, w: 1.05, h: 0.55, fill: { color: C.NAVY }, line: { color: C.NAVY } });
  slide.addText(idx, {
    x: 0.70, y, w: 1.05, h: 0.55,
    fontFace: font(lang), fontSize: 15, bold: true, color: "FFFFFF",
    align: "center", valign: "mid", margin: 0,
  });
  slide.addShape("rect", { x: 1.82, y, w: 10.75, h: 0.55, fill: { color: C.BODYBG }, line: { color: C.BLUE, width: 0.9 } });
  slide.addText(title, {
    x: 2.02, y: y + 0.08, w: 4.25, h: 0.30,
    fontFace: font(lang), fontSize: 15, bold: true, color: C.NAVY,
    margin: 0, fit: "shrink",
  });
  slide.addText(note, {
    x: 6.25, y: y + 0.08, w: 6.05, h: 0.30,
    fontFace: font(lang), fontSize: 13, color: C.BLACK,
    margin: 0, fit: "shrink",
  });
}

function flow(slide, steps, lang) {
  const y = 2.05;
  const w = 2.05;
  const gap = 0.34;
  steps.forEach((step, i) => {
    const x = 0.55 + i * (w + gap);
    card(slide, x, y, w, 1.15, step[0], step[1], lang, {
      fill: i % 2 ? C.BODYBG : C.PANEL,
      line: C.BLUE,
      titleSize: 15,
      bodySize: 13,
    });
    if (i < steps.length - 1) {
      slide.addText("→", {
        x: x + w + 0.04, y: y + 0.33, w: 0.25, h: 0.35,
        fontFace: font(lang), fontSize: 20, bold: true, color: C.NAVY,
        margin: 0,
      });
    }
  });
}

function twoColumn(slide, leftTitle, leftLines, rightTitle, rightLines, lang) {
  card(slide, 0.65, 2.05, 5.85, 3.55, leftTitle, "", lang, { fill: "F4F7FB" });
  card(slide, 6.85, 2.05, 5.85, 3.55, rightTitle, "", lang, { fill: C.BODYBG });
  bulletText(slide, leftLines, 0.95, 2.78, 5.25, 2.40, lang, 16);
  bulletText(slide, rightLines, 7.15, 2.78, 5.25, 2.40, lang, 16);
}

function cover(pres, lang, copy, total) {
  const slide = pres.addSlide();
  slide.background = { color: C.BODYBG };
  coverGradientRule(slide);
  slide.addText(copy.occasion, {
    x: 0.50, y: 1.95, w: 12.33, h: 0.45,
    fontFace: font(lang), fontSize: 24, bold: true, color: C.RED,
    align: "center", margin: 0,
  });
  slide.addText(copy.title, {
    x: 0.75, y: 2.65, w: 11.85, h: 1.35,
    fontFace: font(lang), fontSize: lang === "zh" ? 44 : 40,
    bold: true, color: C.NAVY, align: "center", valign: "mid",
    margin: 0.02, fit: "shrink",
  });
  slide.addText(copy.subtitle, {
    x: 1.20, y: 4.25, w: 10.93, h: 0.55,
    fontFace: font(lang), fontSize: 22, bold: true, color: C.BLACK,
    align: "center", margin: 0,
  });
  slide.addText(copy.footer, {
    x: 1.20, y: 5.15, w: 10.93, h: 0.45,
    fontFace: font(lang), fontSize: 18, bold: true, color: C.BLACK,
    align: "center", margin: 0,
  });
  footer(slide, 1, total, lang);
}

function agenda(pres, lang, copy, total) {
  const slide = pres.addSlide();
  titleBar(slide, copy.title, lang);
  chevron(slide, copy.chevron, 1.35, lang);
  copy.rows.forEach((item, i) => row(slide, 2.05 + i * 0.73, String(i + 1).padStart(2, "0"), item[0], item[1], lang));
  footer(slide, 2, total, lang);
}

function problem(pres, lang, copy, total) {
  const slide = pres.addSlide();
  titleBar(slide, copy.title, lang);
  chevron(slide, copy.chevron, 1.35, lang);
  twoColumn(slide, copy.leftTitle, copy.leftLines, copy.rightTitle, copy.rightLines, lang);
  keyFinding(slide, copy.key, lang);
  footer(slide, 3, total, lang);
}

function grammar(pres, lang, copy, total) {
  const slide = pres.addSlide();
  titleBar(slide, copy.title, lang);
  chevron(slide, copy.chevron, 1.35, lang);
  card(slide, 0.75, 2.05, 2.35, 1.30, copy.cards[0][0], copy.cards[0][1], lang, { fill: C.PANEL });
  card(slide, 3.45, 2.05, 2.35, 1.30, copy.cards[1][0], copy.cards[1][1], lang, { fill: C.BODYBG });
  card(slide, 6.15, 2.05, 2.35, 1.30, copy.cards[2][0], copy.cards[2][1], lang, { fill: C.PANEL });
  card(slide, 8.85, 2.05, 2.35, 1.30, copy.cards[3][0], copy.cards[3][1], lang, { fill: C.BODYBG });
  slide.addText(copy.demoTitle, {
    x: 0.85, y: 4.05, w: 11.65, h: 0.35,
    fontFace: font(lang), fontSize: 18, bold: true, color: C.NAVY,
    align: "center", margin: 0,
  });
  slide.addShape("rect", { x: 1.15, y: 4.65, w: 10.95, h: 0.52, fill: { color: C.BODYBG }, line: { color: C.RED, width: 1.75 } });
  slide.addText(copy.demoKey, {
    x: 1.25, y: 4.75, w: 10.75, h: 0.30,
    fontFace: font(lang), fontSize: lang === "zh" ? 16 : 14,
    bold: true, color: C.RED, align: "center", margin: 0, fit: "shrink",
  });
  keyFinding(slide, copy.key, lang);
  footer(slide, 4, total, lang);
}

function workflow(pres, lang, copy, total) {
  const slide = pres.addSlide();
  titleBar(slide, copy.title, lang);
  chevron(slide, copy.chevron, 1.35, lang);
  flow(slide, copy.steps, lang);
  slide.addText(copy.noteTitle, {
    x: 0.75, y: 4.05, w: 12.0, h: 0.35,
    fontFace: font(lang), fontSize: 18, bold: true, color: C.NAVY,
    margin: 0,
  });
  bulletText(slide, copy.notes, 0.95, 4.55, 11.4, 1.05, lang, 16);
  keyFinding(slide, copy.key, lang);
  footer(slide, 5, total, lang);
}

function architecture(pres, lang, copy, total) {
  const slide = pres.addSlide();
  titleBar(slide, copy.title, lang);
  chevron(slide, copy.chevron, 1.35, lang);
  const items = copy.cards;
  items.forEach((item, i) => {
    const col = i % 3;
    const rowIdx = Math.floor(i / 3);
    card(slide, 0.80 + col * 4.15, 2.05 + rowIdx * 1.45, 3.65, 1.02, item[0], item[1], lang, {
      fill: rowIdx === 0 ? C.PANEL : C.BODYBG,
      line: C.BLUE,
      titleSize: 15,
      bodySize: 13,
    });
  });
  keyFinding(slide, copy.key, lang);
  footer(slide, 6, total, lang);
}

function platform(pres, lang, copy, total) {
  const slide = pres.addSlide();
  titleBar(slide, copy.title, lang);
  chevron(slide, copy.chevron, 1.35, lang);
  card(slide, 0.75, 2.05, 3.70, 1.65, copy.cards[0][0], copy.cards[0][1], lang, { fill: C.PANEL, bodySize: 14 });
  card(slide, 4.85, 2.05, 3.70, 1.65, copy.cards[1][0], copy.cards[1][1], lang, { fill: C.BODYBG, bodySize: 14 });
  card(slide, 8.95, 2.05, 3.70, 1.65, copy.cards[2][0], copy.cards[2][1], lang, { fill: C.PANEL, bodySize: 14 });
  bulletText(slide, copy.notes, 0.95, 4.30, 11.5, 1.20, lang, lang === "zh" ? 16 : 14);
  keyFinding(slide, copy.key, lang);
  footer(slide, 7, total, lang);
}

function buildZh() {
  const total = 7;
  const pres = presBase("zh");
  cover(pres, "zh", {
    occasion: "GitHub Reference Deck · deepPPT",
    title: "deepPPT\n科研风格 PowerPoint 生成 Skill",
    subtitle: "参考模板 · 工作流 · QA 工具链",
    footer: "适用于 Codex / Claude Code / OpenClaw 的本地幻灯片生成",
  }, total);
  agenda(pres, "zh", {
    title: "汇报大纲 · deepPPT 如何工作",
    chevron: "从风格约束到渲染 QA，形成可复现的 PPT 生产线",
    rows: [
      ["定位", "面向中文科研汇报、组会、答辩与 journal club"],
      ["视觉语法", "标题栏、分段渐变横线、chevron 小标题、红色结论框"],
      ["生成流程", "输入材料 → 大纲 → pptxgenjs → QA → 预览复核"],
      ["工具链", "PPTX 文本抽取、结构 QA、PowerPoint/LibreOffice 渲染"],
      ["平台边界", "文本模型可构建，最终视觉验收需要视觉模型或人工复核"],
    ],
  }, total);
  problem(pres, "zh", {
    title: "定位 · 让科研 PPT 有稳定的审美与验收标准",
    chevron: "deepPPT 解决的是“能生成”之后的质量一致性问题",
    leftTitle: "普通自动生成",
    leftLines: ["版式每次漂移，难以像同一套模板", "图片框、来源字样、底部装饰容易混入页面", "视觉问题常在 PowerPoint 打开后才暴露"],
    rightTitle: "deepPPT 方式",
    rightLines: ["先固化参考 deck 的视觉语法", "用脚本生成可复现 PPTX", "用结构 QA + 渲染预览捕获重叠与模板错误"],
    key: "deepPPT 把“科研内容组织”和“幻灯片视觉 QA”放进同一个可执行工作流",
  }, total);
  grammar(pres, "zh", {
    title: "视觉语法 · 从参考 PPT 提炼出的稳定格式",
    chevron: "模板横线、标题栏、证据区和结论框共同建立 deepPPT 识别度",
    cards: [
      ["分段横线", "深蓝到浅色渐变\n不是单条浅蓝线"],
      ["标题栏", "双蓝色竖块 + 黑色粗标题\n保持留白"],
      ["证据对象", "图表居中放大\n不额外套蓝框"],
      ["底部结论", "实质内容页用红框\n目录页不使用"],
    ],
    demoTitle: "示例：每页最后只保留一句能带走的结论",
    demoKey: "红色 key-finding 框是结论，不是装饰，也不是第二段正文",
    key: "风格规则必须被脚本和 QA 共同约束，否则很容易在复制旧页时回退",
  }, total);
  workflow(pres, "zh", {
    title: "工作流 · 生成、渲染、修复形成闭环",
    chevron: "每一版 PPT 都必须经历文本、结构和视觉三层检查",
    steps: [
      ["输入", "PDF / PPTX / 要点"],
      ["大纲", "动作标题 + 每页主张"],
      ["构建", "pptxgenjs"],
      ["结构 QA", "qa_layout.py"],
      ["渲染", "PowerPoint / LibreOffice"],
    ],
    noteTitle: "关键要求",
    notes: ["最终生成必须在 macOS / Windows 的完整 Office 环境验证", "目录 / 汇报大纲页是导航页，不走底部红框 workflow", "如果模型不能看 PNG 预览，必须交给视觉模型或人工验收"],
    key: "deepPPT 的核心不是一次生成，而是可重复的“生成—预览—修复—再验收”循环",
  }, total);
  architecture(pres, "zh", {
    title: "架构 · Skill 文档与确定性脚本分工",
    chevron: "判断放在文档，脆弱步骤落到脚本，降低跨平台不确定性",
    cards: [
      ["SKILL.md", "触发条件、平台边界、完整 QA loop"],
      ["style_guide.md", "颜色、字体、标题栏、图注与红框规则"],
      ["slide_patterns.md", "封面、目录、结果、结论页坐标模式"],
      ["check_env.py", "检查 PowerPoint、LibreOffice、Poppler、Python 包"],
      ["qa_layout.py", "阻断重复横线、目录红框、图题过近等问题"],
      ["render_preview.py", "用 PowerPoint 优先渲染，再 fallback 到 LibreOffice"],
    ],
    key: "deepPPT 用“可读规则 + 可执行检查”让不同 agent 生成同一种 PPT",
  }, total);
  platform(pres, "zh", {
    title: "平台边界 · Codex、Claude Code 与文本模型怎么协作",
    chevron: "能写 PPT 不等于能完成最终视觉验收",
    cards: [
      ["Codex", "可生成 PPT；有图像工具时可做一张概念引导图"],
      ["Claude Code / OpenClaw", "可生成与修复 PPT；默认不生成 intro 概念图"],
      ["文本模型", "可跑确定性 QA；不能单独宣称视觉 QA 完成"],
    ],
    notes: ["PPTX 可以放在 GitHub 作为下载参考；README 里建议配合 PNG 预览图展示", "PowerPoint 是 macOS / Windows 的 fidelity renderer，LibreOffice/Poppler 用于韧性回退"],
    key: "最终发布前，必须同时通过脚本 QA 和渲染视觉复核",
  }, total);
  return writeNormalized(pres, "deepPPT_intro_zh.pptx");
}

function buildEn() {
  const total = 7;
  const pres = presBase("en");
  cover(pres, "en", {
    occasion: "GitHub Reference Deck · deepPPT",
    title: "deepPPT\nResearch-Style PowerPoint Skill",
    subtitle: "Reusable style system, workflow, and QA tools",
    footer: "For local slide generation with Codex, Claude Code, and other agents",
  }, total);
  agenda(pres, "en", {
    title: "Outline · How deepPPT Works",
    chevron: "A reproducible slide pipeline from visual rules to rendered QA",
    rows: [
      ["Positioning", "Academic decks for research talks, defenses, journal clubs, and lab meetings"],
      ["Visual grammar", "Title bar, segmented rule, chevron headers, and red key-finding boxes"],
      ["Generation flow", "Source material → outline → pptxgenjs → QA → rendered preview"],
      ["Toolchain", "PPTX text extraction, structural QA, PowerPoint/LibreOffice rendering"],
      ["Runtime boundary", "Text models can build; final visual sign-off needs vision or human review"],
    ],
  }, total);
  problem(pres, "en", {
    title: "Positioning · Stable Style and QA for Research Decks",
    chevron: "deepPPT focuses on quality consistency after a deck can already be generated",
    leftTitle: "Generic generation",
    leftLines: ["Layouts drift between runs", "Image frames, provenance labels, and random decorations creep in", "Many visual defects appear only after opening PowerPoint"],
    rightTitle: "deepPPT approach",
    rightLines: ["Extract a concrete visual grammar from reference decks", "Generate reproducible PPTX with scripts", "Catch layout regressions with structural QA and rendered previews"],
    key: "deepPPT combines academic narrative design with executable slide QA",
  }, total);
  grammar(pres, "en", {
    title: "Visual Grammar · A Concrete Reference-Derived Format",
    chevron: "Segmented rules, title bars, evidence regions, and conclusion boxes define the deck identity",
    cards: [
      ["Segmented rule", "Navy-to-white gradient\nnot a flat pale line"],
      ["Title bar", "Two blue blocks + bold black title\nwith clean whitespace"],
      ["Evidence object", "Large centered charts\nwithout extra outer frames"],
      ["Key finding", "Red box for substantive slides\nnever for outline slides"],
    ],
    demoTitle: "Example: one takeaway sentence at the bottom of each substantive slide",
    demoKey: "The red key-finding box is the conclusion, not decoration or a second paragraph",
    key: "Style rules need both documentation and automated QA, otherwise copied slides regress quickly",
  }, total);
  workflow(pres, "en", {
    title: "Workflow · Generate, Render, Inspect, Fix",
    chevron: "Every deck should pass text, structural, and visual checks",
    steps: [
      ["Input", "PDF / PPTX / notes"],
      ["Outline", "Action titles"],
      ["Build", "pptxgenjs"],
      ["QA", "qa_layout.py"],
      ["Render", "PowerPoint first"],
    ],
    noteTitle: "Non-negotiables",
    notes: ["Final decks should be rendered on the target macOS or Windows Office environment", "Outline / agenda slides are navigation pages and must not use the bottom red key-finding box", "If the model cannot inspect PNG previews, hand off visual sign-off to a vision model or a human"],
    key: "The real product is the repeatable generate-preview-fix-signoff loop",
  }, total);
  architecture(pres, "en", {
    title: "Architecture · Documents for Judgment, Scripts for Fragile Steps",
    chevron: "deepPPT separates style decisions from deterministic validation",
    cards: [
      ["SKILL.md", "Triggers, platform boundaries, and the QA loop"],
      ["style_guide.md", "Color, typography, title bar, captions, and red box rules"],
      ["slide_patterns.md", "Coordinates for cover, outline, result, and closing slides"],
      ["check_env.py", "Checks PowerPoint, LibreOffice, Poppler, and Python packages"],
      ["qa_layout.py", "Blocks duplicate rules, outline red boxes, tight figure titles"],
      ["render_preview.py", "Renders with PowerPoint first and LibreOffice fallback"],
    ],
    key: "Readable rules plus executable checks let different agents produce one coherent deck style",
  }, total);
  platform(pres, "en", {
    title: "Platform Boundary · Codex, Claude Code, and Text-Only Models",
    chevron: "Being able to build a PPTX is not the same as being able to visually sign it off",
    cards: [
      ["Codex", "Can generate decks; may create one concept image when image tools are available"],
      ["Claude Code / OpenClaw", "Can generate and repair decks; skip generated intro images by default"],
      ["Text-only models", "Can run deterministic QA; cannot claim final visual QA alone"],
    ],
    notes: ["PPTX files are suitable as downloadable GitHub references; README should show PNG previews", "PowerPoint is the fidelity renderer on macOS / Windows, with LibreOffice and Poppler as resilient fallbacks"],
    key: "A public example deck should pass both structural QA and rendered visual review",
  }, total);
  return writeNormalized(pres, "deepPPT_intro_en.pptx");
}

Promise.all([buildZh(), buildEn()]).then(() => {
  console.log("Wrote deepPPT_intro_zh.pptx and deepPPT_intro_en.pptx");
});
