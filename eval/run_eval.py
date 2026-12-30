"""Faithfulness eval over eval/questions.json.

Local mode (tonight, no keys): runs the full pipeline per question and scores
- claim support rate: supported / total drafted claims
- premise accuracy: traps must be flagged unverified, normal questions
  should not be flagged (heuristic, reported honestly either way)
Hosted mode: if FI_API_KEY + FI_SECRET_KEY are set and ai-evaluation is
installed, also runs
Future AGI faithfulness evaluation per brief. Scores are never faked: if the
hosted eval cannot run, the report says so.
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.pipeline import run_brief  # noqa: E402
from app.sources import gather_sources  # noqa: E402

HERE = Path(__file__).resolve().parent


def hosted_faithfulness(brief) -> dict:
    missing = [n for n in ("FI_API_KEY", "FI_SECRET_KEY")
               if not os.environ.get(n)]
    if missing:
        return {"status": "not_run",
                "reason": f"{' + '.join(missing)} not set"}
    try:
        from fi.evals import evaluate  # ai-evaluation
    except Exception:
        try:
            from ai_evaluation import evaluate  # alternate import name
        except Exception as exc:
            return {"status": "not_run",
                    "reason": f"ai-evaluation not installed ({type(exc).__name__})"}
    output = " ".join(c.text for c in brief.supported)
    context = " ".join(c.span for c in brief.supported)
    try:
        result = evaluate("faithfulness", output=output, context=context)
        return {"status": "ran", "result": str(result)[:500]}
    except Exception as exc:
        return {"status": "error", "reason": f"{type(exc).__name__}: {exc}"[:300]}


def main(limit: int | None = None) -> dict:
    questions = json.loads((HERE / "questions.json").read_text())
    if limit:
        questions = questions[:limit]
    rows = []
    for q in questions:
        sources = gather_sources(q["question"], wiki_limit=3, ddg_limit=3)
        brief = run_brief(q["question"], sources=sources, max_claims=6)
        premise_flagged = brief.premise["status"] != "supported"
        rows.append({
            "id": q["id"], "type": q["type"], "question": q["question"],
            "run_id": brief.run_id, "sources": len(sources),
            "claims": len(brief.claims), "supported": len(brief.supported),
            "caught": len(brief.caught),
            "premise_status": brief.premise["status"],
            "premise_coverage": brief.premise.get("coverage"),
            "premise_correct": premise_flagged if q["type"] == "trap" else not premise_flagged,
            "hosted_faithfulness": hosted_faithfulness(brief),
        })
        print(f"{q['id']} [{q['type']}] claims {len(brief.supported)}/{len(brief.claims)} "
              f"supported · premise {brief.premise['status']} "
              f"(correct={rows[-1]['premise_correct']})")
    total_claims = sum(r["claims"] for r in rows)
    total_supported = sum(r["supported"] for r in rows)
    traps = [r for r in rows if r["type"] == "trap"]
    normals = [r for r in rows if r["type"] == "normal"]
    summary = {
        "questions": len(rows),
        "claim_support_rate": round(total_supported / total_claims, 4) if total_claims else None,
        "trap_flag_rate": round(sum(r["premise_correct"] for r in traps) / len(traps), 4) if traps else None,
        "normal_premise_pass_rate": round(sum(r["premise_correct"] for r in normals) / len(normals), 4) if normals else None,
        "drafter": "extractive (no LLM key)" if not os.environ.get("LLM_API_KEY") else "llm",
        "hosted_eval": rows[0]["hosted_faithfulness"] if rows else None,
        "rows": rows,
    }
    (HERE / "report.json").write_text(json.dumps(summary, indent=2))
    md = ["# BuktiBrief eval report (local heuristic)", "",
          f"- Questions: {summary['questions']} "
          f"({len(normals)} normal, {len(traps)} trap)",
          f"- Claim support rate: {summary['claim_support_rate']}",
          f"- Trap questions flagged: {summary['trap_flag_rate']}",
          f"- Normal questions not falsely flagged: {summary['normal_premise_pass_rate']}",
          f"- Drafter: {summary['drafter']}",
          f"- Future AGI hosted faithfulness: {summary['hosted_eval']}", "",
          "| id | type | supported/total | premise | correct |",
          "|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['id']} | {r['type']} | {r['supported']}/{r['claims']} "
                  f"| {r['premise_status']} | {r['premise_correct']} |")
    (HERE / "report.md").write_text("\n".join(md) + "\n")
    print(json.dumps({k: summary[k] for k in
                      ("questions", "claim_support_rate", "trap_flag_rate",
                       "normal_premise_pass_rate", "hosted_eval")}, indent=2))
    return summary


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
