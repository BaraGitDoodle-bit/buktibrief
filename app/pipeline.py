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
from .verifier import Verdict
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
    stage: str = "complete"  # retrieved | premise_checked | drafted | complete
    resumed: bool = False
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
            "stage": self.stage, "resumed": self.resumed,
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


STAGES = ("retrieved", "premise_checked", "drafted", "complete")


def _checkpoint_path(run_id: str) -> Path:
    return RUNS_DIR / f"{run_id}.checkpoint.json"


def _save_checkpoint(state: dict) -> Path:
    RUNS_DIR.mkdir(exist_ok=True)
    path = _checkpoint_path(state["run_id"])
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    return path


def _source_to_dict(s: Source) -> dict:
    return {"title": s.title, "url": s.url, "text": s.text,
            "origin": s.origin, "sentences": s.sentences}


def _claim_from_dict(d: dict) -> Claim:
    c = Claim(text=d["text"], span=d["span"], url=d["url"],
              source_title=d["source_title"], drafter=d.get("drafter", "extractive"))
    if d.get("verdict"):
        v = d["verdict"]
        c.verdict = Verdict(status=v["status"], score=v["score"],
                            reason=v["reason"], method=v["method"])
    return c


def run_brief(question: str, sources: list[Source] | None = None,
              max_claims: int = 8, stop_after: str | None = None,
              run_id: str | None = None) -> Brief:
    """Run the pipeline, checkpointing after every stage.

    Track 01 resilience: judges may stop the agent halfway; the run must
    still finish. stop_after simulates that stop (stage name); the partial
    Brief is returned with stage set and a checkpoint on disk. resume_brief
    picks it up from the checkpoint without redoing finished stages.
    """
    if stop_after is not None and stop_after not in STAGES[:-1]:
        raise ValueError(f"stop_after must be one of {STAGES[:-1]}")
    init_tracing()
    state = {"run_id": run_id or uuid.uuid4().hex[:12], "question": question,
             "max_claims": max_claims, "stage": "started", "resumed": False}
    return _advance(state, sources=sources, stop_after=stop_after)


def resume_brief(run_id: str) -> Brief:
    """Resume a checkpointed run and finish the brief, verifier gate intact."""
    path = _checkpoint_path(run_id)
    if not path.exists():
        raise FileNotFoundError(f"no checkpoint for run {run_id}")
    state = json.loads(path.read_text())
    if state["stage"] == "complete":
        data = load_brief(run_id)
        return _brief_from_dict(data, resumed=True)
    state["resumed"] = True
    init_tracing()
    return _advance(state)


def _brief_from_dict(data: dict, resumed: bool = False) -> Brief:
    return Brief(run_id=data["run_id"], question=data["question"],
                 premise=data["premise"],
                 claims=[_claim_from_dict(c) for c in data["claims"]],
                 sources=data["sources"], drafter=data["drafter"],
                 status=data["status"], created_at=data["created_at"],
                 stage=data.get("stage", "complete"),
                 resumed=resumed or data.get("resumed", False))


def _advance(state: dict, sources: list[Source] | None = None,
             stop_after: str | None = None) -> Brief:
    question = state["question"]
    max_claims = state.get("max_claims", 8)
    with span("buktibrief.run", question=question, resumed=state["resumed"]):
        if state["stage"] == "started":
            with span("gather_sources"):
                srcs = sources if sources is not None else gather_sources(question)
            state["sources_full"] = [_source_to_dict(s) for s in srcs]
            state["stage"] = "retrieved"
            _save_checkpoint(state)
            if stop_after == "retrieved":
                return _partial_brief(state)
        srcs = [Source(**d) for d in state["sources_full"]]
        if state["stage"] == "retrieved":
            with span("check_premise"):
                state["premise"] = check_premise(question, srcs)
            state["stage"] = "premise_checked"
            _save_checkpoint(state)
            if stop_after == "premise_checked":
                return _partial_brief(state)
        if state["stage"] == "premise_checked":
            with span("draft_claims"):
                claims = draft_llm(question, srcs, max_claims)
                drafter = "llm"
                if claims is None:
                    claims = draft_extractive(question, srcs, max_claims)
                    drafter = "extractive (no LLM key configured)"
            state["claims"] = [c.to_dict() for c in claims]
            state["drafter"] = drafter
            state["stage"] = "drafted"
            _save_checkpoint(state)
            if stop_after == "drafted":
                return _partial_brief(state)
        claims = [_claim_from_dict(c) for c in state["claims"]]
        with span("verify_claims", claims=len(claims)):
            verify_all(claims)
        state["claims"] = [c.to_dict() for c in claims]
        state["stage"] = "complete"
        _save_checkpoint(state)
    brief = Brief(
        run_id=state["run_id"], question=question, premise=state["premise"],
        claims=claims, drafter=state["drafter"],
        sources=[{"title": s.title, "url": s.url, "origin": s.origin}
                 for s in srcs],
        stage="complete", resumed=state["resumed"])
    brief.save()
    return brief


def _partial_brief(state: dict) -> Brief:
    srcs = state.get("sources_full", [])
    return Brief(
        run_id=state["run_id"], question=state["question"],
        premise=state.get("premise", {"status": "unchecked",
                                      "reason": "run stopped before premise check"}),
        claims=[_claim_from_dict(c) for c in state.get("claims", [])],
        sources=[{"title": s["title"], "url": s["url"], "origin": s["origin"]}
                 for s in srcs],
        drafter=state.get("drafter", "not drafted yet"),
        status="interrupted", stage=state["stage"],
        resumed=state["resumed"])


def load_brief(run_id: str) -> dict:
    return json.loads((RUNS_DIR / f"{run_id}.json").read_text())


def set_status(run_id: str, status: str) -> dict:
    data = load_brief(run_id)
    data["status"] = status
    (RUNS_DIR / f"{run_id}.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False))
    return data
