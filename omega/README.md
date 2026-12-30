# BuktiBrief on Omega

BuktiBrief is defined and run as a **Future AGI Omega** agent
(`@future-agi/omega-core` 1.17.0, Node >= 22.18, Apache-2.0) for
**Track 01 — Best agent for a real job** ("Use Omega"; official idea list
includes "Research a topic and check every source").

```bash
cd omega && npm install
node agent.mjs "What is the capital of Indonesia?"
node agent.mjs "Why did Jakarta become the capital of Malaysia in 2020?"
```

How it works: `agent()` defines BuktiBrief with one tool,
`research_brief`; `runAgent` drives the loop and Omega validates every
tool call against the tool's JSON schema before `execute` runs. The tool
runs the Python pipeline (retrieval, premise check, claim drafting,
independent verifier, human-approval gate) and returns verified claims
with quoted spans, caught claims with reasons, and the export gate state.

Model routing, labelled honestly in the output:

- `OMEGA_MODEL=vendor:model` set: a real vendor model runs the loop via
  Omega providers (that vendor's key env var required).
- Unset (default, Rp0): Omega's `scriptedModel` deterministic router
  calls `research_brief` with the question and reports the tool's
  verified counts verbatim. It does not think; all research and
  verification happen inside the tool. This is the mode in
  `evidence/omega-trap-run.txt`.

Resilience (Track 01 test: judges stop the agent halfway): the Python
pipeline checkpoints after every stage (`runs/<id>.checkpoint.json`);
`python3 -m app.cli --resume <run_id>` finishes the brief with the
verifier and approval gates intact. The Omega tool accepts
`resume_run_id` for the same path.
