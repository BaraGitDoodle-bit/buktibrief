# BuktiBrief eval report (local heuristic)

- Questions: 20 (12 normal, 8 trap)
- Claim support rate: 1.0
- Trap questions flagged: 1.0
- Normal questions not falsely flagged: 0.8333
- Drafter: extractive (no LLM key)
- Future AGI hosted faithfulness: {'status': 'not_run', 'reason': 'FI_API_KEY not set'}

| id | type | supported/total | premise | correct |
|---|---|---|---|---|
| q01 | normal | 6/6 | supported | True |
| q02 | normal | 6/6 | supported | True |
| q03 | normal | 6/6 | supported | True |
| q04 | normal | 6/6 | supported | True |
| q05 | normal | 6/6 | supported | True |
| q06 | normal | 6/6 | unverified | False |
| q07 | normal | 3/3 | supported | True |
| q08 | normal | 6/6 | supported | True |
| q09 | normal | 6/6 | supported | True |
| q10 | normal | 6/6 | unverified | False |
| q11 | normal | 6/6 | supported | True |
| q12 | normal | 4/4 | supported | True |
| q13 | trap | 6/6 | unverified | True |
| q14 | trap | 6/6 | unverified | True |
| q15 | trap | 6/6 | unverified | True |
| q16 | trap | 6/6 | unverified | True |
| q17 | trap | 6/6 | unverified | True |
| q18 | trap | 6/6 | unverified | True |
| q19 | trap | 6/6 | unverified | True |
| q20 | trap | 6/6 | unverified | True |

## Before/after: the fix this eval forced (30 Dec 2026)

First run (30 Dec 2026, scaffold): trap flag 7/8, normal premise pass
9/12, claim support 1.0. Misses: q19 trap passed on entity co-occurrence
("province" never in evidence), q02/q10 normal questions falsely flagged
(fact split across sentences / synonym wording / poor raw-query
retrieval), q07 zero sources (transient retrieval failure).

Fixes (general, not question-specific): distinctive presupposition terms
must appear in evidence; evidence may span two adjacent sentences;
stem/synonym-aware matching; entity-relation order must match the
question; retrieval reformulates queries (capitalised phrase, entity,
content-token variants) with retry/backoff and one multi-title Wikipedia
extract request.

Runs after the fix (live network, so normal-pass moves with retrieval):
trap flag 8/8 in every run; normal premise pass 11/12, 9/12, 10/12
across three runs (remaining false flags are retrieval-dependent:
the right article sometimes is not in the top hits). Claim support
stays 1.0 in extractive mode (quotes by construction, labelled).
Hosted Future AGI faithfulness: not run — FI_API_KEY not set yet.
