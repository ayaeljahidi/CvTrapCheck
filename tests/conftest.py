import json
import sys
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules.pipeline import analyze_document  # noqa: E402
from scripts import generate_samples  # noqa: E402
from utils.configuration import Settings  # noqa: E402

FONT = str(ROOT / "assets" / "DejaVuSans.ttf")


def make_pdf(lines=("Python developer with Linux experience",), *, extra=None, metadata=None, **save) -> bytes:
    """Synthetic PDF. extra = list of (point, text, insert_text kwargs)."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_font(fontname="dj", fontfile=FONT)
    for i, line in enumerate(lines):
        page.insert_text((60, 80 + 20 * i), line, fontname="dj", fontsize=10)
    for point, text, kwargs in extra or []:
        page.insert_text(point, text, fontname="dj", **kwargs)
    if metadata:
        doc.set_metadata(metadata)
    data = doc.tobytes(**save)
    doc.close()
    return data


def analyze(data: bytes, job: str = generate_samples.JOB, analyzer=None, settings=Settings(), **kw):
    return analyze_document("test.pdf", data, job, settings, analyzer=analyzer, **kw)


class FakeChatClient:
    def __init__(self, outputs):
        self.outputs, self.calls = list(outputs), []

    def chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        item = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        if callable(item):
            item = item(kwargs)
        if isinstance(item, Exception):
            raise item
        content = item if isinstance(item, str) else json.dumps(item)
        message = type("Message", (), {"content": content})()
        choice = type("Choice", (), {"message": message})()
        return type("Response", (), {"choices": [choice]})()


class FakeClient:
    """Stands in for the Hugging Face InferenceClient: no network, no key."""

    def __init__(self, *outputs):
        self.chat = FakeChatClient(outputs)

    def chat_completion(self, **kwargs):
        return self.chat.chat_completion(**kwargs)


@pytest.fixture
def sample():
    return lambda name: generate_samples.SAMPLES[name]()
