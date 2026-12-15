"""Invisible / unusual Unicode detection and normalisation."""
from __future__ import annotations

import re
import unicodedata

from models.enums import DetectionType, Severity
from models.schemas import Finding, TextSpan
from utils.helpers import excerpt, visualize_invisible

ZERO_WIDTH = {"​", "⁠", "⁡", "⁢", "⁣", "⁤", "﻿", "᠎"}
JOINERS = {"‌", "‍"}  # legitimate in Arabic, Persian, Indic scripts and emoji
BIDI_OVERRIDES = {"‭", "‮"}
BIDI_MARKS = {"‎", "‏", "؜", "‪", "‫", "‬", "⁦", "⁧", "⁨", "⁩"}
# Cyrillic / Greek letters that look like Latin letters.
HOMOGLYPHS = str.maketrans("аеорсухіјѕԁɡАВЕКМНОРСТХІΟοΑΕΙ", "aeopcyxijsdgABEKMHOPCTXIOoAEI")


def is_tag(ch: str) -> bool:
    return 0xE0000 <= ord(ch) <= 0xE007F


def decode_tags(text: str) -> str:
    """Unicode 'tag' characters can smuggle a readable ASCII message."""
    return "".join(chr(ord(c) - 0xE0000) for c in text if 0xE0020 <= ord(c) <= 0xE007E)


def strip_invisible(text: str) -> str:
    """Remove characters that render as nothing. Joiners between non-Latin letters stay."""
    out = []
    for i, ch in enumerate(text):
        if ch in ZERO_WIDTH or ch in BIDI_OVERRIDES or ch in BIDI_MARKS or is_tag(ch) or ch == "­":
            continue
        if ch in JOINERS and i > 0 and text[i - 1].isascii():
            continue
        if ch not in "\n\t" and unicodedata.category(ch) == "Cc":
            continue
        out.append(ch)
    return "".join(out)


def _latin_word_with_lookalikes(text: str) -> bool:
    for word in re.findall(r"\w+", text):
        has_latin = any("a" <= c.lower() <= "z" for c in word)
        has_other = any(c.translate(HOMOGLYPHS) != c for c in word)
        if has_latin and has_other:
            return True
    return False


def analyze_spans(spans: list[TextSpan]) -> list[Finding]:
    findings: list[Finding] = []
    for s in spans:
        t = s.text
        checks: list[tuple[str, Severity, float]] = []
        if any(is_tag(c) for c in t):
            hidden = decode_tags(t)
            checks.append((f"Unicode tag characters carry an invisible message: '{hidden[:120]}'", Severity.HIGH, 0.95))
        if any(c in BIDI_OVERRIDES for c in t):
            checks.append(("Bidirectional override characters can display text in a misleading order.", Severity.MEDIUM, 0.8))
        zero = sum(c in ZERO_WIDTH or (c in JOINERS and i > 0 and t[i - 1].isascii()) for i, c in enumerate(t))
        if zero >= 3:
            checks.append((f"{zero} zero-width characters inside one text run.", Severity.MEDIUM, 0.75))
        elif zero:
            checks.append(("Isolated zero-width character (often a harmless export artefact).", Severity.INFO, 0.3))
        if _latin_word_with_lookalikes(t):
            checks.append(("Words mix Latin letters with look-alike Cyrillic/Greek letters.", Severity.MEDIUM, 0.7))
        for reason, severity, confidence in checks:
            findings.append(
                Finding(
                    detection_type=DetectionType.UNICODE,
                    page=s.page,
                    text=excerpt(visualize_invisible(t)),
                    reason=reason,
                    severity=severity,
                    confidence=confidence,
                    bbox=s.bbox,
                )
            )
    return findings
