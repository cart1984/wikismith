# wikismith

Turn a folder of raw notes into a wiki that your AI agents can use, and keep it current.

**Your notes go in, a wiki comes out.** You collect material in `raw/`: notes saved from chats, exports, clippings, photos, PDFs. An agent **forges** it into a wiki of plain Markdown pages, one folder per area of your life, every fact cited back to its source. A note saved from a chat, `raw/captures/2026-03-14_pepper-seeds.md`:

```markdown
# Pepper seeds

Date: 2026-03-14
Source: chat about the garden

Started 12 jalapeño and 6 habanero seeds indoors today, on the heat mat. Habaneros can take three weeks to sprout.
```

and what the next forge makes of it, in `wiki/garden/peppers.md`:

```markdown
---
title: Peppers
area: garden
tags: [seeds]
updated: 2026-03-15
sources: [raw/captures/2026-03-14_pepper-seeds.md]
---

# Peppers

## Seed starting

- 2026: 12 jalapeño and 6 habanero seeds started indoors on March 14, on the heat mat (source: raw/captures/2026-03-14_pepper-seeds.md).
- Habaneros can take three weeks to sprout (source: raw/captures/2026-03-14_pepper-seeds.md).

Related: [[tomatoes]]
```

The vault is a git repository, readable in any editor; [Obsidian](https://obsidian.md) works well but isn't required.

**Your agents use it.** **mcpedia**, wikismith's MCP server, gives every agent you use the wiki: any MCP client, on your laptop, in other repos and containers, or on your phone. Ask "what did I start indoors this spring?", and the agent searches:

```text
1. **Peppers > Seed starting** — wiki/garden/peppers.md
   - 2026: 12 jalapeño and 6 habanero seeds started indoors on March 14, on the heat mat (source: …
```

Say "remember that the peppers went outside on May 20", and it saves a new note: `Captured to raw/captures/2026-05-20_peppers-planted-out.md, committed and pushed.`

**Forges check themselves.** A forge runs as a job, on a branch of its own, and reports what it did and what it couldn't decide:

```text
## Forge forge/2026-05-21-0300Z-7c2e: ready to merge

Forged 2 raw files into garden.

### Added
- wiki/garden/peppers.md: planted out on May 20 (raw/captures/2026-05-20_peppers-planted-out.md)

### Questions
- Did you buy the grow light, or only consider it? — files: raw/captures/2026-05-20_grow-light.md
```

mcpedia then checks every line on the branch and merges it by itself only if it can verify each change: new pages and lines, text moved unchanged. Rewritten or removed facts wait for your OK, with only the lines it couldn't verify. Questions go into a queue you answer whenever it suits you.

**Every change is a git commit,** so the vault has a history and anything can be undone; with a remote, mcpedia pushes:

```console
$ git log --format=%s
Merge forge/2026-05-21-0300Z-7c2e
Forge 2 raw file(s): garden
Add capture: Peppers planted out
```

**Secrets stay out.** Passwords, tokens and your own patterns (a parcel ID, a hostname) are masked before agents or the search index see them, and captures and your own commits are scanned for them.

**Over HTTPS,** agents reach it from other machines without the token or your notes traveling in the clear.

Status: early development. Licensed under MIT.

## Getting started

mcpedia runs in Docker, in a locked-down container (read-only file system, no capabilities, a non-root user, the port on one address only), with the vault's folder mounted from the host. Forge and audit jobs run inside it with [Claude Code](https://claude.com/claude-code). **There's no published image: you build it**, because it includes Claude Code, which isn't ours to redistribute. ([Without Docker](docs/without-docker.md) works too.)

**1. Get the code and write the settings** on the machine that will run mcpedia (the host):

```bash
git clone https://github.com/cart1984/wikismith && cd wikismith
echo "WIKISMITH_VAULT_DIR=$HOME/notes" > .env        # the vault's folder on the host; for a new vault, an empty folder
echo "WIKISMITH_TOKEN=$(openssl rand -hex 32)" >> .env
echo "WIKISMITH_BIND=<the host's address on your clients' network>" >> .env
echo "TZ=America/New_York" >> .env                    # your time zone: the date of captures and forges
echo "GIT_NAME=Your Name" >> .env && echo "GIT_EMAIL=you@example.com" >> .env
claude setup-token                                    # on any machine: a long-lived token for your Claude plan
echo "CLAUDE_CODE_OAUTH_TOKEN=<that token>" >> .env
chmod 600 .env
```

- **`WIKISMITH_BIND`** is required: the port is published on that address only, never on every interface. Use the address your clients reach the host at (at home or through your VPN), or `127.0.0.1` for clients on the host only.
- **`WIKISMITH_TOKEN`:** every client needs it; anyone with it can read the wiki, capture, start jobs and merge.
- **`GIT_NAME` and `GIT_EMAIL`** are who the container's commits are by; it doesn't see your git configuration.
- **`CLAUDE_CODE_OAUTH_TOKEN`** is for the jobs. Without it, everything else works, and jobs fail with a clear message.

`.env` (and the `ssh` folder below) are gitignored, so they stay out of your clone's commits. Changes to the compose file itself, say another mount or a memory limit, go into a `compose.override.yaml` (also gitignored), which Compose merges in.

The vault's folder must be writable for uid 1000, the user the container runs as (`sudo chown -R 1000 ~/notes`); on Docker Desktop (macOS, Windows) mounted files already count as the container's own.

**2. Build, create the vault if it's new, and start:**

```bash
docker compose build                                                  # a few minutes: Claude Code and the search model
docker compose run --rm mcpedia init /vault --name notes --git --no-hook   # only if the folder isn't a vault yet
docker compose up -d
docker compose ps                                                     # "healthy" once it's up
```

`init` creates the folders, `wikismith.yaml` (every setting, commented, at its default), a starter `CLAUDE.md` for your own rules, a git repository and the first commit; it never overwrites anything. The name (`notes` here) is what agents see; you can change it in `wikismith.yaml`. If the vault has a remote, the container needs a key to push: see [Git](#git).

**3. Connect an agent**, here Claude Code, under the vault's name:

```bash
claude mcp add --scope user --transport http notes http://<WIKISMITH_BIND>:8765/mcp --header "Authorization: Bearer <token>"
```

Then ask it to "remember that …", or put some files into `raw/`, commit them, and say "forge my vault". A new vault has no areas yet: the first forge proposes a set from what's in `raw/`, as questions; answer them, and the next forge creates the areas. More in [Using it](#using-it).

This is plain HTTP: the token and everything you read travel unencrypted. That's fine if your clients run on the host itself, and on your own network or through a VPN (WireGuard, Tailscale) if you trust everything on it. Elsewhere, switch on [HTTPS](#https).

**Updating:** `git pull && docker compose up -d --build`. The vault stays in its folder, the search index in the `mcpedia-cache` volume.

The search model is built into the image, which then searches without network; for another model, see [Search](#search). Behind a company proxy that blocks Hugging Face or Claude Code's download: [docs/restricted-networks.md](docs/restricted-networks.md).

## HTTPS

mcpedia itself speaks plain HTTP; HTTPS comes from [Caddy](https://caddyserver.com), a small web server in a container of its own that sits in front of mcpedia, gets and renews certificates by itself, and passes each request on. It takes over mcpedia's address and port: `http://<address>:8765` becomes `https://<name>:8765` (plain HTTP there is redirected), and mcpedia's own port is no longer published. (If your clients only run on the host itself, you need none of this.)

Add to your `.env`:

```bash
COMPOSE_FILE=compose.yaml:compose.https.yaml    # Windows: ; instead of :, and add your compose.override.yaml if you have one
WIKISMITH_HTTPS_NAME=wiki.example.com           # the name your clients use, or the host's IP address
WIKISMITH_HTTPS_CERTS=internal                  # where the certificate comes from: internal, files or letsencrypt
```

Then `docker compose build && docker compose up -d`; `docker compose ps` shows both containers healthy. The name must lead to the host on your clients' network: an entry in your router's or your network's DNS, a hosts file, or simply the IP address. If something's wrong, `docker compose logs caddy` says what.

A client accepts an HTTPS address only with a certificate for that name, signed by someone it trusts. There are three ways to get one:

**`internal`: Caddy's own certificate authority.** No domain needed, and it works for an IP address too; good for a few machines of your own, or to try it out. Each machine trusts Caddy's root certificate once. Copy it out:

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt wikismith-root.crt
```

It lasts about ten years; keep the `caddy-data` volume, or clients must trust a new one.

<details>
<summary>Trusting the root certificate on each system</summary>

These are each system's usual steps; they haven't all been tried with wikismith.

- **Claude Code and other Node.js programs** use their own list: `export NODE_EXTRA_CA_CERTS=/path/to/wikismith-root.crt` before starting them. Python programs: `SSL_CERT_FILE` or, with `requests`, `REQUESTS_CA_BUNDLE`.
- **macOS:** `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain wikismith-root.crt`, or open it in Keychain Access and set it to Always Trust.
- **Windows:** `certutil -addstore -f Root wikismith-root.crt` in an administrator's terminal, or open it and install it for the Local Machine into Trusted Root Certification Authorities.
- **Linux:** `sudo cp wikismith-root.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates` (Debian, Ubuntu).

</details>

**`files`: your own certificate,** e.g. from your company's IT department: computers they manage trust it already. Put `cert.pem` (the certificate with its chain) and `key.pem` into a `certs` folder next to `compose.yaml`, readable by uid 1000 (`sudo chown -R 1000 certs && chmod 600 certs/key.pem`). Replace them before they expire and restart Caddy (`docker compose restart caddy`).

**`letsencrypt`: Let's Encrypt,** trusted everywhere, free, renewed automatically. You need a domain (or a free [DuckDNS](https://www.duckdns.org) name) at a DNS provider with an API: Caddy proves the name is yours by creating a DNS record, so the server never has to be reachable from the internet. Set the provider and an API token that may change the domain's DNS records:

```bash
WIKISMITH_HTTPS_DNS=cloudflare               # or duckdns, …: a module from github.com/caddy-dns
WIKISMITH_HTTPS_DNS_TOKEN=<API token>
WIKISMITH_HTTPS_ACME_CA=https://acme-staging-v02.api.letsencrypt.org/directory   # try it first (untrusted test certificates), then remove
```

`docker compose build` then builds Caddy with that provider's add-on (once, a minute or so). This works for providers that take a single API token (Cloudflare, DuckDNS, deSEC, DigitalOcean, Hetzner and others); for one that needs more, write your own `tls` line in a copy of `caddy/Caddyfile`, mounted over the original in your `compose.override.yaml`. Certificates are public record ([certificate transparency](https://certificate.transparency.dev)): anyone can see that `wiki.example.com` exists, though not reach it, so don't put anything private into the name.

**At work,** on a network you don't control: a certificate from your IT department (`files`) is trusted by your work computers already; otherwise `internal`, with the root certificate trusted on the few computers you use. Before you start, check that another computer can reach the host's port at all (company firewalls often block incoming connections): `curl http://<address>:8765/healthz` there.

**On the internet:** all of this is meant for your own network, reached from outside through a VPN (WireGuard, Tailscale). If you make mcpedia reachable from the internet (a port forward, Cloudflare Tunnel, Tailscale Funnel), HTTPS keeps the token from being read on the way, but anyone can try to guess it: use a long random one, and prefer the VPN.

**One Caddy for several services,** or a proxy you already run (nginx, Traefik, `tailscale serve`): see [docs/proxies.md](docs/proxies.md).

## Connecting agents

Agents connect to `http://<address>:8765/mcp` (with HTTPS: `https://<name>:8765/mcp`) with the header `Authorization: Bearer <token>`. Claude Code, under the vault's name, for all your projects:

```bash
claude mcp add --scope user --transport http notes http://<address>:8765/mcp --header "Authorization: Bearer <token>"
```

Its tools then appear as `mcp__notes__search` and so on, and its prompts as `/mcp__notes__forge`, `/mcp__notes__audit` and `/mcp__notes__capture`. Other clients that support remote (Streamable HTTP) MCP servers take the same URL and header; for a client that only speaks stdio, bridge it with [`mcp-remote`](https://www.npmjs.com/package/mcp-remote). With Caddy's own certificate authority, Claude Code needs `NODE_EXTRA_CA_CERTS` (see the root certificate steps above). On the machine with the vault, agents can also start mcpedia themselves ([without Docker](docs/without-docker.md)). The tools and prompts are listed in [docs/interfaces.md](docs/interfaces.md).

mcpedia's instructions tell agents how the vault is meant to be used: search before answering, cite page paths, capture only when you ask or agree and show you what they'll save, keep secrets and other people's details out under your policy, and never edit vault files themselves.

**Several vaults.** One mcpedia serves one vault, on purpose: each vault has its own secret policy, review rules, git remote and token. Use one clone of wikismith per vault, each with its own `.env` (vault folder, port, token); Compose names each clone's cache volume after its folder, so they stay apart. Register each under its own name (`--scope project` keeps a work vault to work projects). Each server's instructions name its vault, so agents know which one they're talking to.

**From your phone or tablet.** The easiest way is Claude Code's [Remote Control](https://code.claude.com/docs/en/remote-control): run `claude remote-control` on a machine whose Claude Code reaches mcpedia (in an empty folder of its own, not the vault), and open the session from the Claude app's Code tab. The session runs on that machine, so everything works from the phone, also away from home, without opening a port; that machine has to stay on. Other ways:

- **Reading:** sync the vault's git repository to the phone, for example into Obsidian; treat it as read-only and capture through mcpedia.
- **An MCP app on the phone** that lets you set the `Authorization` header can connect over HTTP, on your network or through a VPN.
- **Not the Claude app's own connectors:** they're called from Anthropic's servers and sign in with OAuth, so they can't reach mcpedia on a private network with a token.

**Optional, keeping agents out of the files.** Agents are told never to edit vault files, but an agent in a session opened inside a clone of the vault still could. To rule that out in Claude Code, add a deny rule to `~/.claude/settings.json` (outside the vault); other agents have their own permission settings:

```json
{ "permissions": { "deny": ["Edit(~/notes/wiki/**)", "Edit(~/notes/archive/**)", "Edit(~/notes/raw/**)"] } }
```

## Using it

In any connected client, just ask:

- **Capture:** "remember that the router's admin page moved to port 8443", or the `capture` prompt. The agent shows what it will save and saves it as a new capture.
- **Search and read:** "what did I decide about the fence?"; the agent searches, reads the pages, and cites their paths.
- **Forge:** "forge my vault", or the `forge` prompt. It shows open questions and waiting branches first, then runs a forge and shows its summary; answer its questions there or later.
- **Audit:** "audit my vault", or the `audit` prompt. The report lands in `reports/`.

**Capturing without mcpedia**, from a chat that can't reach it: at the end, ask "Write what we worked out as a note: a title, the date, and the key facts and decisions only, no chat transcript." Save the answer as `raw/captures/YYYY-MM-DD_<short-title>.md` and commit it; the next forge picks it up like any other capture.

**From the terminal**, a job runs in the foreground: `docker compose exec mcpedia wikismith run forge`. **Nightly**, with cron on the host:

```
0 3 * * *  cd ~/wikismith && docker compose exec -T mcpedia wikismith run forge
0 4 * * 0  cd ~/wikismith && docker compose exec -T mcpedia wikismith run audit   # weekly
```

**Starting with notes you already have.** Move your files into a `raw/` folder inside the vault's folder, in whatever subfolders they're in now; wikismith never edits them. Run `init` on that folder, and commit. The first forge reads everything in `raw/`, proposes areas, and leaves each file it can't place unforged with a question. What to expect:

- **Hundreds of files take a while.** A job is stopped after 30 minutes, and a stopped job keeps nothing: its branch is deleted and all its files stay unforged, so the next forge starts over. Either raise the limit in `wikismith.yaml` (`jobs: timeout_minutes: 180`), or forge in batches: a few dozen files at a time, or about 1,500 lines (`wikismith check --check unforged` shows each file's length). Batches also keep each forge's summary and questions short enough to read, and forges read more carefully.
- **Expect questions**, especially about areas. Answer them in one go; the next forge picks up the answers together with the files.
- **A wiki you already built in this layout** (`raw/`, `wiki/<area>/`, `wiki/_log.md`): `init` adds `wikismith.yaml` and leaves the rest alone. Give each area's `_index.md` a `description:` line (`wikismith check` lists the ones without), take your area list out of `CLAUDE.md` (mcpedia reads the areas from the folders), and remove instructions for agents to edit the wiki: agents only capture now.

**Importing files word for word.** Captures are short notes that pass through an agent. For long material that must go in unchanged (a document, prepared digests), run `wikismith import <files or folders> --to import/<folder>` on the machine that holds the vault's folder, while no forge is running: it copies them into `raw/import/<folder>/`, runs the same checks as the pre-commit hook (large files, then secrets), and commits them as one commit. It never overwrites a file in `raw/`.

## The vault

```
notes/
├── raw/              everything you collect, kept as it is: exports, notes, photos, PDFs
│   └── captures/     notes saved through mcpedia, one file each: YYYY-MM-DD_slug.md
├── wiki/
│   ├── _log.md       one line per forged raw file; a raw file not listed here is still new
│   └── <area>/       one folder per area, with an _index.md and its pages
├── archive/<area>/   outdated pages worth looking up; readable, but search skips them unless asked
├── reports/          audit reports
├── wikismith.yaml    settings
└── CLAUDE.md         your own rules for this vault
```

- **Areas** are the folders in `wiki/`. Each has an `_index.md` whose frontmatter has a one-line `description:`; agents see it as the area's summary. A forge never creates an area by itself: it proposes one as a question, and you approve it. To approve areas up front (say, a planned structure before a large import): `wikismith area add <name> "<description>" …`; the next forge creates them.
- **Pages** have frontmatter (`title`, `area`, `tags`, `updated`, `sources`), cite every fact as `(source: raw/...)`, and link each other with `[[wikilinks]]`.
- **`raw/` is never edited** after it's committed, by anyone. The layout below `raw/` is up to you.
- **`CLAUDE.md`** holds your own rules (what goes in which area, how careful to be with purchases, …). Agents get it through `vault_guide`, forge jobs in full. It wins over the general rules.
- **Nothing generated lives in the vault:** the rules, prompts and job instructions come with mcpedia, and the secret hook lives in your git config.

## Forges and audits

A **forge** reads the raw files not yet in `wiki/_log.md`, merges their facts into the right pages, cites every one, and logs each file. An **audit** checks the wiki (links, duplicates, misfiled and outdated pages, contradictions, personal data, large files, direct edits since the last audit, ten facts against their sources) and writes a report to `reports/`; it never changes pages.

Both run as jobs: a headless agent (Claude Code by default) in a git worktree outside the vault, on a branch of its own. Jobs keep running when the session that started them closes, one at a time per vault; a second one queues. Each gets its instructions from mcpedia, plus your `CLAUDE.md` and the vault's settings.

**When a forge merges by itself.** mcpedia checks the branch against `main`, line by line (`src/wikismith/merges.py`), and merges only if every change is verified:

| Merges by itself | Waits for you |
|---|---|
| New pages and lines; frontmatter that only grows | Rewritten or removed lines, listed with examples |
| Provisional lines rewritten or removed: in a section tagged `#open`, `#plan` or `#status`, or tagged themselves (up to 10 per forge) | Tags added to existing headings or lines |
| Index entries extended at the end | Changed frontmatter values |
| Lines moved unchanged (pages merged or split) | Deleted pages whose text appears nowhere else |
| Pages moved to the archive unchanged | New areas you haven't approved |
| Link changes that reduce `wikismith check` issues | Binary files, pages matching `review.flag`, `wikismith.yaml` |
| | New check issues; secrets or personal data in what it adds |

A branch that changes `raw/` is never merged. `review.auto_merge: none` makes every forge wait. Audits only add a report, so they merge by themselves.

**Provisional text.** Open questions, plans and the status of ongoing work are meant to be replaced when new information arrives, unlike facts. Mark them with a tag: on a heading it covers the whole section with its subsections (`## Next steps #plan`), on a line just that line (`- Which hose to buy? #open`). With `review.auto_merge: volatile`, the default, a forge may rewrite or remove such lines without your OK; what counts is whether the line was tagged before the forge, so tagging an existing heading or line still waits for you. The forge's summary lists every one, old and new. More than `review.volatile_max_lines` (10) in one forge, and it waits. The tags are `review.volatile_tags` (`open`, `plan`, `status`); in a vault without them nothing changes. `review.auto_merge: additive` is the earlier behavior: every rewritten line waits.

**What you see for a waiting branch.** `job_status` and `list_pending` show its summary and, under "Changes that need your OK", the diff of each file that keeps it from merging, with the reason (for example `wiki/garden/my-garden.md (flagged for review)`). The other changed files are listed by name. That's enough to decide in any client, a phone included; a long diff is cut, and the report names the `git diff` command for the rest.

**Questions don't block.** A file the forge can't decide (which area? bought or only considered?) stays unforged, with a question in your queue; the rest of the forge merges. `list_pending` shows open questions first, then waiting branches. Answer with `answer_questions`; your answers become one capture, and a new forge starts that uses them. A waiting branch is only ever merged (`merge_forge`) or discarded (`discard_forge`): for "almost, but…", discard it and capture the correction; the next forge redoes it.

**Corrections wait for you.** When a capture says a fact is wrong or has changed, the forge rewrites the old line instead of adding a correction next to it, so the branch waits for your OK. That's on purpose: a rewrite is exactly the change you'd want to see.

**Notifications.** `jobs.notify` runs a command when something waits for you. It gets counts only (`forge: 2 questions, 1 branch waiting`), never content, so a public service like ntfy.sh never sees your notes:

```yaml
jobs:
  notify: [curl, -s, -d, "{message}", "https://ntfy.sh/<your-topic>"]
```

**Another agent.** `jobs.agent` is the command mcpedia runs for a job. Any headless agent CLI can do the work if it reads its instructions from standard input, works in the current folder (reads and edits files, runs `git` and `wikismith`), commits on the branch it's on, and prints the summary as its last output, exiting with 0. Only Claude Code has been tried so far; in Docker, add another agent to the Dockerfile's last stage. The default runs Claude Code with edits allowed and nothing but `git` and `wikismith` as shell commands:

```yaml
jobs:
  agent: [claude, -p, --permission-mode, acceptEdits, --allowedTools, "Bash(git *),Bash(wikismith *),Read,Write,Edit,Glob,Grep"]
```

## Git

Writing needs git: captures are commits, jobs are branches, and git history is how you undo anything. Without a repository, mcpedia is read-only.

| Setup | What happens |
|---|---|
| A remote, `git.sync: true` (default) | Captures, jobs and merges pull first (fast-forward only), so they work on the latest state; commits and merges are pushed after. A failed pull or push is a warning; the commit stays. |
| No remote | Local commits only. |
| `git.sync: false` | Local commits only, even with a remote. |
| `git.commit_captures: false` | Captures are saved but not committed: you commit them. Jobs still commit on their branches. |
| No repository | Read-only: search and reads work; captures and jobs refuse, saying why. |

A capture made while the vault folder is on another branch is saved but not committed, with a note. `git.remote` (default `origin`) and `git.branch` (default `main`) name the remote and the branch mcpedia works with.

**Who commits.** mcpedia uses the vault's git identity: the repository's own `user.name` and `user.email` if set, else the global ones; in the container, `GIT_NAME` and `GIT_EMAIL` from `.env`. With none, it commits as `mcpedia <mcpedia@localhost>`.

**Reaching the remote.** mcpedia runs plain `git pull` and `git push`, with one condition: **it must work without a prompt.** It runs in the background, so there's nobody to type a password or passphrase, or to confirm a new host key. In the container, put a key without a passphrase into an `ssh` folder next to `compose.yaml`, with a `known_hosts` file for the remote; the compose file mounts it read-only as `/home/mcpedia/.ssh`. The key must belong to uid 1000 and have mode 600, or ssh refuses it:

```bash
mkdir -p ssh && ssh-keygen -t ed25519 -N "" -f ssh/id_ed25519   # add ssh/id_ed25519.pub to the remote, e.g. as a deploy key with write access
ssh-keyscan <remote host> > ssh/known_hosts
sudo chown -R 1000 ssh && chmod 600 ssh/id_ed25519               # on Docker Desktop: only the chmod
```

Use a key for the vault only. An HTTPS remote needs a credential helper that asks nothing, such as `store` with a credentials file you mount; a local path (another folder, a NAS share) must be mounted at the same path the remote URL uses. **Don't put a token into the remote's URL** (`https://user:token@…`): it ends up in `.git/config`, where every forge and audit agent can read it with `git remote -v`. The container trusts the vault's folder whoever owns it (`safe.directory`), since the mount usually belongs to a different user.

## Secrets and personal data

Every capture is scanned for secrets (private keys, API tokens, passwords in URLs and sentences, IBANs, card numbers, US Social Security numbers, plus your own patterns) and personal data (your own patterns, such as a parcel ID). What happens depends on two settings with the same values:

| | `secrets.policy` (secrets) | `secrets.pii` (personal data) |
|---|---|---|
| `allow` | kept | kept; not scanned for |
| `warn` | kept, with a warning | kept, with a warning |
| `redact` (default) | replaced with `***REDACTED-…***` | replaced |
| `block` | the capture is refused | the capture is refused |

- With `secrets.mask_reads` (default), secrets are also masked in everything agents read and before the search index sees them; search snippets show `[secret: GitHub token]`. Under `allow`, a `reveal` tool reads a page unmasked when you ask for a specific value.
- Agents are told the same rules, in a form that holds under every value: under anything but `allow`, no secrets, and other people only by first name or role.
- mcpedia refuses to serve a vault with policy `allow` or `warn` whose remote is a cloud host (GitHub, GitLab, …), unless `secrets.allow_cloud_remote` says that's intended.

Your own patterns go into `wikismith.yaml`; a named group `secret` masks only that part:

```yaml
secrets:
  patterns:
    - id: home-hostname
      regex: '\bmyhome-[a-z0-9]+\.example\.org\b'
      description: Home hostname
    - id: parcel-id                  # a made-up format: use your county's
      regex: '\bPCL-\d{4}-\d{6}\b'
      description: Parcel ID
      pii: true
```

**Your own commits** pass the same scan through a pre-commit hook, plus the large-file check below. It runs where you commit by hand, so that machine needs wikismith installed ([without Docker](docs/without-docker.md#install)); then `wikismith hook --vault ~/notes` enables it, `--remove` takes it off. It doesn't touch the vault: it adds an `includeIf` for the vault's folder to your global git config, which points `core.hooksPath` at a hook in `~/.config/wikismith/hooks/`. If the vault has its own `.git/hooks/pre-commit`, that still runs. Bypass it once with `git commit --no-verify`.

**Large files.** Git keeps every committed version forever, so the hook stops large files before they're committed:

- **Images** over 1,600 px or 500 KB are shrunk (photos to JPEG, screenshots stay PNG), with their metadata removed (GPS location included); BMP, TIFF and HEIC are always converted. The original is kept in the vault's cache folder for 30 days. With `files.images: ask`, you decide per image.
- **Other files** over 1 MB (scanned PDFs, manuals, videos) are always asked about: keep, leave out, or abort.
- Without a terminal to ask (Obsidian Git, GUI clients), asking means refusing, with a hint. `wikismith shrink <images>` shrinks by hand.
- Files already in the vault over these limits are listed by `wikismith check --check large`, and by audits. What to do with them is up to you: the history keeps them either way.

The limits are `files.image_max_px`, `files.image_max_kb`, `files.images` (`shrink` or `ask`) and `files.max_kb` in `wikismith.yaml`. They apply to every file you commit to the vault, not only to `raw/`: Obsidian, for example, puts pasted images into the vault's root folder. Forges cite images and PDFs like any other source and embed images from `raw/` (`![[photo.jpg]]`) instead of copying them.

## Search

`search` blends keyword matching (BM25) with local embeddings, which match by meaning, and returns the best section of each page. The model runs locally with [fastembed](https://github.com/qdrant/fastembed); nothing leaves the machine. Pages are split at headings into chunks of at most 400 tokens, fewer if the model reads less.

| Use | Model (`search.model`) | Size | Reads |
|---|---|---|---|
| Default: English, small and good | `BAAI/bge-small-en-v1.5` | 67 MB | 512 tokens |
| Very little memory | `minishlab/potion-retrieval-32M` | 130 MB, very fast | 512 tokens |
| Better English | `BAAI/bge-base-en-v1.5` | 210 MB | 512 tokens |
| Long pages | `nomic-ai/nomic-embed-text-v1.5-Q` | 130 MB | 8,192 tokens |
| Several languages, small | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 220 MB | 128 tokens (small chunks) |
| Several languages, better | `google/embeddinggemma-300m` | 1.2 GB | 2,048 tokens |

Each model gets the query and passage prefixes it expects. Changing the model re-embeds the vault once. In Docker the model is part of the image: set `search.model` in `wikismith.yaml` and build with the same name, `docker compose build --build-arg WIKISMITH_MODEL=<model>`. `search.semantic: false` turns embeddings off (keywords only).

## Appendix: how it fits together

```mermaid
flowchart LR
    owner(["You"])

    subgraph clients["Clients"]
        cc["An MCP client, e.g. Claude Code<br/>(laptop, stdio)"]
        agents["Other agents and containers<br/>(HTTP + token)"]
        phone["Phone or tablet<br/>(the Claude app, through Remote Control)"]
    end

    subgraph server["mcpedia: one per vault"]
        prompts["Prompts<br/>forge · audit · capture"]
        read["Read tools<br/>search · read_page · list_areas<br/>list_area · vault_guide · check_vault"]
        write["Write tools<br/>add_capture · answer_questions"]
        jobtools["Job tools<br/>run_forge · run_audit · job_status<br/>list_pending · merge_forge · discard_forge"]
        index[("Search index<br/>secrets masked")]
        runner["Job runner<br/>one job at a time"]
    end

    subgraph vault["Vault: a git repository, nothing generated in it"]
        raw["raw/<br/>captures/ and your own files"]
        wiki["wiki/&lt;area&gt;/"]
        archive["archive/&lt;area&gt;/"]
        reports["reports/"]
        cfg["wikismith.yaml · CLAUDE.md"]
    end

    subgraph job["Job worktree, outside the vault"]
        agent["Headless agent CLI<br/>(Claude Code by default)<br/>on a forge/… or audit/… branch"]
    end

    remote[("Git remote")]

    owner -- "adds files to raw/,<br/>edits by hand in any editor" --> raw
    owner -- "asks, answers questions,<br/>approves merges" --> cc
    cc --> prompts & read & write & jobtools
    agents --> read & write & jobtools
    phone -- "Remote Control" --> cc

    read --> index
    index -. "reads" .-> wiki & archive
    write -- "new file, committed" --> raw
    jobtools --> runner
    runner -- "starts" --> agent
    agent -. "reads" .-> raw & wiki
    agent -- "edits on its branch" --> wiki & archive & reports
    runner -- "verifies, then merges" --> wiki
    vault -- "pull before, push after" --> remote
```

A few rules shape everything else:

- **Only mcpedia writes to the vault.** Agents never edit files; they save captures (a new file in `raw/captures/`), and everything else happens in a forge or audit job on a branch of its own, which mcpedia merges. You can still edit by hand; audits list such edits, for visibility.
- **Agent work is a job, server work is direct.** Forges and audits always run as jobs: an agent in a separate git worktree, on its own branch, with a summary at the end. Captures, reads, checks, merging and discarding are done by mcpedia directly.
- **mcpedia verifies, it doesn't trust.** A job's branch merges by itself only if mcpedia can check every change.
- **The vault is just the vault.** Nothing generated lives in it.
- **Secrets stay out.** They're masked before indexing and in everything agents read; captures follow your secret policy; your own commits pass a secret scan.

<details>
<summary>A forge, step by step</summary>

```mermaid
sequenceDiagram
    actor O as You
    participant C as Client (e.g. Claude Code)
    participant M as mcpedia
    participant J as Job (headless agent, worktree)
    participant V as Vault (main)

    O->>C: /mcp__notes__forge, or "forge my vault"
    C->>M: list_pending
    M-->>C: open questions and waiting branches first
    C->>M: run_forge
    M->>V: new worktree on branch forge/…
    M->>J: start, with the job instructions
    J->>J: forge what's clear, leave unclear files unforged, commit
    J-->>M: summary, with questions about the unforged files
    M->>M: verify every change on the branch,<br/>and scan what it adds for secrets
    alt everything verified
        M->>V: merge into main, push
    else something couldn't be verified
        M->>M: branch waits, with the lines it couldn't verify
    end
    M->>M: questions go into your queue
    M-)O: optional notification (counts only)
    C->>O: shows the summary and the questions
    opt questions
        O->>C: answers, now or later, from any session
        C->>M: answer_questions
        M->>V: answers saved as one capture
        M->>M: starts the next forge, which uses them
    end
    opt waiting branch
        O->>C: OK, no, or almost but…
        C->>M: merge_forge, or discard_forge (and the correction as a capture)
    end
```

</details>

## Appendix: settings

The vault's own settings are in `wikismith.yaml`: `init` writes it with every setting, commented, at its default; uncomment what you change. mcpedia never changes it. The sections: `name`, `description`, `timezone`, `layout` (folder names), `files` (large files), `access` (what agents may read), `secrets`, `git`, `search`, `review` (`auto_merge`, `flag`, `volatile_tags`, `volatile_max_lines`), `jobs` (`agent`, `timeout_minutes`, `notify`). Unknown keys and wrong types are errors, so a typo never goes unnoticed.

The server's settings are environment variables; in Docker, they go into `.env`.

| Variable | Default | What |
|---|---|---|
| `WIKISMITH_VAULT_DIR` | (required in Docker) | The vault's folder on the host, for `compose.yaml` |
| `WIKISMITH_TOKEN` | (none) | The token clients send as `Authorization: Bearer <token>`; at least 32 characters |
| `WIKISMITH_BIND` | (required in Docker) | The address `compose.yaml` publishes the port on |
| `WIKISMITH_PORT` | `8765` | HTTP port |
| `GIT_NAME`, `GIT_EMAIL` | `mcpedia` | Docker: who the container's commits are by |
| `CLAUDE_CODE_OAUTH_TOKEN` | (none) | Docker: the jobs' login to your Claude plan, from `claude setup-token` |
| `TZ` | `Etc/UTC` in Docker | The date of captures and forges, unless `wikismith.yaml` sets `timezone` |
| `WIKISMITH_VAULT` | the current folder | Without Docker: the vault commands work on, unless `--vault` says otherwise |
| `WIKISMITH_CACHE_DIR` | `$XDG_CACHE_HOME/wikismith`, else `~/.cache/wikismith` | Search indexes, jobs and models (in Docker: `/cache`, the `mcpedia-cache` volume) |
| `WIKISMITH_PUBLIC_URL` | (none) | The addresses the server is reached at by name, e.g. through a proxy: `https://wiki.example.com`, comma-separated. IP addresses and `localhost` always work ([names](docs/interfaces.md#names)). `--public-url` |
| `WIKISMITH_TRUSTED_PROXIES` | `127.0.0.1` | Proxies whose `X-Forwarded-For` and `X-Forwarded-Proto` headers are believed: IP addresses or networks (`172.16.0.0/12`), comma-separated, or `*`. `--trusted-proxies` |
| `WIKISMITH_HTTPS_NAME` | (required with `compose.https.yaml`) | The name (or IP address) your clients reach mcpedia at over HTTPS |
| `WIKISMITH_HTTPS_CERTS` | `internal` | Where the certificate comes from: `internal`, `files` or `letsencrypt` ([HTTPS](#https)) |
| `WIKISMITH_HTTPS_DNS` | (none) | `letsencrypt`: your DNS provider, a module from `github.com/caddy-dns` (e.g. `cloudflare`, `duckdns`) |
| `WIKISMITH_HTTPS_DNS_TOKEN` | (none) | `letsencrypt`: the provider's API token |
| `WIKISMITH_HTTPS_ACME_CA` | Let's Encrypt | `letsencrypt`: the certificate authority's directory URL, e.g. Let's Encrypt's staging to try it |

## Development

```bash
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check && uv run pyright
```

The tests need no network and no AI: semantic search is tested with a small stand-in for the embedding model, and forge and audit jobs with a script that stands in for the agent and makes fixed changes. They use real git repositories with a local bare remote, and real MCP clients (in process, over stdio and over HTTP).

One test runs the real embedding model, to check that it finds pages by meaning and that no chunk is too long for it. It's skipped unless you ask for it, because the model has to be downloaded first (67 MB, once):

```bash
uv run wikismith fetch-model            # download the default model
WIKISMITH_TEST_MODEL=1 uv run pytest    # all tests, including the one with the real model
```

The HTTPS setup's tests (`tests/https/`) run `compose.https.yaml` for real, under their own Compose project and image names, so a wikismith you run is safe: certificates from all three sources, Caddy passing everything on, the name check through it, and the settings check. They need Docker, curl and openssl:

```bash
uv run pytest -m docker
```

<details>
<summary>How the code fits together</summary>

```mermaid
classDiagram
    direction LR
    class cli {
        init()
        serve()
        run()
        hook()
        pre_commit()
    }
    class server {
        build_server()
        tools and prompts
    }
    class httpserve {
        BearerAuth
        healthz
    }
    class hosts {
        HostCheck
    }
    class Vault {
        config
        cache_dir
        today()
    }
    class Reader {
        search()
        read_page()
        list_areas()
    }
    class SearchIndex {
        refresh()
        search()
    }
    class FastEmbedder {
        embed_passages()
        count_tokens()
    }
    class Catalog {
        areas()
        resolve()
    }
    class Captures {
        add()
    }
    class Scanner {
        scan()
        redact()
        placeholder()
    }
    class Git {
        commit()
        run()
    }
    class RepoLock {
        file lock in git dir
    }
    class JobRunner {
        start()
        run()
        merge()
        recover()
    }
    class merges {
        review()
    }
    class QuestionQueue {
        add()
        take()
    }
    class instructions {
        build_instructions()
        vault_guide()
        job_prompt()
    }
    class Checker {
        run()
    }
    class precommit {
        run()
    }
    class media {
        shrink()
    }
    class scaffold {
        init()
        install_hook()
    }

    cli --> server : serve
    cli --> JobRunner : run
    cli --> scaffold : init and hook
    cli --> precommit : pre-commit
    server --> httpserve : over HTTP
    httpserve --> hosts : names first
    server --> Reader
    server --> Captures
    server --> JobRunner
    server --> QuestionQueue
    server --> Checker
    server --> instructions
    Reader --> SearchIndex
    Reader --> Catalog
    SearchIndex --> FastEmbedder
    SearchIndex --> Scanner : masks pages first
    Captures --> Scanner : secret policy
    Captures --> Git
    Git --> RepoLock
    JobRunner --> instructions : job prompt
    JobRunner --> merges : before merging
    JobRunner --> QuestionQueue : the forge questions
    JobRunner --> Checker : issues before and after
    JobRunner --> Git
    merges --> Scanner
    precommit --> media
    precommit --> Scanner
    Reader --> Vault
    Captures --> Vault
    JobRunner --> Vault
```

</details>

- **`server.py`** only wires things up: each tool is a few lines calling a plain class, and the classes are tested without MCP.
- **`src/wikismith/assets/`** holds what agents read: the server instructions, the general rules, the job instructions and the prompts. They matter as much as the code.
