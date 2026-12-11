# wikismith without Docker

The [README](../README.md) runs mcpedia in Docker. wikismith also runs as a plain command on your own machine: then agents on that machine start mcpedia themselves, over stdio, with no token and no network. You also need it installed on the machine where you commit to the vault by hand, for the pre-commit hook ([your own commits](../README.md#secrets-and-personal-data)), even if mcpedia runs in Docker.

## Install

You need Python 3.12 or newer, git and [uv](https://docs.astral.sh/uv/). wikismith isn't published as a package yet; install it from its repository:

```bash
git clone https://github.com/cart1984/wikismith.git
uv tool install ./wikismith            # puts `wikismith` on your PATH
uv tool install './wikismith[heic]'    # the same, plus shrinking iPhone photos (HEIC)
```

**For forge and audit jobs**, install a headless agent CLI: [Claude Code](https://claude.com/claude-code) by default; run `claude` once and log in. Another agent works through `jobs.agent` ([another agent](../README.md#forges-and-audits)). Searching, reading and capturing work without one.

**Running the commands.** Each command works on the vault you name with `--vault`; without it, on `$WIKISMITH_VAULT`, else the current folder. `init` takes the folder as its argument instead:

```bash
wikismith check --vault ~/notes           # from anywhere
cd ~/notes && wikismith check             # from inside the vault
export WIKISMITH_VAULT=~/notes            # once, e.g. in your shell profile; then without --vault
```

The [settings](../README.md#appendix-settings) are the same as in Docker, apart from the ones for `compose.yaml`; every command is listed in [interfaces.md](interfaces.md#commands).

## Create the vault

```bash
wikismith init ~/notes
```

`init` asks two things; `--git`/`--no-git` and `--hook`/`--no-hook` answer them without asking:

- **Set up git?** Captures, forges and audits need it; without git, mcpedia can only search and read. A new repository gets a first commit; an existing one is left for you to review and commit.
- **Check your own commits?** This enables the pre-commit hook for the vault on this machine: secrets, and large files. It changes your global git config, so it asks first. Later: `wikismith hook --vault ~/notes`.

## Git on your own machine

Captures, forges and merges are commits, so they need your git identity (`user.name`, `user.email`): your global one, or one set for the vault (`git -C ~/notes config user.name "Your Name"`). Without one, `init` says so and leaves the first commit to you.

If the vault has a remote, pushing must work without a prompt: mcpedia runs in the background. Your SSH keys and `~/.ssh/config` work as usual, and a key with a passphrase works if an agent holds it (ssh-agent, the macOS keychain, 1Password): mcpedia inherits it from the session or shell that starts it. For HTTPS remotes, a credential helper (the macOS keychain, Git Credential Manager, `gh auth setup-git`). Check with a push from a new terminal: if git asks for nothing, mcpedia can push too.

## Agents over stdio

The client starts mcpedia: the command is `wikismith serve --vault ~/notes`. Claude Code, under the vault's name, for all your projects:

```bash
claude mcp add --scope user notes -- wikismith serve --vault ~/notes
claude mcp add --scope project work -- wikismith serve --vault ~/work-notes   # a second vault, only in this project
```

Claude Code starts it per session. Other clients take the same command in their configuration (`"command": "wikismith", "args": ["serve", "--vault", "/Users/you/notes"]`). GUI apps on macOS may not see your shell's `PATH`; if the server doesn't start, use the full path from `which wikismith`.

## Over HTTP

For other machines and containers, without Docker:

```bash
WIKISMITH_TOKEN=$(openssl rand -hex 32) wikismith serve --vault ~/notes --transport http --host <the machine's address>
```

It listens on port 8765 (`--port`, `WIKISMITH_PORT`); clients connect as in the [README](../README.md#connecting-agents). Reached by a name rather than an IP address, add that address to `WIKISMITH_PUBLIC_URL` ([names](interfaces.md#names)). Instead of a token, `--no-auth` works on a loopback address only, so only for that machine.

There's no HTTPS add-on without Docker: put a proxy of your own in front ([proxies.md](proxies.md#your-own-proxy)).

## Jobs from the terminal

A job runs in the foreground with `wikismith run forge --vault ~/notes`. Nightly, with cron on the machine with the vault:

```
0 3 * * *  wikismith run forge --vault ~/notes
0 4 * * 0  wikismith run audit --vault ~/notes    # weekly
```

`wikismith fetch-model` downloads the search model ahead of time (`--model <name>` for another one); otherwise the first search does.
