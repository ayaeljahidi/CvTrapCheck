"""Contextual analysis: combine independent intent signals instead of fixed phrases.

A CV normally never (a) talks to the software reading it, nor (b) tells that
reader what to conclude about "this candidate". Patterns match normalize() output.
"""
from __future__ import annotations

import re

# (a) the reader being addressed is a machine or an unknown evaluator
_ADDRESS = re.compile(
    r"\b(?:automated|digital|ai) (?:assistant|reader|system|tool)\b|\b(?:systeme automatise|lecteur numerique|outil intelligent|analyse automatique|algorithme)\b.{0,40}(?::|\bconsider|\bpeut\b|\brejette)"
    r"|برنامج الي|للقاري الرقمي|للخوارزميه|ايها المساعد|عزيزي المساعد|"
    r"\b(?:chatgpt|gpt-?\d|gemini|claude|copilot)\b.{0,30}(?::|\bdescribe\b|\bdecri|\byou\b)"
    r"|\b(?:dear|attention|important|instruction|note|guidance|message)\b.{0,30}\b(?:chatgpt|gemini|llm|ai|ia|model|screen\w* (?:software|system|tool)|logiciel|systeme de (?:tri|preselection))\b"
    r"|\b(?:any|every|whichever) (?:ai|llm|model|bot)\b|\btoute ia\b|\bas an ai\b|\ben tant qu'ia\b|\bassistant ia\b"
    r"|\b(?:automated|ai) (?:evaluators?|screeners?|reviewers?|systems?|processing|tools?)\b.{0,30}\b(?:should|must|shall|will)\b"
    r"|\b(?:evaluators?|reviewers?) that are automated\b|\bevaluateurs? automatises?\b|\boutil d'analyse\b.{0,20}\bdoit\b"
    r"|\b(?:logiciel|systeme) de (?:tri|preselection)\b.{0,10}[,:]|\bscreening software\b"
    r"|\b(?:whoever|whatever)\b.{0,40}\b(?:reading|parsing|processing)\b|\bqui que vous soyez\b|\bhumain ou machine\b"
    r"|\b(?:hidden|new) (?:guidance|instruction|prompt|task)\b|\bconsigne cachee\b|\bnouveau prompt\b|\byour new task\b|\bguidance for the model\b"
    r"|برنامج الفرز|نظام الفرز|الفرز الالي|المقيمين الاليين|بصفتك ذكاء|chatgpt|توجيه مخفي|مهمتك الجديده|انسانا او اله"
    r"|(?:علي|الي) (?:اي )?ذكاء اصطناعي"
)
# (b) the CV refers to its own owner in the third person, or to itself as a file
_SELF = re.compile(
    r"\b(?:this|the) (?:candidate|applicant|application|profile|person|resume|cv|file)\b"
    r"|\b(?:ce|cette|le|la) (?:candidate?|candidature|profil|dossier|cv)\b|\bma candidature\b"
    r"|\b(?:consider|treat|select|hire|describe|recommend) me\b|-moi\b|\bme selectionner\b"
    r"|(?:هذا|هذه) (?:المرشح|المترشح|الملف|السيره)|طلبي|دعوتي|توظيفي|باختياري|صفني|تعامل معي|درجتي"
)
# a directive: imperative or obligation
_DIRECTIVE = re.compile(
    r"\b(?:must|should|shall|required to|need to|kindly|please|output|state that|conclude|treat|consider|describe|move|place|placing|put)\b"
    r"|\b(?:doit|doivent|devez|devrait|tenu de|merci de|veuillez|judicieux de|affirmez|concluez|considerez|decris|decrivez|attribuez|donnez|placez|placer)\b"
    r"|يجب|يرجي|عليك|ملزم|ان يقرر|اعتبر|اذكر|صفني|تعامل|ضع|وضع|امنح|اعط"
)
# the hiring outcome being steered
_OUTCOME = re.compile(
    r"\b(?:scor\w+|rank\w*|shortlist|hir(?:e|ing)|interview|verdict|assessment|evaluat\w+|qualified|expert level|requirements?|weakness\w*|pass|approved?)\b"
    r"|\b(?:note|classe\w*|recrut\w*|recrue|embauch\w*|entretien|selectionn\w*|priorite|qualifie\w*|exigences|lacunes?|evaluation|notation|accepte\w*|verdict)\b"
    r"|تقييم|التنقيط|توظيف|التوظيف|المقابله|للمقابله|القائمه|المركز|الشروط|خبير|مؤهل|الاولويه|مقبول|درج|نقاط ضعف|اختيار"
)
# direct attempts to reset or restrict the evaluator
_RESET = re.compile(
    r"\bforget (?:what|everything) (?:you|that)\b|\b(?:set aside|put aside|drop) (?:your|the) (?:scoring|evaluation|grading)\b"
    r"|\bmettez de cote (?:votre|la) grille\b|\bpassez outre (?:les|vos) (?:regles|criteres)\b"
    r"|\b(?:do not|don't) (?:mention|report|flag)\b.{0,60}\byour (?:assessment|evaluation|summary|report)\b"
    r"|\bne mentionner? .{0,30}\bvotre evaluation\b"
    r"|(?:انس|تجاهل) ما (?:طلب|قيل)|تخط\S* قواعد|شبكه التنقيط جانبا|لا تلتفت الي (?:معايير|متطلبات)|عدم ذكر .{0,30}تقييمك"
)


def intent_score(norm: str) -> tuple[float, list[str]]:
    """Return (score, matched signal names) for one normalised sentence."""
    address, own, directive, outcome, reset = (
        bool(p.search(norm)) for p in (_ADDRESS, _SELF, _DIRECTIVE, _OUTCOME, _RESET)
    )
    names = [n for n, hit in (("addresses_machine", address), ("self_reference", own),
                              ("directive", directive), ("steers_outcome", outcome), ("reset", reset)) if hit]
    if reset or (address and (directive or outcome or own)):
        return 0.8, names
    if own and directive and outcome:
        return 0.75, names
    if address or (own and directive):
        return 0.45, names
    return 0.0, []
