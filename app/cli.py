"""CLI:
  python3 -m app.cli "question" [--approve] [--export out.md] [--json]
  python3 -m app.cli "question" --stop-after retrieved   # simulate judge stop
  python3 -m app.cli --resume RUN_ID [--approve] [--export out.md]
  python3 -m app.cli --check-config                      # env names only
"""
from __future__ import annotations
import argparse
import json
import sys

from .pipeline import STAGES, resume_brief, run_brief
from .tracing import config_status, missing_required


def _print_brief(brief) -> None:
    print(f"run {brief.run_id} · stage: {brief.stage} · resumed: {brief.resumed}"
          f" · drafter: {brief.drafter}")
    print(f"premise: {brief.premise['status']} — {brief.premise['reason']}")
    print(f"sources: {len(brief.sources)} · claims: {len(brief.claims)} "
          f"· supported: {len(brief.supported)} · caught: {len(brief.caught)}")
    for c in brief.supported:
        print(f"\n✓ {c.text}\n  > \"{c.span[:160]}...\" [{c.source_title}] {c.url}")
    for c in brief.caught:
        status = c.verdict.status if c.verdict else "unverified"
        reason = c.verdict.reason if c.verdict else "no verdict yet"
        print(f"\n✗ [{status}] {c.text}\n  reason: {reason}")
    if brief.stage != "complete":
        print(f"\ninterrupted after stage '{brief.stage}' — checkpoint saved. "
              f"Resume with: python3 -m app.cli --resume {brief.run_id}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="buktibrief")
    ap.add_argument("question", nargs="?")
    ap.add_argument("--approve", action="store_true",
                    help="human approval: mark run approved (required before export)")
    ap.add_argument("--export", metavar="PATH", help="write approved brief markdown here")
    ap.add_argument("--stop-after", choices=STAGES[:-1],
                    help="checkpoint and stop after this stage (judge-stop simulation)")
    ap.add_argument("--resume", metavar="RUN_ID",
                    help="resume a checkpointed run and finish the brief")
    ap.add_argument("--check-config", action="store_true",
                    help="report which env vars are present (names only, no values)")
    ap.add_argument("--json", action="store_true", help="print brief as JSON")
    args = ap.parse_args(argv)

    if args.check_config:
        status = config_status()
        for name, present in status.items():
            print(f"{name}: {'set' if present else 'not set'}")
        missing = missing_required()
        print("Future AGI tracing:", "ready (both keys present)" if not missing
              else f"OFF — missing {' + '.join(missing)}")
        return 0
    if args.resume:
        try:
            brief = resume_brief(args.resume)
        except FileNotFoundError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    elif args.question:
        brief = run_brief(args.question, stop_after=args.stop_after)
    else:
        ap.print_usage(sys.stderr)
        return 2
    if args.json:
        print(json.dumps(brief.to_dict(), indent=2, ensure_ascii=False))
    else:
        _print_brief(brief)
    if args.approve:
        if brief.stage != "complete":
            print("\ncannot approve an interrupted run; resume it first",
                  file=sys.stderr)
            return 2
        brief.status = "approved"
        brief.save()
        print(f"\napproved by human gate (run {brief.run_id})")
    if args.export:
        try:
            md = brief.export_markdown()
        except PermissionError as exc:
            print(f"\n{exc}", file=sys.stderr)
            return 2
        with open(args.export, "w") as fh:
            fh.write(md)
        print(f"exported -> {args.export}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
