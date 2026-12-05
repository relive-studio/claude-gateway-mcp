# Changelog

All notable changes to this project are recorded here. Versions follow
[Semantic Versioning](https://semver.org/); before 1.0 a minor bump may break
the tool surface or `gateways.json`.

## [0.1.0] — 2026-12-05

First public cut. Dual-licensed: AGPL-3.0, or a commercial license from the
copyright holder.

Released as `relive-relay`; the project was called `claude-gateway-mcp` during
development. Old `CLAUDE_GATEWAY_*` variables and the old data folder are still
read when the new `RELIVE_RELAY_*` ones are absent.

### Added

- MCP server with seven `gateway_*` tools: `gateway_status`, `gateway_models`,
  `gateway_usage`, `gateway_chat`, `gateway_threads`, `gateway_providers`,
  `gateway_report`.
- Delegated turns run a separate `claude -p --output-format json` with a private
  `CLAUDE_CONFIG_DIR` per profile; the user's own `~/.claude` is never touched.
- Gateways: OpenCode Go, OpenCode Zen, OpenRouter, Fireworks, and `custom`.
- Tool scopes for delegated turns: `none`, `read` (default), `edit`, `full`;
  `resume` for continuing a delegated session.
- Profiles in `gateways.json` with key resolution from `key_command`, provider
  env var, or the profile's `settings.json`; keys are only ever shown masked.
- stdio transport by default; `serve --http` for remote hosts.
- One-command install with `uv tool install git+https://github.com/relive-studio/relive-relay`,
  and `relive-relay init`, a guided first run: gateway, hidden key
  prompt, an optional real test call, and connecting Claude Desktop or Claude
  Code (each write asks first). Generated configs need no `PYTHONPATH` once
  the package is installed.
- CLI: `serve`, `init`, `providers`, `setup`, `doctor [--smoke]`, `report [--card]`,
  `desktop-json [--write] [--wsl] [--claude-code]` (`--write` keeps a
  timestamped backup).
- Local-only, redacted run log and `gateway_report` markdown reports; no
  telemetry or upload path. `RELIVE_RELAY_RUN_LOG=0` disables the log.
- Model card `models/deepseek-v4.1-flash.yaml` and the `relive-relay` skill.
- CI on Linux (Python 3.10–3.13), Windows and macOS, plus a job on mcp 1.x;
  a test starts the real stdio server and lists its tools.

### Fixed before release

- `tools="none"` now really removes every built-in tool (`--tools ""`). It used
  to pass no flag, which left Claude Code's default read-only tools available.
  Every scope now sets `--tools` as well as `--allowedTools`.
- `tools="full"` names `PowerShell` only on Windows.
- `setup` refuses to overwrite a `settings.json` it cannot parse (JSONC,
  trailing comma, non-object) instead of replacing it.
- `Authorization: Bearer <value>` is now fully redacted in reports.
- An `ANTHROPIC_API_KEY` in a profile's settings is used as the gateway key
  only beside a non-Anthropic `ANTHROPIC_BASE_URL`, so a real Anthropic key is
  never sent to a third-party gateway.
- The zero-config `env` profile uses an isolated config dir instead of
  `~/.claude`.
- A stale `default_profile` no longer blocks every call.
- Model and session ids are validated before reaching argv (a Windows `.cmd`
  shim passes argv through `cmd.exe`).
- Bare `relive-relay` (no subcommand) serves stdio as documented
  instead of crashing.
- `desktop-json --wsl --write` is refused inside WSL, where it would edit a
  file Claude Desktop never reads.
- `doctor` shows the macOS product version (26.x), not the Darwin kernel
  version (25.x).
- Under FastMCP 1.x the server reports its own version, not the mcp
  library's.
- The `cost:` line says it is Claude Code's estimate at its list prices, not
  what a flat-rate or free gateway plan bills.
- CLI commands no longer crash with `UnicodeEncodeError` on a legacy Windows
  console code page when output holds characters outside it.
