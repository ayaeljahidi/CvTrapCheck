"""Configuration from environment variables, .env and Streamlit secrets."""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    hf_token: str = field(default="", repr=False)
    model: str = "Qwen/Qwen2.5-72B-Instruct"
    repetitions: int = 3
    timeout_seconds: int = 45
    max_retries: int = 2
    max_file_mb: int = 5
    max_pages: int = 10
    max_files: int = 10
    max_chars: int = 30_000
    ocr_dpi: int = 200
    ocr_languages: str = "eng+fra+ara"

    @property
    def ai_enabled(self) -> bool:
        return bool(self.hf_token)


def _int(value: str | None, default: int, low: int, high: int) -> int:
    try:
        return min(high, max(low, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def load_settings(secrets: Mapping | None = None) -> Settings:
    """Streamlit secrets take priority over environment variables."""
    load_dotenv()
    secrets = secrets or {}

    def get(name: str) -> str | None:
        value = secrets.get(name) or os.getenv(name)
        return str(value).strip() if value else None

    return Settings(
        hf_token=get("HF_TOKEN") or "",
        model=get("HF_MODEL") or "Qwen/Qwen2.5-72B-Instruct",
        repetitions=_int(get("EVALUATION_REPETITIONS"), 3, 1, 7),
        timeout_seconds=_int(get("HF_TIMEOUT_SECONDS"), 45, 10, 180),
        max_retries=_int(get("HF_MAX_RETRIES"), 2, 0, 5),
        max_file_mb=_int(get("MAX_FILE_MB"), 5, 1, 20),
        max_pages=_int(get("MAX_PAGES"), 10, 1, 50),
        max_files=_int(get("MAX_FILES"), 10, 1, 30),
        ocr_dpi=_int(get("OCR_DPI"), 200, 100, 300),
        ocr_languages=get("OCR_LANGUAGES") or "eng+fra+ara",
    )
