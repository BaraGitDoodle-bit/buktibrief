"""BuktiBrief pipeline: question -> sources -> claims -> verifier -> approval gate.

Invariant: only SUPPORTED claims enter the brief body. Unsupported/contradicted
claims are shown in a separate 'caught' section, never silently kept.
Export is blocked until a human approves the run.
"""
from __future__ import annotations
import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .claims import Claim, check_premise, draft_extractive, draft_llm, verify_all
from .sources import Source, gather_sources
from .tracing import init_tracing, span

RUNS_DIR = Path(__file__).resolve().parent.parent / "runs"


@dataclass
class Brief:
    run_id: str
    question: str
    premise: dict
    claims: list[Claim]
    sources: list[dict]
    drafter: str
    status: str = "pending_approval"   # pending_approval | approved | rejected
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S%z"))

    @property
    def supported(self) -> list[Claim]:
        return [c for c in self.claims if c.verdict and c.verdict.status == "supported"]

    @property
    def caught(self) -> list[Claim]:
        return [c for c in self.claims if not c.verdict or c.verdict.status != "supported"]

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id, "question": self.question,
            "premise": self.premise, "drafter": self.drafter,
            "status": self.status, "created_at": self.created_at,
            "sources": self.sources,
            "claims": [c.to_dict() for c in self.claims],
            "counts": {"total": len(self.claims), "supported": len(self.supported),
                       "caught": len(self.caught)},
        }

    def save(self) -> Path:
        RUNS_DIR.mkdir(exist_ok=True)
        path = RUNS_DIR / f"{self.run_id}.json"
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False))
        return path

    def export_markdown(self) -> str:
        if self.status != "approved":
            raise PermissionError(
                f"export blocked: run {self.run_id} is '{self.status}', "
                "a human must approve before export")
        lines = [f"# BuktiBrief: {self.question}", "",
                 f"_Generated {self.created_at} · drafter: {self.drafter} · "
                 f"premise: {self.premise['status']}_", ""]
        if self.premise["status"] != "supported":
            lines += [f"> ⚠️ Premise unverified: {self.premise['reason']}", ""]
        lines += ["## Verified claims", ""]
        for i, c in enumerate(self.supported, 1):
            lines += [f"{i}. {c.text}",
                      f"   > \"{c.span}\" — [{c.source_title}]({c.url})", ""]
        if self.caught:
            lines += ["## Caught by verifier (not published as fact)", ""]
            for c in self.caught:
                v = c.verdict
                lines.append(f"- [{v.status if v else 'unverified'}] {c.text} "
                             f"({v.reason if v else 'no verdict'})")
            lines.append("")
        return "\n".join(lines)


def run_brief(question: str, sources: list[Source] | None = None,
              max_claims: int = 8) -> Brief:
    init_tracing()
    with span("buktibrief.run", question=question):
        with span("gather_sources"):
            srcs = sources if sources is not None else gather_sources(question)
        with span("check_premise"):
            premise = check_premise(question, srcs)
        with span("draft_claims"):
            claims = draft_llm(question, srcs, max_claims)
            drafter = "llm"
            if claims is None:
                claims = draft_extractive(question, srcs, max_claims)
                drafter = "extractive (no LLM key configured)"
        with span("verify_claims", claims=len(claims)):
            verify_all(claims)
    brief = Brief(
        run_id=uuid.uuid4().hex[:12], question=question, premise=premise,
        claims=claims, drafter=drafter,
        sources=[{"title": s.title, "url": s.url, "origin": s.origin} for s in srcs])
    brief.save()
    return brief


def load_brief(run_id: str) -> dict:
    return json.loads((RUNS_DIR / f"{run_id}.json").read_text())


def set_status(run_id: str, status: str) -> dict:
    data = load_brief(run_id)
    data["status"] = status
    (RUNS_DIR / f"{run_id}.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False))
    return data
