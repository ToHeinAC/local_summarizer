"""LLM registry and Ollama availability check. Plain python, no LangChain.

Each model exposes an Ollama tag plus human-facing capability/perf metrics
shown in the UI. ``label`` and ``note`` are per-GUI-language dicts; read them
with ``i18n.pick``. ``installed_tags`` queries the local Ollama server so the UI
can warn about models that are not pulled yet.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

# id -> registry entry. Tags match the PRD and the user's local `ollama list`.
MODELS: list[dict] = [
    {
        "id": "standard",
        "tag": "gemma4:e4b",
        "label": {"de": "Standard (gemma4:e4b)", "en": "Standard (gemma4:e4b)"},
        "speed": 2,
        "quality": 2,
        "note": {"de": "Ausgewogene Voreinstellung.", "en": "Balanced default."},
    },
    {
        "id": "smarter",
        "tag": "inkling-2-mini:26b-a5b",
        "label": {
            "de": "Klüger (inkling-2-mini:26b-a5b)",
            "en": "Smarter (inkling-2-mini:26b-a5b)",
        },
        "speed": 1,
        "quality": 3,
        "note": {
            "de": "Denkt vor der Antwort kurz nach (26B MoE, 5B aktiv); langsamer.",
            "en": "Thinks briefly before answering (26B MoE, 5B active); slower.",
        },
    },
    {
        "id": "genauer",
        "tag": "qwen4:35b-a3b",
        "label": {"de": "Genauer (qwen4:35b-a3b)", "en": "More accurate (qwen4:35b-a3b)"},
        "speed": 2,
        "quality": 3,
        "note": {
            "de": "Größtes Modell (35B MoE, 3B aktiv); auf beide GPUs verteilt.",
            "en": "Largest model (35B MoE, 3B active); split across both GPUs.",
        },
    },
    {
        "id": "very_accurate",
        "tag": "muse-glimmer-1.5:30b",
        "label": {
            "de": "Sehr genau (muse-glimmer-1.5:30b)",
            "en": "Very accurate (muse-glimmer-1.5:30b)",
        },
        "speed": 1,
        "quality": 3,
        "note": {
            "de": "Denkt gründlich nach (28B, xhigh); am langsamsten.",
            "en": "Thinks thoroughly (28B, xhigh); slowest.",
        },
    },
]

DEFAULT_MODEL_ID = "standard"

# Context window (num_ctx) per Ollama tag: the largest that keeps the model
# 100 % on one 24 GB RTX 4090 (pinned daemon, NUM_PARALLEL=1, measured
# 2026-11-05). gemma4's sliding-window attention makes 128k cheap (7 GB in
# total). inkling-2 stays at 64k: 128k leaves almost no room on the card.
# qwen4:35b-a3b runs split across both cards (see ollama_server.host_for).
# muse-glimmer: 96k = ~20.2 GB on one card (2026-12-22): the full 108k-char part
# plus 32k of reasoning. At 64k the StrlSchV needed a reduce that truncated.
# Unknown tags get the safe default.
NUM_CTX: dict[str, int] = {
    "gemma4:e4b": 131072,
    "inkling-2-mini:26b-a5b": 65536,
    "qwen4:35b-a3b": 131072,
    "muse-glimmer-1.5:30b": 98304,
}
DEFAULT_NUM_CTX = 8192


def num_ctx(tag: str) -> int:
    """Context window to request for ``tag``."""
    return NUM_CTX.get(tag, DEFAULT_NUM_CTX)


def list_models() -> list[dict]:
    """Return all registered models."""
    return MODELS


def get_model(model_id: str) -> dict:
    """Return the registry entry for ``model_id``; raise KeyError if unknown."""
    for model in MODELS:
        if model["id"] == model_id:
            return model
    raise KeyError(f"Unknown model id: {model_id}")


def installed_tags(host: str, timeout: float = 2.0) -> set[str]:
    """Return the set of model tags installed on the Ollama server.

    Returns an empty set if the server is unreachable.
    """
    url = host.rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return set()
    return {model.get("name", "") for model in payload.get("models", [])}


def annotate_availability(host: str) -> list[dict]:
    """Return models with an ``installed`` bool based on the Ollama server."""
    tags = installed_tags(host)
    annotated = []
    for model in MODELS:
        missing = [] if model["tag"] in tags else [model["tag"]]
        annotated.append({**model, "installed": not missing, "missing": missing})
    return annotated
