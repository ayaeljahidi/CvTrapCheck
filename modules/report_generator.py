"""Module 9: PDF, JSON, CSV and text exports, built in memory."""
from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from models.schemas import CandidateResult
from modules.comparison_engine import compare, explain_change
from utils.helpers import excerpt
from utils.security import csv_safe

DISCLAIMER = (
    "This report supports human review. It is not proof of intent, and no candidate should be "
    "rejected automatically. Detection is heuristic and can miss attacks or flag legitimate content."
)
_FONT = Path(__file__).resolve().parent.parent / "assets" / "DejaVuSans.ttf"


def _font() -> str:
    """DejaVu covers French and Arabic; fall back to Helvetica."""
    if "DejaVu" in pdfmetrics.getRegisteredFontNames():
        return "DejaVu"
    if _FONT.exists():
        pdfmetrics.registerFont(TTFont("DejaVu", str(_FONT), shapable=True))
        return "DejaVu"
    return "Helvetica"


def _is_rtl(text: str) -> bool:
    return any("֐" <= c <= "ࣿ" or "ﭐ" <= c <= "﻿" for c in text)


def build_pdf(results: list[CandidateResult]) -> bytes:
    font = _font()
    styles = getSampleStyleSheet()
    for style in styles.byName.values():
        style.fontName = font
    body = styles["BodyText"]
    rtl = body.clone("rtl", wordWrap="RTL", alignment=2, shaping=1)

    def p(text: str, style=None) -> Paragraph:
        # Untrusted text is always escaped before ReportLab's markup parser.
        style = style or (rtl if _is_rtl(text) else body)
        return Paragraph(escape(text), style)

    story = [p("CV TrapCheck — Security Report", styles["Title"]),
             p(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC"), p(DISCLAIMER), Spacer(1, 10)]

    for r in results:
        story += [p(f"{r.candidate_id} — {r.filename}", styles["Heading2"]),
                  p(f"Risk level: {r.risk.level.value}. " + " ".join(r.risk.reasons)),
                  p(f"SHA-256: {r.sha256}")]
        if r.scoring:
            s = r.scoring
            table = Table(
                [["Version", "Skills", "Experience", "Education", "Score /100"],
                 ["Original", s.original.skills, s.original.experience, s.original.education, s.original.mean],
                 ["Cleaned", s.cleaned.skills, s.cleaned.experience, s.cleaned.education, s.cleaned.mean]],
                hAlign="LEFT",
            )
            table.setStyle(TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), font), ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
            ]))
            story += [Spacer(1, 6), table,
                      p(f"Engine: {s.engine}. Delta {s.delta:+.2f}, noise threshold {s.noise_threshold}. {s.note}"),
                      p(explain_change(r))]
        story.append(p(f"Evidence ({len(r.findings)})", styles["Heading3"]))
        if not r.findings:
            story.append(p("No finding."))
        for f in r.findings[:40]:
            where = f"page {f.page}" if f.page else f.source
            story += [p(f"[{f.severity.value.upper()} {f.confidence:.0%}] {f.detection_type.value} — {where}. {f.reason}"),
                      p(excerpt(f.text, 300)), Spacer(1, 5)]
        if len(r.findings) > 40:
            story.append(p(f"{len(r.findings) - 40} more finding(s): see the JSON export."))
        for w in r.warnings:
            story.append(p(f"Warning: {w}"))

    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, title="CV TrapCheck report").build(story)
    return buffer.getvalue()


def build_json(results: list[CandidateResult]) -> str:
    payload = {
        "disclaimer": DISCLAIMER,
        "candidates": [
            r.model_dump(mode="json", exclude={"content": {"spans", "text", "metadata"}}) for r in results
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def build_csv(results: list[CandidateResult]) -> str:
    frame = compare(results)
    if frame.empty:
        frame = pd.DataFrame([
            {"Candidate": r.candidate_id, "File": r.filename, "Risk": r.risk.level.value,
             "AI instructions": r.instruction_count, "Ambiguous": r.ambiguous_count}
            for r in results
        ])
    for column in ("Candidate", "File"):
        frame[column] = frame[column].map(csv_safe)
    return frame.to_csv(index=False)
