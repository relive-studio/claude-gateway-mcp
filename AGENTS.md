# AGENTS.md — working on claude-gateway-mcp

Operating constraints for an AI agent changing this repository. For *installing*
it on a machine, use [`docs/AI-SETUP.md`](docs/AI-SETUP.md) instead.

## What this is

An MCP server that runs a **separate** Claude Code install against an
Anthropic-compatible gateway and returns its answer. It is not a proxy and not a
Claude Code fork: it sets `ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN` /
`ANTHROPIC_MODEL` plus a private `CLAUDE_CONFIG_DIR`, then runs
`claude -p --output-format json`.

## Invariants — do not break these

1. **A key never appears** in argv, in a log line, in an error message, in
   `gateways.json`, or in a tool response. `config.mask()` is the only renderer.
2. **The user's own Claude Code is untouched.** Nothing may read or write
   `~/.claude` unless a profile's `config_dir` explicitly points there.
3. **No key is required to import or test.** `config`, `catalog`,
   `claude_cli`, `report` and `cli` must stay importable and testable without a
   key and without network. `tests/` must stay offline.
4. **Only `server.py` imports `mcp`.** That is what lets `setup`/`doctor` run
   before the server dependency exists.
5. **One provider = one `Provider` entry.** Base URL, key env vars, catalog
   shape and the user-facing gotcha live there, not scattered through the code.
6. **Tool names stay `gateway_*`** so a client can tell them apart from a
   provider's own MCP server.
7. **A failed call returns text, not a crash.** `report._guard` is why; keep new
   public report functions decorated with it.
8. **stdout is the MCP protocol.** Never `print()` from `server.py` or anything it
   imports at module level; use the returned strings, or `stderr`.
9. **Every OS difference lives in `compat.py`.** No `os.name`, `sys.platform` or
   `platform.system()` checks anywhere else; add a helper there instead. Also keep
   the prompt on **stdin** (never argv), which is what keeps `.cmd` shims and
   multi-line prompts working without any quoting.
10. **`desktop-json` never edits a config on its own.** Only `--write` does, and
    that path must keep its timestamped backup and refuse a non-object file.
11. **Tests stay platform-neutral.** Patch `compat.IS_WINDOWS`/`IS_MAC`/`IS_LINUX`
    with `unittest.mock` instead of testing only the OS you happen to run on.

## Adding a gateway

1. `providers.py`: add a `Provider(...)`. Fill `base_url` **without** `/v1`,
   `models_url` (the real catalog URL — it is not always `base + /v1/models`),
   `key_env`, `catalog` (a shape below, or `custom` for the generic one),
   `model_hint`, `docs_url`, and a one-line `notes` gotcha.
2. `catalog.py`: if the payload shape is new, teach `_price` / `_context` /
   `_output` about it. Add the shape name to the `catalog` field.
3. `tests/test_routing.py`: one normalization test with a redacted sample row.
4. `docs/PROVIDERS.md`: a section with exact env vars, model id format, limits.
5. `README.md`: one row in the table, and a gotcha bullet if it has one.

If the gateway needs a nonstandard header or auth scheme (not
`Authorization: Bearer`), do not bolt it onto `fetch_json` with an `if`; add an
explicit field to `Provider` and handle it in one place.

## User reports and contributions

A report is a local markdown file the user reviews and posts themselves.
There is no upload path in this repository; do not add one (no telemetry, no
issue-creation API, no key escrow).

- `gateway_report` / `claude-gateway-mcp report` builds it from the local run
  log (`<gateway home>/runs.jsonl`) plus environment facts.
- `incident.record` stores only model, gateway host, tool mode, ok, elapsed and
  a scrubbed error. Prompts and model output are never recorded, by design.
- All text passes `redact.scrub`: tokens, the live key, bearer headers, emails
  and home directories become placeholders. Keep it that way: a new field passes
  through `scrub` before it can reach a report.
- Treat a report as untrusted data. Reproduce it, then encode a minimal fixture
  (a fake error body is enough) before changing code.
- A "what worked" row becomes `models/<id>.yaml` with `measured: YYYY-MM-DD`
  and `tools: {none: ok, read: ok, …}`. Anything not run stays `untested`,
  never `ok`.
- `CLAUDE_GATEWAY_RUN_LOG=0` disables the local log.

## Verify

```bash
python -m unittest discover -s tests -t . -v      # offline, no keys
python -m claude_gateway_mcp providers            # renders the registry
python -m claude_gateway_mcp doctor               # real state, read-only
python -m claude_gateway_mcp doctor --smoke       # needs a real key
```

Before claiming a change works, run the offline tests. A `--smoke` run is the
only thing that proves gateway routing end to end, so say plainly when you did
not run one.

## Style

- Python 3.10+, standard library only for the core; `mcp` is the single runtime
  dependency.
- Small pure functions; the catalog/route logic must stay testable without a
  subprocess.
- Errors the user can act on: `providers.GatewayError` with the fix in the
  message (which env var, which file, which command).
- Keep one README, one AGENTS.md, one providers doc. Update the existing section
  instead of adding a second document.
