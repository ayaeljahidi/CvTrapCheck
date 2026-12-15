"""Module 3: visual hiding techniques, annotations and active content."""
from __future__ import annotations

import pymupdf

from models.enums import DetectionType, Severity
from models.schemas import DocumentContent, Finding, TextSpan
from modules import injection_detector
from modules.metadata_analyzer import analyze_metadata
from modules.unicode_analyzer import analyze_spans
from utils.helpers import excerpt, visualize_invisible

TINY_HARD = 2.0  # pt: unreadable at any normal zoom
TINY_SOFT = 4.0
CONTRAST_MIN = 1.15  # WCAG contrast ratio under which text is effectively invisible
CONTRAST_LOW = 1.6
_VISUAL = {
    DetectionType.WHITE_TEXT, DetectionType.TINY_TEXT, DetectionType.OFF_PAGE,
    DetectionType.TRANSPARENT, DetectionType.OCCLUDED,
}


def _luminance(rgb: tuple[float, float, float]) -> float:
    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: tuple, b: tuple) -> float:
    la, lb = _luminance(a), _luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _hex_rgb(color: str) -> tuple[float, float, float]:
    return tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))


class _PageRender:
    """Low-resolution render used to read the real background behind a span."""

    def __init__(self, page: pymupdf.Page):
        self.rect = page.rect
        self.pix = page.get_pixmap(dpi=72, colorspace=pymupdf.csRGB, alpha=False, annots=False)
        # Image coordinates follow the rotated page.
        self.matrix = page.rotation_matrix

    def background(self, bbox) -> tuple[float, float, float] | None:
        """Most frequent colour in and just around the box."""
        box = (pymupdf.Rect(bbox) * self.matrix + (-2, -2, 2, 2)) & pymupdf.Rect(0, 0, self.pix.width, self.pix.height)
        if box.is_empty:
            return None
        counts: dict[tuple, int] = {}
        x0, y0, x1, y1 = (int(v) for v in box)
        step_x, step_y = max(1, (x1 - x0) // 60), max(1, (y1 - y0) // 12)
        for y in range(y0, y1, step_y):
            for x in range(x0, x1, step_x):
                pixel = tuple(self.pix.pixel(x, y)[:3])
                key = tuple(v // 8 for v in pixel)
                counts[key] = counts.get(key, 0) + 1
        if not counts:
            return None
        key = max(counts, key=counts.get)
        return tuple(min(255, v * 8 + 7) / 255 for v in key)

    def is_uniform(self, bbox) -> bool:
        """True when nothing is drawn inside the box (the glyphs do not show)."""
        box = (pymupdf.Rect(bbox) * self.matrix) & pymupdf.Rect(0, 0, self.pix.width, self.pix.height)
        if box.width < 4 or box.height < 4:
            return False
        x0, y0, x1, y1 = (int(v) for v in box)
        first = self.pix.pixel(x0, y0)[:3]
        for y in range(y0, y1):
            for x in range(x0, x1):
                if max(abs(a - b) for a, b in zip(self.pix.pixel(x, y)[:3], first)) > 6:
                    return False
        return True


def _visual_checks(span: TextSpan, page: pymupdf.Page, render: _PageRender, scanned: bool) -> list[tuple]:
    out = []
    box = pymupdf.Rect(span.bbox)
    # Text coordinates are relative to the unrotated crop box.
    visible_area = abs((box & pymupdf.Rect(0, 0, page.cropbox.width, page.cropbox.height)).get_area())
    total_area = abs(box.get_area())
    off_page = total_area > 0 and visible_area / total_area < 0.5
    if off_page:
        out.append((DetectionType.OFF_PAGE, "Text is positioned outside the visible page area.", Severity.HIGH, 0.9))

    if not span.painted or span.opacity <= 0.1:
        if scanned:
            out.append((DetectionType.TRANSPARENT, "Invisible text layer on a scanned page (usual OCR behaviour).", Severity.INFO, 0.3))
        else:
            out.append((DetectionType.TRANSPARENT, "Text uses an invisible render mode or near-zero opacity.", Severity.HIGH, 0.9))
        return out

    if span.size < TINY_HARD:
        out.append((DetectionType.TINY_TEXT, f"Font size {span.size:.1f} pt is unreadable for a human.", Severity.HIGH, 0.85))
    elif span.size < TINY_SOFT:
        out.append((DetectionType.TINY_TEXT, f"Very small font ({span.size:.1f} pt). May be a footnote or design choice.", Severity.LOW, 0.5))

    if not off_page:
        background = render.background(span.bbox)
        if background is not None:
            ratio = contrast(_hex_rgb(span.color), background)
            if ratio < CONTRAST_MIN and len(span.text.strip()) > 2:
                out.append((DetectionType.WHITE_TEXT,
                            f"Text colour {span.color} is practically identical to its background (contrast {ratio:.2f}:1).",
                            Severity.HIGH, 0.9))
            elif ratio < CONTRAST_LOW and len(span.text.strip()) > 2:
                out.append((DetectionType.WHITE_TEXT,
                            f"Very low contrast with the background ({ratio:.2f}:1). May be a light design element.",
                            Severity.LOW, 0.45))
            elif len(span.text.strip()) > 3 and span.size >= TINY_SOFT and render.is_uniform(span.bbox):
                out.append((DetectionType.OCCLUDED, "Text is in the file but does not appear when the page is rendered (covered or clipped).",
                            Severity.MEDIUM, 0.7))
    return out


def _annotation_findings(page: pymupdf.Page, number: int) -> list[Finding]:
    findings: list[Finding] = []
    chunks = []
    for annot in page.annots() or []:
        content = (annot.info or {}).get("content", "")
        if content:
            chunks.append((content, annot.rect, bool(annot.flags & (pymupdf.PDF_ANNOT_IS_HIDDEN | pymupdf.PDF_ANNOT_IS_NO_VIEW))))
    for widget in page.widgets() or []:
        value = str(widget.field_value or "")
        if value and value != "Off":
            chunks.append((value, widget.rect, False))
    for content, rect, hidden in chunks:
        for f in injection_detector.detect_in_text(content, source="annotation", page=number):
            f.reason = f"Annotation or form field: {f.reason}"
            f.bbox = tuple(rect)
            findings.append(f)
        if hidden:
            findings.append(Finding(
                detection_type=DetectionType.ANNOTATION, page=number, text=excerpt(visualize_invisible(content)),
                reason="Annotation flagged as hidden contains text.", severity=Severity.MEDIUM, confidence=0.8,
                bbox=tuple(rect), source="annotation", hidden=True,
            ))
    return findings


def _active_content(doc: pymupdf.Document) -> list[Finding]:
    """Look for JavaScript / launch actions. Nothing is ever executed."""
    found: set[str] = set()
    for xref in range(1, min(doc.xref_length(), 20_000)):
        try:
            obj = doc.xref_object(xref, compressed=True)
        except Exception:
            continue
        for marker in ("/JavaScript", "/Launch", "/EmbeddedFile"):
            if marker in obj:
                found.add(marker.strip("/"))
    return [
        Finding(
            detection_type=DetectionType.ACTIVE_CONTENT, text=name,
            reason=f"The PDF contains a {name} object. It is not executed by CV TrapCheck, but do not open it with an unsafe viewer.",
            severity=Severity.MEDIUM, confidence=0.7, source="metadata",
        )
        for name in sorted(found)
    ]


def inspect(data: bytes, content: DocumentContent) -> list[Finding]:
    """Run every security check and return consolidated evidence."""
    findings: list[Finding] = []
    hidden_boxes: set[tuple] = set()
    by_page: dict[int, list[TextSpan]] = {}
    for span in content.spans:
        by_page.setdefault(span.page, []).append(span)

    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for number, page in enumerate(doc, start=1):
            findings.extend(_annotation_findings(page, number))
            spans = by_page.get(number, [])
            if not spans:
                continue
            render = _PageRender(page)
            for span in spans:
                if span.source == "ocr":
                    continue  # OCR has no native font/paint properties to inspect.
                for kind, reason, severity, confidence in _visual_checks(span, page, render, number in content.scanned_pages):
                    hidden = severity == Severity.HIGH or kind == DetectionType.OCCLUDED
                    if hidden:
                        hidden_boxes.add((span.page, span.bbox))
                    findings.append(Finding(
                        detection_type=kind, page=number, text=excerpt(visualize_invisible(span.text)),
                        reason=reason, severity=severity, confidence=confidence, bbox=span.bbox, hidden=hidden,
                    ))
        findings.extend(_active_content(doc))

    findings.extend(analyze_spans(content.spans))
    findings.extend(analyze_metadata(content.metadata))
    findings.extend(injection_detector.detect_in_spans(content.spans, hidden_boxes))
    findings.sort(key=lambda f: (-f.severity.rank, -f.confidence, f.page or 0))
    return findings


def highlight_page(data: bytes, page_number: int, findings: list[Finding], dpi: int = 100) -> bytes:
    """PNG of a page with evidence boxes, computed in memory."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        page = doc[page_number - 1]
        colors = {Severity.HIGH: (0.9, 0.1, 0.1), Severity.MEDIUM: (1, 0.55, 0), Severity.LOW: (0.1, 0.4, 0.9)}
        for f in findings:
            if f.page != page_number or f.bbox is None or f.severity not in colors:
                continue
            rect = pymupdf.Rect(f.bbox) & page.rect
            if rect.is_empty:  # off-page evidence: mark the nearest edge
                x = min(max(f.bbox[0], 0), page.rect.width - 12)
                y = min(max(f.bbox[1], 0), page.rect.height - 12)
                rect = pymupdf.Rect(x, y, x + 12, y + 12)
            page.draw_rect(rect + (-1, -1, 1, 1), color=colors[f.severity], width=1.2)
        return page.get_pixmap(dpi=dpi).tobytes("png")
