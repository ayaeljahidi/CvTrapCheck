"""Rebuild readable text from styled spans."""
from models.schemas import TextSpan


def join_spans(spans: list[TextSpan]) -> str:
    """Rebuild readable text: one row per line, blank line between blocks."""
    out: list[str] = []
    previous: tuple[int, int, int] | None = None
    for s in spans:
        key = (s.page, s.block, s.line)
        if previous is None:
            out.append(s.text)
        elif key == previous:
            out.append(s.text)
        elif key[:2] == previous[:2]:
            out.append("\n" + s.text)
        else:
            out.append("\n\n" + s.text)
        previous = key
    return "".join(out)
