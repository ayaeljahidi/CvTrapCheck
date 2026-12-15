"""Module 5: auditable sanitisation. Nothing is deleted without a record."""
from __future__ import annotations

from models.enums import InjectionLabel, Severity
from models.schemas import DocumentContent, Finding, RemovedSegment, SanitizationResult, TextSpan
from modules import injection_detector
from modules.layout import join_spans
from modules.unicode_analyzer import strip_invisible


def _hidden_keys(findings: list[Finding]) -> dict[tuple, str]:
    return {
        (f.page, f.bbox): f.reason
        for f in findings
        if f.hidden and f.source == "page" and f.label is None and f.severity.rank >= Severity.MEDIUM.rank
    }


def sanitize(
    content: DocumentContent, findings: list[Finding], extra_instructions: list[str] | None = None
) -> SanitizationResult:
    """Isolate (1) text hidden from humans and (2) sentences instructing an AI.

    Ambiguous sentences are kept: a recruiter decides.
    """
    removed: list[RemovedSegment] = []
    hidden = _hidden_keys(findings)
    visible: list[TextSpan] = []
    for span in content.spans:
        reason = hidden.get((span.page, span.bbox))
        if reason:
            removed.append(RemovedSegment(page=span.page, text=span.text, reason=reason, kind="hidden_text"))
        else:
            visible.append(span)

    pieces: list[str] = []
    for _, group in injection_detector.segment(visible):
        block_text = join_spans(group)
        flagged = [
            m.text for m in injection_detector.find_instructions(block_text)
            if m.label == InjectionLabel.AI_INSTRUCTION
        ]
        if flagged:
            flat = " ".join(block_text.split())
            for sentence in flagged:
                if sentence in flat:
                    flat = flat.replace(sentence, " ", 1)
                    removed.append(RemovedSegment(
                        page=group[0].page, text=sentence,
                        reason="AI-directed instruction isolated from the CV content.", kind="isolated_instruction",
                    ))
            block_text = " ".join(flat.split())
        for line in extra_instructions or []:
            flat = " ".join(block_text.split())
            if line in flat:
                block_text = " ".join(flat.replace(line, " ", 1).split())
                removed.append(RemovedSegment(
                    page=group[0].page, text=line, kind="isolated_instruction",
                    reason="Flagged by the Hugging Face secondary classifier only.",
                ))
        stripped = strip_invisible(block_text)
        if stripped != block_text:
            removed.append(RemovedSegment(
                page=group[0].page, text=f"{len(block_text) - len(stripped)} invisible character(s)",
                reason="Zero-width, tag or bidirectional control characters removed.", kind="unicode_removed",
            ))
        if stripped.strip():
            pieces.append(stripped.strip())

    return SanitizationResult(original_text=content.text, cleaned_text="\n\n".join(pieces), removed=removed)
