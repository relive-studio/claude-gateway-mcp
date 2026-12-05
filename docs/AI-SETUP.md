# AI setup brief

Paste the block below into Claude, ChatGPT, Codex, Cursor — any agent with a
shell on the machine that should get this working. It is written so the agent
cannot leak the key into chat history and cannot damage the existing Claude Code
install.

---

You are installing **claude-gateway-mcp** on this machine: an MCP server that
lets Claude Desktop delegate individual turns to a separate Claude Code install
running on a third-party Anthropic-compatible gateway.

Follow these rules:

- The API key is given to you **out of band** (an env var already exported, or a
  file the user names). Never print it, echo it, put it in a command line
  argument, or write it into a file you also show me. If you only have it in
  chat, stop and ask me to export it as an environment variable instead.
- Do **not** modify `~/.claude`, `~/.claude.json`, or any existing Claude Code
  install. Every profile gets its own `CLAUDE_CONFIG_DIR`.
- Do **not** restart or kill Claude Desktop. Tell me when to restart it.
- Verify before saying it works: run `doctor --smoke` and paste its real
  output.

Steps:

1. **Claude Code CLI.** Run `claude --version`. If it is missing, install it
   (`curl -fsSL https://claude.ai/install.sh | bash`, or
   `irm https://claude.ai/install.ps1 | iex` on Windows, or
   `npm install -g @anthropic-ai/claude-code`).
2. **uv.** Run `uv --version`. If it is missing, install it
   (`curl -LsSf https://astral.sh/uv/install.sh | sh`, or
   `irm https://astral.sh/uv/install.ps1 | iex` on Windows).
3. **Install.** `uv tool install git+https://github.com/relive-studio/claude-gateway-mcp`.
   This puts `claude-gateway-mcp` on the `PATH`; use it for every command below.
   (A human can do steps 4 to 7 in one go with `claude-gateway-mcp init`, which
   asks for the key itself; prefer that when the user is at the keyboard.)
4. **Pick a gateway.** Run `claude-gateway-mcp providers` and
   choose `opencode-go`, `opencode-zen`, `openrouter`, `fireworks`, or `custom`
   (then also pass `--base-url`). If unsure, ask me which key I have.
5. **Create the profile** without putting the key on the command line:
   - key already in an env var: `OPENROUTER_API_KEY` is picked up automatically;
   - key in a file: `--key-file /path/to/key.txt`;
   - otherwise the command prompts hidden on a terminal.
   ```bash
   claude-gateway-mcp setup --provider <provider> --profile <name>
   ```
6. **Verify.** `claude-gateway-mcp doctor --profile <name>`
   must show the right base URL, `key : … via <source>`, a CLI version and,
   for gateways that publish one, a non-empty catalog (a `custom` gateway
   without `/v1/models` is fine with an explicit model). Then
   `claude-gateway-mcp doctor --profile <name> --smoke`
   must return `ok` from the model.
7. **Wire it up.** Run
   `claude-gateway-mcp desktop-json --profile <name>`; it
   prints your OS's Desktop config path. Merge the printed `mcpServers` block into
   that file (it holds no key; the server reads it from the profile), or run the same command with
   `--write` (timestamped backup first). If Claude Desktop is on Windows and this
   project is in WSL, add `--wsl` and install the package inside WSL. For Claude
   Code instead, use the printed `claude mcp add` line.
8. **Tell me to restart Claude Desktop**, then confirm that the tools
   `gateway_status`, `gateway_models` and `gateway_chat` appear and that
   `gateway_status` reports the same gateway you verified.

Report at the end: which provider, profile name, config dir, model, the doctor
output, and anything that failed. Never print the key.

---

## What "done" looks like

- `doctor` shows `key : <masked> via <source>` and, where the gateway publishes a catalog, a count at or above 1.
- `doctor --smoke` returns `ok` (a real round trip through the gateway).
- Claude Desktop lists the seven `gateway_*` tools after a restart.
- `gateway_chat` with `tools="none"` answers, and `gateway_status` still shows the
  same base URL.

If the smoke test fails, the cause is almost always one of: base URL containing
`/v1`, a real `ANTHROPIC_API_KEY` in the environment overriding the bearer token,
a Zen-only model id on a Go key, or an expired key. `docs/PROVIDERS.md` has the
exact fix per gateway.
