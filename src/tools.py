"""LLM access for the agent layer. LangChain is allowed in this module."""

from __future__ import annotations

from langchain_ollama import ChatOllama

from src.models import num_ctx

# Upper bound on one answer, hidden reasoning included: the 2-page template is
# ~2000 tokens, map notes on a 90k-char part reach ~3400, and "low" reasoning
# adds up to ~6000 more (docs/models.md). Guards against a repetition loop.
NUM_PREDICT = 16384
# Every model thinks briefly (user decision 2026-12-21). Always send the field:
# omitted, qwen4 and Inkling think at "high".
REASONING = "low"
# Models that need other settings. Inkling 2 cannot stop reasoning: False only
# hides it, and one run burned 16k hidden tokens for an empty answer. "low" needs
# room for the reasoning in num_predict and the model card's temperature 1.0 (at
# 0.2, 4 of 8 runs looped into the limit; at 1.0, 0 of 10). See docs/models.md.
OVERRIDES: dict[str, dict] = {
    "inkling-2-mini:26b-a5b": {"reasoning": "low", "temperature": 1.0, "num_predict": 16384},
    # xhigh reasoning alone filled 16384 tokens in one finalize call.
    "muse-glimmer-1.5:30b": {"reasoning": "xhigh", "num_predict": 32768},
}
# Ollama options ChatOllama has no field for. Inkling's shipped draft model costs
# ~1.8 GB VRAM and slows German prose.
EXTRA_OPTIONS: dict[str, dict] = {"inkling-2-mini:26b-a5b": {"draft_num_predict": 0}}


def num_predict(tag: str) -> int:
    """Token budget of one answer, hidden reasoning included."""
    return OVERRIDES.get(tag, {}).get("num_predict", NUM_PREDICT)


def make_llm(tag: str, host: str | None = None, temperature: float = 0.2):
    """Build a ChatOllama client for ``tag`` with its measured context window.

    The window is set explicitly per model (``models.NUM_CTX``): left unset,
    Ollama allocates the trained maximum, which spills large models off the GPU.
    """
    kwargs = {
        "model": tag,
        "temperature": temperature,
        "num_ctx": num_ctx(tag),
        "num_predict": NUM_PREDICT,
        "reasoning": REASONING,
        **OVERRIDES.get(tag, {}),
    }
    if host:
        kwargs["base_url"] = host
    llm = ChatOllama(**kwargs)
    if tag not in EXTRA_OPTIONS:
        return llm
    # A bound `options` replaces the ones ChatOllama builds, so repeat them here.
    options = {k: kwargs[k] for k in ("temperature", "num_ctx", "num_predict")}
    return llm.bind(options={**options, **EXTRA_OPTIONS[tag]})


def run_prompt(llm, prompt: str) -> str:
    """Invoke ``llm`` with a text prompt and return stripped text content."""
    return llm.invoke(prompt).content.strip()
