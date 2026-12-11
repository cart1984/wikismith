# Interfaces: the commands, the HTTP server and mcpedia's MCP tools

For scripts, your own clients and the curious: wikismith's commands, what mcpedia's HTTP server offers and how it checks who's asking, and the tools and prompts mcpedia gives agents. To use wikismith, the [README](../README.md) is enough.

## Commands

| Command | What it does |
|---|---|
| `wikismith init [path]` | Create a vault, or add what's missing. `--name`, `--git`/`--no-git`, `--hook`/`--no-hook` |
| `wikismith serve` | Run mcpedia. `--transport stdio` (default) or `http`, `--host`, `--port`, `--no-auth` (loopback only), `--public-url`, `--trusted-proxies` |
| `wikismith run forge\|audit` | Run a job in the foreground, e.g. from cron |
| `wikismith check` | The mechanical checks: `links`, `orphans`, `frontmatter`, `index`, `names` (a page name used twice), `unforged`, `secrets`, `large`. `--check similar` (only when asked for) lists pairs of pages that share much of their text, possible duplicates. `--check <name>`, `--limit`; exit 1 on issues |
| `wikismith import <files> --to <folder>` | Copy files or folders into `raw/<folder>` word for word, check them like the hook does, and commit them |
| `wikismith area add <name> <description> …` | Approve new areas without waiting for a forge to propose them; the next forge creates them |
| `wikismith search <query>` | Search from the terminal. `--top-k`, `--area` |
| `wikismith hook` | Enable the pre-commit hook for this vault; `--remove` disables it |
| `wikismith pre-commit` | What the hook runs: large files, then the secret scan |
| `wikismith scan [files]` | Scan files for secrets; `--staged` scans what's staged |
| `wikismith shrink <images>` | Shrink images to the vault's limits; originals kept for 30 days |
| `wikismith fetch-model` | Download an embedding model ahead of time. `--model`; `--per-file` or `--endpoint <mirror>` for Hugging Face mirrors without the listing API |

Every command that works on a vault takes `--vault <folder>`; the default is `$WIKISMITH_VAULT`, else the current folder. In Docker, run them with `docker compose exec mcpedia wikismith …`.

## The HTTP server

`wikismith serve --transport http` (what runs in Docker) listens on one port, 8765 by default:

| Path | What | Needs |
|---|---|---|
| `/mcp` | mcpedia over Streamable HTTP | the token as `Authorization: Bearer <token>` |
| `/healthz` | Whether the vault is readable and the search index built (`"status": "ok"`), else 503, which makes the container unhealthy. States only, never paths or content | nothing |

**The token.** There are no accounts, just the one token (`WIKISMITH_TOKEN`, at least 32 characters, e.g. `openssl rand -hex 32`); anyone with it can read the wiki, capture, start jobs and merge. A token is required unless the server listens on a loopback address only and you pass `--no-auth` ([without Docker](without-docker.md)). Such a server is for the machine it runs on only: it refuses every request that a proxy forwarded (they carry `X-Forwarded-For` or a similar header), `/healthz` included, and doesn't start with `WIKISMITH_PUBLIC_URL`.

### Names

The server only answers requests addressed to a name it knows: its IP addresses, `localhost`, and the addresses in `WIKISMITH_PUBLIC_URL`. Any other name gets `421` with a hint. This stops a malicious web page from reaching the server through a name of its own ("DNS rebinding"), which matters most with `--no-auth`. If you reach the server by a name, such as `http://nas.local:8765` or through a proxy at `https://wiki.example.com`, add that address to `WIKISMITH_PUBLIC_URL` (several are separated by commas). `compose.https.yaml` does this for its HTTPS name. Requests from web pages (with an `Origin` header) must come from the server's own address, one of those names, or a loopback address (`localhost`, `127.0.0.1`).

**Plain HTTP.** The server itself speaks plain HTTP: the token and everything you read travel unencrypted. HTTPS comes from a proxy in front ([HTTPS](../README.md#https)).

## mcpedia's MCP tools and prompts

| Tool | |
|---|---|
| `search` | Search by meaning and keywords; `area`, `top_k`, `include_archive` |
| `read_page` | A page by name, area path or vault path |
| `list_areas`, `list_area` | The areas with their descriptions; an area's index and pages |
| `vault_guide` | How to use this vault, with your full `CLAUDE.md`; `include_conventions` adds the general rules |
| `check_vault` | The mechanical checks |
| `add_capture` | Save a note into `raw/captures/`; `forge_now` starts a forge |
| `answer_questions` | Save your answers to forge questions, approve proposed areas, and forge again |
| `run_forge`, `run_audit` | Start a job; returns at once |
| `job_status` | A job's state and summary; `wait_seconds` (up to 120) waits for it |
| `list_pending` | Open questions and branches waiting for review |
| `merge_forge`, `discard_forge` | Settle a waiting branch (clients ask you first) |
| `reveal` | Only under policy `allow`: read a page without masking |

Prompts: `forge`, `audit` and `capture`. Claude Code shows them as `/mcp__<name>__forge` and so on; other clients list them in their own way, or the agent uses the tools directly when asked.
