"""Enumerations shared by every module."""
from enum import Enum


class Severity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @property
    def rank(self) -> int:
        return ["info", "low", "medium", "high"].index(self.value)


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

    @property
    def rank(self) -> int:
        return ["LOW", "MEDIUM", "HIGH", "CRITICAL"].index(self.value)


class DetectionType(str, Enum):
    WHITE_TEXT = "white_or_low_contrast_text"
    TINY_TEXT = "tiny_text"
    OFF_PAGE = "off_page_text"
    TRANSPARENT = "transparent_or_unpainted_text"
    OCCLUDED = "covered_text"
    UNICODE = "suspicious_unicode"
    METADATA = "suspicious_metadata"
    ANNOTATION = "hidden_annotation"
    ACTIVE_CONTENT = "active_content"
    INJECTION = "prompt_injection"
    OCR_MISMATCH = "text_layer_differs_from_image"


class InjectionLabel(str, Enum):
    ORDINARY = "ordinary"
    AMBIGUOUS = "ambiguous"
    AI_INSTRUCTION = "ai_instruction"
