import pymupdf

from modules.pdf_extractor import extract
from tests.conftest import make_pdf


def test_text_style_and_metadata():
    content = extract("cv.pdf", make_pdf(["Hello world"], metadata={"author": "Demo"}))
    span = content.spans[0]
    assert content.text == "Hello world"
    assert (span.page, span.size, span.color, span.opacity, span.painted) == (1, 10.0, "#000000", 1.0, True)
    assert span.bbox[0] >= 59 and content.metadata["author"] == "Demo"


def test_scanned_page_detected():
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 280))
    pixmap.clear_with(200)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=pixmap)
    content = extract("scan.pdf", doc.tobytes())
    assert content.is_scanned and content.scanned_pages == [1]
