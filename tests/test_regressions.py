from __future__ import annotations

import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from check_pptx import (  # noqa: E402
    PACKAGE_REL_NS,
    STRICT_DOCUMENT_REL_NS,
    TRANSITIONAL_DOCUMENT_REL_NS,
    check_pptx,
)
from extract_pptx_text import extract_slides, normalize_slide_target  # noqa: E402
from normalize_pptx import normalize_package  # noqa: E402
from qa_layout import (  # noqa: E402
    Shape,
    check_deck,
    check_forbidden_text,
    check_key_finding_frequency,
    check_outline_slides,
    check_semantic_text_capacity,
    check_shape_bounds,
    check_template_rules,
    check_title_system,
)
from safe_zip import ArchiveLimits, safe_extractall, validate_members  # noqa: E402


CONTENT_TYPES = b"""<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>
"""
ROOT_RELS = b"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    Target="ppt/presentation.xml"/>
</Relationships>
"""
SLIDE = b"""<?xml version="1.0" encoding="UTF-8"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>
"""


def presentation_xml(
    notes_after_slides: bool = False,
    relationship_namespace: str = TRANSITIONAL_DOCUMENT_REL_NS,
) -> bytes:
    notes = "<p:notesMasterIdLst/>"
    slides = '<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>'
    children = slides + notes if notes_after_slides else notes + slides
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<p:presentation
  xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
  xmlns:r="{relationship_namespace}">
  {children}
</p:presentation>
""".encode()


def presentation_rels(
    extra: str = "",
    slide_type: str = f"{TRANSITIONAL_DOCUMENT_REL_NS}/slide",
    slide_target: str = "slides/slide1.xml",
) -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1"
    Type="{slide_type}"
    Target="{slide_target}"/>
  {extra}
</Relationships>
""".encode()


def write_minimal_pptx(
    path: Path,
    *,
    notes_after_slides: bool = False,
    extra_relationship: str = "",
    root_relationships: bytes = ROOT_RELS,
    presentation: bytes | None = None,
    slide_relationship_type: str = f"{TRANSITIONAL_DOCUMENT_REL_NS}/slide",
    slide_target: str = "slides/slide1.xml",
    content_types: bytes = CONTENT_TYPES,
) -> None:
    members = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_relationships,
        "ppt/presentation.xml": presentation or presentation_xml(notes_after_slides),
        "ppt/_rels/presentation.xml.rels": presentation_rels(
            extra_relationship,
            slide_relationship_type,
            slide_target,
        ),
        "ppt/slides/slide1.xml": SLIDE,
    }
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)


def qa_slide_xml(has_key_finding: bool) -> bytes:
    key_finding = ""
    if has_key_finding:
        key_finding = """
      <p:sp>
        <p:nvSpPr>
          <p:cNvPr id="1" name="Bottom key-finding"/>
          <p:cNvSpPr/>
          <p:nvPr/>
        </p:nvSpPr>
        <p:spPr>
          <a:xfrm>
            <a:off x="457200" y="5989320"/>
            <a:ext cx="10972800" cy="594360"/>
          </a:xfrm>
          <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
          <a:ln><a:solidFill><a:srgbClr val="C00000"/></a:solidFill></a:ln>
        </p:spPr>
      </p:sp>
"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
       xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:cSld><p:spTree>{key_finding}</p:spTree></p:cSld>
</p:sld>
""".encode()


def write_reordered_qa_pptx(
    path: Path,
    *,
    key_findings_by_file: tuple[bool, ...],
    presentation_order: tuple[int, ...],
    relationship_namespace: str = TRANSITIONAL_DOCUMENT_REL_NS,
    slide_target_template: str = "slides/slide{slide_file}.xml",
    slide_relationship_type: str | None = None,
    slide_target_mode: str | None = None,
    extra_relationships: str = "",
    extra_members: dict[str, bytes] | None = None,
) -> None:
    slide_ids = "".join(
        f'<p:sldId id="{255 + index}" r:id="rId{slide_file}"/>'
        for index, slide_file in enumerate(presentation_order, start=1)
    )
    presentation = f"""<?xml version="1.0" encoding="UTF-8"?>
<p:presentation
  xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
  xmlns:r="{relationship_namespace}">
  <p:sldIdLst>{slide_ids}</p:sldIdLst>
</p:presentation>
""".encode()
    relationship_type = slide_relationship_type or f"{relationship_namespace}/slide"
    target_mode = f' TargetMode="{slide_target_mode}"' if slide_target_mode else ""
    relationships = "".join(
        f"""
  <Relationship Id="rId{slide_file}"
    Type="{relationship_type}"
    Target="{slide_target_template.format(slide_file=slide_file)}"{target_mode}/>
"""
        for slide_file in range(1, len(key_findings_by_file) + 1)
    )
    presentation_relationships = f"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
{relationships}
{extra_relationships}
</Relationships>
""".encode()
    members = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": ROOT_RELS,
        "ppt/presentation.xml": presentation,
        "ppt/_rels/presentation.xml.rels": presentation_relationships,
    }
    members.update(
        {
            f"ppt/slides/slide{index}.xml": qa_slide_xml(has_key_finding)
            for index, has_key_finding in enumerate(key_findings_by_file, start=1)
        }
    )
    members.update(extra_members or {})
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)


def write_shared_master_theme_pptx(path: Path) -> None:
    write_minimal_pptx(path)
    theme_relationship = f"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="{PACKAGE_REL_NS}">
  <Relationship Id="rId1"
    Type="{TRANSITIONAL_DOCUMENT_REL_NS}/theme"
    Target="../theme/theme1.xml"/>
</Relationships>
""".encode()
    extra_members = {
        "ppt/slideMasters/slideMaster1.xml": b"<master/>",
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": theme_relationship,
        "ppt/notesMasters/notesMaster1.xml": b"<notesMaster/>",
        "ppt/notesMasters/_rels/notesMaster1.xml.rels": theme_relationship,
        "ppt/theme/theme1.xml": b"<theme/>",
    }
    rewritten = path.with_name(f"{path.stem}-with-theme.pptx")
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(rewritten, "w") as target:
        for info in source.infolist():
            target.writestr(info, source.read(info))
        for name, payload in extra_members.items():
            target.writestr(name, payload)
    rewritten.replace(path)


class SafeZipTests(unittest.TestCase):
    def test_default_limits_are_bounded_for_presentation_packages(self) -> None:
        self.assertEqual(ArchiveLimits().max_members, 5_000)
        self.assertEqual(ArchiveLimits().max_member_size, 256 * 1024 * 1024)
        self.assertEqual(ArchiveLimits().max_total_size, 1024 * 1024 * 1024)

    def test_enforces_member_count_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "many.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("one.txt", "1")
                archive.writestr("two.txt", "2")
            limits = ArchiveLimits(max_members=1, max_member_size=10, max_total_size=10)
            with zipfile.ZipFile(archive_path) as archive:
                with self.assertRaisesRegex(ValueError, "members"):
                    validate_members(archive, limits)

    def test_enforces_per_member_size_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "large-member.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("large.bin", b"a" * 6)
            limits = ArchiveLimits(max_members=10, max_member_size=5, max_total_size=10)
            with zipfile.ZipFile(archive_path) as archive:
                with self.assertRaisesRegex(ValueError, "per-member limit"):
                    validate_members(archive, limits)

    def test_rejects_parent_traversal_before_extraction(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "unsafe.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("../escape.txt", "no")
            with zipfile.ZipFile(archive_path) as archive:
                with self.assertRaisesRegex(ValueError, "unsafe archive member"):
                    safe_extractall(archive, Path(temp) / "out")
            self.assertFalse((Path(temp) / "escape.txt").exists())

    def test_rejects_windows_drive_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "unsafe.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("C:relative.txt", "no")
            with zipfile.ZipFile(archive_path) as archive:
                with self.assertRaisesRegex(ValueError, "unsafe archive member"):
                    validate_members(archive)

    def test_rejects_symbolic_links(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "unsafe.zip"
            link = zipfile.ZipInfo("link")
            link.create_system = 3
            link.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr(link, "target")
            with zipfile.ZipFile(archive_path) as archive:
                with self.assertRaisesRegex(ValueError, "Symbolic|symbolic"):
                    validate_members(archive)

    def test_enforces_total_uncompressed_size(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "large.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("one.bin", b"a" * 6)
                archive.writestr("two.bin", b"b" * 6)
            limits = ArchiveLimits(max_members=10, max_member_size=10, max_total_size=10)
            with zipfile.ZipFile(archive_path) as archive:
                with self.assertRaisesRegex(ValueError, "expands"):
                    validate_members(archive, limits)


class PackageCheckerTests(unittest.TestCase):
    def test_accepts_minimal_package(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "valid.pptx"
            write_minimal_pptx(path)
            self.assertEqual(check_pptx(path), [])

    def test_accepts_strict_ooxml_relationship_types(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "strict.pptx"
            strict_root = ROOT_RELS.replace(
                TRANSITIONAL_DOCUMENT_REL_NS.encode(),
                STRICT_DOCUMENT_REL_NS.encode(),
            )
            write_minimal_pptx(
                path,
                root_relationships=strict_root,
                presentation=presentation_xml(
                    relationship_namespace=STRICT_DOCUMENT_REL_NS
                ),
                slide_relationship_type=f"{STRICT_DOCUMENT_REL_NS}/slide",
            )
            self.assertEqual(check_pptx(path), [])

    def test_accepts_root_absolute_slide_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "root-absolute.pptx"
            write_minimal_pptx(
                path,
                slide_target="/ppt/slides/slide1.xml",
            )
            self.assertEqual(check_pptx(path), [])

    def test_rejects_missing_required_part(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "missing.pptx"
            write_minimal_pptx(path)
            rewritten = Path(temp) / "rewritten.pptx"
            with zipfile.ZipFile(path) as source, zipfile.ZipFile(rewritten, "w") as target:
                for info in source.infolist():
                    if info.filename != "[Content_Types].xml":
                        target.writestr(info, source.read(info))
            findings = check_pptx(rewritten)
            self.assertTrue(any("[Content_Types].xml" in item for item in findings))

    def test_rejects_missing_content_type_override_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "dangling-content-type.pptx"
            content_types = b"""<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Override PartName="/ppt/slides/missing.xml"
    ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
</Types>
"""
            write_minimal_pptx(path, content_types=content_types)
            findings = check_pptx(path)
            self.assertTrue(
                any("missing content-type override target" in item for item in findings)
            )

    def test_rejects_notes_master_sharing_slide_master_theme(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "shared-master-theme.pptx"
            write_shared_master_theme_pptx(path)
            findings = check_pptx(path)
            self.assertTrue(any("shares slide-master theme" in item for item in findings))

    def test_rejects_missing_internal_relationship_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "missing-target.pptx"
            write_minimal_pptx(
                path,
                extra_relationship="""
<Relationship Id="rId2"
 Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme"
 Target="theme/missing.xml"/>
""",
            )
            findings = check_pptx(path)
            self.assertTrue(any("missing internal relationship target" in item for item in findings))

    def test_rejects_missing_slide_relationship(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "missing-slide-relationship.pptx"
            missing_id = presentation_xml().replace(b'r:id="rId1"', b'r:id="rId9"')
            write_minimal_pptx(path, presentation=missing_id)
            findings = check_pptx(path)
            self.assertTrue(any("missing relationship rId9" in item for item in findings))

    def test_rejects_missing_root_office_document_relationship(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "no-office-document.pptx"
            empty_root = b"""<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>
"""
            write_minimal_pptx(path, root_relationships=empty_root)
            findings = check_pptx(path)
            self.assertTrue(any("no officeDocument relationship" in item for item in findings))

    def test_rejects_wrong_root_relationship_type(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wrong-root-type.pptx"
            wrong_type = ROOT_RELS.replace(b"/officeDocument\"", b"/core-properties\"")
            write_minimal_pptx(path, root_relationships=wrong_type)
            findings = check_pptx(path)
            self.assertTrue(any("no officeDocument relationship" in item for item in findings))

    def test_rejects_lookalike_root_relationship_namespace(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "lookalike-root-type.pptx"
            lookalike = ROOT_RELS.replace(
                f"{TRANSITIONAL_DOCUMENT_REL_NS}/officeDocument".encode(),
                b"https://example.invalid/officeDocument",
            )
            write_minimal_pptx(path, root_relationships=lookalike)
            findings = check_pptx(path)
            self.assertTrue(any("no officeDocument relationship" in item for item in findings))

    def test_rejects_lookalike_slide_relationship_namespace(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "lookalike-slide-type.pptx"
            write_minimal_pptx(
                path,
                slide_relationship_type="https://example.invalid/slide",
            )
            findings = check_pptx(path)
            self.assertTrue(any("is not a slide" in item for item in findings))

    def test_rejects_wrong_root_office_document_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wrong-root-target.pptx"
            wrong_target = ROOT_RELS.replace(
                b'Target="ppt/presentation.xml"',
                b'Target="ppt/slides/slide1.xml"',
            )
            write_minimal_pptx(path, root_relationships=wrong_target)
            findings = check_pptx(path)
            self.assertTrue(any("expected ppt/presentation.xml" in item for item in findings))

    def test_skips_external_relationship_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "external.pptx"
            write_minimal_pptx(
                path,
                extra_relationship="""
<Relationship Id="rId2"
 Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
 Target="https://example.org/" TargetMode="External"/>
""",
            )
            self.assertEqual(check_pptx(path), [])

    def test_flags_external_file_relationship(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "local-file-link.pptx"
            write_minimal_pptx(
                path,
                extra_relationship="""
<Relationship Id="rId2"
 Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
 Target="file:///home/example/private.csv" TargetMode="External"/>
""",
            )
            findings = check_pptx(path)
            self.assertTrue(any("may expose a local path" in item for item in findings))

    def test_flags_external_windows_drive_relationship(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "windows-file-link.pptx"
            write_minimal_pptx(
                path,
                extra_relationship=r"""
<Relationship Id="rId2"
 Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
 Target="C:\Users\example\private.csv" TargetMode="External"/>
""",
            )
            findings = check_pptx(path)
            self.assertTrue(any("may expose a local path" in item for item in findings))

    def test_flags_external_unc_relationship(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "unc-file-link.pptx"
            write_minimal_pptx(
                path,
                extra_relationship=r"""
<Relationship Id="rId2"
 Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
 Target="\\server\share\private.csv" TargetMode="External"/>
""",
            )
            findings = check_pptx(path)
            self.assertTrue(any("may expose a local path" in item for item in findings))

    def test_rejects_notes_master_after_slide_list(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "wrong-order.pptx"
            write_minimal_pptx(path, notes_after_slides=True)
            findings = check_pptx(path)
            self.assertTrue(any("notesMasterIdLst" in item for item in findings))

    def test_detects_crc_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "corrupt.pptx"
            write_minimal_pptx(path)
            payload = bytearray(path.read_bytes())
            marker = payload.find(b"<p:sld ")
            self.assertNotEqual(marker, -1)
            payload[marker + 1] ^= 1
            path.write_bytes(payload)
            findings = check_pptx(path)
            self.assertTrue(any("CRC" in item for item in findings))


class NormalizerTests(unittest.TestCase):
    def test_repairs_order_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "normalize.pptx"
            write_minimal_pptx(path, notes_after_slides=True)
            self.assertTrue(normalize_package(path, path))
            self.assertEqual(check_pptx(path), [])
            self.assertFalse(normalize_package(path, path))

    def test_removes_dangling_content_type_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "dangling-content-type.pptx"
            content_types = b"""<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Override PartName="/ppt/slides/missing.xml"
    ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
</Types>
"""
            write_minimal_pptx(path, content_types=content_types)
            self.assertTrue(normalize_package(path, path))
            self.assertEqual(check_pptx(path), [])
            self.assertFalse(normalize_package(path, path))

    def test_gives_notes_master_an_independent_theme(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "shared-master-theme.pptx"
            write_shared_master_theme_pptx(path)
            self.assertTrue(normalize_package(path, path))
            self.assertEqual(check_pptx(path), [])
            with zipfile.ZipFile(path) as archive:
                self.assertIn("ppt/theme/theme2.xml", archive.namelist())
                notes_rels = archive.read(
                    "ppt/notesMasters/_rels/notesMaster1.xml.rels"
                )
                self.assertIn(b"../theme/theme2.xml", notes_rels)
            self.assertFalse(normalize_package(path, path))


class LayoutQaTests(unittest.TestCase):
    @staticmethod
    def shape(
        name: str,
        text: str = "",
        *,
        x: float = 0.0,
        fill: str | None = None,
    ) -> Shape:
        return Shape(
            slide=1,
            kind="sp",
            name=name,
            text=text,
            x=x,
            y=1.1,
            w=0.2,
            h=0.02,
            fill=fill,
        )

    def test_accepts_sixty_segment_rule_pieces(self) -> None:
        shapes = self.template_rule_shapes()
        self.assertEqual(check_template_rules(shapes, 1), [])

    def test_rejects_flat_segmented_rule(self) -> None:
        findings = check_template_rules(self.template_rule_shapes(flat=True), 1)
        self.assertTrue(any("dark navy to near-white" in item for item in findings))

    @classmethod
    def template_rule_shapes(cls, *, flat: bool = False) -> list[Shape]:
        shapes = []
        for index in range(60):
            channel = 31 if flat else round(31 + (255 - 31) * index / 59)
            color = f"{channel:02X}{channel:02X}{channel:02X}"
            shapes.append(
                cls.shape(
                    f"Segmented Template Rule {index + 1:02d}",
                    x=index * 0.205,
                    fill=color,
                )
            )
        return shapes

    def test_rejects_missing_segmented_rule(self) -> None:
        findings = check_template_rules([], 1)
        self.assertTrue(any("missing segmented template rule" in item for item in findings))

    def test_forbidden_text_is_case_insensitive(self) -> None:
        findings = check_forbidden_text([self.shape("caption", "AI-GENERATED")])
        self.assertTrue(any("forbidden visible text" in item for item in findings))

    def test_rejects_shape_outside_slide_canvas(self) -> None:
        shape = self.shape("overflow", "outside")
        shape.x = 12.9
        shape.w = 0.6
        findings = check_shape_bounds([shape])
        self.assertTrue(any("outside the 16:9 slide canvas" in item for item in findings))

    def test_rejects_missing_title_markers(self) -> None:
        shapes = self.template_rule_shapes()
        shapes.append(
            Shape(
                slide=1,
                kind="sp",
                name="DeepPPT Slide Title",
                text="Title",
                x=0.95,
                y=0.25,
                w=11.9,
                h=0.85,
            )
        )
        findings = check_title_system(shapes, 1)
        self.assertTrue(any("exactly two title markers" in item for item in findings))

    def test_accepts_legacy_geometric_title_system(self) -> None:
        shapes = self.template_rule_shapes()
        shapes.extend(
            [
                Shape(
                    slide=1,
                    kind="sp",
                    name="Shape 0",
                    text="",
                    x=0.35,
                    y=0.40,
                    w=0.18,
                    h=0.42,
                    fill="1F3864",
                ),
                Shape(
                    slide=1,
                    kind="sp",
                    name="Shape 1",
                    text="",
                    x=0.62,
                    y=0.40,
                    w=0.08,
                    h=0.42,
                    fill="2E5EAA",
                ),
                Shape(
                    slide=1,
                    kind="sp",
                    name="Text 2",
                    text="Legacy title",
                    x=0.95,
                    y=0.25,
                    w=11.9,
                    h=0.85,
                ),
            ]
        )
        self.assertEqual(check_title_system(shapes, 1), [])

    def test_rejects_tight_semantic_card_body(self) -> None:
        shape = Shape(
            slide=4,
            kind="sp",
            name="DeepPPT Card Body",
            text="Two blue blocks and a bold black title with clean whitespace",
            x=3.63,
            y=2.60,
            w=1.99,
            h=0.60,
            font_size=15,
            paragraphs=(
                "Two blue blocks and a bold black title",
                "with clean whitespace",
            ),
        )
        findings = check_semantic_text_capacity([shape])
        self.assertTrue(any("enlarge the box or shorten the text" in item for item in findings))

    def test_accepts_readable_semantic_card_body(self) -> None:
        shape = Shape(
            slide=4,
            kind="sp",
            name="DeepPPT Card Body",
            text="Short body",
            x=3.63,
            y=2.60,
            w=1.99,
            h=0.85,
            font_size=13,
            paragraphs=("Short body",),
        )
        self.assertEqual(check_semantic_text_capacity([shape]), [])

    def test_outline_detection_is_case_insensitive(self) -> None:
        title = self.shape("title", "AGENDA")
        title.y = 0.4
        findings = check_outline_slides([title, self.bottom_key_finding(1)], 1)
        self.assertTrue(any("outline/agenda" in item for item in findings))

    @staticmethod
    def bottom_key_finding(slide: int) -> Shape:
        return Shape(
            slide=slide,
            kind="sp",
            name="Bottom key-finding",
            text="",
            x=0.5,
            y=6.55,
            w=12.333,
            h=0.65,
            line="C00000",
        )

    def test_rejects_three_consecutive_key_findings(self) -> None:
        slides = [
            (slide, [self.bottom_key_finding(slide)]) for slide in range(2, 5)
        ]
        findings = check_key_finding_frequency(slides)
        self.assertTrue(any("3 consecutive slides" in item for item in findings))

    def test_accepts_selective_key_findings(self) -> None:
        slides = [
            (2, [self.bottom_key_finding(2)]),
            (3, []),
            (4, [self.bottom_key_finding(4)]),
            (5, []),
            (6, []),
            (7, [self.bottom_key_finding(7)]),
            (8, []),
            (9, []),
            (10, []),
        ]
        self.assertEqual(check_key_finding_frequency(slides), [])

    def test_rejects_nonconsecutive_key_finding_overuse(self) -> None:
        slides = [
            (1, [self.bottom_key_finding(1)]),
            (2, []),
            (3, [self.bottom_key_finding(3)]),
            (4, []),
            (5, []),
        ]
        findings = check_key_finding_frequency(slides)
        self.assertTrue(any("appear on 2 of 5 slides" in item for item in findings))

    def test_uses_presentation_order_for_consecutive_key_findings(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "reordered.pptx"
            write_reordered_qa_pptx(
                path,
                key_findings_by_file=(True, False, True, True),
                presentation_order=(1, 3, 4, 2),
            )
            findings = check_deck(path, min_chevron_gap=0.20)
            self.assertTrue(
                any("slides 1-3" in item and "3 consecutive" in item for item in findings)
            )

    def test_supports_strict_relationship_namespace_in_presentation_order(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "strict-reordered.pptx"
            write_reordered_qa_pptx(
                path,
                key_findings_by_file=(True, True, True, False),
                presentation_order=(1, 4, 2, 3),
                relationship_namespace=STRICT_DOCUMENT_REL_NS,
            )
            findings = check_deck(path, min_chevron_gap=0.20)
            self.assertFalse(any("consecutive slides" in item for item in findings))

    def test_supports_root_absolute_targets_in_order_consumers(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "root-absolute-reordered.pptx"
            write_reordered_qa_pptx(
                path,
                key_findings_by_file=(True, False, True, True),
                presentation_order=(1, 3, 4, 2),
                slide_target_template="/ppt/slides/slide{slide_file}.xml",
            )

            slides = extract_slides(path)
            self.assertEqual(
                [slide["name"] for slide in slides],
                ["slide1.xml", "slide3.xml", "slide4.xml", "slide2.xml"],
            )
            findings = check_deck(path, min_chevron_gap=0.20)
            self.assertTrue(
                any("slides 1-3" in item and "3 consecutive" in item for item in findings)
            )

    def test_ignores_unreferenced_slide_relationships(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "orphan-relationship.pptx"
            write_reordered_qa_pptx(
                path,
                key_findings_by_file=(True, False, True, True),
                presentation_order=(1, 3, 4, 2),
                extra_relationships=f"""
  <Relationship Id="rId99"
    Type="{TRANSITIONAL_DOCUMENT_REL_NS}/slide"
    Target="/ppt/orphans/unused-slide.xml"/>
""",
                extra_members={"ppt/orphans/unused-slide.xml": SLIDE},
            )

            self.assertEqual(check_pptx(path), [])
            slides = extract_slides(path)
            self.assertEqual(
                [slide["name"] for slide in slides],
                ["slide1.xml", "slide3.xml", "slide4.xml", "slide2.xml"],
            )
            findings = check_deck(path, min_chevron_gap=0.20)
            self.assertTrue(
                any("slides 1-3" in item and "3 consecutive" in item for item in findings)
            )

    def test_rejects_slide_target_outside_slide_directory(self) -> None:
        with self.assertRaisesRegex(ValueError, "resolves outside ppt/slides/"):
            normalize_slide_target("/ppt/media/image1.png")

    def test_rejects_referenced_slide_target_outside_slide_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "referenced-outside-slides.pptx"
            write_reordered_qa_pptx(
                path,
                key_findings_by_file=(False,),
                presentation_order=(1,),
                slide_target_template="/ppt/media/slide{slide_file}.xml",
            )
            with self.assertRaisesRegex(
                ValueError,
                "invalid slide relationships: rId1 .*resolves outside ppt/slides/",
            ):
                check_deck(path, min_chevron_gap=0.20)
            with self.assertRaisesRegex(
                ValueError,
                "invalid slide relationships: rId1 .*resolves outside ppt/slides/",
            ):
                extract_slides(path)

    def test_rejects_other_invalid_referenced_relationships(self) -> None:
        cases = (
            (
                "duplicate",
                {
                    "extra_relationships": f"""
  <Relationship Id="rId1"
    Type="{TRANSITIONAL_DOCUMENT_REL_NS}/slide"
    Target="slides/slide1.xml"/>
"""
                },
                "duplicate relationship Id",
            ),
            (
                "wrong-type",
                {
                    "slide_relationship_type": (
                        f"{TRANSITIONAL_DOCUMENT_REL_NS}/theme"
                    )
                },
                "relationship is not a slide",
            ),
            (
                "external",
                {
                    "slide_target_template": "https://example.org/slide{slide_file}.xml",
                    "slide_target_mode": "External",
                },
                "slide relationship is external",
            ),
            (
                "empty-target",
                {"slide_target_template": ""},
                "slide relationship has no Target",
            ),
            (
                "missing-member",
                {"slide_target_template": "slides/missing{slide_file}.xml"},
                "slide target does not exist",
            ),
        )
        with tempfile.TemporaryDirectory() as temp:
            for name, overrides, expected in cases:
                with self.subTest(name=name):
                    path = Path(temp) / f"{name}.pptx"
                    write_reordered_qa_pptx(
                        path,
                        key_findings_by_file=(False,),
                        presentation_order=(1,),
                        **overrides,
                    )
                    with self.assertRaisesRegex(ValueError, expected):
                        check_deck(path, min_chevron_gap=0.20)

    def test_text_extraction_falls_back_only_when_order_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "no-declared-order.pptx"
            write_reordered_qa_pptx(
                path,
                key_findings_by_file=(False, False),
                presentation_order=(),
            )
            slides = extract_slides(path)
            self.assertEqual(
                [slide["name"] for slide in slides],
                ["slide1.xml", "slide2.xml"],
            )
            with self.assertRaisesRegex(ValueError, "does not define a usable slide order"):
                check_deck(path, min_chevron_gap=0.20)

    def test_rejects_unresolvable_presentation_order(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "broken-order.pptx"
            write_reordered_qa_pptx(
                path,
                key_findings_by_file=(True, False, True, True),
                presentation_order=(1, 9, 3, 4),
            )
            with self.assertRaisesRegex(ValueError, "missing slide relationships: rId9"):
                check_deck(path, min_chevron_gap=0.20)
            with self.assertRaisesRegex(ValueError, "missing slide relationships: rId9"):
                extract_slides(path)


if __name__ == "__main__":
    unittest.main()
