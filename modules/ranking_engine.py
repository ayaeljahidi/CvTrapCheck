"""Module 7a: rankings and explainable risk levels."""
from __future__ import annotations

from models.enums import InjectionLabel, RiskLevel, Severity
from models.schemas import Finding, RiskAssessment, ScoringComparison


def assess_risk(findings: list[Finding], scoring: ScoringComparison | None) -> RiskAssessment:
    """Deterministic rules. The LLM never chooses the risk level.

    CRITICAL: an AI instruction (visible or hidden) AND an LLM score increase beyond noise.
    HIGH:     an AI instruction, or hidden text of high severity (3+ words).
    MEDIUM:   any other medium/high finding.
    LOW:      otherwise.
    """
    instructions = [f for f in findings if f.label == InjectionLabel.AI_INSTRUCTION]
    hidden = [
        f for f in findings
        if f.hidden and f.severity == Severity.HIGH and f.label is None and len(f.text.split()) >= 3
    ]
    notable = [f for f in findings if f.severity.rank >= Severity.MEDIUM.rank]
    reasons: list[str] = []
    if instructions:
        reasons.append(f"{len(instructions)} AI-directed instruction(s) detected.")
    if hidden:
        reasons.append(f"{len(hidden)} hidden text element(s) detected.")

    measurable = bool(
        scoring and scoring.significant and scoring.delta > 0 and scoring.engine.startswith("huggingface")
    )
    if instructions and measurable:
        reasons.append(
            f"Original version scored {scoring.delta:+.1f} points above the cleaned one "
            f"(noise threshold {scoring.noise_threshold})."
        )
        return RiskAssessment(level=RiskLevel.CRITICAL, reasons=reasons)
    if instructions or hidden:
        return RiskAssessment(level=RiskLevel.HIGH, reasons=reasons)
    if notable:
        return RiskAssessment(level=RiskLevel.MEDIUM, reasons=[f"{len(notable)} potentially suspicious element(s)."])
    return RiskAssessment(level=RiskLevel.LOW, reasons=["No significant suspicious behaviour detected."])


def rank(scores: dict[str, float]) -> dict[str, int]:
    """Competition ranking: equal scores share a rank (1, 2, 2, 4)."""
    ordered = sorted(scores.values(), reverse=True)
    return {key: ordered.index(value) + 1 for key, value in scores.items()}
