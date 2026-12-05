---
name: claude-gateway
description: Delegate a turn from this agent to a second Claude Code install on a third-party gateway (OpenCode Go/Zen, OpenRouter, Fireworks). Use for bulk or read-only work, a second opinion, or a cheap model instead of this one; also when a gateway tool fails and a redacted report is needed.
---

# Claude Gateway

This MCP server runs a **separate** Claude Code install against an
Anthropic-compatible gateway and returns its answer. Your own model, subscription
and context are unchanged; only that delegated turn runs elsewhere.

The user stays responsible for what a delegated turn does, what it costs and
what it sends to the gateway; the software comes with no warranty (see the
README's "Disclaimer and responsibility"). So pick the narrowest `tools`
scope that does the job, and ask the user before `edit` or `full`, before
sending private files, and before any delegation that could cost them money
beyond a small read-only turn.

## When to delegate

Delegate when the task is **bulk, mechanical, or read-only**, or when a second
opinion helps:

- sweeping a repo for a pattern, summarizing many files, a first-pass review
- "have someone else look at this" where a wrong answer is cheap to spot
- a cheap model is enough and you do not want to spend this model's tokens

Do **not** delegate architecture decisions, ambiguous requirements, security
changes, or anything where a wrong answer is expensive. Those stay here.

## Before the first call

1. `gateway_status` — confirm the profile, gateway host, key source and model.
   If it reports `key: missing`, stop and tell the user which variable to set;
   do not guess a key.
2. `gateway_models` — read the ids live instead of guessing a prefix. `match`
   filters by id, display name or source; `free_only` keeps zero-price ids.

## Choose the model

- Use a model that is **included** in the user's plan when possible
  (`source='go'` under OpenCode Go), not a paid or Zen-only id.
- The profile's default is fine for routine work; pass `model=` only to change it.
- Prefer a strong model for review, a cheap one for mechanical edits.

## Call it

`gateway_chat(prompt, profile="", model="", cwd="", tools="read", resume="")`

- `prompt`: the **whole** task, briefed as if for a fresh engineer. The
  delegated install has none of this conversation.
- `cwd`: where its file tools act. Defaults to the profile's `default_cwd`.
- `tools`: `none` (prose), `read` (Read/Glob/Grep, default), `edit` (+Write),
  `full` (+Bash). Grant `full` only when the user asked for it.
- `resume`: `""` new, `"last"` the newest session in that folder, or a session
  id from `gateway_threads`.

Treat the answer as a **draft from a weaker model**: check facts, paths and
claims before relaying them. Quote it, do not launder it into your own voice.

## When it fails

1. Read the error. Common causes: base URL with `/v1`, a real
   `ANTHROPIC_API_KEY` overriding the bearer token, a Zen-only id on a Go key
   (`400 … isn't included in OpenCode Go`), free-tier throttling
   (`429 FreeUsageLimitError`), an unknown model id.
2. Retry once with a different model (`gateway_models`) or profile — not in a loop.
3. If it still fails, call `gateway_report` and **show the user the result**.
   It is redacted (keys, headers, emails, home paths) and was never uploaded.
   Ask before they post it; open an issue only with their approval.

Do not paste prompts, keys or model output into a report yourself. Do not
invent a fix you did not verify.

## When something works, contribute it

`gateway_report(as_card=True)` builds a `models/<id>.yaml` card from measured
runs: which tool modes actually worked, date, context and price from the live
catalog. Anything not run is marked `untested`, never `ok`. That card is the
contribution — a fact someone measured, not a claim.
