<div align="center">

**English** | [简体中文](./README.md)

</div>

<p align="center">
  <img src="assets/icon.svg" width="150" alt="deepPPT icon">
</p>

<h1 align="center">deepPPT</h1>

<p align="center">
  <b>Research-style PowerPoint generation and QA for academic decks</b><br>
  <i>科研风格 PowerPoint 生成与质量控制 Skill</i>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-v0.1.4-blue" alt="Version">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/platform-Codex%20%7C%20Claude_Code%20%7C%20OpenClaw-purple" alt="Platform">
  <img src="https://img.shields.io/badge/output-PPTX-orange" alt="Output">
</p>

## Overview

deepPPT is an Agent Skill for creating academic PowerPoint decks: lab meetings, defenses, journal clubs, research reports, and conference-style presentations. It does more than describe a style. It includes deterministic scripts for environment checks, PPTX text extraction, package checks, layout QA, and rendered previews through PowerPoint or LibreOffice.

The goal is consistency across agents: segmented navy-to-white template rules, two-block title bars, blue chevron section headers, evidence-first layouts, and red key-finding boxes reserved for genuinely important takeaways.

## Examples

GitHub can store `.pptx` files as downloadable references. Since README pages do not provide native slide playback, this repository also includes PNG contact-sheet previews.

| Language | PPTX | Preview |
| --- | --- | --- |
| Chinese | [deepPPT_intro_zh.pptx](./references/example_pptx/deepPPT_intro_zh.pptx) | <img src="./assets/previews/deepPPT_intro_zh_contact_sheet.png" width="420" alt="Chinese example preview"> |
| English | [deepPPT_intro_en.pptx](./references/example_pptx/deepPPT_intro_en.pptx) | <img src="./assets/previews/deepPPT_intro_en_contact_sheet.png" width="420" alt="English example preview"> |

## Features

- Encodes a concrete academic slide grammar: title bars, segmented rules, chevrons, and selectively used red key-finding boxes.
- Rebuilds new decks from papers, outlines, structured notes, or content extracted from an existing PPTX; it does not modify the input PPTX in place.
- Allows one Codex-only concept image on an intro slide when image tools are available; Claude Code, OpenClaw, and unknown runtimes skip that path by default.
- Uses `qa_layout.py` to block duplicate template rules, red boxes on outline slides, runs of three or more red key-finding boxes, visible build/provenance labels, and overly tight figure titles.
- Uses `render_preview.py` to render through native PowerPoint first, with LibreOffice and Poppler as resilient fallbacks.
- Rendered previews help review layout, readability, and template consistency before delivery.

## Install

The skill directory name must match the invocation name `deep-ppt`. On
macOS/Linux, install for Codex with:

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/jiadizhunine/deepPPT.git ~/.codex/skills/deep-ppt
cd ~/.codex/skills/deep-ppt

python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm install -g pptxgenjs@4.0.1
```

Install for Claude Code with:

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/jiadizhunine/deepPPT.git ~/.claude/skills/deep-ppt
cd ~/.claude/skills/deep-ppt

python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm install -g pptxgenjs@4.0.1
```

Recommended macOS rendering toolchain:

```bash
brew install node python@3.12 poppler
brew install --cask libreoffice
```

On Windows, install Microsoft PowerPoint desktop, Node.js, Python 3.12,
LibreOffice, and Poppler. This example installs for Codex; replace `.codex`
with `.claude` for Claude Code:

```powershell
New-Item -ItemType Directory -Force "$HOME\.codex\skills" | Out-Null
git clone https://github.com/jiadizhunine/deepPPT.git "$HOME\.codex\skills\deep-ppt"
Set-Location "$HOME\.codex\skills\deep-ppt"

py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
npm install -g pptxgenjs@4.0.1
```

## Usage

Invoke `$deep-ppt` from a Skills-aware agent and provide the source material, audience, and delivery context:

```text
Use $deep-ppt to create a 12-slide Chinese lab meeting deck from this paper PDF.
Keep the deepPPT visual style, include rendered QA, and provide the final PPTX.
```

Check the local environment:

```bash
.venv/bin/python scripts/check_env.py
```

Recommended QA loop after generation:

```bash
.venv/bin/python scripts/normalize_pptx.py output.pptx
.venv/bin/python scripts/check_pptx.py output.pptx
.venv/bin/python scripts/extract_pptx_text.py output.pptx
.venv/bin/python scripts/qa_layout.py output.pptx
.venv/bin/python scripts/render_preview.py output.pptx --out preview
```

## Workflow

1. Ingest a PDF, outline, or structured notes; for PPTX input, extract its content and leave the source file unchanged.
2. Plan the deck with action titles; keep red boxes off by default and opt in only for a decisive result, synthesis, recommendation, or final take-home.
3. Build the deck using `pptxgenjs`.
4. Normalize PptxGenJS package order, then run deterministic QA for text, package relationships, and template rules.
5. Render previews with PowerPoint first and LibreOffice/Poppler as fallback.
6. Visually inspect overlap, cropping, contrast, figure readability, and template consistency.

## Repository Layout

```text
SKILL.md                         # skill entrypoint and workflow
style_guide.md                   # visual style guide
slide_patterns.md                # reusable slide patterns and coordinates
pptxgenjs.md                     # generation guidance
scripts/check_env.py             # full environment check
scripts/check_pptx.py            # deepPPT package and relationship checks
scripts/safe_zip.py              # PPTX ZIP safety boundary
scripts/libreoffice_runtime.py   # LibreOffice lookup and headless environment
scripts/normalize_pptx.py        # fix PptxGenJS OOXML element order
scripts/qa_layout.py             # structural QA
scripts/render_preview.py        # rendered preview generation
references/example_pptx/         # public example PPTX files
assets/previews/                 # README preview images
assets/icons/                    # icon candidates
```

## License

The original deepPPT code in this release is covered by the [MIT License](./LICENSE). The project no longer bundles a generic Office toolkit or OOXML schemas.
