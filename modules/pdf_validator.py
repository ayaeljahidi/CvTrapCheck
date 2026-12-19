"""Module 1: upload validation. Never trusts the filename or extension alone."""
from __future__ import annotations

from dataclasses import dataclass

import pymupdf

from utils.security import sanitize_filename, sha256

# Keep MuPDF from writing details about untrusted files to stderr.
pymupdf.TOOLS.mupdf_display_errors(False)


@dataclass
class ValidationResult:
    filename: str
    ok: bool
    error: str = ""
    code: str = ""
    sha256: str = ""
    page_count: int = 0


def validate_pdf(
    name: str,
    data: bytes,
    *,
    max_file_mb: int = 5,
    max_pages: int = 10,
    seen_hashes: set[str] | None = None,
) -> ValidationResult:
    filename = sanitize_filename(name)

    def fail(code: str, error: str) -> ValidationResult:
        return ValidationResult(filename, False, error, code)

    if not filename.lower().endswith(".pdf"):
        return fail("extension", "Only .pdf files are accepted.")
    if not data:
        return fail("empty", "The file is empty.")
    if len(data) > max_file_mb * 1024 * 1024:
        return fail("size", f"The file exceeds the {max_file_mb} MB limit.")
    if b"%PDF-" not in data[:1024]:
        return fail("signature", "Missing PDF signature: this is not a PDF file.")

    digest = sha256(data)
    if seen_hashes is not None and digest in seen_hashes:
        return fail("duplicate", "Duplicate of a file already in this batch.")

    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                return fail("encrypted", "Password-protected PDF. Upload an unprotected copy.")
            pages = doc.page_count
            if pages == 0:
                return fail("corrupted", "The PDF has no readable page (corrupted or empty).")
            if pages > max_pages:
                return fail("pages", f"{pages} pages exceeds the {max_pages}-page limit.")
            has_content = False
            for page in doc:
                if page.get_text("text").strip() or page.get_images() or page.get_drawings() or page.first_annot:
                    has_content = True
                    break
            if not has_content and not doc[0].get_texttrace():
                return fail("empty", "Empty PDF: no text, image or drawing on any page.")
    except Exception:  # MuPDF raises several types on hostile input
        return fail("corrupted", "The PDF is corrupted or cannot be parsed.")

    if seen_hashes is not None:
        seen_hashes.add(digest)
    return ValidationResult(filename, True, sha256=digest, page_count=pages)
