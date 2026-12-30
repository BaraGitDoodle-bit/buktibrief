"""traceAI (Future AGI) tracing hooks.

Per official docs (docs.futureagi.com/docs/get-started/send-your-first-trace)
tracing requires BOTH FI_API_KEY and FI_SECRET_KEY from Dashboard -> Build
-> Keys. Activates only when both exist in the environment. Without them
this is an honest no-op with a clear log line — traces are never faked.
Key values are never printed.
"""
from __future__ import annotations
import os
import sys
from contextlib import contextmanager

_enabled = False
REQUIRED_ENV = ("FI_API_KEY", "FI_SECRET_KEY")
OPTIONAL_ENV = ("FI_BASE_URL", "FI_TRACES_URL", "LLM_BASE_URL", "LLM_API_KEY",
                "LLM_MODEL", "OMEGA_MODEL")


def config_status() -> dict:
    """Which relevant env vars are present — names only, never values."""
    return {name: bool(os.environ.get(name))
            for name in REQUIRED_ENV + OPTIONAL_ENV}


def missing_required() -> list[str]:
    return [n for n in REQUIRED_ENV if not os.environ.get(n)]


def init_tracing() -> bool:
    global _enabled
    missing = missing_required()
    if missing:
        print(f"[buktibrief] {' + '.join(missing)} not set — traceAI tracing "
              "OFF (no-op). Set FI_API_KEY and FI_SECRET_KEY to enable "
              "Future AGI traces.", file=sys.stderr)
        return False
    try:
        from fi_instrumentation import register  # fi-instrumentation-otel
        from fi_instrumentation.fi_types import ProjectType
        register(project_type=ProjectType.OBSERVE, project_name="buktibrief")
        _enabled = True
        print("[buktibrief] traceAI tracing ON (Future AGI).", file=sys.stderr)
    except Exception as exc:  # package missing or init failure: stay honest
        print(f"[buktibrief] FI keys set but traceAI init failed "
              f"({type(exc).__name__}); tracing OFF. "
              "pip install fi-instrumentation-otel traceai-openai",
              file=sys.stderr)
        _enabled = False
    return _enabled


@contextmanager
def span(name: str, **attrs):
    """Pipeline-stage span; real OTel span when tracing is on, else no-op."""
    if _enabled:
        try:
            from opentelemetry import trace
            tracer = trace.get_tracer("buktibrief")
            with tracer.start_as_current_span(name) as sp:
                for k, v in attrs.items():
                    sp.set_attribute(k, str(v)[:500])
                yield sp
                return
        except Exception:
            pass
    yield None
