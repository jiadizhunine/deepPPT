"""Extract ordered slide text from a PPTX using only the Python standard library.

Usage:
    python scripts/extract_pptx_text.py deck.pptx
    python scripts/extract_pptx_text.py deck.pptx --format tsv > deck-text.tsv
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

from defusedxml import ElementTree as ET

from check_pptx import PACKAGE_REL_NS, resolve_internal_target
from safe_zip import validate_members


NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}

TRANSITIONAL_DOCUMENT_REL_NS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
)
STRICT_DOCUMENT_REL_NS = "http://purl.oclc.org/ooxml/officeDocument/relationships"
DOCUMENT_REL_NAMESPACES = (
    TRANSITIONAL_DOCUMENT_REL_NS,
    STRICT_DOCUMENT_REL_NS,
)
SLIDE_RELATIONSHIP_TYPES = {
    f"{namespace}/slide" for namespace in DOCUMENT_REL_NAMESPACES
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", help="Input .pptx file")
    parser.add_argument(
        "--format",
        choices=("text", "tsv"),
        default="text",
        help="Output format (default: text)",
    )
    args = parser.parse_args()

    pptx_path = Path(args.pptx)
    if not pptx_path.exists() or pptx_path.suffix.lower() != ".pptx":
        print(f"Error: invalid PowerPoint file: {pptx_path}", file=sys.stderr)
        return 2

    try:
        slides = extract_slides(pptx_path)
    except Exception as exc:
        print(f"Error: failed to extract text: {exc}", file=sys.stderr)
        return 1

    if args.format == "tsv":
        print("slide_index\tslide_file\thidden\ttext")
        for idx, slide in enumerate(slides, start=1):
            text = " | ".join(slide["paragraphs"])
            text = text.replace("\t", " ").replace("\n", " ")
            print(f"{idx}\t{slide['name']}\t{slide['hidden']}\t{text}")
    else:
        for idx, slide in enumerate(slides, start=1):
            hidden = " hidden" if slide["hidden"] else ""
            print(f"# Slide {idx}: {slide['name']}{hidden}")
            for para in slide["paragraphs"]:
                print(para)
            print()

    return 0


def extract_slides(pptx_path: Path) -> list[dict]:
    with zipfile.ZipFile(pptx_path, "r") as zf:
        validate_members(zf)
        order = get_slide_order(zf)
        slides = []
        for slide_name, hidden in order:
            xml = zf.read(f"ppt/slides/{slide_name}")
            slides.append(
                {
                    "name": slide_name,
                    "hidden": hidden,
                    "paragraphs": extract_slide_paragraphs(xml),
                }
            )
        return slides


def get_slide_order(
    zf: zipfile.ZipFile, *, allow_fallback: bool = True
) -> list[tuple[str, bool]]:
    pres_root = ET.fromstring(zf.read("ppt/presentation.xml"))
    declared_order: list[tuple[str, bool]] = []
    unresolved: list[str] = []
    for sld_id in pres_root.iter():
        if local_name(sld_id.tag) != "sldId":
            continue
        rid = relationship_id(sld_id)
        if not rid:
            unresolved.append("<missing r:id>")
            continue
        hidden = sld_id.attrib.get("show", "1").casefold() in {"0", "false", "off"}
        declared_order.append((rid, hidden))

    referenced_ids = {rid for rid, _hidden in declared_order}
    relationships_by_id: dict[str, list[dict[str, str]]] = {}
    rels_root = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
    for rel in rels_root.iter():
        if rel.tag != f"{{{PACKAGE_REL_NS}}}Relationship":
            continue
        rid = rel.attrib.get("Id", "")
        if rid in referenced_ids:
            relationships_by_id.setdefault(rid, []).append(dict(rel.attrib))

    members = set(zf.namelist())
    order: list[tuple[str, bool]] = []
    invalid: list[str] = []
    for rid, hidden in declared_order:
        relationships = relationships_by_id.get(rid, [])
        if not relationships:
            unresolved.append(rid)
            continue
        if len(relationships) > 1:
            invalid.append(f"{rid} (duplicate relationship Id)")
            continue

        relationship = relationships[0]
        if relationship.get("Type", "") not in SLIDE_RELATIONSHIP_TYPES:
            invalid.append(f"{rid} (relationship is not a slide)")
            continue
        if relationship.get("TargetMode", "").casefold() == "external":
            invalid.append(f"{rid} (slide relationship is external)")
            continue
        target = relationship.get("Target", "")
        if not target:
            invalid.append(f"{rid} (slide relationship has no Target)")
            continue
        try:
            slide_file = normalize_slide_target(target)
        except ValueError as exc:
            invalid.append(f"{rid} ({exc})")
            continue
        if f"ppt/slides/{slide_file}" not in members:
            invalid.append(f"{rid} (slide target does not exist: {target})")
            continue
        order.append((slide_file, hidden))

    if order and not unresolved and not invalid:
        return order

    if unresolved:
        refs = ", ".join(unresolved)
        raise ValueError(
            f"presentation order references missing slide relationships: {refs}"
        )
    if invalid:
        details = "; ".join(invalid)
        raise ValueError(
            f"presentation order has invalid slide relationships: {details}"
        )

    slide_files = [
        name.removeprefix("ppt/slides/")
        for name in zf.namelist()
        if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
    ]
    if not slide_files:
        return []
    if not allow_fallback:
        raise ValueError("presentation.xml does not define a usable slide order")

    # Text extraction can inspect legacy decks with no declared order, but it
    # never silently replaces a declared invalid order with package-number order.
    return [(name, False) for name in sorted(slide_files, key=slide_sort_key)]


def relationship_id(elem: ET.Element) -> str | None:
    for namespace in DOCUMENT_REL_NAMESPACES:
        rid = elem.attrib.get(f"{{{namespace}}}id")
        if rid:
            return rid
    return None


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def normalize_slide_target(target: str) -> str:
    resolved, error = resolve_internal_target("ppt/presentation.xml", target)
    if error:
        raise ValueError(f"invalid slide relationship target {target!r}: {error}")
    prefix = "ppt/slides/"
    if not resolved.startswith(prefix):
        raise ValueError(
            f"slide relationship target {target!r} resolves outside {prefix}: {resolved}"
        )
    return resolved.removeprefix(prefix)


def extract_slide_paragraphs(xml: bytes) -> list[str]:
    root = ET.fromstring(xml)
    paragraphs = []
    for para in root.findall(".//a:p", NS):
        parts = []
        for elem in para.iter():
            if elem.tag == f"{{{NS['a']}}}t" and elem.text:
                parts.append(elem.text)
            elif elem.tag == f"{{{NS['a']}}}br":
                parts.append("\n")
        text = "".join(parts)
        text = "\n".join(line.strip() for line in text.splitlines())
        text = re.sub(r"[ \t]+", " ", text).strip()
        if text:
            paragraphs.append(text)
    return paragraphs


def slide_sort_key(name: str) -> int:
    match = re.search(r"(\d+)", name)
    return int(match.group(1)) if match else 0


if __name__ == "__main__":
    raise SystemExit(main())
