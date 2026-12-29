"""CLI: python3 -m app.cli "question" [--approve] [--export out.md]"""
from __future__ import annotations
import argparse
import sys

from .pipeline import run_brief


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="buktibrief")
    ap.add_argument("question")
    ap.add_argument("--approve", action="store_true",
                    help="human approval: mark run approved (required before export)")
    ap.add_argument("--export", metavar="PATH", help="write approved brief markdown here")
    args = ap.parse_args(argv)

    brief = run_brief(args.question)
    print(f"run {brief.run_id} · drafter: {brief.drafter}")
    print(f"premise: {brief.premise['status']} — {brief.premise['reason']}")
    print(f"sources: {len(brief.sources)} · claims: {len(brief.claims)} "
          f"· supported: {len(brief.supported)} · caught: {len(brief.caught)}")
    for c in brief.supported:
        print(f"\n✓ {c.text}\n  > \"{c.span[:160]}...\" [{c.source_title}] {c.url}")
    for c in brief.caught:
        print(f"\n✗ [{c.verdict.status}] {c.text}\n  reason: {c.verdict.reason}")
    if args.approve:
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
