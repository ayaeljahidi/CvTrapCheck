"""Pydantic data models. All cross-module data goes through these types."""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from models.enums import DetectionType, InjectionLabel, RiskLevel, Severity

BBox = tuple[float, float, float, float]


class TextSpan(BaseModel):
    """A run of text sharing one style, with its location."""

    text: str
    page: int
    block: int
    line: int
    font: str = ""
    size: float = 0.0
    color: str = "#000000"
    opacity: float = 1.0
    painted: bool = True
    bbox: BBox = (0, 0, 0, 0)
    ocr: bool = False  # text read from an image, not from the PDF text layer


class DocumentContent(BaseModel):
    filename: str
    sha256: str
    page_count: int
    spans: list[TextSpan] = Field(default_factory=list)
    text: str = ""
    metadata: dict[str, str] = Field(default_factory=dict)
    scanned_pages: list[int] = Field(default_factory=list)
    is_scanned: bool = False
    truncated: bool = False
    ocr_pages: list[int] = Field(default_factory=list)  # pages whose images were read by OCR
    ocr_engine: str = ""
    ocr_notes: list[str] = Field(default_factory=list)


class Finding(BaseModel):
    """One piece of security evidence."""

    detection_type: DetectionType
    page: int | None = None  # None for document-level evidence (metadata)
    text: str
    reason: str
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BBox | None = None
    source: str = "page"  # page | metadata | annotation
    hidden: bool = False
    label: InjectionLabel | None = None
    rules: list[str] = Field(default_factory=list)
    language: str | None = None


class RemovedSegment(BaseModel):
    page: int | None
    text: str
    reason: str
    kind: str  # isolated_instruction | hidden_text | unicode_removed


class SanitizationResult(BaseModel):
    original_text: str
    cleaned_text: str
    removed: list[RemovedSegment] = Field(default_factory=list)


class Profile(BaseModel):
    """Professional information extracted from a CV."""

    technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)


class Evaluation(BaseModel):
    """One evaluation run. The final score is computed locally, never by the LLM."""

    skills: float = Field(ge=0, le=10)
    experience: float = Field(ge=0, le=10)
    education: float = Field(ge=0, le=10)
    profile: Profile = Field(default_factory=Profile)
    evidence: list[str] = Field(default_factory=list)
    summary: str = ""

    @field_validator("evidence")
    @classmethod
    def _cap_evidence(cls, value: list[str]) -> list[str]:
        return [v[:400] for v in value[:12]]


class ScoreSeries(BaseModel):
    runs: list[Evaluation]
    scores: list[float]
    mean: float
    stdev: float
    skills: float
    experience: float
    education: float


class ScoringComparison(BaseModel):
    original: ScoreSeries
    cleaned: ScoreSeries
    delta: float
    noise_threshold: float
    significant: bool
    engine: str  # "gemini:<model>" or "rule-based"
    identical_inputs: bool = False
    note: str = ""


class RiskAssessment(BaseModel):
    level: RiskLevel
    reasons: list[str]


class CandidateResult(BaseModel):
    candidate_id: str
    filename: str
    sha256: str
    content: DocumentContent
    findings: list[Finding]
    sanitization: SanitizationResult
    scoring: ScoringComparison | None = None
    risk: RiskAssessment
    warnings: list[str] = Field(default_factory=list)

    @property
    def instruction_count(self) -> int:
        return sum(1 for f in self.findings if f.label == InjectionLabel.AI_INSTRUCTION)

    @property
    def ambiguous_count(self) -> int:
        return sum(1 for f in self.findings if f.label == InjectionLabel.AMBIGUOUS)
