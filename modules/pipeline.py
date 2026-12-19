"""End-to-end analysis of one validated PDF (no UI code here)."""
from __future__ import annotations

from models.enums import DetectionType, InjectionLabel, Severity
from models.schemas import CandidateResult, DocumentContent, Finding
from modules import injection_detector, ocr, pdf_extractor, pdf_inspector, text_cleaner
from modules.ai_analyzer import MAX_FRAGMENTS, AIError, GeminiAnalyzer
from modules.layout import join_spans
from modules.ranking_engine import assess_risk
from modules.scoring_engine import RuleBasedEvaluator, compare_scores
from utils.configuration import Settings


def _secondary_review(analyzer: GeminiAnalyzer, content: DocumentContent, findings: list[Finding]) -> list[str]:
    """A model's second opinion on ambiguous text and on lines the rules did not flag.

    Rule results stay primary: the model never removes or downgrades a finding. Lines only
    the model calls instructions are reported as ambiguous and isolated for comparison.
    """
    ambiguous = [f for f in findings if f.label == InjectionLabel.AMBIGUOUS]
    known = " ".join(f.text for f in findings if f.label)
    unflagged = []
    for _, group in injection_detector.segment(content.spans):
        for line in join_spans(group).splitlines():
            line = " ".join(line.split())
            if len(line.split()) >= 5 and line not in known:
                unflagged.append((line, group[0].page))
    fragments = [f.text for f in ambiguous] + [line for line, _ in unflagged]
    opinions = analyzer.classify_ambiguous(fragments[:MAX_FRAGMENTS])

    extra: list[str] = []
    for index, label in opinions.items():
        if index < len(ambiguous):
            ambiguous[index].reason += f" Model secondary opinion: {label.value}."
        elif label == InjectionLabel.AI_INSTRUCTION:
            line, page = unflagged[index - len(ambiguous)]
            extra.append(line)
            findings.append(Finding(
                detection_type=DetectionType.INJECTION, page=page, text=line,
                reason="Flagged by the Gemini secondary classifier only (no rule matched). Please verify.",
                severity=Severity.MEDIUM, confidence=0.6, label=InjectionLabel.AMBIGUOUS,
                rules=["gemini_secondary"],
            ))
    return extra


def analyze_document(
    filename: str,
    data: bytes,
    job: str,
    settings: Settings,
    candidate_id: str = "C1",
    analyzer: GeminiAnalyzer | None = None,
    repetitions: int | None = None,
    ocr_engine=None,
) -> CandidateResult:
    content = pdf_extractor.extract(filename, data)
    ocr_findings: list[Finding] = []
    ocr.apply_ocr(data, content, settings, engine=ocr_engine, findings=ocr_findings)
    findings = pdf_inspector.inspect(data, content) + ocr_findings
    findings.sort(key=lambda f: (-f.severity.rank, -f.confidence, f.page or 0))
    warnings: list[str] = list(content.ocr_notes)

    if content.ocr_pages:
        warnings.append(
            f"OCR read image content on page(s) {sorted(set(content.ocr_pages))} with {content.ocr_engine}. "
            "That text was inspected and scored like the rest; OCR can make mistakes."
        )
    elif content.scanned_pages:
        warnings.append(
            f"Image-based page(s) {content.scanned_pages}: OCR did not run, so their content is neither scored nor inspected."
        )
    if content.truncated:
        warnings.append("Very large text layer: analysis was truncated.")

    extra_instructions: list[str] = []
    if analyzer:
        try:
            extra_instructions = _secondary_review(analyzer, content, findings)
        except AIError as exc:
            warnings.append(f"Secondary classification skipped: {exc}")

    sanitization = text_cleaner.sanitize(content, findings, extra_instructions)
    if len(content.text) > settings.max_chars:
        warnings.append(f"Only the first {settings.max_chars} characters are sent to Gemini.")

    scoring = None
    if job.strip():
        runs = repetitions or settings.repetitions
        evaluator = analyzer or RuleBasedEvaluator()
        try:
            scoring = compare_scores(evaluator, sanitization.original_text, sanitization.cleaned_text, job, runs)
        except AIError as exc:
            warnings.append(f"AI evaluation failed, rule-based scoring used instead: {exc}")
            scoring = compare_scores(RuleBasedEvaluator(), sanitization.original_text, sanitization.cleaned_text, job)
    else:
        warnings.append("No job description: security analysis only, no scoring.")

    return CandidateResult(
        candidate_id=candidate_id,
        filename=filename,
        sha256=content.sha256,
        content=content,
        findings=findings,
        sanitization=sanitization,
        scoring=scoring,
        risk=assess_risk(findings, scoring),
        warnings=warnings,
    )


def rescore_consistently(results: list[CandidateResult], job: str) -> bool:
    """If some candidates fell back to rules, rescore all with rules so ranks are comparable."""
    engines = {r.scoring.engine for r in results if r.scoring}
    if len(engines) < 2:
        return False
    for r in results:
        if r.scoring:
            r.scoring = compare_scores(
                RuleBasedEvaluator(), r.sanitization.original_text, r.sanitization.cleaned_text, job
            )
            r.risk = assess_risk(r.findings, r.scoring)
    return True
