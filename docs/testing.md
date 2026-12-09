# Testing

Run: `uv run pytest`. Tests are fully offline — the summarizer LLM, the
conversion/OCR calls, the model-availability query and GPU/daemon discovery
(`nvidia-smi`, `ollama serve`) are all monkeypatched, so no Ollama server, GPU
or network is required. 199 tests total (under the 200 cap).

| File | Covers |
|---|---|
| `test_config.py` | defaults + env overrides, incl. `OCR_MODEL`/`REWRITE_MODEL`/`PDF_DPI` |
| `test_prompts.py` | prompt constants and their `{}` slots, overview/part slots, source-language notes, no-LaTeX rule, OCR/rewrite prompt invariants |
| `test_extract.py` | pdf/docx/txt/md → Markdown, rewrite vs OCR routing, unsupported/no extension, stripping |
| `test_md_convert.py` | text-layer detection, U+FFFE hyphen rejoin, OCR prompt selection, DOCX headings/lists/tables/order, VRAM unload, page progress |
| `test_theme.py` | palette keys, CSS `<style>` block, font imports, icon-font guard |
| `test_language.py` | English/German detection, fallbacks |
| `test_models.py` | exactly the four models, registry shape, default, availability annotation, unreachable server, a measured `num_ctx` for every tag |
| `test_templates.py` | exactly the four report types, default, length targets, objective/method sections, `detailed` cites and lists references, `action_items` ends in measures |
| `test_agent.py` | balanced line-aligned chunk split, window-sized budget, whole document in one prompt when it fits, overview → notes → final, reduce only on overflow, progress monotonicity, Markdown-first ingest, `fast=True` skips the per-page rewrite, `return_markdown` tuple, focus reaches map + finalize (and adds nothing when blank), language resolution, empty input |
| `test_export.py` | md/docx/pdf output validity, unicode, exporters registry |
| `test_gpu_placement.py` | nvidia-smi parsing, single-GPU pin/split policy, `cuda_env` |
| `test_ollama_server.py` | pinned-daemon resolution (fail-open paths, adoption, caching), per-model routing to the split daemon (`host_for`, `active_hosts`, its env), model-store discovery, VRAM size estimate |
| `test_auth.py` | env-seeded store, hashed (never plaintext) storage, wrong password, unknown user, missing seed, corrupt/missing store |
| `test_usage.py`, `test_usage_stats.py`, `test_usage_chart.py` | usage log append/read, aggregation per day/user, fixed user colors, plotly figure |
| `test_app.py` | UI helpers, accepted formats, config wiring, theme availability, the GUI-language toggle, usage logging and the T. Hein-only statistics panel, and the single-window upload→summary flow via `AppTest` |
| `test_i18n.py` | catalogue key/placeholder parity across languages, `t` formatting + fallback, `pick` |

## UI tests
`test_app.py` runs the real Streamlit script via `streamlit.testing.v1.AppTest`.
The `anon` fixture stubs `models.annotate_availability`, `ollama_server.host`/
`ollama_server.status` (so a test run never tries to reach a real Ollama daemon
or spawn a pinned one) and points `auth.DATA_ROOT` at `tmp_path`; `at` builds on
it by presetting
`session_state["user"]`, i.e. signed in. Signed out, the app must render only the
login form (no tabs); valid credentials sign in, invalid ones error, and
**Abmelden** clears the session. Widget labels are asserted in German (the
default). Clicking `lang_btn` must flip `session_state["ui_lang"]`, relabel every
surface in English, survive Logout, and reach `agent.run(ui_lang=...)`.
`i18n.LANGUAGE_NAMES` is checked to cover every `LANGUAGE_LABELS` code. It also
asserts that there are no tabs, that the sidebar has neither a selectbox nor a
radio (the app is summarization only — there is no section to choose), that the
model, precision, language and template selectors all live in the main panel, the
**Zusammenfassen** disabled-state (until a file is uploaded via
`file_uploader.set_value`), and that clicking it calls
`agent.run(filename=..., data=..., fast=True)` with no `text=` argument — i.e. the
single click converts and summarizes in one pass. The precision selectbox is
covered both ways: the precise option sends `fast=False, return_markdown=True` and
surfaces the generated document Markdown as an **Erzeugtes Markdown herunterladen
(.md)** download, while fast mode leaves `converted_md` `None` with no such button.

## Fixtures (`conftest.py`)
In-memory sample documents (`txt_bytes`, `md_bytes`, `docx_bytes`, `pdf_bytes`,
`scanned_pdf_bytes`), a `FakeLLM`, and `stub_ollama` (a `StubOllama` patching
`ollama_client.ocr/rewrite/unload` and recording calls).

`scanned_pdf_bytes` is a PDF page with **no text layer**, so it exercises the
OCR branch of the per-page router; `pdf_bytes` has one and exercises the rewrite
branch.

Edge cases covered: empty document, unsupported/no extension, multi-chunk
map-reduce, undetectable language, unreachable Ollama, unicode PDF, a page whose
text layer is below `TEXT_THRESHOLD` (page numbers only), progress running
backwards, and OCR-model eviction only when OCR actually ran.

## What the tests do not cover
The stubs assert *which* model each page is routed to, not OCR quality. Both
paths were verified manually against a live Ollama (`deepseek-ocr:3b` on a
rasterized scan, `gemma4:e2b` on a digital page).
