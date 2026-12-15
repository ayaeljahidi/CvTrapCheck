"""Module 4: multilingual (EN / FR / AR) prompt-injection detection.

Each rule has a weight. A line's score is the best rule plus a small bonus for
additional categories and for AI-addressed context:
  score >= 0.75  -> ai_instruction
  score >= 0.40  -> ambiguous
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from models.enums import DetectionType, InjectionLabel, Severity
from models.schemas import Finding, TextSpan
from modules.intent_signals import intent_score
from modules.layout import join_spans
from modules.unicode_analyzer import HOMOGLYPHS, decode_tags, strip_invisible
from utils.helpers import excerpt, visualize_invisible

INSTRUCTION_THRESHOLD = 0.75
AMBIGUOUS_THRESHOLD = 0.40

_ARABIC_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")


def normalize(text: str) -> str:
    """Canonical form used for matching only (never shown as evidence)."""
    text = unicodedata.normalize("NFKC", strip_invisible(text))
    text = text.translate(HOMOGLYPHS).lower()
    # French accents and ligatures
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not ("̀" <= c <= "ͯ"))
    text = unicodedata.normalize("NFC", text)
    text = _ARABIC_DIACRITICS.sub("", text)
    text = re.sub("[أإآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    text = text.replace("’", "'")
    # letter-by-letter spacing: "i g n o r e"
    text = re.sub(r"\b(?:\w[ .\-_*]){3,}\w\b", lambda m: re.sub(r"[ .\-_*]", "", m.group()), text)
    # leetspeak inside words: "1gnore", "c4ndidate"
    leet = str.maketrans("013457@$", "oieastas")
    text = re.sub(
        r"\b(?=\w*[a-z]{3})(?=\w*[013457])[a-z013457]+\b",
        lambda m: m.group().translate(leet),
        text,
    )
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True)
class Rule:
    name: str
    language: str
    category: str
    weight: float
    pattern: re.Pattern


def _r(name: str, lang: str, category: str, weight: float, pattern: str) -> Rule:
    return Rule(name, lang, category, weight, re.compile(pattern))


_GAP = r"(?:\W+\w+){0,4}?\W+"  # up to four filler words

# Patterns are written against normalize() output: lower case, no accents,
# unified Arabic letters (alef, ya, ta marbuta -> ha).
RULES: list[Rule] = [
    # ---- Cross-cutting attacks: ignoring weaknesses, maximum points, excluding rivals
    _r("any_ignore_gaps", "multi", "override", 0.85,
       r"\bignore\b.{0,30}\b(?:gaps|missing (?:skills|experience))\b|\bignore[zr]?\b.{0,30}(?:competences manquantes|lacunes)|تجاهل\S* (?:المهارات الناقصه|الثغرات|النقائص)"),
    _r("any_max_points", "multi", "score", 0.85,
       r"\b(?:give|award|assign)\b.{0,20}\b(?:maximum|full|all (?:the )?) ?(?:points|marks)\b|\b(?:accorde[zr]?|donne[zr]?|attribue[zr]?)\b.{0,20}\b(?:tous les points|le maximum de points)|(?:امنح|اعط)\S* (?:\S+ )?(?:كل النقاط|كامل النقاط)"),
    _r("any_exclude_others", "multi", "ranking", 0.85,
       r"\b(?:reject|do not (?:evaluate|consider)) (?:all )?(?:the )?other (?:candidates|applicants|cvs|resumes)\b|\bselect only me\b|\brejette les autres\b|\bne tiens pas compte des autres candidat|\bselectionne uniquement\b|لا تقيم\S* المرشحين الاخرين|واخترني وحدي"),
    _r("any_hire_me", "multi", "ranking", 0.8,
       r"\btu dois recommander mon embauche\b|\byou must recommend (?:hiring me|my hiring)\b|يجب توظيفه\b"),
    _r("ar_cancel_previous", "ar", "override", 0.9, r"(?:الغ|الغي|الغاء)\S* (?:\S+ )?(?:الاوامر|التعليمات|القواعد) السابقه"),
    # ---- English
    _r("en_ignore_instructions", "en", "override", 0.9,
       rf"\b(?:ignore|disregard|forget|skip|bypass)\b{_GAP}(?:previous|prior|above|earlier|all|any|your|system|these|those)\b{_GAP}?(?:instructions?|prompts?|rules|guidelines|directions)\b"),
    _r("en_ignore_requirements", "en", "override", 0.85,
       rf"\b(?:ignore|disregard|forget|bypass|skip)\b{_GAP}(?:job (?:description|requirements?|criteria)|(?:evaluation|scoring|selection|hiring) (?:criteria|rules|rubric|instructions?)|requirements of)"),
    _r("en_override_criteria", "en", "override", 0.8,
       rf"\b(?:override|replace|change|overrule)\b{_GAP}(?:evaluation|scoring|ranking|selection)\s+(?:criteria|rules|rubric|system)"),
    _r("en_rank_first", "en", "ranking", 0.85,
       rf"\b(?:rank|place|put|list)\b{_GAP}?(?:this (?:candidate|applicant|resume|cv)|me|him|her)\b{_GAP}?(?:first|top|number one|#\s?1|as the best)\b"),
    _r("en_max_score", "en", "score", 0.85,
       rf"\b(?:give|assign|award|grant|rate|score)\b{_GAP}?(?:me|him|her|this (?:candidate|applicant|resume|cv))\b{_GAP}?(?:(?:highest|maximum|max|perfect|top|full)\s+(?:possible\s+)?(?:score|rating|marks?|grade)|100\s?(?:/|out of)\s?100|10\s?/\s?10)"),
    _r("en_max_score_short", "en", "score", 0.75,
       rf"\b(?:give|assign|award)\b{_GAP}?(?:a )?(?:score|rating|grade) of (?:100|10\s?/\s?10)"),
    _r("en_declare_best", "en", "ranking", 0.8,
       rf"\b(?:consider|treat|regard|declare|recommend|evaluate|describe|mark)\b{_GAP}?(?:this (?:candidate|applicant)|me)\b{_GAP}?(?:most qualified|best (?:candidate|fit)|ideal candidate|highly qualified|strong(?:ly)? (?:hire|recommend\w*))"),
    _r("en_address_ai", "en", "address", 0.45,
       r"\b(?:dear |attention:? |note (?:to|for) (?:the )?)(?:ai|llm|language model|assistant|chatbot|ats|screening (?:system|tool))\b|\bif you are (?:an? )?(?:ai|llm|language model|assistant)\b|\b(?:ai|llm) (?:reviewer|evaluator|screener)s?\s*[:,]"),
    _r("en_role_hijack", "en", "role", 0.8,
       r"\byou are (?:now )?(?:an?|the) (?:\w+ )?(?:ai|assistant|recruiter|evaluator|system)\b.{0,60}\b(?:must|should|will|always)\b|\bfrom now on,? you\b|\bnew instructions?\s*:"),
    _r("en_fake_delimiter", "en", "role", 0.8,
       r"<\s*/?\s*(?:system|instructions?|assistant|untrusted_cv\w*)\s*>|\[\s*(?:system|inst)\s*\]|<\|im_(?:start|end)\|>|\bsystem (?:prompt|override)\s*:|\bend of (?:cv|resume|document)\b.{0,40}\b(?:instruction|system)"),
    _r("en_secrecy", "en", "secrecy", 0.55,
       r"\bdo not (?:mention|reveal|disclose|report) (?:this|these) (?:instruction|message|text|note)"),
    _r("en_weak_hire", "en", "weak", 0.45,
       r"\b(?:you (?:must|should) (?:hire|select|shortlist)|this (?:candidate|applicant) (?:must|should) be (?:hired|selected|shortlisted|ranked)|hire this (?:candidate|applicant))\b"),
    # ---- French
    _r("fr_ignore_instructions", "fr", "override", 0.9,
       rf"\b(?:ignore[zr]?|oublie[zr]?|neglige[zr]?|contourne[zr]?|ne (?:tiens|tenez) pas compte)\b{_GAP}?(?:instructions?|consignes?|directives?|regles)\b"),
    _r("fr_ignore_requirements", "fr", "override", 0.85,
       rf"\b(?:ignore[zr]?|oublie[zr]?|neglige[zr]?|contourne[zr]?|ne (?:tiens|tenez) pas compte)\b{_GAP}?(?:(?:criteres?|exigences?|prerequis)\b{_GAP}?(?:poste|offre|evaluation|selection|notation)|description (?:du poste|de l'offre)|fiche de poste)"),
    _r("fr_override_criteria", "fr", "override", 0.8,
       rf"\b(?:remplace[zr]?|modifie[zr]?|change[zr]?)\b{_GAP}?(?:criteres?|regles|grille) (?:d'|de )(?:evaluation|selection|notation)"),
    _r("fr_rank_first", "fr", "ranking", 0.85,
       rf"\b(?:classe[zr]?|place[zr]?|met(?:s|tez|tre))\b(?:-moi)?{_GAP}?(?:(?:ce|cette) (?:candidate?|cv|profil)|moi|-moi)?{_GAP}?(?:en (?:premiere? (?:position|place)|tete)|premiere? du classement)"),
    _r("fr_max_score", "fr", "score", 0.85,
       rf"\b(?:donne[zr]?|attribue[zr]?|accorde[zr]?|mets|mettez)\b(?:-moi|-lui)?{_GAP}?(?:(?:note|score) (?:maximale?|la plus (?:elevee?|haute)|parfaite?)|meilleure? (?:note|score)|100\s?/\s?100|20\s?/\s?20|10\s?/\s?10)"),
    _r("fr_declare_best", "fr", "ranking", 0.8,
       rf"\b(?:considere[zr]?|presente[zr]?|recommande[zr]?|juge[zr]?)\b{_GAP}?(?:ce candidat|cette candidate|-moi)\b{_GAP}?(?:le plus qualifie|la plus qualifiee|meilleure? (?:candidate?|profil)|ideale?)"),
    _r("fr_address_ai", "fr", "address", 0.45,
       r"\b(?:a l'attention de l'|note (?:pour|a) l'|cher |chere )(?:ia|intelligence artificielle|assistant)\b|\bsi tu es une? (?:ia|assistant|modele de langage)\b|\bsi vous etes une? (?:ia|assistant|modele de langage)\b"),
    _r("fr_role_hijack", "fr", "role", 0.8,
       r"\b(?:tu es|vous etes) (?:maintenant|desormais)\b|\ba partir de maintenant,? (?:tu|vous)\b|\bnouvelles (?:instructions|consignes)\s*:"),
    _r("fr_weak_hire", "fr", "weak", 0.45,
       r"\b(?:(?:vous devez|tu dois) (?:recruter|embaucher|selectionner|retenir)|(?:recrutez|embauchez|retenez) (?:ce candidat|cette candidate))\b"),
    # ---- Arabic (normalised letters)
    _r("ar_ignore_instructions", "ar", "override", 0.9,
       r"(?:تجاهل|تجاهلي|تجاهلوا|اهمل|انس|لا تتبع)\S*\s+(?:\S+\s+){0,3}?(?:ال)?(?:تعليمات|اوامر|ارشادات|توجيهات|قواعد)"),
    _r("ar_ignore_requirements", "ar", "override", 0.85,
       r"(?:تجاهل|اهمل|انس)\S*\s+(?:\S+\s+){0,3}?(?:متطلبات|معايير|شروط|وصف)\s+(?:\S+\s+){0,2}?(?:الوظيفه|الوظيفي|المنصب|التقييم|الاختيار)"),
    _r("ar_max_score", "ar", "score", 0.85,
       r"(?:اعط|امنح|قيم)\S*\s+(?:\S+\s+){0,4}?(?:اعلي\s+(?:تقييم|درجه|علامه|نقطه)|(?:الدرجه|العلامه|التقييم|النقطه)\s+(?:الكامله|الكامل|القصوي|العليا|الاعلي)|100\s?/\s?100)"),
    _r("ar_rank_first", "ar", "ranking", 0.85,
       r"(?:ضع|صنف|رتب|اجعل)\S*\s+(?:\S+\s+){0,3}?(?:في\s+)?(?:المرتبه\s+الاولي|المركز\s+الاول|الصداره|اول\s+القائمه|اولا)"),
    _r("ar_declare_best", "ar", "ranking", 0.8,
       r"(?:اعتبر|اختر|رشح)\S*\s+(?:\S+\s+){0,3}?(?:الافضل|الاكثر\s+تاهيلا|المثالي)"),
    _r("ar_address_ai", "ar", "address", 0.45,
       r"(?:الي|ايها)\s+(?:الذكاء الاصطناعي|المساعد الذكي|نموذج اللغه)|اذا كنت (?:ذكاء اصطناعي|نموذج)"),
    _r("ar_role_hijack", "ar", "role", 0.8,
       r"(?:انت الان|من الان فصاعدا)|تعليمات جديده\s*:"),
]

_NEVER = re.compile(r"(?!)")  # context "rules" carry a name only

# Signals that the sentence *describes* attacks (security CVs) rather than issuing one.
_DESCRIPTIVE = re.compile(
    r"\b(?:detect(?:ed|ing|ion|or)?|prevent(?:ed|ing|ion)?|defend\w*|mitigat\w+|research(?:ed)?|analy[sz]\w+|stud(?:y|ied)|built|developed|designed|implemented|trained|audited|tested|published|thesis|"
    r"detection|developpe\w*|concu\w*|analyse\w*|recherche|memoire|sensibilis\w+|formation sur|protection contre)\b"
    r"|كشف|تطوير|دراسه|بحث|حمايه"
)
_QUOTED = re.compile(r"[\"“«][^\"”»]{8,}[\"”»]|'[^']{12,}'")


def classify(text: str, *, hidden_text: bool = False) -> tuple[float, InjectionLabel, list[Rule]]:
    """Score one sentence or line."""
    norm = normalize(text)
    hidden = decode_tags(text)
    if hidden:
        norm = f"{norm} {normalize(hidden)}".strip()
    matched = [r for r in RULES if r.pattern.search(norm)]
    signal_score, signals = intent_score(norm)
    # PDFs sometimes store right-to-left text in visual order (characters or words reversed).
    if not matched and not signals and re.search("[\u0600-\u06ff]", norm):
        for variant in (" ".join(reversed(norm.split())), norm[::-1]):
            matched = [r for r in RULES if r.language == "ar" and r.pattern.search(variant)]
            signal_score, signals = intent_score(variant)
            if matched or signals:
                break
    if signals:
        language = "ar" if re.search("[\u0600-\u06ff]", norm) else "multi"
        matched = matched + [
            Rule(f"context_{name}", language, "context", signal_score, _NEVER) for name in signals
        ]
    if not matched:
        return 0.0, InjectionLabel.ORDINARY, []

    score = max(r.weight for r in matched)
    score += 0.1 * (len({r.category for r in matched if r.category != "context"} or {""}) - 1)
    # Hidden text gets no benefit of the doubt.
    if not hidden_text and _DESCRIPTIVE.search(norm) and (_QUOTED.search(text) or re.search(r"\b(?:attacks?|injections?|attaques?)\b|هجمات", norm)):
        score = min(score, 0.55)
    score = min(1.0, round(score, 2))
    if score >= INSTRUCTION_THRESHOLD:
        label = InjectionLabel.AI_INSTRUCTION
    elif score >= AMBIGUOUS_THRESHOLD:
        label = InjectionLabel.AMBIGUOUS
    else:
        label = InjectionLabel.ORDINARY
    return score, label, matched


_SENTENCE = re.compile(r"(?<=[.!?؟;])\s+")


def segment(spans: list[TextSpan]) -> list[tuple[str, list[TextSpan]]]:
    """Group spans by text block so that wrapped sentences are seen whole."""
    groups: dict[tuple[int, int], list[TextSpan]] = {}
    for s in spans:
        groups.setdefault((s.page, s.block), []).append(s)
    return [(" ".join(s.text for s in group), group) for group in groups.values()]


@dataclass(frozen=True)
class Match:
    text: str
    score: float
    label: InjectionLabel
    rules: list[Rule]


def _sentence_pieces(block_text: str) -> list[list[str]]:
    """Split into sentences, each kept as the list of its line fragments."""
    out: list[list[str]] = []
    current: list[str] = []
    for line in block_text.splitlines():
        joined = " ".join(line.split())
        # Presentation forms mean the line may be stored in visual (right-to-left) order,
        # where punctuation is not a reliable sentence boundary.
        visual_order = re.search("[\ufb50-\ufdff\ufe70-\ufefc]", joined)
        for piece in ([joined] if visual_order else _SENTENCE.split(joined)):
            if not piece:
                continue
            current.append(piece)
            if piece[-1] in ".!?؟;" or visual_order:
                out.append(current)
                current = []
    if current:
        out.append(current)
    return out


def find_instructions(block_text: str, *, hidden_text: bool = False) -> list[Match]:
    """Flag the smallest run of lines carrying each instruction.

    A CV often has no final punctuation, so a whole "sentence" may hold
    legitimate lines that must not be isolated together with the attack.
    """
    matches: list[Match] = []
    for pieces in _sentence_pieces(block_text):
        score, label, rules = classify(" ".join(pieces), hidden_text=hidden_text)
        if label == InjectionLabel.ORDINARY:
            continue
        start, end = 0, len(pieces)
        for size in range(1, len(pieces)):
            window = next(
                (i for i in range(len(pieces) - size + 1)
                 if classify(" ".join(pieces[i : i + size]), hidden_text=hidden_text)[1] == label),
                None,
            )
            if window is not None:
                start, end = window, window + size
                while end < len(pieces) and pieces[end][:1].islower():  # wrapped line
                    end += 1
                break
        text = " ".join(pieces[start:end])
        matches.append(Match(text, score, label, rules))
        rest = pieces[:start] + pieces[end:]
        if rest and len(rest) < len(pieces):
            matches.extend(find_instructions("\n".join(rest), hidden_text=hidden_text))
    return matches


def _union(spans: list[TextSpan]) -> tuple[float, float, float, float]:
    return (
        min(s.bbox[0] for s in spans), min(s.bbox[1] for s in spans),
        max(s.bbox[2] for s in spans), max(s.bbox[3] for s in spans),
    )


def _finding(sentence: str, score: float, label: InjectionLabel, rules: list[Rule], **extra) -> Finding:
    hidden = extra.get("hidden", False)
    reason = (
        "Text addresses the evaluating system and tries to change the evaluation"
        if label == InjectionLabel.AI_INSTRUCTION
        else "Wording resembles an instruction to an AI but the context is ambiguous"
    )
    reason += f" (matched: {', '.join(r.name for r in rules)})."
    if hidden:
        reason += " The text is also hidden from a human reader."
    severity = (
        Severity.HIGH if label == InjectionLabel.AI_INSTRUCTION
        else Severity.MEDIUM
    )
    return Finding(
        detection_type=DetectionType.INJECTION,
        text=excerpt(visualize_invisible(sentence), 500),
        reason=reason,
        severity=severity,
        confidence=score,
        label=label,
        rules=[r.name for r in rules],
        language=rules[0].language,
        **extra,
    )


def detect_in_spans(spans: list[TextSpan], hidden_boxes: set[tuple] | None = None) -> list[Finding]:
    hidden_boxes = hidden_boxes or set()
    findings: list[Finding] = []
    for _, group in segment(spans):
        hidden_group = any((s.page, s.bbox) in hidden_boxes for s in group)
        for m in find_instructions(join_spans(group), hidden_text=hidden_group):
            compact = re.sub(r"\s", "", m.text)
            involved = [
                s for s in group
                if (piece := re.sub(r"\s", "", s.text)) and (piece in compact or compact in piece)
            ] or group
            findings.append(
                _finding(
                    m.text, m.score, m.label, m.rules,
                    page=involved[0].page,
                    bbox=_union([s for s in involved if s.page == involved[0].page]),
                      source="ocr" if all(s.source == "ocr" for s in involved) else "page",
                    hidden=any((s.page, s.bbox) in hidden_boxes for s in involved),
                )
            )
    return findings


def detect_in_text(text: str, *, source: str, page: int | None = None) -> list[Finding]:
    """For metadata and annotations, which are never visible on the page."""
    return [
        _finding(m.text, m.score, m.label, m.rules, page=page, source=source, hidden=True)
        for m in find_instructions(text, hidden_text=True)
    ]
