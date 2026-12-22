# IMPLEMENTATION

Current implementation state of Local Summarizer. Compact by design; deep
detail lives in [docs/](docs/). See [PRD.md](PRD.md) for goals and
[AGENTS.md](AGENTS.md) for collaboration rules.

## Status
All planned features implemented and tested (212 tests passing). End-to-end
verified against a live Ollama server, including OCR of a scanned PDF. The app
does one thing: summarize a document.

## Architecture (one screen)
Layered. LangChain/LangGraph are confined to the **agent layer**
(`src/agent.py`, `src/tools.py`); everything else is plain Python.
`ollama_client.py` uses the plain `ollama` package, not LangChain.

```
app.py ─ Streamlit UI: login gate, progress, downloads, logout  (no LangChain)
  ├─ auth.py          bcrypt user store (data/users.json)
  ├─ i18n.py          German (default) / English UI strings
  ├─ theme.py         Forest palette + injected CSS
  ├─ ollama_server.host() ─ resolves the GPU-pinned Ollama daemon, or the shared one
  │    └─ gpu_placement.py  single-GPU placement policy (nvidia-smi, CUDA env)
  └─ agent.run(filename=…, fast=True, host=…) ─ LangGraph: ingest→chunk→map→reduce→finalize
     ├─ extract.py       file bytes → plain text   (called inside ingest)
     │    └─ md_convert.py  PDF per-page verbatim/OCR, DOCX→MD
     │         └─ ollama_client.py  vision OCR (rewrite unused in fast mode)
     ├─ tools.py         ChatOllama wrapper        (LangChain OK)
     ├─ language.py      detect source language
     ├─ templates.py     template registry
     ├─ models.py        model registry + availability
     ├─ export.py        summary → md/pdf/docx
     ├─ prompts.py       all prompt constants
     └─ config.py        dotenv config
```

Sign-in gates everything: `app.py` calls `auth.verify()` before the window is
rendered (see [docs/ui.md](docs/ui.md)). One-click flow:

- **Upload & summarize** — in the main panel pick the model and precision
  selectbox (quality parameters), upload a **PDF/DOCX/TXT/MD**, then pick summary
  language and template, optionally set a **focus** (question or direction), press
  **Zusammenfassen**. That single click calls
  `agent.run(filename=…, data=…, fast=…)`: the ingest node converts the file to
  text (`fast=True` → digital PDF pages verbatim; the precise option flips it to
  `fast=False` → per-page LLM rewrite; scanned pages always OCR'd by a vision
  model), detects language, chunks, map-reduces via the selected Ollama model, and
  finalizes → `export.py` produces the `.md`/`.pdf`/`.docx` download bytes. The
  intermediate Markdown is not previewed; the precise mode does offer it as a
  separate `.md` download.

The one progress callback threads through the whole run, so Streamlit stays out
of the agent and ingestion layers. Details: [docs/architecture.md](docs/architecture.md),
[docs/agent.md](docs/agent.md), [docs/ingestion.md](docs/ingestion.md),
[docs/ui.md](docs/ui.md).

## Module map
| Module | Role | Docs |
|---|---|---|
| `src/app.py` | Streamlit UI: login gate, single upload→summary window, sidebar, logout | [ui](docs/ui.md) |
| `src/auth.py` | bcrypt user store + `verify()` | [ui](docs/ui.md) |
| `src/usage.py` | Usage log `data/usage.jsonl` (logins, jobs, downloads) | [ui](docs/ui.md) |
| `src/usage_stats.py` | Pure aggregation of the usage log | [ui](docs/ui.md) |
| `src/usage_chart.py` | Plotly daily bar chart (total or per user) | [ui](docs/ui.md) |
| `src/ui_stats.py` | "Nutzungsstatistik" panel, only for T. Hein | [ui](docs/ui.md) |
| `src/i18n.py` | German/English UI strings, `t()` / `pick()` | [ui](docs/ui.md) |
| `src/theme.py` | Forest palette + injectable CSS | [ui](docs/ui.md) |
| `src/agent.py` | LangGraph map-reduce summarizer + `run()` entry point | [agent](docs/agent.md) |
| `src/tools.py` | `ChatOllama` factory + prompt runner | [agent](docs/agent.md) |
| `src/extract.py` | PDF/DOCX/TXT/MD → Markdown (dispatch) | [ingestion](docs/ingestion.md) |
| `src/md_convert.py` | PDF per-page rewrite/OCR routing, DOCX → Markdown | [ingestion](docs/ingestion.md) |
| `src/ollama_client.py` | Plain-Python Ollama: `ocr`, `rewrite`, `unload` | [ingestion](docs/ingestion.md) |
| `src/language.py` | `langdetect` source-language detection | [ingestion](docs/ingestion.md) |
| `src/templates.py` | Summary template registry | [templates](docs/templates.md) |
| `src/models.py` | Model registry + Ollama availability check | [models](docs/models.md) |
| `src/export.py` | Markdown → md/pdf/docx bytes | [export](docs/export.md) |
| `src/prompts.py` | Named prompt constants | [agent](docs/agent.md) |
| `src/config.py` | dotenv-backed config | — |
| `src/gpu_placement.py` | Single-GPU placement policy (nvidia-smi, CUDA env) | [gpu](docs/gpu.md) |
| `src/ollama_server.py` | GPU-pinned Ollama daemon, `host()`/`status()` | [gpu](docs/gpu.md) |

## Key decisions
- **Summarization only**: the app has one job and one window — no sections, no
  sidebar mode switch. A stock-portfolio tracker briefly lived here as a second
  sidebar section (phase 4, commit `2f1fa12`) and was removed again: it shared no
  domain, no data and no dependency with summarization, and it forced a mode
  radio onto an otherwise single-purpose tool. Its home is the sibling
  **hundred-bagger** app, whose DuckDB schema was already designed around exactly
  that feature (its Phase 4). Dropping it also removed this app's only network
  dependency (`yfinance`), so "fully offline" is unqualified again — do not
  reintroduce a network call here without revisiting that claim.
- **Authentication**: a bcrypt-hashed user store in `data/users.json` (gitignored),
  seeded on first run from the `SEED_PW_*` variables in `.env` (`auth.SEED_USERS`
  maps each account to its variable), so no password is ever committed. Ported from
  [KB_BS_local-wiki-he](https://github.com/ToHeinAC/KB_BS_local-wiki-he) without
  its per-database access and maintainer layers — this app has no per-user data,
  so a user is either signed in or not. Delete `data/users.json` to re-seed.
- **Bilingual UI, German by default**: every user-facing string lives in
  `src/i18n.py`; a sidebar button toggles German ↔ English and the choice is kept
  in `session_state["ui_lang"]` (it survives Logout). Model and template labels
  are per-language dicts in their own registries. Progress labels are built in
  the agent/ingestion layers, so the language is passed down explicitly
  (`agent.run(ui_lang=...)`, `extract.to_markdown(lang=...)`). Strings the LLM
  reads stay English — `prompts.py` and each template's `structure` — so
  `i18n.LANGUAGE_NAMES` holds the display names for the summary-language codes
  while `prompts.LANGUAGE_LABELS` keeps the English ones the finalize prompt
  needs. See [docs/ui.md](docs/ui.md).
- **Single-window, one-click flow**: settings (model, summary language,
  template) and the file upload live on one screen; pressing **Zusammenfassen**
  converts *and* summarizes in a single `agent.run(filename=…, fast=…)` pass
  (`fast=True` by default, `fast=False` when the precise option is selected).
  No separate convert step; the earlier two-tab, download-the-`.md`-first workflow
  was dropped as friction. The precise mode is the one exception: it *also* returns
  the generated document Markdown (`agent.run(return_markdown=True)`) so the UI can
  offer it as a standalone `.md` download next to the summary.
- **Plain-text conversion (default) + precision selectbox**: the UI converts with
  `fast=True` by default — digital PDF pages use their extracted text layer
  verbatim (zero LLM rewrite calls); scanned pages still OCR. Trade-off: plainer
  text and raw reading order on multi-column layouts, in exchange for a
  near-instant, byte-exact conversion. A main-panel selectbox (*Schnellmodus
  (wörtlich)* by default, or *Genaues Markdown (LLM)*) opts into the per-page
  LLM-rewrite path (`fast=False`), which formats each text page
  (headings/lists/tables) without changing wording at the cost of one LLM call
  per page; that formatted Markdown is downloadable in the UI. The rewrite runs
  on a small fixed model (`REWRITE_MODEL`, default `gemma3:4b`) — independent
  of the summarization model, so the model selector only affects
  summarization. It was `LiquidAI/lfm2.5-1.2b-instruct:latest` until that model
  started throwing a 500 ("peg-native format") from Ollama's structured-output
  grammar on some rewrite calls — see [docs/ingestion.md](docs/ingestion.md).
- **Markdown-first ingestion**: every upload becomes text before
  summarization. PDF pages are routed per page — a text layer ≥ 40 chars is used
  verbatim (or, with `fast=False`, LLM-rewritten with wording preserved);
  anything less is rasterized and OCR'd by a vision model. Ported from
  [KB_BS_local-wiki-he](https://github.com/ToHeinAC/KB_BS_local-wiki-he)
  (Apache-2.0). See [docs/ingestion.md](docs/ingestion.md).
- **OCR is an Ollama vision model** (`deepseek-ocr:3b`), not tesseract — keeps
  the app offline with no system binaries.
- **Cost**: because the UI converts with `fast=True`, a digital PDF adds **no**
  LLM calls before summarizing (its text layer is used verbatim); only scanned
  pages cost a vision-model OCR call. The `fast=False` per-page rewrite (one LLM
  call per page) uses the small `REWRITE_MODEL`, so even the precise path stays
  cheap relative to a summarization-sized model, and it never rewords. See
  [docs/ingestion.md](docs/ingestion.md).
- **Performance**: (1) Every Ollama call pins `num_ctx` explicitly — the
  summarizer per model (`models.NUM_CTX`, 131072 for gemma4:e4b), conversion
  at 8192 / 16384 for OCR. Left unset, Ollama allocated the trained window ×
  `NUM_PARALLEL=4` on the shared daemon and spilled across both GPUs (~5×
  slower); on the pinned single-slot daemon gemma4 at 128k needs ~7 GB. (2) Scanned PDF pages
  are OCR'd concurrently (`md_convert.MAX_CONVERT_WORKERS=4`); this needs
  `OLLAMA_NUM_PARALLEL≥2` on the Ollama server to matter (~1.9× on a 6-page PDF).
  Both cost no precision. See [docs/ingestion.md](docs/ingestion.md),
  [docs/agent.md](docs/agent.md).
- **Theme**: Forest palette (green/cream), Inter + Libre Baskerville, ported
  from the same repo. Colors are duplicated in `.streamlit/config.toml` and
  `theme.FOREST` and must stay in sync. See [docs/ui.md](docs/ui.md).
- **Models**: `gemma4:e4b` (standard, default), `inkling-2-mini:26b-a5b`
  (smarter, replaced qwen3:14b on 2026-12-17), `qwen4:35b-a3b` (*Genauer*, 35B MoE),
  `muse-glimmer-1.5:30b` (*Sehr genau*, thinks at `xhigh`, `num_ctx` 96k, `num_predict` 32k).
  Every other model thinks at `low` (2026-12-21; speed and quality not re-measured).
  `gpt-oss:20b` (accurate) was dropped on 2026-12-21. Schnell
  (lfm2.5), Qwen3.8 27B and the gemma4+Qwen3.8 hybrid were dropped on
  2026-12-09, and with them the `map_tag` path. Tags match `ollama list`.
  Uninstalled models are flagged in the UI. See [docs/models.md](docs/models.md).
- **GPU pinning**: every LLM call this app makes — summarization, OCR, the
  per-page Markdown rewrite, and VRAM eviction — goes through
  `ollama_server.host()`, which resolves once per process to a second Ollama
  daemon pinned to a single (currently free) GPU, or falls back unchanged to
  the shared system daemon if pinning is off, remote, or impossible. Splitting
  a model's layers across both GPUs costs a cross-device hop per token and no
  extra speed (94 → 170 tok/s pinned vs split, measured on this box's two RTX
  4090s). Per model, as in the sibling `local-llm-testing` GUI: a model too big
  for one card (qwen4:35b-a3b, 36 GB) gets `ollama_server.host_for(tag)` → a
  second daemon of ours spanning both GPUs (`OLLAMA_SPLIT_PORT`, 11436,
  `NUM_PARALLEL=1`), 129 tok/s; the other daemon is emptied before each job. Ported from
  [KB_BS_local-wiki-he](https://github.com/ToHeinAC/KB_BS_local-wiki-he)
  (Apache-2.0). See [docs/gpu.md](docs/gpu.md).
- **PDF export**: `fpdf2` (pure Python). Uses a system DejaVu Unicode font when
  present, else Helvetica with latin-1 fallback. See [docs/export.md](docs/export.md).
- **Formats in**: PDF, DOCX, TXT, MD. **Formats out**: MD/PDF/DOCX (the summary).
- **Summarization pipeline (window-sized)**: a document that fits one prompt
  (≤ ~108k chars ≈ 30 pages for gemma4:e4b) is summarized in a **single pass**
  from the full text. Longer ones are cut into the fewest balanced parts; one
  call writes a document overview from the opening pages, each part gets
  structured notes (objective / method / results / conclusions / measures /
  references) *with that overview*, and the final template sees all notes at
  once — reduce only runs if they overflow. Replaced fixed 6000-char chunks
  with 3-level reduce (93 map calls and ~15 min for the 184-page StrlSchV).
  Prompt rules (source-language notes, no example identifiers, no LaTeX) each
  fix a measured failure. See [docs/agent.md](docs/agent.md).
- **Optional focus**: a collapsed *Fokus (optional)* expander under language and
  template takes a research question or a direction (formal criteria, a content
  emphasis), with three examples. It reaches `agent.run(focus=...)`, which adds
  `MAP_FOCUS` to every map call (so notes keep what the focus needs) and
  `FINALIZE_FOCUS` to finalize: the summary opens with a short section stating
  whether, where and how the document addresses the focus, then weights the
  template towards it. Empty (the default) = the prompts are unchanged. See
  [docs/agent.md](docs/agent.md).
- **Upload check**: right after upload the UI says whether the chosen model can
  summarize the file — possible (single pass / N parts), possible but risky
  (notes must be merged), or not possible (no text; button disabled). A
  prediction from the text length (`extract.measure` → `agent.plan`), no LLM
  call. See [docs/ui.md](docs/ui.md).
- **Four report types**: Executive Summary (½ page), Stichpunkte (1 page),
  Ausführlich mit Referenzen (2 pages), Maßnahmen (1 page); lengths are given
  to the LLM as word counts. See [docs/templates.md](docs/templates.md).

## Run & test
```bash
uv run streamlit run src/app.py --server.port 8530
uv run pytest
./tunnel.sh                     # optional: public URL via Cloudflare quick tunnel
./tunnel.sh stop                # shut the app + tunnel down again
```
Test map: [docs/testing.md](docs/testing.md).

**Public access is the nginx reverse proxy**, not the tunnel: it serves this app
at `https://ai.brenk.com/smrz/` from a permanent URL, which is why
`.streamlit/config.toml` sets `baseUrlPath = "smrz"`. Proxy config and rationale:
`local_app-orchestrator/deploy/ai.brenk.com.conf` and its `docs/reverse-proxy.md`.

`tunnel.sh` is **retired but kept** as a fallback. It starts the app if needed,
then exposes port 8530 as a temporary `*.trycloudflare.com` URL (no Cloudflare
account; needs `cloudflared`). It moves any named-tunnel config aside to force
quick-tunnel mode and restores it once the tunnel has registered. Ported from
[KB_BS_local-wiki-he](https://github.com/ToHeinAC/KB_BS_local-wiki-he). Since
`baseUrlPath` was introduced, the URL it prints points at the port root and 404s
— append `/smrz/`. Nothing consumes `/tmp/summarizer-app-url.txt` any more.

**Persistence.** The app and the tunnel are started with `setsid nohup`, so they
get their own session *and* ignore `SIGHUP`; closing the terminal leaves both
running. The script itself returns as soon as the URL is printed. A detached
watchdog stops the tunnel once port 8530 stops listening. The UI has **no** exit
button precisely because it would trip that watchdog and drop the public URL;
Logout only clears the session, leaving the app and tunnel up. `./tunnel.sh stop`
kills both.

`setsid` alone is not enough: it removes the controlling terminal but leaves
`SIGHUP` at its default action, so anything that signals the process group still
kills the app. `nohup` supplies the ignore. The watchdog is passed the tunnel's
PID as an argument rather than a `pkill -f` pattern — a pattern would appear in
the watchdog's own command line and it would kill itself.

## Known constraints
- Requires a reachable Ollama server (`OLLAMA_HOST`, default
  `http://localhost:11434`). Summarizing a PDF also needs `OCR_MODEL` pulled.
- Port 8530 is mandated by the PRD; free it if another app holds it.
- Sign-in protects the UI, not the data: `data/users.json` holds only password
  hashes, and the app itself serves plain HTTP. TLS is terminated by the nginx
  reverse proxy that fronts it at `https://ai.brenk.com/smrz/`; do not expose
  port 8530 directly.
- The app answers **only** under `/smrz/` (`baseUrlPath` in
  `.streamlit/config.toml`, matching the proxy path). Its port root 404s.
- The theme's webfonts load from Google Fonts on first paint; without network
  access the app still runs and falls back to `system-ui` / `Georgia`.
