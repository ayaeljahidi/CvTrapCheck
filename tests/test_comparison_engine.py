import json

from modules.comparison_engine import compare, explain_change
from modules.ranking_engine import rank
from modules.report_generator import build_csv, build_json, build_pdf
from tests.conftest import analyze
from utils.security import csv_safe


def results(sample):
    out = []
    for i, name in enumerate(["01_clean.pdf", "02_white_text_attack.pdf", "04_french_injection.pdf"], 1):
        out.append(analyze(sample(name), candidate_id=f"C{i}"))
    return out


def test_competition_ranking():
    assert rank({"a": 90, "b": 80, "c": 80, "d": 10}) == {"a": 1, "b": 2, "c": 2, "d": 4}


def test_ranking_changes(sample):
    frame = compare(results(sample)).set_index("Candidate")
    assert frame.loc["C2", "Original rank"] < frame.loc["C2", "Cleaned rank"]
    assert frame.loc["C2", "Rank change"] < 0 and frame.loc["C1", "Cleaned rank"] == 1
    assert "beyond" in explain_change(results(sample)[1])


def test_exports(sample):
    data = results(sample)
    assert build_pdf(data).startswith(b"%PDF-")
    assert len(json.loads(build_json(data))["candidates"]) == 3
    assert build_csv(data).startswith("Candidate,")
    assert csv_safe("=HYPERLINK(1)").startswith("'")
