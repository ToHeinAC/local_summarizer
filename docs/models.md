# Models

`src/models.py` registers the selectable Ollama LLMs and checks which are
installed on the local server.

| id | tag | label | speed | quality |
|---|---|---|---|---|
| `standard` *(default)* | `gemma4:e4b` | Standard | 2 | 2 |
| `smarter` | `inkling-2-mini:26b-a5b` | Klüger / Smarter | 1 | 3 |
| `genauer` | `qwen4:35b-a3b` | Genauer / More accurate | 2 | 3 |
| `very_accurate` | `muse-glimmer-1.5:30b` | Sehr genau / Very accurate | 1 | 3 |

`gpt-oss:20b` (`accurate`) was dropped and `muse-glimmer-1.5:30b` (dense 28B,
19 GB, thinks at `xhigh`) added on 2026-12-21.

`qwen4:35b-a3b` (MoE, 3B active, 36 GB blob incl. vision projector) replaced
`fast` (lfm2.5-1.2b), `qwen38` (Qwen3.8 27B) and the `hybrid`
(gemma4 map + Qwen3.8 finalize) on 2026-12-09; with the hybrid gone, the
registry no longer has a `map_tag` and every job runs on one model.

It is the only model that does not fit one 24 GB card, so it runs on the
**split daemon** spanning both GPUs (`ollama_server.host_for`, see
[gpu.md](gpu.md)) — the placement the sibling
[`local-llm-testing`](https://github.com/ToHeinAC/local-llm-testing) bench
chose for it. Ollama itself adds MTP speculative decoding for this model
(`draft_num_predict 4` in its Modelfile → `--spec-type draft-mtp`); nothing to
configure. Measured 2026-12-09, `think` off: **129 tok/s** decode on the split
daemon vs 181 for gemma4:e4b pinned.

## Thinking per model (`tools.REASONING`, `tools.OVERRIDES`)
Measured 2026-12-17 on one RTX 4090 (Ollama 0.40.21), one ~27k-token part of the
StrlSchV, `detailed` template unless noted; one run per cell for the first three:

| tag | sent | tokens with `false` | tokens with `low` |
|---|---|---|---|
| `gemma4:e4b` | `false` | 2691 | 4524 (thinking is on/off only) |
| `gpt-oss:20b` (dropped 2026-12-21) | `false` | 1406 (a trace of reasoning remains) | 3640 |
| `qwen4:35b-a3b` | `false` | 3074 | 9344 |
| `inkling-2-mini:26b-a5b` | **`low`** | 9445; map notes: 16384, **empty answer** | 4819-9314 |

Since 2026-12-21 every model is sent `low` (user decision; `REASONING`), with
`NUM_PREDICT` raised from 6144 to 16384 to leave room for it, and
`muse-glimmer-1.5:30b` is sent `xhigh` (its own default) with `num_predict` 32768:
at 16384 its finalize call on the 43-page 1509-09 report spent the whole budget
on reasoning and returned an empty answer (`done_reason=length`, 2026-12-21).
An empty final answer now raises (`i18n` key `empty_summary`) instead of
finishing with a blank window.
Always send the field: omitted, qwen4 and Inkling think at `high`. Inkling
cannot stop reasoning; `false` only hides it, and it still counts against
`num_predict`. Its other settings:

- **`temperature` 1.0** (model card). At our usual 0.2, 4 of 8 `low` runs hit a
  16384-token limit, two of them without any answer; at 1.0, 0 of 10 (max 9314).
- **`num_predict` 16384**, to leave room for the reasoning.
- **`draft_num_predict` 0**: the shipped draft adds ~1.8 GB VRAM and was slower
  here (90 vs 97 tok/s). It is passed via a bound `options`.

It overshoots length targets: 1600-3500 words for the 1000-1200 of `detailed`.

## KV cache
f16 with flash attention, which Ollama enables by itself. Inkling's cache is only
2.3 GB at 64k (8 full-attention layers, 40 sliding-window). `OLLAMA_KV_CACHE_TYPE=q8_0`
halves that (card: 21.2 → 20.4 GB) with no speed gain (99 vs 100 tok/s), so it is not set.

## Context window per model (`NUM_CTX`)
`num_ctx(tag)` returns the window `tools.make_llm` requests; unknown tags get
`DEFAULT_NUM_CTX=8192`. Values are the largest window that keeps the model
100 % on one RTX 4090 (24 GB), measured on the pinned daemon
(`NUM_PARALLEL=1`) on 2026-11-05 via `ollama ps` + `nvidia-smi` — except
qwen4, measured on the split daemon (both cards) on 2026-12-09:

| tag | `num_ctx` | GPU memory at that window | limit |
|---|---|---|---|
| `gemma4:e4b` | 131072 | ~7.2 GB card total | trained max; sliding-window attention keeps KV small |
| `inkling-2-mini:26b-a5b` | 65536 | ~20 GB | enough for a full prompt plus reasoning; 128k also loads but fills the card (~22 GB) |
| `muse-glimmer-1.5:30b` | 98304 | ~20.2 GB (2026-12-22; 64k: 19.8, 128k: 20.6) | full 108k-char part plus 32k of `xhigh` reasoning. At 64k (76.8k-char parts) the StrlSchV needed a reduce whose first call hit the limit and truncated; at 96k: 5 parts, no reduce, 13 min |
| `qwen4:35b-a3b` | 131072 | ~23.5 GB over two cards (~14 GB each) | 100 % GPU; hybrid linear/full attention keeps KV small |

The agent sizes its chunks from this window (see [agent.md](agent.md)); a test
requires an entry for every registry tag so none silently falls back to 8192.
On the shared fallback daemon (`NUM_PARALLEL=4`) Ollama allocates the window
per slot, so the larger windows cost proportionally more VRAM there.

`speed`/`quality` are 1-3 metrics rendered as stars in the UI. Tags match the
PRD and the user's `ollama list`. `label` and `note` are `{"de": ..., "en": ...}`
dicts read with `i18n.pick`, so the sidebar follows the GUI language.

## API
- `list_models()` / `get_model(id)` (raises `KeyError` if unknown)
- `installed_tags(host) -> set[str]` — queries `GET {host}/api/tags` via stdlib
  `urllib`; returns an empty set if the server is unreachable (no crash).
- `annotate_availability(host) -> list[dict]` — each model plus an `installed`
  bool and a `missing` tag list (empty, or the one tag). The UI warns and disables **Zusammenfassen** / **Summarize** for
  uninstalled models,
  suggesting `ollama pull <tag>`.
