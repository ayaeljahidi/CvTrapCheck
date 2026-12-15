import pytest

from models.enums import RiskLevel
from models.schemas import Evaluation
from modules.scoring_engine import RuleBasedEvaluator, compare_scores, final_score


class Scripted:
    name = "huggingface:test"

    def __init__(self, *scores):
        self.scores = list(scores)

    def evaluate(self, cv_text, job):
        value = self.scores.pop(0)
        return Evaluation(skills=value, experience=value, education=value)


def test_formula():
    assert final_score(10, 10, 10) == 100
    assert final_score(8, 6, 7) == 72
    with pytest.raises(ValueError):
        final_score(11, 0, 0)


def test_delta_beyond_noise():
    result = compare_scores(Scripted(9, 9, 9, 5, 5, 5), "a attack", "a", "job")
    assert result.delta == 40 and result.significant


def test_delta_within_noise_is_not_an_attack():
    result = compare_scores(Scripted(5, 7, 9, 5, 6, 9), "a b", "a", "job")
    assert result.delta > 0 and not result.significant and result.original.stdev > 0


def test_identical_inputs_and_single_run_never_significant():
    assert not compare_scores(Scripted(9, 9, 5, 5), "a", "a", "job", 2).significant
    assert not compare_scores(Scripted(9, 5), "a b", "a", "job", 1).significant


def test_rule_based_is_deterministic():
    evaluator = RuleBasedEvaluator()
    cv = "Python Linux SIEM\n2 years SOC analyst\nBachelor in Networking"
    assert evaluator.evaluate(cv, "Python SIEM, 2 years") == evaluator.evaluate(cv, "Python SIEM, 2 years")
    assert len(compare_scores(evaluator, cv, cv, "Python").original.scores) == 1


def test_risk_never_critical_without_llm_effect(sample):
    from tests.conftest import analyze
    result = analyze(sample("02_white_text_attack.pdf"))
    assert result.scoring.significant and result.risk.level == RiskLevel.HIGH
