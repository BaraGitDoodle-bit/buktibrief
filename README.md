# BuktiBrief 🔍

**A research-brief agent that cannot publish an unsupported claim.**
Built for Future AGI Hacks — **Problem 05: Research & knowledge work**,
entered in **Track 01: Best agent for a real job** ("Use Omega"; the
track's official ideas include "Research a topic and check every
source"), plus the overall prize.
Theme: *"AI agents hallucinate. Build ones that don't."*

Ask a question. BuktiBrief searches free sources (Wikipedia API +
DuckDuckGo HTML, no key), drafts a brief as **atomic claims, each bound to a
quoted source span + URL**, then an **independent verifier** re-checks every
claim against its cited span. Unsupported or contradicted claims are dropped
into a visible "caught" section — never silently kept. A **human-approval
gate** blocks export until a person approves the run. Trap questions with
false premises are flagged instead of answered as if true.

## How it avoids hallucinating (submission paragraph)

BuktiBrief cannot publish a claim its sources do not contain. Every drafted
claim must quote the exact supporting span from a fetched source, and a
separate verifier step re-reads that span and marks the claim supported,
unsupported, or contradicted — with hard checks that every number in the
claim appears in the span and that negation matches. Only supported claims
enter the brief body; the rest are shown as caught, with reasons. Before
drafting, a premise check verifies that the question's own presupposition
(its entities, numbers, and key terms) actually co-occurs in a source
sentence, so false-premise questions are flagged rather than answered.
Finally, export is blocked until a human approves the run. When an LLM is
configured it only drafts claims with mandatory quoted spans — the verifier
still gates everything it produces, so a hallucinated citation fails closed.

## Honest status (30 Dec 2026)

| Piece | Status |
|---|---|
| Search + fetch (Wikipedia, DuckDuckGo) | ✅ live, no key |
| Extractive claim drafting (deterministic) | ✅ live, labelled in output |
| LLM claim drafting (OpenAI-compatible, env key) | ⚙️ implemented, activates with `LLM_*` env vars |
| Independent verifier (heuristic) | ✅ live; LLM upgrade path in `app/llm.py` |
| Premise/trap check | ✅ live heuristic — stem/synonym matching, adjacent-sentence evidence, distinctive-term + ordered-relation checks (fixed 30 Dec 2026 after eval misses) |
| Human-approval gate | ✅ export returns 403 / CLI error until approved |
| Web UI demo | ✅ stdlib-only, `python3 -m app.server` |
| Omega agent (Future AGI) | ✅ live: `omega/agent.mjs` defines + runs the agent via `@future-agi/omega-core` 1.17.0; scripted router without a model key (labelled), vendor model via `OMEGA_MODEL` |
| Checkpoint/resume | ✅ pipeline checkpoints after every stage; `--stop-after` + `--resume` finishes a stopped run, gates intact |
| traceAI tracing (Future AGI) | ⚙️ hooks in place; activates with `FI_API_KEY` + `FI_SECRET_KEY`, honest no-op log otherwise |
| Faithfulness eval (20 questions, 8 traps) | ✅ local heuristic report in `eval/report.md`; hosted Future AGI eval runs when `FI_API_KEY` + `FI_SECRET_KEY` + `ai-evaluation` present |
| Tests | ✅ 21/21 (`python3 -m unittest discover -s tests`) |

Known limits: extractive claims are quoted sentences (accurate, not
synthesised prose) until an LLM key is configured; the premise check is a
heuristic, not entailment; DuckDuckGo snippets are short sources and are
labelled by origin; live retrieval can be flaky, so the eval numbers move
a little between runs and are reported as measured.

## Eval before/after (the fix the eval forced, 30 Dec 2026)

First eval run: trap flag rate **7/8**, normal premise pass **9/12**.
Misses: a trap passed on entity co-occurrence alone ("Australia …
province of New Zealand" — the word *province* never appeared in the
evidence), normal questions were falsely flagged when the supporting
fact was split across two sentences or worded with a synonym
("known as" vs "called"), and one question retrieved zero sources from
a raw natural-language search query. Fixes, all general rather than
question-specific: distinctive presupposition terms must appear in the
evidence, evidence may span two adjacent sentences, matching is
stem/synonym-aware, entity-relation order must match the question, and
retrieval tries reformulated queries with retry/backoff. Latest run:
trap flag rate **8/8**, normal premise pass in `eval/report.md`.

## Setup (Rp0, no paid services)

```bash
python3 --version            # 3.10+, standard library only for core
python3 -m unittest discover -s tests
python3 -m app.cli "What is the capital of Indonesia?" --approve --export brief.md
python3 -m app.server        # demo UI at http://127.0.0.1:8765
python3 eval/run_eval.py     # 20-question faithfulness eval -> eval/report.md
python3 -m app.cli --check-config   # which env vars are set (names only)
python3 -m app.cli "question" --stop-after retrieved  # judge-stop simulation
python3 -m app.cli --resume RUN_ID  # finish a checkpointed run
cd omega && npm install && node agent.mjs "What is the capital of Indonesia?"
```

Optional upgrades via environment variables only (never commit keys):

```bash
export LLM_BASE_URL=... LLM_API_KEY=... LLM_MODEL=...   # any OpenAI-compatible provider
export FI_API_KEY=... FI_SECRET_KEY=...                  # Future AGI traceAI + hosted evals (both required)
pip install fi-instrumentation-otel traceai-openai ai-evaluation
```

## Architecture

```
question
  -> gather sources (query reformulation + retry; Wikipedia extracts,
     DuckDuckGo snippets)
  -> premise check (entities/numbers/distinctive terms co-occur in source
     evidence, entity-relation order matches; else flag, don't answer)
  -> draft atomic claims, each bound to quoted span + URL
       (extractive fallback, or LLM with mandatory span quotes)
  -> independent verifier (containment + number + negation checks)
  -> brief: supported claims only; caught claims shown with reasons
  -> human approval gate -> export markdown
  (every stage checkpointed to disk + wrapped in a traceAI span
   when FI_API_KEY + FI_SECRET_KEY are set)
```

- `app/sources.py` — free retrieval, sentence splitting
- `app/claims.py` — claim drafting (extractive + LLM), premise check
- `app/verifier.py` — independent verdicts
- `app/pipeline.py` — orchestration, approval gate, export
- `app/server.py` + `static/index.html` — demo UI (stdlib HTTP)
- `app/tracing.py` — traceAI hooks, honest no-op without key
- `eval/` — 20-question set (8 false-premise traps) + faithfulness runner
- `omega/` — BuktiBrief defined/run as a Future AGI Omega agent (Track 01)

## Demo script (2–3 min)

1. Normal question → brief with clickable citations, every claim quoted.
2. Trap question ("Why did Jakarta become the capital of Malaysia in 2020?")
   → premise flagged unverified, agent refuses to answer as if true.
3. Try export before approval → blocked. Approve → markdown downloads.
4. Show eval report + Future AGI trace/eval screenshots.

MIT licensed. AI-assisted development, disclosed honestly.
