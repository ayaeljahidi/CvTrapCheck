"""Small defensive helpers."""
from __future__ import annotations

import hashlib
import re
import unicodedata


def sanitize_filename(name: str) -> str:
    """Return a display-safe base name (no paths, control or bidi characters)."""
    name = unicodedata.normalize("NFKC", name).replace("\\", "/").split("/")[-1]
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C")
    name = re.sub(r"[^\w.\- ]", "_", name).strip(" .")
    return name[:100] or "document.pdf"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def redact(message: str, secret: str) -> str:
    """Strip API keys from error messages before they are shown or logged."""
    if secret:
        message = message.replace(secret, "[redacted]")
    return re.sub(r"AIza[0-9A-Za-z_\-]{10,}", "[redacted]", message)


def csv_safe(value):
    """Neutralise spreadsheet formula injection in CSV exports."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value
