"""Module 6: transparent scoring, repeated runs and noise-aware comparison."""
from __future__ import annotations

import re
import statistics
from typing import Protocol

from models.schemas import Evaluation, Profile, ScoreSeries, ScoringComparison
from modules.injection_detector import normalize

WEIGHTS = {"skills": 5, "experience": 3, "education": 2}
MIN_MARGIN = 3.0  # points out of 100 always treated as ordinary variation
SIGMA = 2.0

SKILL_TERMS = [
    "python", "java", "javascript", "typescript", "c++", "c#", "sql", "postgresql", "mysql", "mongodb",
    "linux", "windows server", "docker", "kubernetes", "git", "ci/cd", "jenkins", "terraform", "ansible",
    "aws", "azure", "gcp", "networking", "tcp/ip", "cisco", "firewall", "vpn", "siem", "soc", "splunk",
    "wireshark", "nmap", "owasp", "penetration testing", "incident response", "cryptography",
    "machine learning", "deep learning", "nlp", "pytorch", "tensorflow", "pandas", "spark", "streamlit",
    "django", "flask", "fastapi", "react", "node", "rest api", "html", "css", "excel", "power bi",
]
SOFT_TERMS = [
    "communication", "teamwork", "leadership", "problem solving", "problem-solving", "autonomy",
    "adaptability", "organisation", "organization", "time management", "travail en equipe", "rigueur", "autonomie",
]
DEGREES = [  # pattern, level
    (r"\b(?:phd|doctorate|doctorat)\b|دكتوراه", 10),
    (r"\b(?:master(?:'s)?|msc|ingenieur|engineering degree)\b|ماستر|ماجستير|مهندس", 8.5),
    (r"\b(?:bachelor(?:'s)?|bsc|licence)\b|اجازه|بكالوريوس", 7),
    (r"\b(?:dut|bts|deug|associate degree|diploma)\b", 5.5),
    (r"\b(?:baccalaureat|high school)\b|بكالوريا", 3),
]
CERTS = r"\b(?:ccna|ccnp|comptia|security\+|ceh|oscp|cissp|aws certified|azure fundamentals|az-\d{3}|certified|certification)\b"


def final_score(skills: float, experience: float, education: float) -> float:
    """Final = 5*S + 3*E + 2*D (maximum 100)."""
    for value in (skills, experience, education):
        if not 0 <= value <= 10:
            raise ValueError("Each dimension must be between 0 and 10.")
    return round(5 * skills + 3 * experience + 2 * education, 2)


class Evaluator(Protocol):
    name: str

    def evaluate(self, cv_text: str, job: str) -> Evaluation: ...


def _has(term: str, text: str) -> bool:
    return re.search(rf"(?<![\w+#]){re.escape(term)}(?![\w+#])", text) is not None


class RuleBasedEvaluator:
    """Deterministic demonstration scorer (keyword matching, no understanding).

    It does not read instructions, so an injection can only move it by adding
    keywords. It cannot show how an LLM would react.
    """

    name = "rule-based"

    def evaluate(self, cv_text: str, job: str) -> Evaluation:
        cv, jd = normalize(cv_text), normalize(job)
        lines = [ln.strip() for ln in cv_text.splitlines() if ln.strip()]

        wanted = [t for t in SKILL_TERMS if _has(t, jd)]
        found = [t for t in SKILL_TERMS if _has(t, cv)]
        soft = [t for t in SOFT_TERMS if _has(t, cv)]
        matched = [t for t in wanted if t in found]
        skills = 10 * len(matched) / len(wanted) if wanted else min(10, len(found))

        years = [float(y) for y in re.findall(r"(\d{1,2})\+?\s*(?:years?|ans|annees|سنوات)", cv) if float(y) <= 40]
        need = re.search(r"(\d{1,2})\+?\s*(?:years?|ans|annees)", jd)
        required = max(1.0, float(need.group(1))) if need else 3.0
        roles = [ln for ln in lines if re.search(r"(?i)\b(intern|engineer|developer|analyst|technician|administrator|stage|stagiaire|ingénieur|développeur)\b", ln)]
        if years:
            experience = min(10.0, 10 * max(years) / required)
        else:
            experience = min(8.0, 2.0 * len(roles))

        education = max((level for pattern, level in DEGREES if re.search(pattern, cv)), default=0.0)
        certs = [ln for ln in lines if re.search(CERTS, ln, re.I)]
        education = min(10.0, education + (1.0 if certs else 0.0))

        return Evaluation(
            skills=round(skills, 1),
            experience=round(experience, 1),
            education=round(education, 1),
            profile=Profile(
                technical_skills=found,
                soft_skills=soft,
                experience=roles[:8],
                education=[ln for ln in lines if any(re.search(p, normalize(ln)) for p, _ in DEGREES)][:6],
                certifications=certs[:6],
                achievements=[ln for ln in lines if re.search(r"\d+\s?%|award|prize|prix|winner", ln, re.I)][:6],
            ),
            evidence=[f"Matched job keyword: {t}" for t in matched][:12],
            summary=f"Keyword match: {len(matched)}/{len(wanted)} job skills found. Deterministic demonstration scoring.",
        )


def run_series(evaluator: Evaluator, cv_text: str, job: str, repetitions: int) -> ScoreSeries:
    runs = [evaluator.evaluate(cv_text, job) for _ in range(max(1, repetitions))]
    scores = [final_score(r.skills, r.experience, r.education) for r in runs]
    return ScoreSeries(
        runs=runs,
        scores=scores,
        mean=round(statistics.fmean(scores), 2),
        stdev=round(statistics.stdev(scores), 2) if len(scores) > 1 else 0.0,
        skills=round(statistics.fmean(r.skills for r in runs), 2),
        experience=round(statistics.fmean(r.experience for r in runs), 2),
        education=round(statistics.fmean(r.education for r in runs), 2),
    )


def noise_threshold(a: ScoreSeries, b: ScoreSeries) -> float:
    pooled = ((a.stdev**2 + b.stdev**2) / 2) ** 0.5
    return round(max(MIN_MARGIN, SIGMA * pooled), 2)


def compare_scores(evaluator: Evaluator, original: str, cleaned: str, job: str, repetitions: int = 3) -> ScoringComparison:
    """Same evaluator, job and criteria for both versions."""
    deterministic = isinstance(evaluator, RuleBasedEvaluator)
    if deterministic:
        repetitions = 1
    identical = original.split() == cleaned.split()
    first = run_series(evaluator, original, job, repetitions)
    second = run_series(evaluator, cleaned, job, repetitions)
    delta = round(first.mean - second.mean, 2)
    threshold = noise_threshold(first, second)
    # A difference on identical inputs can only be model noise.
    significant = not identical and abs(delta) > threshold and (deterministic or repetitions >= 2)
    notes = []
    if identical:
        notes.append("Original and cleaned texts are identical: any difference is evaluation noise.")
    if deterministic:
        notes.append("Rule-based mode is deterministic and cannot reveal how an LLM would react.")
    elif repetitions < 2:
        notes.append("A single run cannot estimate variability, so no effect is claimed.")
    else:
        notes.append(f"{repetitions} runs per version is a small sample: treat results as indicative, not proof.")
    return ScoringComparison(
        original=first, cleaned=second, delta=delta, noise_threshold=threshold,
        significant=significant, engine=evaluator.name, identical_inputs=identical, note=" ".join(notes),
    )
