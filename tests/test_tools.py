from src import models, tools


def test_make_llm_thinks_low_and_uses_the_model_window():
    llm = tools.make_llm("qwen4:35b-a3b", "http://127.0.0.1:1")
    assert llm.reasoning == "low"
    assert tools.NUM_PREDICT == 16384  # room for the reasoning
    assert llm.num_ctx == models.num_ctx("qwen4:35b-a3b")
    assert llm.num_predict == tools.NUM_PREDICT


def test_inkling_thinks_low_with_its_own_budget_and_no_draft(monkeypatch):
    """think=False only hides Inkling's reasoning, which then eats the whole answer."""
    sent = {}

    def fake_chat(self, **params):
        sent.update(params)
        yield {"message": {"role": "assistant", "content": "ok"}, "done": True, "done_reason": "stop"}

    monkeypatch.setattr("ollama.Client.chat", fake_chat)
    tag = models.get_model("smarter")["tag"]
    assert tag == "inkling-2-mini:26b-a5b"
    assert tools.run_prompt(tools.make_llm(tag, "http://127.0.0.1:1"), "hi") == "ok"
    assert sent["think"] == "low"
    assert sent["options"] == {
        "temperature": 1.0,
        "num_ctx": models.num_ctx(tag),
        "num_predict": tools.num_predict(tag),
        "draft_num_predict": 0,
    }
    assert tools.num_predict(tag) == tools.num_predict("gemma4:e4b") == tools.NUM_PREDICT


def test_muse_glimmer_thinks_at_xhigh():
    llm = tools.make_llm("muse-glimmer-1.5:30b", "http://127.0.0.1:1")
    assert llm.reasoning == "xhigh"
    assert llm.num_ctx == 98304
    # xhigh reasoning alone filled 16384 tokens on a 43-page report's finalize.
    assert llm.num_predict == tools.num_predict(llm.model) == 32768
    # The ollama client validates ``think``; 0.6.2 rejected "xhigh".
    from ollama._types import ChatRequest

    ChatRequest(model="m", think=llm.reasoning)

