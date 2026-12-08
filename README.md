# Scrawl

[![Tests](https://github.com/tycop3land/scrawl/actions/workflows/tests.yml/badge.svg)](https://github.com/tycop3land/scrawl/actions/workflows/tests.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Scrawl syncs handwritten notes from GoodNotes (via Google Drive), transcribes them using Claude, and lets you ask natural language questions about what you wrote. It works as a web app, an MCP server for Claude Code, and supports automated syncing via cron.

## How It Works

```
GoodNotes (iPad)  -->  Google Drive (PDFs)  -->  Scrawl
                                                   |
                                            1. Downloads PDFs
                                            2. Renders pages as images
                                            3. Transcribes handwriting (Claude Haiku)
                                            4. Generates embeddings (sentence-transformers)
                                            5. Stores in Postgres + pgvector
                                                   |
                                            Ask questions via:
                                              - Web UI (FastAPI)
                                              - MCP Server (Claude Code)
```

**Sync** pulls PDFs from your GoodNotes backup folder in Google Drive. Each PDF page is rendered as an image and sent to Claude Haiku for handwriting transcription. The transcribed text is embedded using `sentence-transformers` and stored in a Neon Postgres database with pgvector. Only new or modified files are processed — unchanged notebooks are skipped automatically by comparing Drive's `modifiedTime` against the last sync timestamp.

**Query** takes your natural language question, embeds it, runs a vector similarity search to find the most relevant note pages, then sends those pages as context to Claude Sonnet to generate an answer with source citations.

**Organization** is automatic — the Drive folder structure is captured as `folder_path` and `category` on each notebook. You can also add tags for cross-cutting labels via the web UI. Queries can be filtered by category, folder path, or tag.

## Prerequisites

- Python 3.12+ (managed via [uv](https://docs.astral.sh/uv/))
- A Google Cloud project with the Drive API enabled
- An Anthropic API key with credits
- A Neon database (free tier works fine)
- GoodNotes backing up to Google Drive as PDFs

## Setup

### 1. Install uv

**macOS:**
```bash
brew install uv
```

**Linux:**
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env
```

### 2. Clone and install dependencies

```bash
cd scrawl
uv sync
```

### 3. Set up Google Cloud credentials

You need an OAuth 2.0 client ID to let Scrawl read your Google Drive.

1. Go to the [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project (or select an existing one)
3. Enable the **Google Drive API**: APIs & Services > Library > search "Google Drive API" > Enable
4. Configure the **OAuth consent screen**: APIs & Services > OAuth consent screen
   - User type: External
   - Add your email as a test user
   - Add scope: `https://www.googleapis.com/auth/drive.readonly`
5. Create **OAuth credentials**: APIs & Services > Credentials > + CREATE CREDENTIALS > OAuth client ID
   - Application type: **Desktop app**
   - Download the JSON file
   - Save it as `credentials.json` in the project root

**Note:** While your app is in "Testing" mode, the OAuth token expires every 7 days. The refresh token handles renewal automatically, but if it gets revoked you'll need to re-authorize from a machine with a browser. Publishing your GCP app removes this limitation.

### 4. Set up Neon database

1. Create a free account at [neon.tech](https://neon.tech)
2. Create a new project
3. Enable pgvector: run `CREATE EXTENSION IF NOT EXISTS vector;` in the SQL editor
4. Create the tables (Scrawl will auto-create them on first sync, but you can also run them manually):

```sql
CREATE TABLE notebooks (
    id SERIAL PRIMARY KEY,
    drive_file_id TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    folder_path TEXT,
    category TEXT,
    drive_modified_at TIMESTAMPTZ,
    last_synced_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE pages (
    id SERIAL PRIMARY KEY,
    notebook_id INTEGER REFERENCES notebooks(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    transcription TEXT NOT NULL,
    embedding vector(384),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(notebook_id, page_number)
);

CREATE TABLE notebook_tags (
    id SERIAL PRIMARY KEY,
    notebook_id INTEGER REFERENCES notebooks(id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    UNIQUE(notebook_id, tag)
);
```

5. Copy your connection string from the Neon dashboard

### 5. Get an Anthropic API key

1. Go to [console.anthropic.com](https://console.anthropic.com)
2. Create an API key under Settings > API Keys
3. Add credits under Plans & Billing (even $5 covers thousands of pages)

### 6. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your values:

| Variable | Description |
|----------|-------------|
| `ANTHROPIC_API_KEY` | Your Anthropic API key |
| `NEON_DATABASE_URL` | Postgres connection string from Neon |
| `GOOGLE_CREDENTIALS_PATH` | Path to `credentials.json` (default: `./credentials.json`) |
| `GOOGLE_TOKEN_PATH` | Where the OAuth token is saved (default: `./token.json`) |
| `GOODNOTES_FOLDER_NAME` | Name of the GoodNotes root folder in Drive (default: `GoodNotes 5`) |
| `GOODNOTES_SUBFOLDER_IDS` | Comma-separated Drive folder IDs to sync (empty = sync all) |

**Finding a folder ID:** Open the folder in Google Drive in a browser. The ID is the last segment of the URL: `drive.google.com/drive/folders/<folder-id>`

## Usage

### First sync

On first run, a browser window will open for Google OAuth. Authorize with the account that has GoodNotes backups.

```bash
uv run python -c "from scrawl.sync import sync_notes; print(sync_notes())"
```

### Web app

```bash
uv run uvicorn scrawl.web:app --reload
```

Open [http://localhost:8000](http://localhost:8000) to use the chat interface. The sidebar shows your notebooks grouped by category with tags. Click "Sync Notes" to pull new notes from Drive.

Visit [http://localhost:8000/notebooks/view](http://localhost:8000/notebooks/view) for the full notebooks page — expand any notebook to see page transcriptions, and add or remove tags.

### MCP server (Claude Code)

The MCP server lets you query your notes directly from Claude Code. It connects to Neon for reads and optionally to Google Drive for syncing.

MCP configuration is authentication-agnostic — the setup is the same whether Claude Code uses a direct Anthropic API key, AWS Bedrock, or any other provider.

#### What you need

- **For browsing notes (any machine):** Neon database URL only. Tools like `list_notebooks`, `get_page`, `get_notebook_summary`, and `list_categories` work with just the database connection.
- **For natural language search:** Neon database URL + Anthropic API key. The `search_notes` tool uses the Anthropic API for RAG-based Q&A.
- **For syncing from Drive:** Google `credentials.json` and `token.json` must be present on the machine running the MCP server. If they're not available, `sync_from_drive` will return a clear error — all other tools still work.

#### Setup

The easiest way to add the MCP server is via the CLI:

```bash
claude mcp add scrawl --scope user -- uv --directory /path/to/scrawl run python -m scrawl.mcp_server
```

Replace `/path/to/scrawl` with the actual path to the Scrawl project directory (e.g. `~/projects/scrawl`).

The `--scope user` flag makes it available in all projects. Use `--scope project` to scope it to the current repo only.

Environment variables are loaded automatically from the project's `.env` file (via `python-dotenv`), so you don't need to pass them in the MCP config. Just make sure your `.env` file exists in the Scrawl project directory:

```
NEON_DATABASE_URL=postgresql://...
ANTHROPIC_API_KEY=sk-ant-...   # optional — only needed for search_notes
```

#### Manual configuration

If you prefer to edit the config file directly, add to `~/.claude.json` (user scope) or `.mcp.json` in a repo (project scope):

```json
{
  "mcpServers": {
    "scrawl": {
      "type": "stdio",
      "command": "uv",
      "args": [
        "--directory", "/path/to/scrawl",
        "run", "python", "-m", "scrawl.mcp_server"
      ]
    }
  }
}
```

#### Work laptop setup (remote — no local install)

If your home server is running the Scrawl MCP server over HTTP (see [Automated syncing](#automated-syncing) below), your work laptop just needs a URL:

```bash
claude mcp add scrawl --scope user --transport http --url http://YOUR_SERVER:8100/mcp
```

Or add to `~/.claude.json` manually:

```json
{
  "mcpServers": {
    "scrawl": {
      "type": "http",
      "url": "http://YOUR_SERVER:8100/mcp"
    }
  }
}
```

Replace `YOUR_SERVER` with your home server's IP or Tailscale hostname. If your work laptop is outside your home network, use [Tailscale](https://tailscale.com) to connect securely — install it on both machines and use the Tailscale hostname instead of the IP.

No Python, no `uv`, no project files needed on the work machine. This works regardless of how Claude Code authenticates (AWS Bedrock, direct API key, etc.).

#### Verifying it works

After adding the config, restart Claude Code. You should see the Scrawl tools available:

- **`search_notes(query, category?, folder_path?, tag?)`** — ask a natural language question about your notes. Requires `ANTHROPIC_API_KEY`. Optionally filter by category (e.g. `"Accounts"`), folder path (e.g. `"Accounts/Acme"`), or tag.
- **`list_notebooks()`** — show all synced notebooks with folder paths and page counts.
- **`get_page(notebook_name, page_number)`** — read a specific page transcription.
- **`get_notebook_summary(notebook_name)`** — get all pages from a notebook.
- **`list_categories()`** — list categories with notebook/page counts.
- **`sync_from_drive(force?)`** — trigger a sync from Google Drive. Only works on machines with Google credentials configured.

#### Multi-machine setup

Scrawl is designed to work across multiple machines sharing the same Neon database:

| Machine | Can browse | Can search | Can sync | Setup |
|---------|-----------|------------|----------|-------|
| Personal laptop | Yes | Yes | Yes | Full local setup with all credentials |
| Work machine | Yes | Yes | No | Just a URL pointing to your home server — no local install |
| Home server | Yes | Yes | Yes (cron) | Runs MCP HTTP server + cron sync |

All machines read from and write to the same Neon database. Notes synced from any machine are immediately queryable from all others.

## Automated syncing

For always-fresh notes without manual syncing, deploy Scrawl to an always-on server (e.g. a home Linux server).

### Server setup

1. Clone the repo on your server:
   ```bash
   git clone https://github.com/tycop3land/scrawl.git ~/scrawl
   ```

2. Copy your Google auth tokens (generated during first sync on your laptop):
   ```bash
   scp ~/projects/scrawl/credentials.json user@server:~/scrawl/
   scp ~/projects/scrawl/token.json user@server:~/scrawl/
   ```

3. SSH into the server, edit `scripts/setup_server.sh` with your API keys, and run it:
   ```bash
   bash ~/scrawl/scripts/setup_server.sh
   ```

   The setup script installs `uv`, sets up dependencies, writes the `.env`, tests the DB connection, schedules the cron job, and starts the MCP HTTP server on port 8100 as a systemd service.

4. Test the sync:
   ```bash
   cd ~/scrawl && uv run python scripts/cron_sync.py
   ```

### Auto-deploy from GitHub

Pushing to `main` automatically deploys to your server via GitHub Actions over Tailscale. One-time setup:

1. **Generate a deploy SSH key** (no passphrase):
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/scrawl-deploy -N ""
   ```

2. **Add the public key to the server**:
   ```bash
   ssh-copy-id -i ~/.ssh/scrawl-deploy.pub user@server
   ```

3. **Create a Tailscale OAuth client** — go to the [Tailscale admin console](https://login.tailscale.com/admin/settings/oauth), create an OAuth client with the **Auth Keys: Write** scope and the tag `tag:ci`. You'll need to add `tag:ci` to your ACL policy first:
   ```json
   "tagOwners": {
     "tag:ci": ["autogroup:admin"]
   }
   ```

4. **Add GitHub secrets** — go to the repo's Settings > Secrets and variables > Actions:
   - `TS_OAUTH_CLIENT_ID` — Tailscale OAuth client ID
   - `TS_OAUTH_SECRET` — Tailscale OAuth client secret
   - `SERVER_HOST` — your server's Tailscale hostname or IP
   - `SERVER_USER` — SSH username (e.g. `ty`)
   - `SERVER_SSH_KEY` — contents of `~/.ssh/scrawl-deploy` (the private key, `cat ~/.ssh/scrawl-deploy`)

5. **Allow passwordless service restart** on the server:
   ```bash
   echo "ty ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart scrawl-mcp" | sudo tee /etc/sudoers.d/scrawl-deploy
   ```

After this, every `git push origin main` deploys automatically — the runner joins your tailnet, SSHs into the server, pulls code, syncs deps, and restarts the MCP server.

### Cron schedule

The default cron runs at **7:00 PM Monday–Friday**. Edit `CRON_HOUR`, `CRON_MINUTE`, and `CRON_DAYS` in `scripts/setup_server.sh` to change the schedule, then re-run the script.

Sync logs are written to `~/scrawl/logs/sync.log`.

### Notes on server deployment

- The `.venv` directory is platform-specific and gitignored. `uv sync` creates it fresh on each machine.
- The Google OAuth token auto-refreshes using the saved refresh token. If it ever gets revoked (rare), re-authorize from a machine with a browser and copy the new `token.json` to the server.

## Filtering queries

You can scope searches to specific parts of your notes:

- **By category** (top-level folder): `category="Accounts"`
- **By folder path** (any depth): `folder_path="Accounts/Acme"`
- **By tag** (manually applied): `tag="priority"`

These filters work in the web API (`POST /ask`), MCP server, and programmatically via `scrawl.rag.ask()`.

## Cost

- **Transcription** (Claude Haiku): ~$0.001 per page
- **Q&A** (Claude Sonnet): ~$0.01–0.05 per question
- **Embeddings**: Free (local sentence-transformers)
- **Database** (Neon free tier): 0.5 GB storage, 190 compute hours/month

## Testing and evals

**Unit tests** cover the pure logic (change detection, query building, context assembly, schedule parsing, eval scoring). They stub the database, Drive, Anthropic and torch, so they run in well under a second, and CI runs them on every pull request and before every deploy.

```bash
uvx pytest -q
```

**Retrieval evals** measure whether search actually surfaces the page that answers a question. Write cases about your own notes (one JSON object per line, listing the question and the page or pages that answer it), then run:

```bash
cp evals/cases.example.jsonl evals/cases.jsonl   # gitignored: it describes your private notes
uv run python scripts/eval_retrieval.py --k 5
```

```
[PASS] What did I decide about the kitchen backsplash?  (rank 1)
[MISS] What dose did the vet recommend?  (not in top 5)

cases: 2   hit@5: 50%   MRR: 0.50
```

- **hit@k** is the share of questions whose answering page appears in the top k results. **MRR** rewards ranking it first.
- `--answers` also generates each answer with Claude and checks it for `must_include` terms.
- `--min-hit-rate 0.8` exits non-zero below the threshold, so you can use evals to gate a change to the embedding model, chunking or prompts.

## Project structure

```
scrawl/
├── src/scrawl/
│   ├── config.py          — Settings and env vars
│   ├── drive.py           — Google Drive OAuth and file operations
│   ├── pdf.py             — PDF to page images (PyMuPDF)
│   ├── transcribe.py      — Handwriting transcription (Claude Haiku)
│   ├── embed.py           — Text embeddings (sentence-transformers)
│   ├── db.py              — Neon/pgvector database operations
│   ├── sync.py            — End-to-end sync pipeline
│   ├── changes.py         — Change detection (what needs re-syncing)
│   ├── evals.py           — Retrieval eval scoring (hit@k, MRR, answer checks)
│   ├── rag.py             — RAG query pipeline
│   ├── web.py             — FastAPI web app
│   └── mcp_server.py      — MCP server for Claude Code
├── scripts/
│   ├── cron_sync.py       — Cron-friendly sync with logging
│   ├── eval_retrieval.py  — Run retrieval evals against your notes
│   └── setup_server.sh    — One-shot server setup script
├── evals/
│   └── cases.example.jsonl — Eval case format (real cases.jsonl is gitignored)
├── tests/                 — Unit tests (pytest)
├── templates/
│   ├── index.html         — Chat UI with notebook sidebar
│   └── notebooks.html     — Full notebook details and tag management
├── credentials.json       — Google OAuth client secret (gitignored)
├── token.json             — Google OAuth token (gitignored)
├── .env                   — Environment config (gitignored)
└── pyproject.toml         — Dependencies
```
