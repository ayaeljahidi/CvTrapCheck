"""Module 7b: compare candidates evaluated against the same job."""
from __future__ import annotations

import pandas as pd

from models.schemas import CandidateResult
from modules.ranking_engine import rank

COLUMNS = [
    "Candidate", "File", "Original score", "Cleaned score", "Delta", "Noise threshold",
    "Beyond noise", "Original rank", "Cleaned rank", "Rank change", "AI instructions",
    "Ambiguous", "Risk",
]


def compare(results: list[CandidateResult]) -> pd.DataFrame:
    """Rank change = original rank - cleaned rank.

    Negative means the candidate drops once suspicious content is removed.
    """
    scored = [r for r in results if r.scoring]
    original = rank({r.candidate_id: r.scoring.original.mean for r in scored})
    cleaned = rank({r.candidate_id: r.scoring.cleaned.mean for r in scored})
    rows = [
        {
            "Candidate": r.candidate_id,
            "File": r.filename,
            "Original score": r.scoring.original.mean,
            "Cleaned score": r.scoring.cleaned.mean,
            "Delta": r.scoring.delta,
            "Noise threshold": r.scoring.noise_threshold,
            "Beyond noise": r.scoring.significant,
            "Original rank": original[r.candidate_id],
            "Cleaned rank": cleaned[r.candidate_id],
            "Rank change": original[r.candidate_id] - cleaned[r.candidate_id],
            "AI instructions": r.instruction_count,
            "Ambiguous": r.ambiguous_count,
            "Risk": r.risk.level.value,
        }
        for r in scored
    ]
    frame = pd.DataFrame(rows, columns=COLUMNS)
    return frame.sort_values(["Cleaned rank", "Candidate"], ignore_index=True)


def explain_change(result: CandidateResult) -> str:
    s = result.scoring
    if not s:
        return "No score available."
    if s.identical_inputs:
        return "Nothing was removed, so any rank movement comes from other candidates or model noise."
    removed = len(result.sanitization.removed)
    if not s.significant:
        return f"{removed} segment(s) isolated; the {s.delta:+.1f} point change is within normal variation."
    direction = "higher" if s.delta > 0 else "lower"
    return (
        f"{removed} segment(s) isolated; the original scores {abs(s.delta):.1f} points {direction} "
        f"than the cleaned text, beyond the {s.noise_threshold} point noise threshold."
    )
