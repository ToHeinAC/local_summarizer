# Local Summarizer

Local, offline document summarizer. Upload a file, get a template-driven,
language-aware summary from a local Ollama LLM, and download it as `.md`,
`.pdf`, or `.docx`. No cloud APIs, no embeddings, no vector DB. **The UI is
German by default and toggles to English** with one sidebar button; the summary
language is chosen separately, per run (auto-detect by default).

## Features
One window, one click. In the main panel pick the **model** and a **precision**
mode (*Schnellmodus* — fast/verbatim, the default — or *Genaues Markdown* —
precise, LLM-formatted), the **summary language** (auto-detect by default) and
**template**, upload a **PDF, DOCX, TXT, or MD** file, and press
**Zusammenfassen** (Summarize). That single click:

1. **converts** the document to text — by default digital PDF pages are used
   verbatim (near-instant, byte-exact) and scanned pages (no text layer) are
   **OCR'd locally** by an Ollama vision model (no tesseract, no system
   binaries); the *precise* option instead LLM-formats each text page and offers
   that generated document Markdown as its own `.md` download; then
2. **summarizes** it with the chosen local LLM.

The summary is shown and downloadable as **Markdown, PDF, or DOCX**. There is no
separate convert step and no intermediate Markdown to manage.

Also: **sign-in** (bcrypt-hashed local user store), a **🌐 language toggle** in
the sidebar, and a live **progress bar** across the whole run. **Abmelden**
(logout) clears the session but leaves the app — and any live tunnel — running;
there is no in-app exit button, so stop the server from the terminal
(`./tunnel.sh stop`) to avoid tearing a tunnel down unexpectedly.

## Requirements
- Python ≥ 3.12, [`uv`](https://docs.astral.sh/uv/), and [Ollama](https://ollama.com).
- Pull at least the default summarization model:
  ```bash
  ollama pull gemma4:e4b        # standard (default)
  ollama pull inkling-2-mini:26b-a5b  # smarter (needs Ollama >= 0.40.18)
  ollama pull qwen4:35b-a3b     # more accurate (36 GB; runs across both GPUs)
  ollama pull muse-glimmer-1.5:30b  # very accurate (thinks at xhigh; slowest)
  ```
  The UI greys out and warns about any model that is not installed.
- To summarize **PDFs**, also pull the OCR model:
  ```bash
  ollama pull deepseek-ocr:3b   # reads scanned pages
  ```

> **Note:** by default the UI reads digital PDF pages verbatim (no LLM call per
> page), so only scanned pages need the OCR model. The per-page Markdown rewrite
> (`REWRITE_MODEL`, default `gemma4:e4b`) runs only for the *precise* option (and
> direct API callers) via `agent.run(fast=False)`.

## Setup & run
```bash
uv sync
cp .env.example .env            # optional: adjust OLLAMA_HOST / defaults
uv run streamlit run src/app.py --server.port 8530
```

Then open **<http://localhost:8530/smrz/>** — not `http://localhost:8530/`, which
returns 404. `.streamlit/config.toml` sets `baseUrlPath = "smrz"` so the app can
be served under a path by the reverse proxy; see [Remote access](#remote-access).

### Restart (pick up code changes)
```bash
bash .claude/skills/restart-app/scripts/restart_app.sh
```

SIGTERMs the running app on port 8530 and relaunches it detached
(`setsid nohup`, headless, log in `/tmp/summarizer-app.log`). Safe to run whether
or not the app is up. If a Cloudflare quick tunnel is live, its URL is kept.

## Sign-in
The app requires a login. Set the seed passwords in `.env` before the first run:

```bash
SEED_PW_HEIN=...        # account "T. Hein"
SEED_PW_GAST=...        # account "Gast"
SEED_PW_BRENK=...       # account "Brenk"
```

On first run `data/users.json` is created from them. Only bcrypt hashes are
stored, and both `.env` and `data/` are gitignored — no credential ever reaches
the repo. To change a password, update `.env` and delete `data/users.json` so it
is re-seeded; to change the accounts themselves, edit `auth.SEED_USERS`.

## Remote access

The app is served publicly at **<https://ai.brenk.com/smrz/>** by an nginx
reverse proxy, which terminates TLS and maps that path onto port 8530. The URL is
permanent. Two things must agree, or the app renders blank:

| Side | Setting |
|---|---|
| nginx | `location /smrz/` → `proxy_pass http://172.16.4.112:8530;` |
| this app | `.streamlit/config.toml` → `[server] baseUrlPath = "smrz"` |

The proxy config and the reasoning live in the orchestrator repo:
`local_app-orchestrator/deploy/ai.brenk.com.conf` and `docs/reverse-proxy.md`.
The orchestrator at <https://ai.brenk.com/> links here.

### Cloudflare quick tunnel (retired)

```bash
./tunnel.sh
```

Superseded by the reverse proxy and **kept only as a fallback**. It still starts
the app and opens a temporary `*.trycloudflare.com` URL for port 8530, but note
that URL now lands on the app's port *root*, which 404s — the app answers at
`/smrz/`, so the tunnel URL must be visited with `/smrz/` appended. `tunnel.sh`
does not do that for you. Nothing reads `/tmp/summarizer-app-url.txt` any more;
the orchestrator uses the permanent URL above. `./tunnel.sh stop` shuts down app
and tunnel. Requires
[`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).

## Tests
```bash
uv run pytest
```

## Documentation
- [IMPLEMENTATION.md](IMPLEMENTATION.md) — current state and module map.
- [docs/](docs/) — per-component detail.
- [PRD.md](PRD.md) — original goals. [AGENTS.md](AGENTS.md) — collaboration rules.

## License
Apache-2.0. See [LICENSE](LICENSE).
