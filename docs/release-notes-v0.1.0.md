Initial public release.

Highlights:
- Research-style PowerPoint generation skill for academic decks.
- Chinese and English reference PPTX decks with rendered contact-sheet previews.
- Deterministic QA scripts for environment checks, PPTX text extraction, layout checks, and rendered preview generation.
- Cross-platform guidance for Codex, Claude Code, OpenClaw, macOS, and Windows.
- Clear model-capability boundary: text-only models can build and run deterministic QA, while final visual sign-off requires a vision-capable reviewer or human inspection.

Install:
```bash
git clone https://github.com/jiadizhunine/deepPPT.git
cd deepPPT
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm install -g pptxgenjs
```
