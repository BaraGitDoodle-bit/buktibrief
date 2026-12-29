"""traceAI (Future AGI) tracing hooks.

Activates only when FI_API_KEY exists in the environment. Without it this is
an honest no-op with a clear log line — traces are never faked.
"""
from __future__ import annotations
import os
import sys
from contextlib import contextmanager

_enabled = False


def init_tracing() -> bool:
    global _enabled
    if not os.environ.get("FI_API_KEY"):
        print("[buktibrief] FI_API_KEY not set — traceAI tracing OFF (no-op). "
              "Set FI_API_KEY to enable Future AGI traces.", file=sys.stderr)
        return False
    try:
        from fi_instrumentation import register  # fi-instrumentation-otel
        register(project_name="buktibrief")
        _enabled = True
        print("[buktibrief] traceAI tracing ON (Future AGI).", file=sys.stderr)
    except Exception as exc:  # package missing or init failure: stay honest
        print(f"[buktibrief] FI_API_KEY set but traceAI init failed "
              f"({type(exc).__name__}); tracing OFF. "
              "pip install fi-instrumentation-otel traceai-openai", file=sys.stderr)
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
