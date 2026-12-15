"""Bounded, in-memory OCR for image-based PDF pages."""
from __future__ import annotations

import io

import pymupdf

from models.schemas import TextSpan


def recognize_page(page: pymupdf.Page, number: int, *, dpi: int = 200,
                   languages: str = "eng+fra+ara") -> tuple[list[TextSpan], list[str]]:
    """Return line spans in PDF coordinates and warnings; OCR output remains untrusted."""
    try:
        import pytesseract
        from PIL import Image

        available = set(pytesseract.get_languages(config=""))
        requested = [lang for lang in languages.split("+") if lang]
        selected = [lang for lang in requested if lang in available]
        missing = [lang for lang in requested if lang not in available]
        warnings = [f"Page {number}: OCR language packs unavailable: {', '.join(missing)}."] if missing else []
        if not selected:
            return [], warnings + [f"Page {number}: OCR could not run; no requested language pack is installed."]
        # Cap raster dimensions to avoid allocating enormous images for hostile PDFs.
        scale = min(dpi / 72, 3000 / max(page.rect.width, page.rect.height, 1))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False)
        image = Image.open(io.BytesIO(pix.tobytes("png")))
        data = pytesseract.image_to_data(image, lang="+".join(selected), output_type=pytesseract.Output.DICT, timeout=30)
        groups: dict[tuple[int, int, int], list[int]] = {}
        for i, word in enumerate(data["text"]):
            if word.strip():
                key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
                groups.setdefault(key, []).append(i)
        spans = []
        for line, indexes in enumerate(groups.values()):
            x0 = min(data["left"][i] for i in indexes)
            y0 = min(data["top"][i] for i in indexes)
            x1 = max(data["left"][i] + data["width"][i] for i in indexes)
            y1 = max(data["top"][i] + data["height"][i] for i in indexes)
            box = pymupdf.Rect(x0 / scale, y0 / scale, x1 / scale, y1 / scale) * page.derotation_matrix
            confidences = [float(data["conf"][i]) for i in indexes if float(data["conf"][i]) >= 0]
            spans.append(TextSpan(text=" ".join(data["text"][i].strip() for i in indexes), page=number,
                                  block=100000 + line, line=0, bbox=tuple(box), source="ocr",
                                  confidence=sum(confidences) / len(confidences) / 100 if confidences else None))
        if not spans:
            warnings.append(f"Page {number}: OCR returned no text; content may be missing from analysis.")
        return spans, warnings
    except Exception as exc:
        # Avoid leaking document data or local executable paths in diagnostics.
        return [], [f"Page {number}: OCR failed ({type(exc).__name__}); content may be missing from analysis. Check Tesseract installation and language packs."]
