"""Module 2: text, style and position extraction with PyMuPDF."""
from __future__ import annotations

import pymupdf

from models.schemas import DocumentContent, TextSpan
from modules.layout import join_spans
from modules.ocr_engine import recognize_page
from utils.security import sha256

MAX_SPANS = 20_000
# Keep text lying outside the page: it is exactly what we want to inspect.
_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_MEDIABOX_CLIP & ~pymupdf.TEXT_PRESERVE_IMAGES


def _page_spans(page: pymupdf.Page, number: int) -> list[TextSpan]:
    # Invisible render mode (3) is reported by the text trace.
    unpainted = [pymupdf.Rect(t["bbox"]) for t in page.get_texttrace() if t["type"] == 3]
    data = page.get_text("dict", clip=pymupdf.INFINITE_RECT(), flags=_FLAGS)
    spans: list[TextSpan] = []
    for b_index, block in enumerate(data.get("blocks", [])):
        for l_index, line in enumerate(block.get("lines", [])):
            for span in line.get("spans", []):
                if not span["text"].strip():
                    continue
                box = pymupdf.Rect(span["bbox"])
                center = (box.tl + box.br) / 2
                spans.append(
                    TextSpan(
                        text=span["text"],
                        page=number,
                        block=b_index,
                        line=l_index,
                        font=span.get("font", ""),
                        size=round(span.get("size", 0.0), 2),
                        color=f"#{span.get('color', 0):06x}",
                        opacity=round(span.get("alpha", 255) / 255, 3),
                        painted=not any(r.contains(center) for r in unpainted),
                        bbox=tuple(round(v, 2) for v in span["bbox"]),
                    )
                )
    return spans


def extract(filename: str, data: bytes, *, ocr_dpi: int = 200, ocr_languages: str = "eng+fra+ara") -> DocumentContent:
    """Extract a validated PDF. Everything stays in memory."""
    spans: list[TextSpan] = []
    scanned: list[int] = []
    truncated = False
    ocr_pages: list[int] = []
    ocr_warnings: list[str] = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        metadata = {k: str(v) for k, v in (doc.metadata or {}).items() if v}
        xmp = doc.get_xml_metadata()
        if xmp:
            metadata["xmp"] = xmp[:20_000]
        page_count = doc.page_count
        for number, page in enumerate(doc, start=1):
            page_spans = _page_spans(page, number)
            visible_chars = sum(
                len(s.text.strip()) for s in page_spans if s.painted and s.opacity > 0.1
            )
            page_area = abs(page.rect.get_area()) or 1
            image_area = sum(
                abs((pymupdf.Rect(i["bbox"]) & page.rect).get_area()) for i in page.get_image_info()
            )
            # A scan is a large image with little or no painted text (an OCR layer is unpainted).
            if image_area / page_area > 0.6 and visible_chars < 50:
                scanned.append(number)
                # An existing OCR text layer remains native evidence; do not duplicate it.
                if sum(len(s.text.strip()) for s in page_spans) < 50:
                    recognized, warnings = recognize_page(page, number, dpi=ocr_dpi, languages=ocr_languages)
                    page_spans.extend(recognized)
                    ocr_warnings.extend(warnings)
                    if recognized:
                        ocr_pages.append(number)
                else:
                    ocr_warnings.append(f"Page {number}: existing text layer used without OCR; image text may differ from the extracted layer.")
            spans.extend(page_spans)
            if len(spans) > MAX_SPANS:
                spans, truncated = spans[:MAX_SPANS], True
                break

    return DocumentContent(
        filename=filename,
        sha256=sha256(data),
        page_count=page_count,
        spans=spans,
        text=join_spans(spans),
        metadata=metadata,
        scanned_pages=scanned,
        is_scanned=bool(scanned) and len(scanned) == page_count,
        truncated=truncated,
        ocr_pages=ocr_pages,
        ocr_warnings=ocr_warnings,
    )
