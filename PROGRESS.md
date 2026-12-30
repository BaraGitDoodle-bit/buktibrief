# BuktiBrief progress

## 30 Dec 2026 (night scaffold, Bara order: "Gas setup Future AGI dan bangun BuktiBrief malam ini")

Built locally at `~/workspace/future-agi-hacks/buktibrief/` — fresh project,
stdlib-only Python (FastAPI/httpx not installed in this environment), Rp0.

### Built
- Source retrieval: Wikipedia API extracts + DuckDuckGo HTML snippets, no key
  (`app/sources.py`). Network verified live from this VM.
- Claim drafting: deterministic extractive drafter (claims are quoted source
  sentences, ranked by distinct-token coverage + entity/title bonus), clearly
  labelled in output. LLM drafter implemented behind env vars
  (`LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL`, OpenAI-compatible) with mandatory
  quoted spans; verifier gates its output the same way.
- Independent verifier (`app/verifier.py`): token containment, hard number
  check, negation-mismatch = contradicted. Only SUPPORTED claims enter the
  brief; caught claims are listed with reasons, never silently kept.
- Premise/trap check: question entities + numbers + key terms must co-occur
  in a source sentence, else premise flagged unverified.
- Human-approval gate: export blocked (CLI error / HTTP 403) until approved.
- Web UI: stdlib HTTP server + static page (ask, citations, caught section,
  approve/export gate).
- traceAI hooks (`app/tracing.py`): activate only with `FI_API_KEY`; honest
  no-op log line otherwise. No fake traces.
- Eval: 20 questions (12 normal, 8 false-premise traps) + runner with local
  heuristic scoring and Future AGI hosted faithfulness path
  (`ai-evaluation`, runs only when `FI_API_KEY` present).
- README with honest status table + anti-hallucination submission paragraph,
  MIT LICENSE.

### Verified by running
- Tests: **10/10 pass** (claim binding, verifier verdicts incl. number and
  negation traps, false-premise flagging, approval gate).
- End-to-end demo: "What is the capital of Indonesia and where is it
  located?" → 4 sources, 8/8 claims supported, approved + exported to
  `evidence/demo-brief-jakarta.md`.
- Trap demo: "Why did Jakarta become the capital of Malaysia in 2020?" →
  premise **unverified** (saved in `evidence/demo-trap-jakarta-malaysia.txt`);
  export without approval correctly blocked.
- Local eval over 20 questions (`eval/report.md`): claim support rate 1.0
  (extractive claims are quotes by construction), trap flag rate **7/8**,
  normal-question premise pass **9/12**. Honest misses: q19 trap not flagged
  (coverage 0.6), q02/q10 normal questions falsely flagged, q07 returned
  zero sources on that run (transient retrieval failure, 0 claims).
- Web UI smoke test: `GET /` 200, unknown-run export 404.
- No secrets in code (grep clean); keys are env-only.

### Blocked / next steps
1. `FI_API_KEY` from Future AGI workspace setup (browser lane, secure route)
   → install `fi-instrumentation-otel traceai-openai ai-evaluation`, run one
   traced run + hosted faithfulness eval, screenshot traces/evals (bonus).
   Start traces ~2 Jan (14-day retention).
2. Free LLM key (`LLM_*` env) → synthesised atomic claims instead of quotes;
   re-run eval, fix one eval-found failure (q19 premise) for bonus proof.
3. Public GitHub repo + README polish (parent lane; not created tonight).
4. Demo video 2–3 min (script in README), screenshots, Spaces submit draft
   by 6 Jan, final submit before 7 Jan 2027 23:59 IST.
5. Round 1 mentor walkthrough 9–10 Jan and possible 16 Jan final are live
   human steps — Bara's decision if shortlisted (clashes Frontier 15–17 Jan).

## 30 Dec 2026 (continued, Bara: "lanjutin ngga sih") — eval-fix round

### One thing fixed because eval showed it wrong (bonus evidence)
First eval: trap flag **7/8**, normal premise pass **9/12**. Diagnosis:
- q19 trap passed because entities co-occurred while the presupposed
  relation term ("province") never appeared in the evidence.
- q02/q10 normal questions falsely flagged: supporting fact split across
  two sentences, synonym wording ("known as" vs "called"), and a raw
  natural-language search query that never retrieved Mars.
- q07 zero sources: transient retrieval failure, no retry.
Fixes (general, no question-specific hacks): distinctive-term requirement
in premise evidence; adjacent-sentence evidence units; stem/synonym
matching; ordered entity-relation check (also caught q18's reversed
relation, which co-occurrence passed); query reformulation variants +
retry/backoff; Wikipedia extracts in one multi-title request.
After: trap flag **8/8 in every run**; normal premise pass 11/12, 9/12,
10/12 across three live-network runs (remaining false flags are
retrieval-dependent). Claim support 1.0 (extractive quotes, labelled).
Tests 10/10 → **17/17**. Detail in `eval/report.md`.

### Also done
- README polished for public repo (setup, architecture, honest status,
  before/after eval section, demo script).
- `SUBMISSION-DRAFT.md`: track/stack/problem/anti-hallucination, link
  placeholders, screenshot checklist (traces/evals pending FI keys).
- Repo-ready copy at `~/workspace/future-agi-hacks/buktibrief-repo/`
  (public files only; tests verified from the copy; no secrets/.env).
- Tracing still honest no-op until FI_API_KEY + FI_SECRET_KEY arrive via
  secure route. No public repo created here (parent lane).

## 30 Dec 2026 — track labelling correction + Omega + resume (Kaito audit)

Kaito's audit caught a real labelling error, verified against the
official Spaces page: problem statements (6) are separate from tracks
(5). BuktiBrief is **Problem 05 Research & knowledge work** entered in
**Track 01 Best agent for a real job** ($500, "Use Omega", ideas include
"Research a topic and check every source"); Track 05 is Best RL
environment. README/SUBMISSION-DRAFT corrected; every "Track 05
Research" claim removed.

- Omega integrated genuinely: `omega/agent.mjs` defines BuktiBrief with
  `agent()` + tool `research_brief`, run via `runAgent`
  (@future-agi/omega-core 1.17.0, Node 24). No model key: Omega
  `scriptedModel` deterministic router, labelled in output; vendor model
  via `OMEGA_MODEL`. Verified live: normal question 6/6 supported,
  trap question premise flagged unverified
  (`evidence/omega-trap-run.txt`).
- Checkpoint/resume for the Track 01 stop-halfway test: pipeline
  persists state after retrieval/premise/draft stages; `--stop-after`
  simulates the stop, `--resume RUN_ID` finishes with verifier +
  approval gates intact. Tested.
- FI_SECRET_KEY wired: tracing + hosted eval now require both
  FI_API_KEY and FI_SECRET_KEY per official docs; `--check-config`
  reports present env names only. Still honest no-op without keys.
- Tests 17 -> 21, all green.
