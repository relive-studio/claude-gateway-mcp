<p align="center">
  <img src="assets/banner.jpg" width="880"
       alt="One agent, one gateway, every model: an agent's request passes through the claude-gateway-mcp gateway and fans out to many model providers.">
</p>

<p align="center"><sub>Provider logos are trademarks of their respective owners, shown only to
indicate compatibility. No affiliation or endorsement is implied.</sub></p>

# <picture><source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg"><img src="assets/logo-light.svg" width="36" alt=""></picture> claude-gateway-mcp

**One agent. One gateway. Every model.** Give your AI agent a second Claude
Code that runs on other models.

Your agent (Claude Desktop, Claude Code, Codex, any MCP host) keeps its own
model and billing. When it wants a second opinion, a cheap bulk pass, or a
model it cannot reach, it hands one task to this MCP server. The server runs a
*separate* Claude Code, with its own isolated profile, against an Anthropic-compatible gateway
(OpenCode Go/Zen, OpenRouter, Fireworks, or your own) and returns the answer.

> Independent project, not affiliated with or endorsed by Anthropic. It drives
> the official `claude` CLI; it does not modify or redistribute it.

## What you can do with it

Ask your main agent things like:

- *"Have DeepSeek review this diff and tell me what it would change."* (second opinion)
- *"Use the cheap model to summarise every file in `docs/`."* (bulk pass, off your main quota)
- *"Ask Kimi and GLM the same question and compare the answers."* (model comparison)
- *"Let the gateway model draft the tests, read-only, then show me."* (scoped delegation)

The host agent picks the model, the working directory and how much the
delegated turn may do, from `none` (no tools at all) up to `full` (shell),
for each call.

## What it is, and what it is not

- **It is** a small Python MCP server (seven `gateway_*` tools) that launches
  `claude -p` with the right `ANTHROPIC_BASE_URL`, key and model, in a private
  `CLAUDE_CONFIG_DIR` per gateway profile.
- **It is not** a proxy, a Claude Code fork, or a way to use Anthropic models
  for free. You bring a key for a gateway you already pay for (or a free tier).
- **Your own Claude Code is untouched**: its login, history, settings and MCP
  servers are never read or written, unless you deliberately point a profile's
  `config_dir` at an existing config.
- **Tool scopes limit tools, they are not an OS sandbox.** `full` can run any
  shell command in the working directory you give it.
- **No telemetry.** The only network calls go to the gateway you configured.

```
Claude Desktop            (your Anthropic subscription, unchanged)
      │  MCP over stdio
      ▼
claude-gateway-mcp ──────► claude -p --output-format json
      │                       CLAUDE_CONFIG_DIR = <profile dir>
      │                       ANTHROPIC_BASE_URL = <gateway>
      │                       ANTHROPIC_AUTH_TOKEN = <key>
      ▼
OpenCode Go · OpenCode Zen · OpenRouter · Fireworks · your own gateway
```

No proxy, no shim, no Docker. Claude Code already speaks the Messages API to any
`ANTHROPIC_BASE_URL`; this server just picks the right base URL, key and model
per call and hands back the answer.

## Status

`0.1.0`, early. What has actually been exercised:

| | Windows | macOS | Linux |
|---|---|---|---|
| offline test suite | yes (3.10) | yes (3.15, Apple silicon) | yes (3.12, WSL) |
| real delegated turn through OpenCode Go | yes (`none`, `read`) | yes (smoke) | not yet |
| MCP server lists all 7 tools (mcp 2.3) | yes | yes | n/a |
| Claude Desktop loads the server after restart | not yet | yes | n/a |

Model-by-model results live in [`models/`](models/); anything not run is
marked `untested`, never `ok`.

## Supported gateways

| `--provider` | Base URL (`ANTHROPIC_BASE_URL`) | Key variable | Model ids look like |
|---|---|---|---|
| `opencode-go` | `https://opencode.ai/inference/go/anthropic` | `OPENCODE_GO_API_KEY` | `deepseek-v4.1-flash`, `glm-5.4`, `kimi-k3` |
| `opencode-zen` | `https://opencode.ai/inference/anthropic` | `OPENCODE_ZEN_API_KEY` | `big-pickle`, `qwen3.8-max` |
| `openrouter` | `https://openrouter.ai/api` * | `OPENROUTER_API_KEY` | `anthropic/claude-sonnet-4.5`, `deepseek/deepseek-chat` |
| `fireworks` | `https://api.fireworks.ai/inference` * | `FIREWORKS_API_KEY` | `accounts/fireworks/models/kimi-k3` |
| `custom` | per profile | `GATEWAY_API_KEY` | whatever your gateway serves |

\* these two bases have **no** `/v1`: Claude Code appends `/v1/messages` itself.
Putting `/v1` in the base URL is the single most common setup mistake (it becomes
`/v1/v1/messages` and 404s).

Model ids are always read live from the gateway — `gateway_models` never goes
stale, and you never have to guess a prefix.

## Platforms

Same code on Windows, macOS and Linux. Every OS difference (binary discovery,
the Desktop config path, shims, the store directory) lives in
`claude_gateway_mcp/compat.py`, and the prompt always travels on **stdin**, so
no shell ever has to quote it.

| | Windows | macOS | Linux |
|---|---|---|---|
| Claude Code install | PowerShell installer: `irm claude.ai/install.ps1`, then `iex` | `curl -fsSL claude.ai/install.sh` into `bash` | same as macOS |
| also | `npm i -g @anthropic-ai/claude-code` | Homebrew: `brew install --cask claude-code` | Homebrew, npm, snap |
| launcher it finds | `%USERPROFILE%\.local\bin\claude.exe`, then npm `.cmd`, WinGet | `~/.local/bin/claude`, `/opt/homebrew/bin/claude` | `~/.local/bin/claude`, `/usr/local/bin/claude` |
| Python in the venv | `.venv\Scripts\python.exe` | `.venv/bin/python` | `.venv/bin/python` |
| Claude Desktop config | `%APPDATA%\Claude\claude_desktop_config.json` | `~/Library/Application Support/Claude/claude_desktop_config.json` | `~/.config/Claude/claude_desktop_config.json` |
| profile store | `%LOCALAPPDATA%\claude-gateway-mcp` | `~/Library/Application Support/claude-gateway-mcp` | `~/.local/share/claude-gateway-mcp` |
| shims | `.cmd`/`.bat` via `cmd.exe`, `.ps1` via `powershell.exe -File` | — | — |

`desktop-json` prints the config path for your OS. `--write` merges the block
into that file (timestamped backup first) and `--wsl` emits a `wsl.exe` command.

**WSL**: Claude Desktop runs on Windows, so it cannot start a Linux path. Install
the package *inside* WSL (`uv tool install git+https://github.com/relive-studio/claude-gateway-mcp`), run
`desktop-json --wsl` there, and paste the printed block into the Windows config
(`%APPDATA%\Claude\claude_desktop_config.json`). `--write` is refused under
`--wsl` because it would edit a Linux file Desktop never reads.

Paths in the JSON use forward slashes, which the config accepts on every OS.

## Quick start (about 5 minutes)

You need three things:

- **Claude Code**, the command-line tool (`claude --version` shows 2.x). You do
  not need to log it in to anything; this server gives it the gateway instead.
- **[uv](https://docs.astral.sh/uv/)**, which installs Python tools in one
  command and brings its own Python.
- **An API key for one gateway.** If you have none yet, pick one:

  | Gateway | Good for | How to get a key |
  |---|---|---|
  | OpenCode Go | flat monthly price, DeepSeek / Kimi / GLM / Qwen | [opencode.ai Go docs](https://opencode.ai/docs/console/go/) |
  | OpenCode Zen | pay per use, a few free models | [opencode.ai Zen docs](https://opencode.ai/docs/console/models/) |
  | OpenRouter | the widest choice of models, pay per use | [openrouter.ai/keys](https://openrouter.ai/keys) |
  | Fireworks AI | fast open models, pay per use | [Fireworks docs](https://docs.fireworks.ai/nexus/harnesses) |

  Keep the key somewhere safe (a password manager). You will paste it once,
  into a hidden prompt, in step 2. Never paste it into a chat with an AI.

<details>
<summary>Don't have Claude Code or uv yet?</summary>

```bash
# macOS / Linux / WSL
curl -fsSL https://claude.ai/install.sh | bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```powershell
# Windows PowerShell
irm https://claude.ai/install.ps1 | iex
irm https://astral.sh/uv/install.ps1 | iex
```
</details>

**1. Install** (one command, same on every OS):

```bash
uv tool install git+https://github.com/relive-studio/claude-gateway-mcp
```

Then **open a new terminal** and check it: `claude-gateway-mcp --version`
prints the version. If it says *command not found*, run `uv tool update-shell`,
open a new terminal again, and retry (uv puts the command in `~/.local/bin`,
which a fresh install may not have on its `PATH` yet).

**2. Set it up** (a guided wizard):

```bash
claude-gateway-mcp init
```

It asks four things: which gateway, a profile name, your key (hidden prompt,
stored only in that profile's private `settings.json`), and which app to
connect. It can run one real test call and add itself to Claude Desktop (with
a backup of its config) or Claude Code. Nothing is written without your yes.

**3. Check it in your app.** Quit Claude Desktop completely (macOS: ⌘Q;
Windows: right-click the tray icon, Quit; closing the window is not enough)
and open it again. In a new chat, ask:

> *Call gateway_status.*

You should see Claude ask to use the `gateway_status` tool from
`claude-gateway`; allow it, and it answers with your gateway, profile and a
masked key. In Claude Code, start a new session and run `/mcp`:
`claude-gateway` is listed as connected.

**4. Use it.** Ask in plain words:

> *Use gateway_chat to ask DeepSeek for a second opinion on `src/app.py`, read-only.*

> *Ask the gateway model to summarise every file in `docs/`, then compare its
> summary with yours.*

The tools appear as `gateway_status`, `gateway_models`, `gateway_chat`, and so
on (see [Tools](#tools)). Your app asks before each tool call unless you allow
it permanently. If something is off, run `claude-gateway-mcp doctor`, and see
[Troubleshooting](#troubleshooting).

**Update** with `uv tool upgrade claude-gateway-mcp`; **remove** with
`uv tool uninstall claude-gateway-mcp` (then delete the `claude-gateway` entry
from your app's MCP config).

### Manual setup (no wizard)

The same steps as separate commands, for scripts or for wiring several
profiles:

```bash
# a profile: isolated Claude Code config + gateway + default model.
# The key comes from a hidden prompt, the provider env var
# (OPENROUTER_API_KEY, ...), --key-file <path>, or "key_command" in the profile.
claude-gateway-mcp setup --provider openrouter --profile or

claude-gateway-mcp doctor --profile or --smoke          # one real round trip
claude-gateway-mcp desktop-json --profile or --write    # add it to Claude Desktop
claude-gateway-mcp desktop-json --profile or --claude-code   # print the Claude Code line
```

`desktop-json` without `--write` only prints the block, which looks like this
(no key in it: the server reads the key from the profile):

```json
{
  "mcpServers": {
    "claude-gateway": {
      "command": "/path/to/python",
      "args": ["-m", "claude_gateway_mcp", "serve"],
      "env": { "CLAUDE_GATEWAY_PROFILE": "or" }
    }
  }
}
```

| App config | Path |
|---|---|
| Claude Desktop, Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| Claude Desktop, macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Claude Desktop, Linux | `~/.config/Claude/claude_desktop_config.json` |

### From source (contributors)

```bash
git clone https://github.com/relive-studio/claude-gateway-mcp
cd claude-gateway-mcp
uv venv && uv pip install -e .        # or: python -m venv .venv && pip install -e .
.venv/bin/python -m unittest discover -s tests -t .   # Windows: .venv\Scripts\python.exe
```

### Use it from other MCP hosts

`claude-gateway` is plain MCP: **stdio** by default, and **streamable HTTP**
with `serve --http` for hosts that connect over a URL (ChatGPT). The command,
args and env are the same everywhere; only the wrapping differs. Get the exact
values for your machine with `desktop-json`.

A host often passes no working directory, which is why the profile has
`default_cwd` (or `CLAUDE_GATEWAY_CWD`): the delegated turn's file tools
start there.

Each host's own config format, with the same command, args and env. Replace
`/path/to/python` with the `command` that `claude-gateway-mcp desktop-json`
prints for your machine (an absolute path, because apps started from a dock or
start menu often do not see your shell's `PATH`):

<details>
<summary><b>Codex CLI</b> (<code>~/.codex/config.toml</code>)</summary>

```toml
[mcp_servers.claude_gateway]
command = '/path/to/python'
args = ["-m", "claude_gateway_mcp", "serve"]
startup_timeout_sec = 30
tool_timeout_sec = 900

[mcp_servers.claude_gateway.env]
CLAUDE_GATEWAY_PROFILE = "go"
CLAUDE_GATEWAY_CWD = '/path/to/your/project'
```
</details>

<details>
<summary><b>OpenCode</b> (<code>~/.config/opencode/opencode.jsonc</code>, under <code>mcp</code>)</summary>

```jsonc
"claude-gateway": {
  "type": "local",
  "command": ["/path/to/python",
              "-m", "claude_gateway_mcp", "serve"],
  "environment": {
    "CLAUDE_GATEWAY_PROFILE": "go",
    "CLAUDE_GATEWAY_CWD": "/path/to/your/project"
  },
  "timeout": { "startup": 30000, "execution": 900000 }
}
```
</details>

<details>
<summary><b>Hermes</b> (<code>config.yaml</code>, under <code>mcp_servers:</code>)</summary>

```yaml
mcp_servers:
  claude-gateway:
    command: /path/to/python
    args: [-m, claude_gateway_mcp, serve]
    env:
      CLAUDE_GATEWAY_PROFILE: go
      CLAUDE_GATEWAY_CWD: /path/to/your/project
    enabled: true
```
</details>

<details>
<summary><b>ChatGPT and other remote-only hosts</b> (HTTP transport)</summary>

They cannot start a local process, so they need the HTTP transport plus an
HTTPS URL:

```bash
claude-gateway-mcp serve --http --host 127.0.0.1 --port 8787
# MCP endpoint: http://127.0.0.1:8787/mcp
```

Expose it over HTTPS (Cloudflare Tunnel, ngrok, Tailscale Funnel) and add that
URL as a custom connector in ChatGPT's developer mode. Keep the bind on
`127.0.0.1`, and treat the tunnel URL like a credential: anyone who has it can
spend your gateway key. Only the transport changes; every tool is identical.
</details>

On Windows use `.venv\Scripts\python.exe` and Windows paths.
**Rule of thumb:** if the app has an MCP client config, add a server block; if
the app manages its own MCP manifest, add the server from its settings UI.

## Tools

| tool | what it does |
|---|---|
| `gateway_status` | base URL, config dir, masked key **and where it came from**, CLI version, catalog size, per-profile |
| `gateway_models` | live model ids; `match` filter, `free_only`, `limit`, `refresh` |
| `gateway_usage` | allowance meters where published (OpenCode Go: rolling / weekly / monthly) |
| `gateway_chat` | one delegated turn: `prompt`, `profile`, `model`, `cwd`, `tools`, `resume`, `timeout_s` |
| `gateway_threads` | recent delegated sessions, ids usable with `resume` |
| `gateway_providers` | supported gateways, base URLs, key variables, gotchas |
| `gateway_report` | a redacted report (or `models/<id>.yaml` card) you review and post yourself; never uploaded |

`gateway_chat(tools=…)` decides what the delegated turn may do:

| value | Claude Code flags |
|---|---|
| `none` | `--tools ""`: no tools at all, prose only |
| `read` (default) | `Read,Glob,Grep` |
| `edit` | `+ Edit,Write,MultiEdit` |
| `full` | `+ Bash` (and `PowerShell` on Windows) |

The scope is passed as `--tools`, which decides which built-in tools exist in
the delegated turn, plus `--allowedTools`, which pre-approves them so a
headless run never waits on a permission prompt.

`resume=""` starts a new session, `"last"` continues the newest one in that
directory (`--continue`), anything else is treated as a session id (`--resume`).

## Profiles

One file holds everything except keys: `gateways.json` in the gateway home
(`%LOCALAPPDATA%\claude-gateway-mcp` on Windows,
`~/Library/Application Support/claude-gateway-mcp` on macOS,
`~/.local/share/claude-gateway-mcp` on Linux; override with
`CLAUDE_GATEWAY_HOME`).

```json
{
  "default_profile": "or",
  "profiles": {
    "or": {
      "provider": "openrouter",
      "config_dir": "~/.local/share/claude-gateway-mcp/claude/or",
      "model": "anthropic/claude-sonnet-4.5"
    },
    "go": {
      "provider": "opencode-go",
      "config_dir": "~/.local/share/claude-gateway-mcp/claude/go",
      "model": "deepseek-v4.1-flash"
    }
  }
}
```

Optional per-profile keys: `base_url` (required for `custom`, overrides otherwise),
`default_cwd` (working dir when a host passes none) and `key_command` (a shell
command whose stdout is the key, e.g. `op read op://private/openrouter/key`).

Key resolution order, first hit wins:

1. `key_command` on the profile
2. the provider's env var (`OPENROUTER_API_KEY`, `FIREWORKS_API_KEY`, …)
3. `ANTHROPIC_AUTH_TOKEN` inside `<config_dir>/settings.json`
4. (profile `env` only) `ANTHROPIC_AUTH_TOKEN` in this process

Step 3 is why this drops onto an existing third-party Claude Code setup — point
`config_dir` at it and the key is already there.

Env overrides: `CLAUDE_GATEWAY_PROFILE`, `CLAUDE_GATEWAY_CONFIG` (store path),
`CLAUDE_GATEWAY_HOME`, `CLAUDE_GATEWAY_CLI` (`claude` binary).

## CLI

```text
claude-gateway-mcp [serve] [--http --host … --port …]   # MCP stdio (default) or HTTP
claude-gateway-mcp init                          # guided first run (interactive)
claude-gateway-mcp providers                     # gateways, bases, key vars
claude-gateway-mcp setup --provider … [--profile …] [--config-dir …]
                        [--model …] [--base-url …] [--key-file …] [--key-env …]
                        [--no-key] [--force]
claude-gateway-mcp doctor [--profile …] [--smoke] [--model …]
claude-gateway-mcp report [--profile …] [--card]
claude-gateway-mcp desktop-json [--profile …] [--name …] [--write] [--wsl]
                                [--claude-code]
```

`setup` also writes `<config_dir>/settings.json` (merged, `chmod 600`) so the
same directory can be used by `claude` interactively:

```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "https://openrouter.ai/api",
    "ANTHROPIC_AUTH_TOKEN": "…",
    "ANTHROPIC_MODEL": "anthropic/claude-sonnet-4.5",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "anthropic/claude-sonnet-4.5",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "anthropic/claude-sonnet-4.5",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "anthropic/claude-sonnet-4.5",
    "ANTHROPIC_API_KEY": ""
  },
  "model": "anthropic/claude-sonnet-4.5"
}
```

Run it yourself with `CLAUDE_CONFIG_DIR=<config_dir> claude`.

## Gotchas

- **`ANTHROPIC_API_KEY` beats `ANTHROPIC_AUTH_TOKEN`.** A real Anthropic key in
  the environment sends `x-api-key` instead of your gateway bearer, and OpenRouter
  then ignores the key. This server clears it for every delegated turn.
- **OpenRouter wants it empty, not unset.** `"ANTHROPIC_API_KEY": ""` is
  deliberate.
- **A gateway base URL has no `/v1`.** Claude Code appends `/v1/messages`.
- **OpenCode splits its catalogs.** Go models go to `/inference/go/anthropic`,
  Zen models to `/inference/anthropic`; the server routes per model id. A Go key
  does not cover Zen — free Zen ids can answer `429 FreeUsageLimitError`.
- **Fireworks model ids are account paths**, `accounts/fireworks/models/<name>`.
  Serverless and on-demand only, not direct-route deployments.
- **Remote Control is disabled** by Claude Code when `ANTHROPIC_BASE_URL` is not
  `api.anthropic.com`. Expected, not a bug.
- **Non-Claude models are not supported by Anthropic** — that is the point, but
  it also means tool-calling quality and prompt-cache behaviour vary by model.
- **Claude Code may ask about the key once in interactive mode** if you have a
  saved Anthropic login. Run `/logout` or `/status` inside that profile to see
  which credential is live.

## Security

- Keys are never printed (`gateway_status` masks them), never put on a command
  line (`setup` reads env vars, files, or a hidden prompt), and never written to
  `gateways.json`.
- `settings.json` and `gateways.json` are created `0600` where the filesystem
  supports it.
- Each profile is an isolated `CLAUDE_CONFIG_DIR`: your normal `~/.claude`
  sessions, MCP servers and login are untouched.
- The server has no telemetry and makes no network calls except to the gateway
  you configured (catalog, usage, and the delegated turn).
- `tools="full"` gives the delegated turn shell access in `cwd`. Use `read` or
  `none` for untrusted models.

## Troubleshooting

| symptom | fix |
|---|---|
| `Claude Code CLI not found` | install it, or set `CLAUDE_GATEWAY_CLI` to the binary |
| `401 Invalid bearer token` | key is wrong/expired, or `ANTHROPIC_API_KEY` is set; re-run `doctor` |
| `404 … /v1/v1/messages` | base URL includes `/v1`; drop it |
| `429 FreeUsageLimitError` | free tier exhausted for that model; pick another or use a paid id |
| `400 … isn't included in OpenCode Go` | Zen-only id on a Go key; filter with `gateway_models(match="go")` or add a Zen profile |
| `model not found` | ids are gateway-specific; read them from `gateway_models` |
| tools never appear in Claude Desktop | the app was not fully quit and reopened, or the config points at a removed install; re-run `claude-gateway-mcp desktop-json --write` and check `claude-gateway-mcp doctor` |
| catalog unavailable | the key cannot read `/v1/models`; `gateway_chat` may still work with an explicit model |

## Reporting a problem (no telemetry)

Nothing is uploaded, ever. `gateway_report` writes a markdown file under the
gateway home, with keys, bearer headers, emails and home paths replaced by
placeholders, and prints it for you to review:

```bash
claude-gateway-mcp report            # an incident report
claude-gateway-mcp report --card     # a models/<id>.yaml card
```

It is built from the local run log (model, gateway host, tool mode, ok,
elapsed, scrubbed error). Prompts and model output are never recorded, so they
cannot appear in it. `CLAUDE_GATEWAY_RUN_LOG=0` turns the log off.

Post it as a GitHub issue. For agents, `skills/claude-gateway/SKILL.md` tells
the host to call `gateway_report`, show you the result, and ask before sharing.

"Not working" is a starting point, not a bug report: `doctor --smoke` and the
model card exist so a report can become a fixture and a test.

## Have an AI set it up

Point an agent at [`docs/AI-SETUP.md`](docs/AI-SETUP.md) — it contains a
copy-paste brief with the exact commands, the rules (no keys in chat, no edits to
`~/.claude`), and the verification step. [`AGENTS.md`](AGENTS.md) covers working
*on* this repo.

## Layout

```
claude_gateway_mcp/
  compat.py       every OS difference: binary paths, Desktop config, shims, store
  providers.py    gateway registry (base URL, key var, catalog shape, gotchas)
  config.py       profiles, key resolution, settings.json writer
  catalog.py      live model catalogs, normalized + cached
  claude_cli.py   find `claude`, build the isolated env, run one turn
  report.py       the text every tool and the CLI return
  redact.py       the scrubber: keys, headers, emails, home paths
  incident.py     local run log, model card, incident report
  server.py       MCP surface (only module that imports `mcp`)
  cli.py          serve / setup / doctor / report / desktop-json
skills/claude-gateway/  host-agent skill: when to delegate, how to report
tests/            offline unit tests (no network, no keys)
docs/PROVIDERS.md per-gateway detail
```

Adding a gateway is one `Provider(...)` entry in `providers.py` plus a catalog
normalizer if its `/v1/models` shape is new. See `AGENTS.md`.

## Disclaimer and responsibility

**This software is provided "as is", without warranty of any kind, and you use
it entirely at your own risk.** To the maximum extent permitted by applicable
law, the authors and contributors accept no responsibility or liability for any
use of it, or for any loss, damage, cost or claim arising from that use. In
particular:

- **What a delegated agent does.** A delegated turn is a separate AI agent.
  With `tools="edit"` or `tools="full"` it can change or delete files and run
  shell commands in the working directory you give it. You choose the scope,
  the directory and the model; review what it does.
- **Model output.** Answers come from third-party models that can be wrong,
  incomplete or unsafe. Nothing they produce is checked or endorsed by this
  project.
- **Third-party services and software.** Gateways (OpenCode, OpenRouter,
  Fireworks or any other), model providers, Claude Code, MCP hosts, and any
  other MCP server, skill, plugin or extension you install next to this one
  are operated or published by others under their own terms. This project does
  not control, vet or support them, including the skill shipped in `skills/`
  once you install or modify it.
- **Costs, limits and accounts.** Usage is billed or rate-limited by your
  gateway under your account. Cost figures shown by this tool are estimates.
  You are responsible for your keys, your spending, and for complying with
  every provider's terms of service and usage policies.
- **Data you send.** Prompts and any files a delegated turn reads are sent to
  the gateway you configure. Decide what may leave your machine.
- **Your obligations.** You are responsible for using this software lawfully
  and for any consequence of your use, including use by agents you let call it.

This summary does not replace the license: the disclaimer of warranty and the
limitation of liability in sections 15 and 16 of the [AGPL-3.0](LICENSE) (or of
a commercial license, where one applies) govern. Nothing here limits liability
that cannot be limited by law.

## License

Copyright (C) 2026 illyacordoba.

**Dual-licensed.**

- **AGPL-3.0** ([LICENSE](LICENSE)) for everyone. Use it, change it, run it
  privately. If you distribute a modified version, *or run one as a network
  service* (for example behind `serve --http`), you must publish your changes
  under the AGPL too.
- **Commercial license** for organisations that want to ship or host it
  without the AGPL's obligations, or that need a license their policy allows.
  Ask by opening an issue titled "Commercial license" in this repository.

Using the unmodified tool on your own machine, the way this README describes,
creates no obligation beyond keeping the license notice.

Contributions are accepted under the terms in
[CONTRIBUTING.md](CONTRIBUTING.md), which keep the dual license possible.

Claude Code, which this server launches, is Anthropic's software under its
own terms; this project does not include or redistribute it.
