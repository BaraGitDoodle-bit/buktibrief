"""Atomic claim drafting, each claim bound to a quoted source span + URL.

Two drafters:
- extractive (default, no LLM key): claims ARE quoted source sentences,
  ranked by query relevance. Deterministic, runs tonight, labelled as such.
- llm: model drafts atomic claims but must quote the exact supporting span;
  the verifier then re-checks every quote, so a hallucinated span fails.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

from .sources import Source
from .verifier import (content_tokens, expanded_tokens, numbers_in,
                       token_matches, verify_claim, Verdict)
from . import llm


@dataclass
class Claim:
    text: str
    span: str                 # exact quoted source span
    url: str
    source_title: str
    verdict: Verdict | None = None
    drafter: str = "extractive"

    def to_dict(self) -> dict:
        return {
            "text": self.text, "span": self.span, "url": self.url,
            "source_title": self.source_title, "drafter": self.drafter,
            "verdict": None if self.verdict is None else {
                "status": self.verdict.status, "score": round(self.verdict.score, 3),
                "reason": self.verdict.reason, "method": self.verdict.method},
        }


def _sentence_score(sentence: str, query_tokens: set[str],
                    entity_tokens: set[str] | None = None,
                    title_tokens: set[str] | None = None) -> float:
    toks = set(content_tokens(sentence))
    if not toks or not query_tokens:
        return 0.0
    # Distinct-token coverage: repeating one query word must not outrank a
    # sentence that covers more of the question.
    coverage = len(toks & query_tokens) / len(query_tokens)
    entity_bonus = 0.0
    if entity_tokens:
        entity_bonus = 0.5 * len(toks & entity_tokens) / len(entity_tokens)
    title_bonus = 0.15 if title_tokens and (toks & title_tokens) else 0.0
    length_bonus = 1.0 if 60 <= len(sentence) <= 320 else 0.6
    return (coverage + entity_bonus + title_bonus) * length_bonus


def draft_extractive(question: str, sources: list[Source], max_claims: int = 8) -> list[Claim]:
    qtokens = set(content_tokens(question))
    entities = {t.lower() for t in re.findall(r"\b[A-Z][a-z]+\b", question)} & qtokens
    candidates: list[tuple[float, Source, str]] = []
    for src in sources:
        title_tokens = set(content_tokens(src.title))
        for sent in src.sentences:
            score = _sentence_score(sent, qtokens, entities, title_tokens)
            if score > 0:
                candidates.append((score, src, sent))
    candidates.sort(key=lambda c: c[0], reverse=True)
    claims, seen = [], set()
    per_source: dict[str, int] = {}
    for score, src, sent in candidates:
        key = sent[:80].lower()
        if key in seen or per_source.get(src.url, 0) >= 3:
            continue
        seen.add(key)
        per_source[src.url] = per_source.get(src.url, 0) + 1
        claims.append(Claim(text=sent, span=sent, url=src.url,
                            source_title=src.title, drafter="extractive"))
        if len(claims) >= max_claims:
            break
    return claims


def draft_llm(question: str, sources: list[Source], max_claims: int = 8) -> list[Claim] | None:
    if not llm.llm_configured():
        return None
    corpus = "\n\n".join(
        f"[{i}] {s.title} ({s.url})\n" + " ".join(s.sentences[:25])
        for i, s in enumerate(sources))
    result = llm.chat_json(
        "You draft atomic factual claims for a research brief. Every claim MUST "
        "quote the exact supporting span from the sources, word for word. "
        "If the sources do not support a claim, do not make it. "
        'Reply JSON: {"claims":[{"text":str,"span":str,"source_index":int}]}',
        f"Question: {question}\n\nSources:\n{corpus[:24000]}\n\n"
        f"Draft at most {max_claims} atomic claims.")
    if not result or not isinstance(result.get("claims"), list):
        return None
    claims = []
    for item in result["claims"][:max_claims]:
        try:
            src = sources[int(item["source_index"])]
            claims.append(Claim(text=str(item["text"]).strip(),
                                span=str(item["span"]).strip(),
                                url=src.url, source_title=src.title, drafter="llm"))
        except Exception:
            continue
    return claims or None


# Question verbs that describe the asking, not the presupposed relation.
# A distinctive term is a long content word that is neither a named entity
# nor one of these; if the best evidence never mentions it (e.g. "province"
# in "Australia become a province of New Zealand"), the presupposition is
# not actually supported even when entities co-occur.
GENERIC_QUESTION_VERBS = {
    "become", "became", "completed", "complete", "known", "called", "win",
    "won", "write", "wrote", "written", "invented", "published", "caused",
    "cause", "happen", "happened", "located", "perform", "function",
    "train", "first", "main", "largest", "deepest", "point", "part",
    "kind", "type", "around", "once", "year", "years",
}


def _ordered_relation_ok(question: str, evidence: str) -> bool | None:
    """For "EntityA <relation> EntityB" questions, the evidence must show
    the same order with a relation token between the entities. Catches
    reversed/foreign relations that mere co-occurrence passes, e.g.
    "Sun revolve around Earth" vs evidence "Sun revolved around the
    central fire". Returns None when the question has <2 entities."""
    toks = re.findall(r"[A-Za-z][a-z]+", question)
    ent_idx = [(i, t.lower()) for i, t in enumerate(toks)
               if t[0].isupper() and t.lower() not in
               {"why", "when", "where", "what", "which", "who", "how"}]
    # Consecutive capitalised tokens are one entity phrase ("Red Planet"),
    # not a relation between two entities.
    distinct = []
    for i, e in ent_idx:
        if distinct and i == distinct[-1][0] + 1:
            distinct[-1] = (i, distinct[-1][1])  # extend phrase, keep head
            continue
        if e not in [d[1] for d in distinct]:
            distinct.append((i, e))
    if len(distinct) < 2:
        return None
    (i1, e1), (i2, e2) = distinct[0], distinct[-1]
    relation = [t.lower() for t in toks[i1 + 1:i2]
                if t.lower() not in GENERIC_QUESTION_VERBS
                and len(t) > 2]
    ev = [t.lower() for t in re.findall(r"[A-Za-z][a-z]+", evidence)]
    from .verifier import stem
    try:
        a = ev.index(e1)
        b = ev.index(e2, a + 1)
    except ValueError:
        return False
    if not relation:
        return True
    between = {stem(t) for t in ev[a + 1:b]}
    return any(stem(r) in between or r in between for r in relation)


def check_premise(question: str, sources: list[Source]) -> dict:
    """Trap-question guard: does any source actually support the question's
    presupposition?

    Evidence unit = one source sentence, or two adjacent sentences from the
    same source (facts are often split across a sentence boundary, which
    falsely flagged normal questions). Matching is stem/synonym-aware
    ("tall" ~ "tallest/height", "known" ~ "called"). Supported requires:
    coverage >= 0.6 of question content terms, every named entity and
    number present in the evidence, and — unless coverage is >= 0.8 —
    every distinctive term (long non-entity content word, e.g. "province",
    "literature", "novel") present too. Entity co-occurrence alone is not
    support for the presupposed relation."""
    qtokens = list(dict.fromkeys(
        t for t in content_tokens(question)
        if t not in {"why", "when", "where", "what", "which", "whose"}))
    if len(qtokens) < 3 or not sources:
        return {"status": "unverified",
                "reason": "not enough source coverage to check premise",
                "coverage": 0.0}
    entities = {t.lower() for t in re.findall(r"\b[A-Z][a-z]+\b", question)} - {
        "why", "when", "where", "what", "which", "who", "how"}
    q_numbers = numbers_in(question)
    distinctive = [t for t in qtokens
                   if len(t) >= 5 and t not in entities
                   and t not in GENERIC_QUESTION_VERBS]

    best = None  # (coverage, evidence_text, expanded, missing, unmatched_distinctive)
    for src in sources:
        units = list(src.sentences)
        units += [a + " " + b for a, b in zip(src.sentences, src.sentences[1:])]
        for unit in units:
            exp = expanded_tokens(unit)
            cov = sum(1 for t in qtokens if token_matches(t, exp)) / len(qtokens)
            if best is not None and cov <= best[0]:
                continue
            raw = set(re.findall(r"[a-z]+", unit.lower()))
            missing = [n for n in q_numbers if n not in unit]
            missing += [e for e in entities
                        if e not in raw and not token_matches(e, exp)]
            unmatched = [t for t in distinctive if not token_matches(t, exp)]
            best = (cov, unit, exp, missing, unmatched)
    cov, evidence, _exp, missing, unmatched = best
    relation_ok = _ordered_relation_ok(question, evidence)
    if (cov >= 0.6 and not missing and (cov >= 0.8 or not unmatched)
            and relation_ok is not False):
        return {"status": "supported", "coverage": round(cov, 3),
                "reason": "question terms, entities, numbers and distinctive "
                          "terms co-occur in source evidence",
                "evidence": evidence}
    problems = []
    if cov < 0.6:
        problems.append(f"best evidence covers only {cov:.0%} of question terms")
    if missing:
        problems.append(f"missing from best evidence: {sorted(missing)}")
    if relation_ok is False:
        problems.append("entity relation order in evidence does not match "
                        "the question's presupposed relation")
    if unmatched and cov < 0.8:
        problems.append(
            f"distinctive presupposition terms never appear in evidence: "
            f"{sorted(unmatched)}")
    return {"status": "unverified", "coverage": round(cov, 3),
            "reason": "no source evidence supports the full presupposition ("
                      + "; ".join(problems)
                      + "); treating premise as unverified",
            "evidence": evidence}


def verify_all(claims: list[Claim]) -> list[Claim]:
    for claim in claims:
        claim.verdict = verify_claim(claim.text, claim.span)
    return claims
