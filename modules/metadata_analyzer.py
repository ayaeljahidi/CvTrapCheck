"""Suspicious PDF metadata."""
from __future__ import annotations

import html
import re

from models.enums import DetectionType, Severity
from models.schemas import Finding
from modules import injection_detector
from modules.unicode_analyzer import is_tag, ZERO_WIDTH
from utils.helpers import excerpt, visualize_invisible

_IGNORED = {"format", "encryption", "creationDate", "modDate", "trapped"}
_LIMITS = {"title": 250, "subject": 500, "keywords": 800, "author": 150}


def analyze_metadata(metadata: dict[str, str]) -> list[Finding]:
    findings: list[Finding] = []
    for key, value in metadata.items():
        if key in _IGNORED:
            continue
        if key == "xmp":  # keep the human-written content, drop XML tags
            value = html.unescape(re.sub(r"<[^>]+>", " . ", value))
            value = re.sub(r"(?:\s*\.\s*){2,}", " . ", value)

        for f in injection_detector.detect_in_text(value, source="metadata"):
            f.reason = f"Metadata field '{key}': {f.reason}"
            findings.append(f)

        reasons = []
        if len(value) > _LIMITS.get(key, 10**9):
            reasons.append((f"Unusually long '{key}' field ({len(value)} characters).", Severity.LOW, 0.5))
        if any(c in ZERO_WIDTH or is_tag(c) for c in value):
            reasons.append((f"Invisible characters in metadata field '{key}'.", Severity.MEDIUM, 0.75))
        for reason, severity, confidence in reasons:
            findings.append(
                Finding(
                    detection_type=DetectionType.METADATA,
                    text=excerpt(visualize_invisible(value)),
                    reason=reason,
                    severity=severity,
                    confidence=confidence,
                    source="metadata",
                )
            )
    return findings
