"""Run deterministic layout QA checks on a deepPPT deck.

This complements rendered visual review by failing on common structural issues
that are easy to miss in a contact sheet:

- duplicate or flat template rules
- red key-finding boxes on outline/agenda/table-of-contents slides
- runs of three or more slides with bottom red key-finding boxes
- bottom red key-finding boxes on more than one third of the deck
- figure/subfigure titles colliding with or sitting too close to full-width
  chevron headers
- objects outside the 16:9 slide canvas
- missing or displaced title-system components on standard content slides
- semantic card body text that cannot fit at its authored font size
- visible build/provenance labels

Usage:
    python scripts/qa_layout.py deck.pptx
    python scripts/qa_layout.py deck.pptx --min-chevron-gap 0.20
"""

from __future__ import annotations

import argparse
import math
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from extract_pptx_text import get_slide_order
from safe_zip import validate_members


EMU_PER_INCH = 914400
SLIDE_WIDTH = 13.333
SLIDE_HEIGHT = 7.5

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
    font_size: float | None = None
    paragraphs: tuple[str, ...] = ()
    margins: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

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

        order = get_slide_order(zf, allow_fallback=False)
        for slide_no, (slide_file, _hidden) in enumerate(order, start=1):
            name = f"ppt/slides/{slide_file}"
            parser = etree.XMLParser(resolve_entities=False, no_network=True)
            root = etree.fromstring(zf.read(name), parser=parser)
            shapes = extract_shapes(root, slide_no)
            slide_shapes.append((slide_no, shapes))
            findings.extend(check_forbidden_text(shapes))
            findings.extend(check_shape_bounds(shapes))
            findings.extend(check_template_rules(shapes, slide_no))
            findings.extend(check_title_system(shapes, slide_no))
            findings.extend(check_outline_slides(shapes, slide_no))
            findings.extend(check_chevron_clearance(shapes, min_chevron_gap))
            findings.extend(check_semantic_text_capacity(shapes))
    findings.extend(check_key_finding_frequency(slide_shapes))
    return findings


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
        paragraphs = tuple(
            "".join(paragraph.xpath(".//a:t/text()", namespaces=NS)).strip()
            for paragraph in elem.findall(".//a:p", NS)
            if "".join(paragraph.xpath(".//a:t/text()", namespaces=NS)).strip()
        )
        text = " ".join(paragraphs)
        font_sizes = [
            int(value) / 100
            for value in elem.xpath(
                ".//a:rPr/@sz | .//a:defRPr/@sz | .//a:endParaRPr/@sz",
                namespaces=NS,
            )
        ]
        body_pr = elem.find(".//a:bodyPr", NS)
        margins = (0.0, 0.0, 0.0, 0.0)
        if body_pr is not None:
            margins = tuple(
                emu_to_inch(body_pr.get(attribute))
                for attribute in ("lIns", "tIns", "rIns", "bIns")
            )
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
                font_size=max(font_sizes) if font_sizes else None,
                paragraphs=paragraphs,
                margins=margins,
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


def check_shape_bounds(shapes: list[Shape]) -> list[str]:
    findings = []
    tolerance = 0.02
    for shape in shapes:
        if (
            shape.x < -tolerance
            or shape.y < -tolerance
            or shape.right > SLIDE_WIDTH + tolerance
            or shape.bottom > SLIDE_HEIGHT + tolerance
        ):
            findings.append(
                f"slide {shape.slide}: object {shape.name or '<unnamed>'!r} lies outside "
                f"the 16:9 slide canvas at x={shape.x:.2f}, y={shape.y:.2f}, "
                f"right={shape.right:.2f}, bottom={shape.bottom:.2f}"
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
    else:
        ordered = sorted(segmented, key=lambda shape: (shape.y, shape.x))
        colors = [shape.fill for shape in ordered]
        luminance = [hex_luminance(color) for color in colors]
        if any(value is None for value in luminance):
            findings.append(
                f"slide {slide_no}: segmented template rule must use explicit RGB fills"
            )
        else:
            values = [value for value in luminance if value is not None]
            inversions = sum(
                current + 0.01 < previous
                for previous, current in zip(values, values[1:], strict=False)
            )
            if (
                len(set(colors)) < 24
                or values[0] > 0.45
                or values[-1] < 0.90
                or values[-1] - values[0] < 0.45
                or inversions > 2
            ):
                findings.append(
                    f"slide {slide_no}: segmented template rule must progress from "
                    "dark navy to near-white, not a flat or reversed line"
                )
        if max(shape.y for shape in ordered) - min(shape.y for shape in ordered) > 0.03:
            findings.append(
                f"slide {slide_no}: segmented template rule pieces are not horizontally aligned"
            )
        span = max(shape.right for shape in ordered) - min(shape.x for shape in ordered)
        if span < 11.5:
            findings.append(
                f"slide {slide_no}: segmented template rule spans only {span:.2f} inches"
            )
    if segmented and flat_rules:
        names = ", ".join(rule.name or "<unnamed>" for rule in flat_rules[:3])
        findings.append(
            f"slide {slide_no}: duplicate flat horizontal template rule visible ({names})"
        )
    return findings


def check_title_system(shapes: list[Shape], slide_no: int) -> list[str]:
    segmented = [
        shape for shape in shapes if shape.name.startswith("Segmented Template Rule")
    ]
    if not segmented or min(shape.y for shape in segmented) >= 1.25:
        return []

    findings = []
    primary = [shape for shape in shapes if shape.name == "DeepPPT Title Marker Primary"]
    if not primary:
        primary = [
            shape
            for shape in shapes
            if not shape.text
            and shape.fill == "1F3864"
            and 0.20 <= shape.x <= 0.55
            and 0.20 <= shape.y <= 0.65
            and 0.12 <= shape.w <= 0.25
            and 0.25 <= shape.h <= 0.65
        ]
    secondary = [shape for shape in shapes if shape.name == "DeepPPT Title Marker Secondary"]
    if not secondary:
        secondary = [
            shape
            for shape in shapes
            if not shape.text
            and shape.fill == "2E5EAA"
            and 0.50 <= shape.x <= 0.80
            and 0.20 <= shape.y <= 0.65
            and 0.04 <= shape.w <= 0.15
            and 0.25 <= shape.h <= 0.65
        ]
    titles = [shape for shape in shapes if shape.name == "DeepPPT Slide Title"]
    if not titles:
        titles = [
            shape
            for shape in shapes
            if shape.text
            and not shape.text.startswith("▸")
            and 0.75 <= shape.x <= 1.25
            and 0.10 <= shape.y <= 0.45
            and shape.w >= 8.0
            and shape.h >= 0.55
        ]

    if len(primary) != 1 or len(secondary) != 1:
        findings.append(
            f"slide {slide_no}: standard content slides require exactly two title markers"
        )
    if len(titles) != 1:
        findings.append(
            f"slide {slide_no}: standard content slides require one slide title"
        )
        return findings

    title = titles[0]
    if title.x < 0.75 or title.y < 0.0 or title.right > 13.20 or title.bottom > 1.12:
        findings.append(
            f"slide {slide_no}: slide title escapes its header region "
            f"(x={title.x:.2f}, y={title.y:.2f}, right={title.right:.2f}, "
            f"bottom={title.bottom:.2f})"
        )
    return findings


def check_semantic_text_capacity(shapes: list[Shape]) -> list[str]:
    findings = []
    for shape in card_body_shapes(shapes):
        if not shape.text or not shape.font_size:
            continue
        required = estimated_text_height(shape)
        if required > shape.h + 0.02:
            findings.append(
                f"slide {shape.slide}: card body {shape.text!r} needs about "
                f"{required:.2f} inches at {shape.font_size:g} pt but its text box is "
                f"only {shape.h:.2f} inches high; enlarge the box or shorten the text"
            )
    return findings


def card_body_shapes(shapes: list[Shape]) -> list[Shape]:
    bodies = [shape for shape in shapes if shape.name == "DeepPPT Card Body"]
    frames = [
        shape
        for shape in shapes
        if shape.kind == "sp"
        and not shape.text
        and shape.line in {"2E5EAA", "1F3864"}
        and shape.w >= 1.5
        and shape.h >= 0.8
    ]
    for shape in shapes:
        if not shape.text or shape in bodies:
            continue
        if any(
            shape.x >= frame.x - 0.02
            and shape.right <= frame.right + 0.02
            and shape.y >= frame.y + 0.42
            and shape.bottom <= frame.bottom + 0.02
            for frame in frames
        ):
            bodies.append(shape)
    return bodies


def estimated_text_height(shape: Shape) -> float:
    font_size = shape.font_size or 12.0
    left, top, right, bottom = shape.margins
    available_width_points = max(1.0, (shape.w - left - right) * 72)
    line_capacity = max(1.0, available_width_points / font_size)
    lines = 0
    for paragraph in shape.paragraphs or (shape.text,):
        visual_units = sum(character_width_units(char) for char in paragraph)
        lines += max(1, math.ceil(visual_units / line_capacity))
    return top + bottom + lines * font_size * 1.18 / 72


def character_width_units(character: str) -> float:
    if character.isspace():
        return 0.32
    if ord(character) >= 0x2E80:
        return 1.0
    if character in "MW@%&":
        return 0.90
    if character in "ilI1.,:;'|!":
        return 0.28
    if character.isupper():
        return 0.66
    return 0.52


def check_outline_slides(shapes: list[Shape], slide_no: int) -> list[str]:
    title_text = " ".join(shape.text for shape in shapes if shape.y < 1.2)
    folded_title = title_text.casefold()
    is_outline = any(
        marker in folded_title
        for marker in (
            "汇报提纲",
            "汇报大纲",
            "大纲",
            "目录",
            "outline",
            "agenda",
            "table of contents",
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
    total = sum(has_bottom_key_finding(shapes) for _, shapes in slides)
    limit = max(1, len(slides) // 3)
    if total > limit:
        findings.append(
            f"bottom red key-finding boxes appear on {total} of {len(slides)} slides; "
            f"use at most {limit} and reserve them for decision-worthy conclusions"
        )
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


def hex_luminance(color: str | None) -> float | None:
    if color is None or len(color) != 6:
        return None
    try:
        red, green, blue = (
            int(color[index : index + 2], 16) for index in (0, 2, 4)
        )
    except ValueError:
        return None
    return (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255


if __name__ == "__main__":
    raise SystemExit(main())
