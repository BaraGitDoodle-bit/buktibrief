# BuktiBrief — Future AGI Hacks submission draft

- **Track:** 05 — Research & knowledge work ("find, check, explain
  information people can trust")
- **Team:** The Android AI Architect (solo) — Nur Toha Mubarak, Indonesia
- **Deadline:** 7 Jan 2027 23:59 IST, via Geek Room Spaces dashboard

## Problem statement

AI research agents hallucinate citations: they state facts with confident
references that do not contain the claim, and they answer false-premise
questions as if the premise were true. For knowledge work that is worse
than no answer, because the fake citation manufactures trust.

## What BuktiBrief does

Ask a question. BuktiBrief retrieves free sources (Wikipedia API +
DuckDuckGo HTML, no key), drafts the brief as atomic claims where **every
claim is bound to a quoted source span + URL**, then an **independent
verifier** re-reads each cited span and marks the claim supported,
unsupported, or contradicted (hard checks: every number in the claim must
appear in the span; negation must match). Only supported claims enter the
brief; caught claims are shown with reasons, never silently kept. A
**premise check** runs first: the question's entities, numbers, and
distinctive presupposition terms must actually co-occur in source evidence
with the same entity-relation order, so trap questions ("Why did Jakarta
become the capital of Malaysia in 2020?") are flagged unverified instead
of answered. Export is blocked until a **human approves** the run.

## How it avoids hallucinating

BuktiBrief cannot publish a claim its sources do not contain. Every
drafted claim must quote the exact supporting span from a fetched source,
and a separate verifier step re-reads that span before anything is
published — so a hallucinated citation fails closed. When an LLM is
configured it only drafts claims with mandatory quoted spans; the verifier
still gates everything it produces. The premise check, the caught-claims
section, and the human-approval gate make the agent's uncertainty visible
instead of smoothing it over.

## Stack

- Python 3.10+ standard library only for the core (no paid services, Rp0)
- Retrieval: Wikipedia API extracts + DuckDuckGo HTML snippets
- Drafting: deterministic extractive drafter (labelled in output);
  OpenAI-compatible LLM drafter behind env vars with mandatory span quotes
- Verifier: token containment + number + negation checks (heuristic);
  premise check with stem/synonym matching, adjacent-sentence evidence,
  distinctive-term and ordered-relation checks
- Future AGI: traceAI tracing hooks (`app/tracing.py`, activate with
  `FI_API_KEY` + `FI_SECRET_KEY`) and `ai-evaluation` faithfulness eval
  path in `eval/run_eval.py` — both honest no-ops until keys are set,
  never faked
- Demo UI: stdlib HTTP server + static page

## Eval evidence (local heuristic, 20 questions: 12 normal, 8 traps)

See `eval/report.md`. Before/after the 30 Dec 2026 premise/retrieval fix:
trap flag rate 7/8 → 8/8 (every run after the fix); normal premise
pass 9/12 → 10/12 latest run (11/12 best; live-retrieval dependent,
reported as measured).
Claim support rate 1.0 in extractive mode (claims are quotes by
construction — labelled, not hidden).

## Links (placeholders until published)

- Public repo: TODO (parent lane — GitHub)
- Live demo: TODO
- Demo video (2–3 min): TODO

## Screenshot checklist

- [ ] Brief with clickable citations + caught section (demo UI)
- [ ] Trap question premise flagged unverified
- [ ] Export blocked before approval / approved export
- [ ] Future AGI trace of one full run (pending FI keys, ~2 Jan)
- [ ] Future AGI hosted faithfulness eval scores (pending FI keys)
- [ ] eval/report.md before/after table (bonus: one thing fixed because
      eval showed it wrong — premise check, 30 Dec 2026)

## Honest limits

Extractive claims are quoted sentences until an LLM key is configured; the
premise check is a heuristic, not entailment; DuckDuckGo snippets are
short sources labelled by origin. AI-assisted development, disclosed.
