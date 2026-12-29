"""Provider-agnostic LLM layer (OpenAI-compatible), env vars only.

Set LLM_BASE_URL, LLM_API_KEY, LLM_MODEL to enable. Keys are read from the
environment, never hardcoded, never printed. Without them BuktiBrief runs its
deterministic extractive pipeline and labels output accordingly.
"""
from __future__ import annotations
import json
import os
import urllib.request


def llm_configured() -> bool:
    return bool(os.environ.get("LLM_API_KEY") and os.environ.get("LLM_BASE_URL")
                and os.environ.get("LLM_MODEL"))


def chat_json(system: str, user: str) -> dict | None:
    """One chat completion expecting a JSON object back; None on any failure."""
    if not llm_configured():
        return None
    base = os.environ["LLM_BASE_URL"].rstrip("/")
    body = json.dumps({
        "model": os.environ["LLM_MODEL"],
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }).encode()
    req = urllib.request.Request(
        f"{base}/chat/completions", data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.environ['LLM_API_KEY']}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())
        return json.loads(data["choices"][0]["message"]["content"])
    except Exception:
        return None
