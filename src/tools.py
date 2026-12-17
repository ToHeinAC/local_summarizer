"""LLM access for the agent layer. LangChain is allowed in this module."""

from __future__ import annotations

from langchain_ollama import ChatOllama

from src.models import num_ctx

# Upper bound on one answer: the 2-page template is ~2000 tokens, map notes on
# a 90k-char part reach ~3400. Guards against a runaway repetition loop.
NUM_PREDICT = 6144
# Thinking models (qwen4, gemma4, gpt-oss) otherwise spend thousands of hidden
# tokens reasoning before answering: ~4x slower, and the budget can run out
# mid-thought, leaving an empty answer. Summarizing needs no chain of thought.
REASONING = False
# Models that need other settings. Inkling 2 cannot stop reasoning: False only
# hides it, and one run burned 16k hidden tokens for an empty answer. "low" needs
# room for the reasoning in num_predict and the model card's temperature 1.0 (at
# 0.2, 4 of 8 runs looped into the limit; at 1.0, 0 of 10). See docs/models.md.
OVERRIDES: dict[str, dict] = {
    "inkling-2-mini:26b-a5b": {"reasoning": "low", "temperature": 1.0, "num_predict": 16384},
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
