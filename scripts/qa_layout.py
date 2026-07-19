"""Run deterministic layout QA checks on a deepPPT deck.

This complements rendered visual review by failing on common structural issues
that are easy to miss in a contact sheet:

- duplicate or flat template rules
- red key-finding boxes on outline/agenda/table-of-contents slides
- runs of three or more slides with bottom red key-finding boxes
- figure/subfigure titles colliding with or sitting too close to full-width
  chevron headers
- visible build/provenance labels

Usage:
    python scripts/qa_layout.py deck.pptx
    python scripts/qa_layout.py deck.pptx --min-chevron-gap 0.20
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from safe_zip import validate_members


EMU_PER_INCH = 914400
SLIDE_RE = re.compile(r"ppt/slides/slide(\d+)\.xml$")

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}

FORBIDDEN_VISIBLE_TEXT = (
    "AI-generated",
    "Source figure extracted",
    "from original deck",
    "model name",
    "tool name",
)


@dataclass
class Shape:
    slide: int
    kind: str
    name: str
    text: str
    x: float
    y: float
    w: float
    h: float
    fill: str | None = None
    line: str | None = None

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", help="Input .pptx file")
    parser.add_argument(
        "--min-chevron-gap",
        type=float,
        default=0.20,
        help="Minimum visual clearance after a full-width chevron header, in inches",
    )
    args = parser.parse_args()

    pptx = Path(args.pptx)
    if not pptx.exists() or pptx.suffix.lower() != ".pptx":
        print(f"Error: invalid PowerPoint file: {pptx}", file=sys.stderr)
        return 2

    try:
        findings = check_deck(pptx, args.min_chevron_gap)
    except Exception as exc:
        print(f"Error: failed to inspect PPTX: {exc}", file=sys.stderr)
        return 1

    if findings:
        print("deepPPT layout QA failed:")
        for item in findings:
            print(f"- {item}")
        return 1

    print("deepPPT layout QA passed")
    return 0


def check_deck(pptx: Path, min_chevron_gap: float) -> list[str]:
    findings: list[str] = []
    slide_shapes: list[tuple[int, list[Shape]]] = []
    with zipfile.ZipFile(pptx, "r") as zf:
        validate_members(zf)
        bad_member = zf.testzip()
        if bad_member:
            findings.append(f"PPTX zip integrity failed at {bad_member}")

        for name in sorted(zf.namelist(), key=slide_sort_key):
            match = SLIDE_RE.fullmatch(name)
            if not match:
                continue
            slide_no = int(match.group(1))
            parser = etree.XMLParser(resolve_entities=False, no_network=True)
            root = etree.fromstring(zf.read(name), parser=parser)
            shapes = extract_shapes(root, slide_no)
            slide_shapes.append((slide_no, shapes))
            findings.extend(check_forbidden_text(shapes))
            findings.extend(check_template_rules(shapes, slide_no))
            findings.extend(check_outline_slides(shapes, slide_no))
            findings.extend(check_chevron_clearance(shapes, min_chevron_gap))
    findings.extend(check_key_finding_frequency(slide_shapes))
    return findings


def slide_sort_key(name: str) -> tuple[int, str]:
    match = SLIDE_RE.fullmatch(name)
    return (int(match.group(1)), name) if match else (10_000, name)


def extract_shapes(root: etree._Element, slide_no: int) -> list[Shape]:
    shapes: list[Shape] = []
    for elem in root.findall(".//p:cSld/p:spTree/*", NS):
        tag = etree.QName(elem).localname
        if tag not in {"sp", "pic"}:
            continue
        c_nv_pr = elem.find(".//p:cNvPr", NS)
        off = elem.find(".//a:off", NS)
        ext = elem.find(".//a:ext", NS)
        if off is None or ext is None:
            continue
        text = "".join(elem.xpath(".//a:t/text()", namespaces=NS)).strip()
        shapes.append(
            Shape(
                slide=slide_no,
                kind=tag,
                name=c_nv_pr.get("name", "") if c_nv_pr is not None else "",
                text=" ".join(text.split()),
                x=emu_to_inch(off.get("x")),
                y=emu_to_inch(off.get("y")),
                w=emu_to_inch(ext.get("cx")),
                h=emu_to_inch(ext.get("cy")),
                fill=srgb_value(elem.find(".//a:solidFill/a:srgbClr", NS)),
                line=srgb_value(elem.find(".//a:ln/a:solidFill/a:srgbClr", NS)),
            )
        )
    return shapes


def emu_to_inch(value: str | None) -> float:
    return int(value or "0") / EMU_PER_INCH


def srgb_value(elem: etree._Element | None) -> str | None:
    return elem.get("val") if elem is not None else None


def check_forbidden_text(shapes: list[Shape]) -> list[str]:
    findings = []
    for shape in shapes:
        for forbidden in FORBIDDEN_VISIBLE_TEXT:
            if forbidden.casefold() in shape.text.casefold():
                findings.append(
                    f"slide {shape.slide}: forbidden visible text {forbidden!r}"
                )
    return findings


def check_template_rules(shapes: list[Shape], slide_no: int) -> list[str]:
    findings = []
    segmented = [
        shape for shape in shapes if shape.name.startswith("Segmented Template Rule")
    ]
    flat_rules = [
        shape
        for shape in shapes
        if shape.kind == "sp"
        and shape.w >= 11.5
        and shape.h <= 0.08
        and not shape.name.startswith("Segmented Template Rule")
        and shape.name != "Inherited Hairline Mask"
    ]
    if not segmented:
        findings.append(
            f"slide {slide_no}: missing segmented template rule"
        )
    elif len(segmented) != 60:
        findings.append(
            f"slide {slide_no}: expected 60 segmented template rule pieces, found {len(segmented)}"
        )
    if segmented and flat_rules:
        names = ", ".join(rule.name or "<unnamed>" for rule in flat_rules[:3])
        findings.append(
            f"slide {slide_no}: duplicate flat horizontal template rule visible ({names})"
        )
    return findings


def check_outline_slides(shapes: list[Shape], slide_no: int) -> list[str]:
    title_text = " ".join(shape.text for shape in shapes if shape.y < 1.2)
    is_outline = any(
        marker in title_text
        for marker in (
            "汇报提纲",
            "汇报大纲",
            "大纲",
            "目录",
            "Outline",
            "Agenda",
            "Table of contents",
        )
    )
    if not is_outline:
        return []

    if has_bottom_key_finding(shapes):
        return [
            f"slide {slide_no}: outline/agenda slides must not use the bottom red key-finding box"
        ]
    return []


def has_bottom_key_finding(shapes: list[Shape]) -> bool:
    return any(
        shape.kind == "sp"
        and shape.y >= 6.2
        and (
            (shape.line == "C00000" and shape.w >= 10.0)
            or (shape.fill == "C00000" and shape.text and shape.w >= 8.0)
        )
        for shape in shapes
    )


def check_key_finding_frequency(
    slides: list[tuple[int, list[Shape]]], max_consecutive: int = 2
) -> list[str]:
    findings: list[str] = []
    run: list[int] = []

    def flush() -> None:
        if len(run) <= max_consecutive:
            return
        span = f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0])
        findings.append(
            f"slides {span}: bottom red key-finding boxes appear on "
            f"{len(run)} consecutive slides; use them selectively "
            f"(maximum {max_consecutive} consecutive)"
        )

    for slide_no, shapes in slides:
        if has_bottom_key_finding(shapes):
            run.append(slide_no)
            continue
        flush()
        run = []
    flush()
    return findings


def check_chevron_clearance(shapes: list[Shape], min_gap: float) -> list[str]:
    findings = []
    full_width_chevrons = [
        shape
        for shape in shapes
        if shape.text.startswith("▸")
        and shape.x <= 0.7
        and shape.w >= 8.0
        and shape.y < 2.0
    ]
    for chevron in full_width_chevrons:
        min_y = chevron.bottom + min_gap
        for shape in shapes:
            if not is_top_figure_title_candidate(shape):
                continue
            if not (chevron.y < shape.y < min_y):
                continue
            findings.append(
                "slide "
                f"{shape.slide}: title/caption {shape.text!r} starts at y={shape.y:.2f}; "
                f"must be >= {min_y:.2f} after chevron {chevron.text!r}"
            )
    return findings


def is_top_figure_title_candidate(shape: Shape) -> bool:
    if shape.kind != "sp" or not shape.text:
        return False
    if shape.text.startswith("▸"):
        return False
    if shape.y < 1.2 or shape.y > 2.05:
        return False
    if shape.h > 0.38:
        return False
    if shape.text.endswith("/ 17") or shape.text.endswith(" / 17"):
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
