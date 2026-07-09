"""Normalize known PptxGenJS package-order issues in a generated PPTX.

PptxGenJS 4.0.1 can place ``p:notesMasterIdLst`` after ``p:sldIdLst`` in
``ppt/presentation.xml``.  PowerPoint expects the notes-master list first.
This command moves that element before the slide list and rewrites the package
atomically.  It is a no-op for already conforming files.

Usage:
    python scripts/normalize_pptx.py deck.pptx
    python scripts/normalize_pptx.py input.pptx --output normalized.pptx
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

from lxml import etree

from safe_zip import validate_members


PRESENTATION_XML = "ppt/presentation.xml"
PRESENTATION_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", help="Input .pptx file")
    parser.add_argument("--output", help="Output .pptx (default: normalize in place)")
    args = parser.parse_args()

    source = Path(args.pptx).resolve()
    destination = Path(args.output).resolve() if args.output else source
    if not source.is_file() or source.suffix.lower() != ".pptx":
        print(f"Error: invalid PowerPoint file: {source}", file=sys.stderr)
        return 2
    if destination.suffix.lower() != ".pptx":
        print(f"Error: output must use the .pptx extension: {destination}", file=sys.stderr)
        return 2

    try:
        changed = normalize_package(source, destination)
    except (OSError, ValueError, zipfile.BadZipFile, etree.XMLSyntaxError) as exc:
        print(f"Error: failed to normalize PPTX: {exc}", file=sys.stderr)
        return 1

    state = "normalized" if changed else "already conforming"
    print(f"PPTX package order: {state} ({destination})")
    return 0


def normalize_package(source: Path, destination: Path) -> bool:
    temp_path: Path | None = None
    try:
        with zipfile.ZipFile(source, "r") as archive:
            validate_members(archive)
            try:
                presentation_xml = archive.read(PRESENTATION_XML)
            except KeyError as exc:
                raise ValueError(f"missing {PRESENTATION_XML}") from exc
            normalized_xml, changed = normalize_presentation_xml(presentation_xml)

            if not changed and source == destination:
                return False

            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                prefix=f".{destination.stem}-",
                suffix=".pptx",
                dir=destination.parent,
                delete=False,
            ) as temp_file:
                temp_path = Path(temp_file.name)

            with zipfile.ZipFile(temp_path, "w") as output:
                for info in archive.infolist():
                    payload = (
                        normalized_xml
                        if info.filename == PRESENTATION_XML
                        else archive.read(info)
                    )
                    output.writestr(info, payload)

        if temp_path is None:
            raise RuntimeError("normalizer did not create a temporary package")
        shutil.copystat(source, temp_path)
        os.replace(temp_path, destination)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)

    return changed


def normalize_presentation_xml(xml: bytes) -> tuple[bytes, bool]:
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    root = etree.fromstring(xml, parser=parser)
    notes_master = root.find(f"{{{PRESENTATION_NS}}}notesMasterIdLst")
    slide_list = root.find(f"{{{PRESENTATION_NS}}}sldIdLst")
    if notes_master is None or slide_list is None:
        return xml, False
    if root.index(notes_master) < root.index(slide_list):
        return xml, False

    root.remove(notes_master)
    root.insert(root.index(slide_list), notes_master)
    return (
        etree.tostring(
            root,
            encoding="UTF-8",
            xml_declaration=True,
            standalone=True,
        ),
        True,
    )


if __name__ == "__main__":
    raise SystemExit(main())
