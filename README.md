<div align="center">

[English](./README.en.md) | **简体中文**

</div>

<p align="center">
  <img src="assets/icon.svg" width="150" alt="deepPPT icon">
</p>

<h1 align="center">deepPPT</h1>

<p align="center">
  <b>面向科研汇报的 PowerPoint 生成与质量控制 Skill</b><br>
  <i>Research-style academic PPTX generation with deterministic and visual QA.</i>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-v0.1.0-blue" alt="Version">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/platform-Codex%20%7C%20Claude_Code%20%7C%20OpenClaw-purple" alt="Platform">
  <img src="https://img.shields.io/badge/output-PPTX-orange" alt="Output">
</p>

## 简介

deepPPT 是一个 Agent Skill，用来生成中文科研汇报、组会、答辩、journal club 和会议风格 PowerPoint。它不只描述“怎么排版”，还把容易出错的步骤做成脚本检查：环境检查、PPTX 文本抽取、结构 QA、PowerPoint/LibreOffice 渲染预览。

它的目标是让不同 agent 生成的 PPT 看起来像同一套模板：深蓝到浅色的分段横线、双蓝块标题栏、蓝色 chevron 小标题、图表证据区、底部红色 key-finding 结论框。

## 示例

GitHub 可以保存 `.pptx` 文件，适合作为可下载参考；README 中无法像网页一样原生播放 PPTX，因此本仓库同时提供 PNG contact sheet 预览。

| 语言 | PPTX | 预览 |
| --- | --- | --- |
| 中文 | [deepPPT_intro_zh.pptx](./references/example_pptx/deepPPT_intro_zh.pptx) | <img src="./assets/previews/deepPPT_intro_zh_contact_sheet.png" width="420" alt="中文示例预览"> |
| English | [deepPPT_intro_en.pptx](./references/example_pptx/deepPPT_intro_en.pptx) | <img src="./assets/previews/deepPPT_intro_en_contact_sheet.png" width="420" alt="English example preview"> |

## 功能特色

- 固化科研 PPT 视觉语法：标题栏、分段横线、chevron 小标题、红色结论框。
- 支持从论文、已有 PPTX、提纲或要点生成新的学术汇报。
- Codex 环境可选生成一张介绍页概念图；Claude Code、OpenClaw 和未知运行时默认跳过该路径。
- 通过 `qa_layout.py` 阻断重复模板线、目录页红框、可见 provenance 标签、图题过近等问题。
- 通过 `render_preview.py` 优先使用本机 PowerPoint 渲染，再使用 LibreOffice/Poppler 做回退预览。
- 明确模型能力边界：文本模型可构建和跑确定性 QA，但最终视觉验收需要视觉模型或人工复核。

## 安装

```bash
git clone https://github.com/jiadizhunine/deepPPT.git
cd deepPPT

python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt

npm install -g pptxgenjs
```

macOS 建议安装完整渲染工具链：

```bash
brew install node python@3.12 poppler
brew install --cask libreoffice
```

Windows 需要安装 Microsoft PowerPoint desktop、Node.js、Python 3.12、LibreOffice 和 Poppler，然后使用：

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
npm install -g pptxgenjs
```

## 使用

在支持 Skills 的 agent 中调用 `$deep-ppt`，给出主题、材料和目标场景：

```text
Use $deep-ppt to create a 12-slide Chinese lab meeting deck from this paper PDF.
Keep the deepPPT visual style, include rendered QA, and provide the final PPTX.
```

手动检查环境：

```bash
.venv/bin/python scripts/check_env.py
```

生成后建议运行：

```bash
.venv/bin/python scripts/extract_pptx_text.py output.pptx
.venv/bin/python scripts/qa_layout.py output.pptx
.venv/bin/python scripts/render_preview.py output.pptx --out preview
```

## 工作流程

1. 读取来源材料：PDF、PPTX、提纲或结构化要点。
2. 规划大纲：每页用动作标题表达主张。
3. 使用 `pptxgenjs` 构建 PPTX。
4. 运行确定性 QA：文本、PPTX 包完整性、结构规则、模板规则。
5. 渲染预览：优先 PowerPoint，必要时 LibreOffice/Poppler 回退。
6. 视觉复核：检查重叠、裁切、低对比、图表可读性、模板一致性。

## 项目结构

```text
SKILL.md                         # skill 入口与工作流
style_guide.md                   # 视觉规范
slide_patterns.md                # 常用页面模式与坐标
pptxgenjs.md                     # 从零生成 PPTX 的实践说明
editing.md                       # 编辑已有 PPTX 的实践说明
scripts/check_env.py             # 完整运行环境检查
scripts/qa_layout.py             # 结构 QA
scripts/render_preview.py        # 渲染预览
references/example_pptx/         # 公开示例 PPTX
assets/previews/                 # README 预览图
assets/icons/                    # 图标候选
```

## 隐私与安全

- 不要把包含真实身份、未公开课题、实验数据、医院/学校内部信息的 PPTX 直接提交到公开仓库。
- 可见幻灯片不应写入 `AI-generated`、模型名、工具名、原始文件来源等构建痕迹。
- 如果需要披露来源或生成过程，放在 speaker notes 或最终交付说明中，而不是幻灯片可见正文里。
- 文本模型不能单独完成最终视觉 QA；需要视觉模型或人工检查渲染后的 PNG/contact sheet。

## 许可证

MIT
