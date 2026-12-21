"""Environment-based configuration."""
from __future__ import annotations
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from dotenv import load_dotenv
DEFAULT_MODEL = 'gemini-2.5-flash'
@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = field(default='', repr=False)
    model: str = DEFAULT_MODEL
    ocr_engine: str = 'tesseract'  # tesseract | off
    ocr_scope: str = 'images'
    ocr_languages: str = 'eng+fra+ara'
    ocr_dpi: int = 200
    ocr_timeout_seconds: int = 60
    repetitions: int = 3
    timeout_seconds: int = 45
    max_retries: int = 2
    max_file_mb: int = 5
    max_pages: int = 10
    max_files: int = 10
    max_chars: int = 30000
    @property
    def ai_enabled(self): return bool(self.gemini_api_key)
    @property
    def ocr_enabled(self): return self.ocr_engine != "off"
def _int(value, default, low, high):
    try: return min(high, max(low, int(value)))
    except (TypeError, ValueError): return default
def load_settings(secrets: Mapping | None = None) -> Settings:
    load_dotenv(); secrets = secrets or {}
    def get(name):
        value = secrets.get(name) or os.getenv(name)
        return str(value).strip() if value else None
    vercel = os.getenv('VERCEL') == '1'
    engine = (get('OCR_ENGINE') or ('off' if vercel else 'tesseract')).lower()
    scope = (get('OCR_SCOPE') or 'images').lower()
    return Settings(
        gemini_api_key=get('GEMINI_API_KEY') or '', model=get('GEMINI_MODEL') or DEFAULT_MODEL,
        ocr_engine=engine if engine in {'tesseract','off'} else 'tesseract',
        ocr_scope=scope if scope in {'scanned','images'} else 'images',
        ocr_languages=get('OCR_LANGUAGES') or 'eng+fra+ara',
        ocr_dpi=_int(get('OCR_DPI'),200,100,400), ocr_timeout_seconds=_int(get('OCR_TIMEOUT_SECONDS'),60,10,300),
        repetitions=_int(get('EVALUATION_REPETITIONS'),3,1,7), timeout_seconds=_int(get('GEMINI_TIMEOUT_SECONDS'),45,10,180),
        max_retries=_int(get('GEMINI_MAX_RETRIES'),2,0,5),
        max_file_mb=_int(get('MAX_FILE_MB'),4 if vercel else 5,1,4 if vercel else 20),
        max_pages=_int(get('MAX_PAGES'),10,1,50), max_files=_int(get('MAX_FILES'),10,1,30),
    )
