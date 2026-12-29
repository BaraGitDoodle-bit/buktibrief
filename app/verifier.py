"""Independent claim verifier.

Heuristic mode (no LLM): token containment of claim in cited span, hard checks
on numbers/dates, negation mismatch. LLM mode upgrades verdicts when a
provider key is configured (see app/llm.py). A claim is only ever SUPPORTED
when its cited span actually contains it; anything else is dropped or flagged.
"""
from __future__ import annotations
import re
from dataclasses import dataclass

STOP = set("""a an the and or of to in on for with as by at from is are was were be been
being it its this that these those which who whom what when where why how do does did
can could should would may might not no yes if then than so such into about over under
after before between during each other more most many much also only own same s t""".split())

NEGATIONS = {"not", "no", "never", "none", "cannot", "n't", "without", "fails", "failed"}


SYNONYM_GROUPS = [
    {"known", "called", "nicknamed", "named"},
    {"tall", "height", "tallest"},
    {"completed", "completion", "finished", "constructed", "built"},
    {"become", "became", "becomes"},
    {"win", "won", "wins", "awarded"},
    {"write", "wrote", "written", "authored"},
    {"invented", "invent", "created", "developed"},
    {"published", "publication", "released"},
    {"largest", "biggest"},
    {"capital", "capitol"},
]
_SYN = {}
for _g in SYNONYM_GROUPS:
    for _w in _g:
        _SYN.setdefault(_w, set()).update(_g)


def stem(token: str) -> str:
    """Crude suffix stemmer: completed/completion -> complet, tallest -> tall."""
    t = token.lower()
    for suf in ("ational", "ation", "ition", "ing", "edly", "ed", "est", "ly", "es", "s"):
        if t.endswith(suf) and len(t) - len(suf) >= 3:
            t = t[: -len(suf)]
            break
    return t


def expanded_tokens(text: str) -> set[str]:
    """Content tokens + stems + synonym-group members, for premise matching.
    Deliberately NOT used for claim verification, which stays literal."""
    out: set[str] = set()
    for t in content_tokens(text):
        out.add(t)
        out.add(stem(t))
        for syn in _SYN.get(t, ()):  # synonym surface forms and their stems
            out.add(syn)
            out.add(stem(syn))
    return out


def token_matches(token: str, expanded: set[str]) -> bool:
    return token in expanded or stem(token) in expanded


def content_tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9][a-z0-9\-']*", text.lower())
            if t not in STOP and len(t) > 2]


def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,\.]*%?", text))


@dataclass
class Verdict:
    status: str          # supported | unsupported | contradicted
    score: float         # 0..1 containment of claim content tokens in span
    reason: str
    method: str = "heuristic"


def verify_claim(claim_text: str, span: str) -> Verdict:
    if not span or not span.strip():
        return Verdict("unsupported", 0.0, "claim has no cited source span")
    claim_tokens = content_tokens(claim_text)
    if not claim_tokens:
        return Verdict("unsupported", 0.0, "claim has no verifiable content")
    span_tokens = set(content_tokens(span))
    hit = sum(1 for t in claim_tokens if t in span_tokens)
    score = hit / len(claim_tokens)

    claim_nums, span_nums = numbers_in(claim_text), numbers_in(span)
    missing_nums = claim_nums - span_nums
    if missing_nums:
        return Verdict("unsupported", score,
                       f"numbers not in cited span: {sorted(missing_nums)}")

    claim_neg = bool(NEGATIONS & set(re.findall(r"[a-z']+", claim_text.lower())))
    span_neg = bool(NEGATIONS & set(re.findall(r"[a-z']+", span.lower())))
    if score >= 0.55 and claim_neg != span_neg:
        return Verdict("contradicted", score,
                       "negation mismatch between claim and cited span")

    if score >= 0.75:
        return Verdict("supported", score, "claim content contained in cited span")
    if score >= 0.5:
        return Verdict("unsupported", score,
                       "partial overlap only; not enough to publish as fact")
    return Verdict("unsupported", score, "cited span does not contain this claim")
