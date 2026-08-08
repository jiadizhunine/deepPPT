"""Render PPTX previews with the best available local backend.

Backends:
  - PPTX to PDF: platform PowerPoint first on macOS/Windows, LibreOffice fallback
  - PDF to PNG: pdftoppm, or pypdfium2 + Pillow

Usage:
    python scripts/render_preview.py deck.pptx
    python scripts/render_preview.py deck.pptx --out preview
"""

from __future__ import annotations

import argparse
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from libreoffice_runtime import (
    find_libreoffice,
    libreoffice_environment,
    running_in_wsl,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", help="Input .pptx file")
    parser.add_argument(
        "--out",
        default=None,
        help="Output directory (default: <pptx-stem>-preview)",
    )
    parser.add_argument("--dpi", type=int, default=150, help="PNG render DPI")
    parser.add_argument("--cols", type=int, default=4, help="Contact sheet columns")
    args = parser.parse_args()

    pptx = Path(args.pptx).resolve()
    if not pptx.exists() or pptx.suffix.lower() != ".pptx":
        print(f"Error: invalid PowerPoint file: {pptx}", file=sys.stderr)
        return 2

    out_dir = Path(args.out or f"{pptx.stem}-preview").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{pptx.stem}.pdf"
    slides_dir = out_dir / "slides"
    slides_dir.mkdir(exist_ok=True)
    clear_previous_render(pdf_path, slides_dir)

    try:
        pdf_backend = convert_pptx_to_pdf(pptx, pdf_path)
        png_backend, slide_paths = render_pdf_to_pngs(pdf_path, slides_dir, args.dpi)
        sheet_path = build_contact_sheet(slide_paths, out_dir, args.cols)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"PPTX to PDF backend: {pdf_backend}")
    print(f"PDF to PNG backend: {png_backend}")
    print(f"PDF: {pdf_path}")
    print(f"Slides: {slides_dir}")
    if sheet_path:
        print(f"Contact sheet: {sheet_path}")
    else:
        print("Contact sheet: skipped (Pillow unavailable)")
    return 0


def convert_pptx_to_pdf(pptx: Path, pdf_path: Path) -> str:
    system = platform.system()
    if system == "Darwin":
        candidates = [
            ("macOS PowerPoint", _convert_with_macos_powerpoint),
            ("LibreOffice", _convert_with_libreoffice),
        ]
    elif system == "Windows":
        candidates = [
            ("Windows PowerPoint", _convert_with_windows_powerpoint),
            ("LibreOffice", _convert_with_libreoffice),
        ]
    elif running_in_wsl():
        candidates = [("WSL LibreOffice", _convert_with_libreoffice)]
    else:
        candidates = [("LibreOffice", _convert_with_libreoffice)]

    errors = []
    for name, fn in candidates:
        try:
            if fn(pptx, pdf_path):
                return name
        except Exception as exc:
            errors.append(f"{name}: {exc}")

    detail = "; ".join(errors) if errors else "no supported PPTX-to-PDF backend found"
    raise RuntimeError(
        "could not convert PPTX to PDF. Install LibreOffice, or use PowerPoint "
        "on native macOS/Windows. WSL uses its Linux LibreOffice installation "
        f"and does not automate Windows PowerPoint. Details: {detail}"
    )


def _convert_with_libreoffice(pptx: Path, pdf_path: Path) -> bool:
    executable = libreoffice_executable()
    if not executable:
        return False

    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    produced = pdf_path.parent / f"{pptx.stem}.pdf"
    produced.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="deepppt-libreoffice-") as profile:
        profile_uri = Path(profile).resolve().as_uri()
        result = subprocess.run(
            [
                str(executable),
                f"-env:UserInstallation={profile_uri}",
                "--headless",
                "--nologo",
                "--nodefault",
                "--nofirststartwizard",
                "--convert-to",
                "pdf:impress_pdf_Export",
                "--outdir",
                str(pdf_path.parent),
                str(pptx),
            ],
            capture_output=True,
            text=True,
            env=libreoffice_environment(),
            timeout=120,
        )
    if result.returncode != 0 or not produced.exists():
        raise RuntimeError((result.stderr or result.stdout or "conversion failed").strip())
    if produced != pdf_path:
        produced.replace(pdf_path)
    return True


def libreoffice_executable() -> Path | None:
    return find_libreoffice()


def _convert_with_macos_powerpoint(pptx: Path, pdf_path: Path) -> bool:
    if platform.system() != "Darwin":
        return False
    app_candidates = (
        Path("/Applications/Microsoft PowerPoint.app"),
        Path.home() / "Applications" / "Microsoft PowerPoint.app",
    )
    if not any(path.exists() for path in app_candidates) or not shutil.which("osascript"):
        return False
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.unlink(missing_ok=True)

    # Microsoft Office for Mac may prompt for access when AppleScript writes to
    # arbitrary folders. Write inside PowerPoint's own container first, then let
    # Python copy the exported PDF to the requested destination.
    sandbox_dir = (
        Path.home()
        / "Library"
        / "Containers"
        / "com.microsoft.Powerpoint"
        / "Data"
        / "tmp"
        / "deepPPT-preview"
    )
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    sandbox_id = f"{os.getpid()}-{uuid.uuid4().hex[:8]}"
    sandbox_pptx = sandbox_dir / f"{pptx.stem}-{sandbox_id}.pptx"
    sandbox_pdf = sandbox_dir / f"{pptx.stem}-{sandbox_id}.pdf"
    shutil.copy2(pptx, sandbox_pptx)

    script = '''
on run argv
    set inputPath to item 1 of argv
    set outputPath to item 2 of argv
    tell application "Microsoft PowerPoint"
        activate
        set presentationCountBeforeOpen to count of presentations
        open POSIX file inputPath
        repeat with attempt from 1 to 40
            if (count of presentations) > presentationCountBeforeOpen then exit repeat
            delay 0.25
        end repeat
        set presentationCountAfterOpen to count of presentations
        if presentationCountAfterOpen <= presentationCountBeforeOpen then
            error "PowerPoint did not finish opening the presentation"
        end if
        set openedPresentation to presentation presentationCountAfterOpen
        try
            save openedPresentation in POSIX file outputPath as save as PDF
        on error errorMessage number errorNumber
            close openedPresentation saving no
            error errorMessage number errorNumber
        end try
        close openedPresentation saving no
    end tell
end run
'''
    try:
        result = subprocess.run(
            ["osascript", "-", str(sandbox_pptx), str(sandbox_pdf)],
            input=script,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0 or not sandbox_pdf.exists():
            raise RuntimeError(
                (result.stderr or result.stdout or "conversion failed").strip()
            )
        shutil.copy2(sandbox_pdf, pdf_path)
        return True
    finally:
        sandbox_pptx.unlink(missing_ok=True)
        sandbox_pdf.unlink(missing_ok=True)


def _convert_with_windows_powerpoint(pptx: Path, pdf_path: Path) -> bool:
    if platform.system() != "Windows":
        return False
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        return False
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.unlink(missing_ok=True)

    command = f'''
$ErrorActionPreference = "Stop"
$inputPath = {quote_powershell(str(pptx))}
$outputPath = {quote_powershell(str(pdf_path))}
$pp = $null
$pres = $null
try {{
    $pp = New-Object -ComObject PowerPoint.Application
    $pres = $pp.Presentations.Open($inputPath, $true, $false, $false)
    $pres.SaveAs($outputPath, 32)
}} finally {{
    if ($pres -ne $null) {{
        try {{ $pres.Close() | Out-Null }} finally {{
            [System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($pres) | Out-Null
        }}
    }}
    if ($pp -ne $null) {{
        try {{ $pp.Quit() | Out-Null }} finally {{
            [System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($pp) | Out-Null
        }}
    }}
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}}
'''
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0 or not pdf_path.exists():
        raise RuntimeError((result.stderr or result.stdout or "conversion failed").strip())
    return True


def render_pdf_to_pngs(pdf_path: Path, slides_dir: Path, dpi: int) -> tuple[str, list[Path]]:
    if shutil.which("pdftoppm"):
        prefix = slides_dir / "slide"
        result = subprocess.run(
            ["pdftoppm", "-png", "-r", str(dpi), str(pdf_path), str(prefix)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        slide_paths = sorted(slides_dir.glob("slide-*.png"), key=slide_image_sort_key)
        if result.returncode != 0 or not slide_paths:
            raise RuntimeError((result.stderr or result.stdout or "pdftoppm failed").strip())
        return "pdftoppm", slide_paths

    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError(
            "could not render PDF pages to PNG. Install Poppler/pdftoppm, "
            "or install Python packages pypdfium2 and Pillow."
        ) from exc
    try:
        import PIL.Image  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "pypdfium2 is installed, but Pillow is missing; install Pillow or Poppler/pdftoppm."
        ) from exc

    slide_paths = []
    pdf = pdfium.PdfDocument(str(pdf_path))
    scale = dpi / 72
    for index in range(len(pdf)):
        image = pdf[index].render(scale=scale).to_pil()
        path = slides_dir / f"slide-{index + 1:02d}.png"
        image.save(path)
        slide_paths.append(path)
    return "pypdfium2", slide_paths


def build_contact_sheet(slide_paths: list[Path], out_dir: Path, cols: int) -> Path | None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    if not slide_paths:
        return None

    cols = max(1, min(cols, 6))
    thumb_w = 360
    pad = 18
    label_h = 34
    rows = math.ceil(len(slide_paths) / cols)
    with Image.open(slide_paths[0]) as first:
        thumb_h = int(thumb_w * first.height / first.width)

    sheet = Image.new(
        "RGB",
        (cols * thumb_w + (cols + 1) * pad, rows * (thumb_h + label_h) + (rows + 1) * pad),
        "white",
    )
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    for idx, path in enumerate(slide_paths):
        with Image.open(path) as img:
            img.thumbnail((thumb_w, thumb_h), Image.LANCZOS)
            x = pad + (idx % cols) * (thumb_w + pad)
            y = pad + (idx // cols) * (thumb_h + label_h + pad)
            sheet.paste(img, (x, y))
            draw.text((x, y + thumb_h + 6), f"Slide {idx + 1}", fill=(30, 30, 30), font=font)

    sheet_path = out_dir / "contact-sheet.png"
    sheet.save(sheet_path)
    return sheet_path


def clear_previous_render(pdf_path: Path, slides_dir: Path) -> None:
    pdf_path.unlink(missing_ok=True)
    for pattern in ("slide-*.png", "slide-*.jpg", "slide-*.jpeg"):
        for path in slides_dir.glob(pattern):
            path.unlink(missing_ok=True)


def slide_image_sort_key(path: Path) -> tuple[int, str]:
    match = re.search(r"(\d+)(?=\.[^.]+$)", path.name)
    return (int(match.group(1)) if match else 0, path.name)


def quote_powershell(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


if __name__ == "__main__":
    raise SystemExit(main())
