"""Text helpers."""
from __future__ import annotations


def excerpt(text: str, limit: int = 300) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def visualize_invisible(text: str) -> str:
    """Make invisible characters readable as <U+XXXX> in evidence excerpts."""
    import unicodedata

    out = []
    for ch in text:
        if ch not in "\n\t" and (unicodedata.category(ch) in {"Cf", "Co", "Cc", "Cn"} or ch == "�"):
            out.append(f"<U+{ord(ch):04X}>")
        else:
            out.append(ch)
    return "".join(out)
