"""Pluggable LLM backends: Claude (cloud), Ollama (local), or none.

Why a local LLM?  It runs fully offline on a laptop (no API key, no data
leaves the machine) which is attractive on hackathon Wi-Fi.  The trade-off:
a 3-8B parameter model follows the "cite every sentence" rule less
reliably than a frontier model, so our citation validator in answer.py
(which turns uncited answers into refusals) matters even more.

Ollama exposes a simple REST API on http://localhost:11434.  We call
POST /api/chat with stream=false and temperature 0 (deterministic answers
are easier to evaluate).  num_ctx is raised to 8192 because Ollama's
default context window is too small for ~16 retrieved chunks - a silent
truncation there would drop evidence without any error.

Select with the RAG_LLM environment variable: auto | claude | ollama | extractive
  auto = Claude if credentials exist, else Ollama if it is running, else extractive.

Author: Sadique
"""
import json
import os
import urllib.error
import urllib.request

from config import LLM_MODEL

OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b-instruct")
BACKENDS = ["auto", "claude", "ollama", "extractive"]


def claude_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or os.environ.get("RAG_FORCE_LLM"))


def ollama_available() -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=1.5) as r:
            models = [m["name"] for m in json.load(r).get("models", [])]
        return any(m == OLLAMA_MODEL or m.split(":")[0] == OLLAMA_MODEL.split(":")[0]
                   for m in models)
    except (OSError, ValueError, urllib.error.URLError):
        return False


def resolve_backend(choice: str | None = None) -> str:
    choice = (choice or os.environ.get("RAG_LLM", "auto")).lower()
    if choice != "auto":
        return choice
    if claude_available():
        return "claude"
    if ollama_available():
        return "ollama"
    return "extractive"


def describe(backend: str) -> str:
    return {"claude": f"Claude ({LLM_MODEL})",
            "ollama": f"Local LLM via Ollama ({OLLAMA_MODEL})",
            "extractive": "Extractive (quotes the best sentences, no LLM)"}.get(backend, backend)


class LLMRefusal(Exception):
    pass


def generate(backend: str, system: str, user: str) -> str:
    if backend == "claude":
        return _claude(system, user)
    if backend == "ollama":
        return _ollama(system, user)
    raise ValueError(f"backend {backend!r} does not generate text")


def _claude(system, user):
    import anthropic

    msg = anthropic.Anthropic().messages.create(
        model=LLM_MODEL, max_tokens=2000, output_config={"effort": "low"},
        system=system, messages=[{"role": "user", "content": user}])
    if msg.stop_reason == "refusal":
        raise LLMRefusal()
    return "".join(b.text for b in msg.content if b.type == "text").strip()


def _ollama(system, user):
    body = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 8192},
    }).encode()
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)["message"]["content"].strip()
