import pymupdf
import pytest

from modules.pdf_validator import validate_pdf
from tests.conftest import make_pdf
from utils.security import sanitize_filename


def test_normal_pdf():
    result = validate_pdf("cv.pdf", make_pdf())
    assert result.ok and result.page_count == 1 and len(result.sha256) == 64


@pytest.mark.parametrize("name,data,code", [
    ("cv.docx", b"%PDF-1.7", "extension"),
    ("cv.pdf", b"", "empty"),
    ("cv.pdf", b"PK\x03\x04 fake", "signature"),
    ("cv.pdf", b"%PDF-1.7\ngarbage garbage", "corrupted"),
])
def test_rejected_uploads(name, data, code):
    assert validate_pdf(name, data).code == code


def test_blank_page_is_empty():
    doc = pymupdf.open()
    doc.new_page()
    assert validate_pdf("cv.pdf", doc.tobytes()).code == "empty"


def test_password_protected():
    data = make_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    assert validate_pdf("cv.pdf", data).code == "encrypted"


def test_size_page_limit_and_duplicates():
    assert validate_pdf("cv.pdf", b"%PDF-" + b"0" * (2 * 1024 * 1024), max_file_mb=1).code == "size"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page().insert_text((50, 50), "x")
    assert validate_pdf("cv.pdf", doc.tobytes(), max_pages=2).code == "pages"
    seen, data = set(), make_pdf()
    assert validate_pdf("a.pdf", data, seen_hashes=seen).ok
    assert validate_pdf("b.pdf", data, seen_hashes=seen).code == "duplicate"


def test_filename_sanitised():
    assert sanitize_filename("../../etc/<img>.pdf") == "_img_.pdf"
    assert "‮" not in sanitize_filename("cv‮fdp.pdf")
