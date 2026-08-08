"""Check the package structure and relationships of a deepPPT PPTX file.

This is a focused package checker, not an OOXML schema validator.  It verifies
ZIP safety and integrity, the core presentation parts, slide references, all
internal relationship targets, content-type override targets, and the package
issues corrected by ``normalize_pptx.py``.

Usage:
    python scripts/check_pptx.py deck.pptx
"""

from __future__ import annotations

import argparse
import posixpath
import re
import sys
import zipfile
from pathlib import Path
from types import EllipsisType
from urllib.parse import unquote, urlsplit
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree as ET

from safe_zip import validate_members


PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
PRESENTATION_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
TRANSITIONAL_DOCUMENT_REL_NS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
)
STRICT_DOCUMENT_REL_NS = "http://purl.oclc.org/ooxml/officeDocument/relationships"
DOCUMENT_REL_NAMESPACES = (
    TRANSITIONAL_DOCUMENT_REL_NS,
    STRICT_DOCUMENT_REL_NS,
)
OFFICE_DOCUMENT_RELATIONSHIP_TYPES = {
    f"{namespace}/officeDocument" for namespace in DOCUMENT_REL_NAMESPACES
}
SLIDE_RELATIONSHIP_TYPES = {
    f"{namespace}/slide" for namespace in DOCUMENT_REL_NAMESPACES
}
THEME_RELATIONSHIP_TYPES = {
    f"{namespace}/theme" for namespace in DOCUMENT_REL_NAMESPACES
}
WINDOWS_DRIVE_PATH = re.compile(r"^[A-Za-z]:[\\/]")
REQUIRED_PARTS = {
    "[Content_Types].xml",
    "_rels/.rels",
    "ppt/presentation.xml",
    "ppt/_rels/presentation.xml.rels",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", help="Input .pptx file")
    args = parser.parse_args()

    pptx = Path(args.pptx)
    if not pptx.is_file() or pptx.suffix.lower() != ".pptx":
        print(f"Error: invalid PowerPoint file: {pptx}", file=sys.stderr)
        return 2

    findings = check_pptx(pptx)
    if findings:
        print("deepPPT package check failed:")
        for finding in findings:
            print(f"- {finding}")
        return 1

    print("deepPPT package check passed")
    return 0


def check_pptx(pptx: Path) -> list[str]:
    """Return package findings.  An empty list means the focused checks pass."""

    findings: list[str] = []
    try:
        with zipfile.ZipFile(pptx, "r") as archive:
            validate_members(archive)
            members = {info.filename for info in archive.infolist() if not info.is_dir()}

            try:
                corrupt_member = archive.testzip()
            except (RuntimeError, zipfile.BadZipFile) as exc:
                findings.append(f"ZIP integrity check could not complete: {exc}")
            else:
                if corrupt_member:
                    findings.append(f"ZIP CRC mismatch: {corrupt_member}")

            for part in sorted(REQUIRED_PARTS - members):
                findings.append(f"missing required package part: {part}")

            inspect_content_types(archive, members, findings)
            relationships = inspect_relationship_parts(archive, members, findings)
            inspect_master_theme_ownership(relationships, findings)
            inspect_root_relationship(relationships.get("_rels/.rels", []), findings)
            inspect_presentation(archive, members, relationships, findings)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        findings.append(f"cannot inspect PPTX package: {exc}")

    return findings


def inspect_content_types(
    archive: zipfile.ZipFile,
    members: set[str],
    findings: list[str],
) -> None:
    """Verify that every OPC content-type override names an existing part."""

    name = "[Content_Types].xml"
    if name not in members:
        return
    try:
        root = ET.fromstring(archive.read(name))
    except (KeyError, ParseError) as exc:
        findings.append(f"invalid content-type XML in {name}: {exc}")
        return

    seen_parts: set[str] = set()
    for override in root.findall(f"{{{CONTENT_TYPES_NS}}}Override"):
        part_name = override.get("PartName", "")
        content_type = override.get("ContentType", "")
        if not content_type:
            findings.append(f"content-type override {part_name or '<unknown>'} has no type")
        resolved, error = resolve_content_type_part_name(part_name)
        if error:
            findings.append(f"invalid content-type override {part_name!r}: {error}")
            continue
        if resolved in seen_parts:
            findings.append(f"duplicate content-type override for /{resolved}")
        seen_parts.add(resolved)
        if resolved not in members:
            findings.append(f"missing content-type override target {resolved}")


def inspect_relationship_parts(
    archive: zipfile.ZipFile,
    members: set[str],
    findings: list[str],
) -> dict[str, list[dict[str, str]]]:
    """Parse relationship parts and verify every internal target exists."""

    parsed: dict[str, list[dict[str, str]]] = {}
    for rels_name in sorted(name for name in members if name.endswith(".rels")):
        try:
            root = ET.fromstring(archive.read(rels_name))
        except (KeyError, ParseError) as exc:
            findings.append(f"invalid relationship XML in {rels_name}: {exc}")
            continue

        source_part = relationship_source_part(rels_name)
        if source_part is ...:
            findings.append(f"relationship part is not in an _rels directory: {rels_name}")
            continue
        if source_part is not None and source_part not in members:
            findings.append(
                f"relationship part {rels_name} has no source part {source_part}"
            )

        records: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        for rel in root.findall(f"{{{PACKAGE_REL_NS}}}Relationship"):
            record = dict(rel.attrib)
            records.append(record)
            rel_id = record.get("Id", "")
            if not rel_id:
                findings.append(f"relationship without Id in {rels_name}")
            elif rel_id in seen_ids:
                findings.append(f"duplicate relationship Id {rel_id!r} in {rels_name}")
            seen_ids.add(rel_id)

            target = record.get("Target", "")
            if not target:
                findings.append(f"relationship {rel_id or '<unknown>'} has no Target in {rels_name}")
                continue
            if record.get("TargetMode", "").casefold() == "external":
                if external_target_exposes_local_path(target):
                    findings.append(
                        f"external relationship may expose a local path "
                        f"({rels_name}, {rel_id or '<unknown>'})"
                    )
                continue

            resolved, error = resolve_internal_target(source_part, target)
            if error:
                findings.append(
                    f"invalid internal target {target!r} in {rels_name}: {error}"
                )
            elif resolved not in members:
                findings.append(
                    f"missing internal relationship target {resolved} "
                    f"({rels_name}, {rel_id or '<unknown>'})"
                )
        parsed[rels_name] = records
    return parsed


def inspect_root_relationship(
    records: list[dict[str, str]],
    findings: list[str],
) -> None:
    """Require one internal officeDocument relationship to the presentation."""

    office_documents = [
        record
        for record in records
        if record.get("Type", "") in OFFICE_DOCUMENT_RELATIONSHIP_TYPES
    ]
    if not office_documents:
        findings.append("package root has no officeDocument relationship")
        return
    if len(office_documents) > 1:
        findings.append("package root has multiple officeDocument relationships")

    for record in office_documents:
        rel_id = record.get("Id", "<unknown>")
        if record.get("TargetMode", "").casefold() == "external":
            findings.append(f"root officeDocument relationship {rel_id} is external")
            continue
        target, error = resolve_internal_target(None, record.get("Target", ""))
        if error:
            findings.append(
                f"root officeDocument relationship {rel_id} has invalid target: {error}"
            )
        elif target != "ppt/presentation.xml":
            findings.append(
                f"root officeDocument relationship {rel_id} points to {target}, "
                "expected ppt/presentation.xml"
            )


def inspect_master_theme_ownership(
    relationships: dict[str, list[dict[str, str]]],
    findings: list[str],
) -> None:
    """Reject a notes master that reuses a slide master's theme part."""

    slide_themes = referenced_themes(relationships, "ppt/slideMasters/_rels/")
    notes_themes = referenced_themes(relationships, "ppt/notesMasters/_rels/")
    for theme in sorted(slide_themes & notes_themes):
        findings.append(
            f"notes master shares slide-master theme part {theme}; "
            "PowerPoint will repair the package"
        )


def referenced_themes(
    relationships: dict[str, list[dict[str, str]]],
    prefix: str,
) -> set[str]:
    themes: set[str] = set()
    for rels_name, records in relationships.items():
        if not rels_name.startswith(prefix):
            continue
        source_part = relationship_source_part(rels_name)
        if not isinstance(source_part, str):
            continue
        for record in records:
            if record.get("Type", "") not in THEME_RELATIONSHIP_TYPES:
                continue
            if record.get("TargetMode", "").casefold() == "external":
                continue
            resolved, error = resolve_internal_target(source_part, record.get("Target", ""))
            if error is None:
                themes.add(resolved)
    return themes


def inspect_presentation(
    archive: zipfile.ZipFile,
    members: set[str],
    relationships: dict[str, list[dict[str, str]]],
    findings: list[str],
) -> None:
    """Verify slide references and the notes-master/slide-list order."""

    presentation_name = "ppt/presentation.xml"
    if presentation_name not in members:
        return
    try:
        root = ET.fromstring(archive.read(presentation_name))
    except (KeyError, ParseError) as exc:
        findings.append(f"invalid presentation XML: {exc}")
        return

    children = list(root)
    notes_index = element_index(children, f"{{{PRESENTATION_NS}}}notesMasterIdLst")
    slides_index = element_index(children, f"{{{PRESENTATION_NS}}}sldIdLst")
    if notes_index is not None and slides_index is not None and notes_index > slides_index:
        findings.append("notesMasterIdLst must appear before sldIdLst in presentation.xml")

    rels_name = "ppt/_rels/presentation.xml.rels"
    records = relationships.get(rels_name, [])
    by_id = {record.get("Id", ""): record for record in records if record.get("Id")}
    slide_ids = root.findall(f".//{{{PRESENTATION_NS}}}sldId")
    if not slide_ids:
        findings.append("presentation.xml does not list any slides")
        return

    for index, slide_id in enumerate(slide_ids, start=1):
        rel_id = next(
            (
                slide_id.get(f"{{{namespace}}}id", "")
                for namespace in DOCUMENT_REL_NAMESPACES
                if slide_id.get(f"{{{namespace}}}id")
            ),
            "",
        )
        if not rel_id:
            findings.append(f"slide entry {index} has no relationship id")
            continue
        relationship = by_id.get(rel_id)
        if relationship is None:
            findings.append(f"slide entry {index} references missing relationship {rel_id}")
            continue
        if relationship.get("Type", "") not in SLIDE_RELATIONSHIP_TYPES:
            findings.append(f"slide entry {index} relationship {rel_id} is not a slide")
            continue
        if relationship.get("TargetMode", "").casefold() == "external":
            findings.append(f"slide entry {index} relationship {rel_id} is external")
            continue

        target, error = resolve_internal_target(presentation_name, relationship.get("Target", ""))
        if error:
            findings.append(f"slide entry {index} has invalid target: {error}")
        elif target not in members:
            findings.append(f"slide entry {index} target does not exist: {target}")


def relationship_source_part(rels_name: str) -> str | None | EllipsisType:
    """Map a relationship part name to its source package part."""

    if rels_name == "_rels/.rels":
        return None
    directory, filename = posixpath.split(rels_name)
    parent, marker = posixpath.split(directory)
    if marker != "_rels" or not filename.endswith(".rels"):
        return ...
    return posixpath.join(parent, filename.removesuffix(".rels"))


def resolve_internal_target(
    source_part: str | None,
    target: str,
) -> tuple[str, str | None]:
    """Resolve an OPC relationship target to a ZIP member name."""

    if "\\" in target:
        return "", "backslashes are not valid package separators"
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc:
        return "", "URI must use TargetMode=External"
    path = unquote(parsed.path)
    if not path:
        return "", "empty package path"

    if path.startswith("/"):
        resolved = posixpath.normpath(path.lstrip("/"))
    else:
        base = posixpath.dirname(source_part) if source_part else ""
        resolved = posixpath.normpath(posixpath.join(base, path))
    if resolved in {"", ".", ".."} or resolved.startswith("../"):
        return "", "target escapes the package root"
    return resolved, None


def resolve_content_type_part_name(part_name: str) -> tuple[str, str | None]:
    """Resolve an OPC Override PartName, which must be package-root absolute."""

    if not part_name.startswith("/"):
        return "", "PartName must start with /"
    parsed = urlsplit(part_name)
    if parsed.query or parsed.fragment:
        return "", "PartName must not contain a query or fragment"
    return resolve_internal_target(None, part_name)


def external_target_exposes_local_path(target: str) -> bool:
    """Identify external relationships that reveal local filesystem paths."""

    decoded = unquote(target.strip())
    if urlsplit(decoded).scheme.casefold() == "file":
        return True
    if WINDOWS_DRIVE_PATH.match(decoded):
        return True
    return decoded.startswith(("\\\\", "//"))


def element_index(elements: list[ET.Element], tag: str) -> int | None:
    return next((index for index, element in enumerate(elements) if element.tag == tag), None)


if __name__ == "__main__":
    raise SystemExit(main())
