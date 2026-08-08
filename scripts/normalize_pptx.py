"""Normalize known PptxGenJS package issues in a generated PPTX.

PptxGenJS 4.0.1 can place ``p:notesMasterIdLst`` after ``p:sldIdLst`` in
``ppt/presentation.xml```, and can leave content-type overrides for slide-master
parts that were not written.  PowerPoint repairs both cases on open.  This
command fixes them and rewrites the package atomically.  It is a no-op for
already conforming files.

Usage:
    python scripts/normalize_pptx.py deck.pptx
    python scripts/normalize_pptx.py input.pptx --output normalized.pptx
"""

from __future__ import annotations

import argparse
import os
import posixpath
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

from lxml import etree

from check_pptx import (
    PACKAGE_REL_NS,
    THEME_RELATIONSHIP_TYPES,
    relationship_source_part,
    resolve_content_type_part_name,
    resolve_internal_target,
)
from safe_zip import validate_members


PRESENTATION_XML = "ppt/presentation.xml"
CONTENT_TYPES_XML = "[Content_Types].xml"
PRESENTATION_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
THEME_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.theme+xml"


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
    print(f"PPTX package: {state} ({destination})")
    return 0


def normalize_package(source: Path, destination: Path) -> bool:
    temp_path: Path | None = None
    try:
        with zipfile.ZipFile(source, "r") as archive:
            validate_members(archive)
            members = {info.filename for info in archive.infolist() if not info.is_dir()}
            try:
                presentation_xml = archive.read(PRESENTATION_XML)
            except KeyError as exc:
                raise ValueError(f"missing {PRESENTATION_XML}") from exc
            try:
                content_types_xml = archive.read(CONTENT_TYPES_XML)
            except KeyError as exc:
                raise ValueError(f"missing {CONTENT_TYPES_XML}") from exc
            normalized_presentation, presentation_changed = normalize_presentation_xml(
                presentation_xml
            )
            normalized_content_types, content_types_changed = normalize_content_types_xml(
                content_types_xml, members
            )
            (
                theme_replacements,
                theme_additions,
                normalized_content_types,
                themes_changed,
            ) = normalize_notes_master_themes(
                archive,
                members,
                normalized_content_types,
            )
            changed = presentation_changed or content_types_changed or themes_changed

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
                    if info.filename == PRESENTATION_XML:
                        payload = normalized_presentation
                    elif info.filename == CONTENT_TYPES_XML:
                        payload = normalized_content_types
                    elif info.filename in theme_replacements:
                        payload = theme_replacements[info.filename]
                    else:
                        payload = archive.read(info)
                    output.writestr(info, payload)
                for name, payload in theme_additions.items():
                    output.writestr(name, payload)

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


def normalize_content_types_xml(xml: bytes, members: set[str]) -> tuple[bytes, bool]:
    """Remove overrides for package parts that do not exist."""

    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    root = etree.fromstring(xml, parser=parser)
    changed = False
    for override in list(root.findall(f"{{{CONTENT_TYPES_NS}}}Override")):
        resolved, error = resolve_content_type_part_name(override.get("PartName", ""))
        if error is None and resolved not in members:
            root.remove(override)
            changed = True
    if not changed:
        return xml, False
    return (
        etree.tostring(
            root,
            encoding="UTF-8",
            xml_declaration=True,
            standalone=True,
        ),
        True,
    )


def normalize_notes_master_themes(
    archive: zipfile.ZipFile,
    members: set[str],
    content_types_xml: bytes,
) -> tuple[dict[str, bytes], dict[str, bytes], bytes, bool]:
    """Give each notes master a theme part distinct from slide masters."""

    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    slide_themes = theme_targets_for_relationship_parts(
        archive, members, "ppt/slideMasters/_rels/", parser
    )
    replacements: dict[str, bytes] = {}
    additions: dict[str, bytes] = {}
    content_root = etree.fromstring(content_types_xml, parser=parser)
    known_members = set(members)

    notes_rels = sorted(
        name
        for name in members
        if name.startswith("ppt/notesMasters/_rels/") and name.endswith(".rels")
    )
    for rels_name in notes_rels:
        source_part = relationship_source_part(rels_name)
        if not isinstance(source_part, str):
            continue
        root = etree.fromstring(archive.read(rels_name), parser=parser)
        rels_changed = False
        for relationship in root.findall(f"{{{PACKAGE_REL_NS}}}Relationship"):
            if relationship.get("Type", "") not in THEME_RELATIONSHIP_TYPES:
                continue
            resolved, error = resolve_internal_target(
                source_part, relationship.get("Target", "")
            )
            if error is not None or resolved not in slide_themes or resolved not in members:
                continue
            new_theme = next_theme_part(known_members)
            known_members.add(new_theme)
            additions[new_theme] = archive.read(resolved)
            relationship.set(
                "Target",
                posixpath.relpath(new_theme, posixpath.dirname(source_part)),
            )
            add_content_type_override(content_root, new_theme)
            rels_changed = True
        if rels_changed:
            replacements[rels_name] = serialize_xml(root)

    if not additions:
        return {}, {}, content_types_xml, False
    return replacements, additions, serialize_xml(content_root), True


def theme_targets_for_relationship_parts(
    archive: zipfile.ZipFile,
    members: set[str],
    prefix: str,
    parser: etree.XMLParser,
) -> set[str]:
    targets: set[str] = set()
    for rels_name in sorted(
        name for name in members if name.startswith(prefix) and name.endswith(".rels")
    ):
        source_part = relationship_source_part(rels_name)
        if not isinstance(source_part, str):
            continue
        root = etree.fromstring(archive.read(rels_name), parser=parser)
        for relationship in root.findall(f"{{{PACKAGE_REL_NS}}}Relationship"):
            if relationship.get("Type", "") not in THEME_RELATIONSHIP_TYPES:
                continue
            resolved, error = resolve_internal_target(
                source_part, relationship.get("Target", "")
            )
            if error is None:
                targets.add(resolved)
    return targets


def next_theme_part(members: set[str]) -> str:
    index = 1
    while f"ppt/theme/theme{index}.xml" in members:
        index += 1
    return f"ppt/theme/theme{index}.xml"


def add_content_type_override(root: etree._Element, member: str) -> None:
    part_name = f"/{member}"
    for override in root.findall(f"{{{CONTENT_TYPES_NS}}}Override"):
        if override.get("PartName") == part_name:
            return
    override = etree.Element(f"{{{CONTENT_TYPES_NS}}}Override")
    override.set("PartName", part_name)
    override.set("ContentType", THEME_CONTENT_TYPE)
    root.append(override)


def serialize_xml(root: etree._Element) -> bytes:
    return etree.tostring(
        root,
        encoding="UTF-8",
        xml_declaration=True,
        standalone=True,
    )


if __name__ == "__main__":
    raise SystemExit(main())
