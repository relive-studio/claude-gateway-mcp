# Providers

Everything here is the same three things, per gateway: the `ANTHROPIC_BASE_URL`,
which env var holds the key, and what a model id looks like. Claude Code appends
`/v1/messages` to the base URL itself, so **no base URL below ends in `/v1`**.

Run `python -m claude_gateway_mcp providers` for the same table from the code.

---

## OpenCode Go

```text
ANTHROPIC_BASE_URL   = https://opencode.ai/inference/go/anthropic
ANTHROPIC_AUTH_TOKEN = <OpenCode Go key>
ANTHROPIC_MODEL      = deepseek-v4.1-flash
```

- Flat-rate subscription. The catalog is
  `https://opencode.ai/inference/go/v1/models`; usage meters are
  `https://opencode.ai/inference/go/v1/usage`.
- Model ids are bare: `deepseek-v4.1-flash`, `glm-5.4`, `kimi-k3`, `qwen4-max`, …
  Date suffixes belong to the model's display name, not the id
  (`DeepSeek V4.1 Flash 1017` is still `deepseek-v4.1-flash`).
- Zen ids are reachable only through the Zen base URL, which a Go key does not
  cover (see below). This server merges both catalogs and routes per id, so you
  can see the whole list and pick a Go one.

```bash
python -m claude_gateway_mcp setup --provider opencode-go --profile go \
  --model deepseek-v4.1-flash
```

## OpenCode Zen

```text
ANTHROPIC_BASE_URL   = https://opencode.ai/inference/anthropic
ANTHROPIC_AUTH_TOKEN = <OpenCode Zen key>
```

- Pay-per-token, with a handful of zero-price ids. Catalog:
  `https://opencode.ai/inference/v1/models`. The lineup changes, so read the
  ids live from `gateway_models` rather than a count in a doc.
- A **Go** key does not authenticate here: free ids answer
  `429 FreeUsageLimitError`, Zen-only ids answer
  `400 … isn't included in OpenCode Go`. Use a Zen key for this profile.
- Free ids are throttled hard and can be region/account dependent. Do not build a
  workflow that assumes they are always available.

## OpenRouter

```text
ANTHROPIC_BASE_URL   = https://openrouter.ai/api          # no /v1
ANTHROPIC_AUTH_TOKEN = sk-or-v1-...
ANTHROPIC_API_KEY    = ""                                  # must be EMPTY, not unset
```

- OpenRouter calls this its "Anthropic Skin": `/v1/messages` with native tool
  use, thinking blocks and model mapping. Catalog: `https://openrouter.ai/api/v1/models`.
- Why `ANTHROPIC_API_KEY` must be an empty string: Claude Code sends that variable
  as `x-api-key` and prefers it over the bearer token, which means the request
  goes out unauthenticated. `setup` writes the empty string for you and every
  delegated turn clears it.
- Model ids are vendor-prefixed: `anthropic/claude-sonnet-4.5`,
  `deepseek/deepseek-chat`, `qwen/qwen3-coder`, `openai/gpt-5.1`, …
- Billing is OpenRouter credits, including reasoning tokens. Check the dashboard
  before letting a delegated turn run long.
- `CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1` is set by `setup` here: Claude
  Code reads `/v1/models` and fills its `/model` picker. It is opt-in upstream so
  a shared key does not advertise every model it can reach.

```bash
# asks for the key with a hidden prompt
python -m claude_gateway_mcp setup --provider openrouter --profile or \
  --model anthropic/claude-sonnet-4.5
```

## Fireworks AI

```text
ANTHROPIC_BASE_URL   = https://api.fireworks.ai/inference   # no /v1
ANTHROPIC_AUTH_TOKEN = <FIREWORKS_API_KEY>
```

- Anthropic-compatible Messages endpoint at `/v1/messages`. Catalog:
  `https://api.fireworks.ai/inference/v1/models`.
- Model ids are account paths, used verbatim and **without** a `fireworks_ai/`
  prefix: `accounts/fireworks/models/kimi-k3`,
  `accounts/fireworks/models/glm-5`, `accounts/fireworks/models/kimi-k2p6`.
- Supported for serverless and on-demand deployments. Direct-route deployments
  do not serve the Anthropic endpoint — leave them to the OpenAI-compatible path.
- Regional endpoints exist (`https://us.api.fireworks.ai/inference`); pass
  `--base-url` and `--provider custom` if your account requires one.

## Custom / self-hosted

Anything that implements the Anthropic Messages API works: LiteLLM, a company
gateway, a local router, vLLM behind a translating proxy.

```bash
GATEWAY_API_KEY=... python -m claude_gateway_mcp setup --provider custom \
  --profile lab --base-url https://llm.example.com --model my-model
```

- The catalog is read from `<base-url>/v1/models`; if the gateway does not serve
  one, `gateway_models` reports the error and `gateway_chat` still works when you
  pass an explicit `model`.
- A gateway that only speaks OpenAI's `/chat/completions` is **not** enough. The
  base must serve `/v1/messages` with Anthropic request/response shapes.

---

## Minimum a gateway must serve

| endpoint | used for |
|---|---|
| `POST /v1/messages` | the delegated turn (required) |
| `GET /v1/models` | model picker / catalog (optional) |
| `GET /v1/usage` | allowance meters (optional, OpenCode Go only) |

Streaming is not required: `claude -p --output-format json` consumes one
complete response.

## Known Claude Code behaviour with third-party bases

- **Remote Control is disabled** when `ANTHROPIC_BASE_URL` is not
  `api.anthropic.com`.
- **`/logout` first** if Claude Code was previously signed in with an Anthropic
  account: a cached login overrides the env vars and you get confusing
  model-not-found errors. `claude` → `/status` shows which auth token and base
  URL are live.
- **Directory-scoped settings win over environment variables** in some setups;
  the per-profile `CLAUDE_CONFIG_DIR` here avoids that entirely.
- **Model-aware limits**: `CLAUDE_CODE_MAX_CONTEXT_TOKENS` is set per call from
  the catalog's `context` value, so a 1M-context model is not treated as a 200k
  one.

## Adding a provider

See `AGENTS.md` → "Adding a gateway": one `Provider(...)` entry in
`providers.py`, a normalizer if the catalog shape is new, one test, one doc
section, one README row.
