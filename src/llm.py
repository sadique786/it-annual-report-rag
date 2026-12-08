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
from pathlib import Path

from config import LLM_MODEL

OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b-instruct")
BACKENDS = ["auto", "claude", "ollama", "extractive"]


def claude_available() -> bool:
    """Env-var credentials, or a profile saved by `ant auth login`
    (stored under ~/.config/anthropic/, which the SDK reads automatically)."""
    if any(os.environ.get(v) for v in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                                       "ANTHROPIC_PROFILE", "RAG_FORCE_LLM")):
        return True
    cfg = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "anthropic"
    return cfg.is_dir() and any(cfg.rglob("*"))


def _installed_models():
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=1.5) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except (OSError, ValueError, urllib.error.URLError):
        return []


def ollama_available() -> bool:
    """True if Ollama runs and has the wanted model, or another model of the
    same family (e.g. qwen2.5:3b-instruct when qwen2.5:7b-instruct is wanted)."""
    global OLLAMA_MODEL
    models = _installed_models()
    if OLLAMA_MODEL in models:
        return True
    family = [m for m in models if m.split(":")[0] == OLLAMA_MODEL.split(":")[0]]
    if family:
        OLLAMA_MODEL = family[0]      # use what the user actually pulled
        return True
    return False


def default_choice() -> str:
    """The RAG_LLM environment variable, if valid, else 'auto'."""
    env = os.environ.get("RAG_LLM", "auto").lower()
    return env if env in BACKENDS else "auto"


def resolve_backend(choice: str | None = None) -> str:
    choice = (choice or default_choice()).lower()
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
