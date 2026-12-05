# claude-gateway-mcp: an MCP server that delegates tasks to a second Claude Code
# running on an Anthropic-compatible gateway.
# Copyright (C) 2026 illyacordoba
# SPDX-License-Identifier: AGPL-3.0-only
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU Affero General Public License, version 3, as
# published by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License for more
# details. You should have received a copy of it along with this program (the
# LICENSE file); if not, see <https://www.gnu.org/licenses/>.

"""Human-readable answers for both the MCP tools and the CLI.

Deliberately free of any ``mcp`` import so `setup`/`doctor` still work before the
optional server dependency is installed.
"""
from __future__ import annotations

import functools
import json
import subprocess
import time
import urllib.error
from pathlib import Path

from . import catalog, claude_cli, compat, config, incident, providers, redact


def _guard(fn):
    @functools.wraps(fn)
    def inner(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except providers.GatewayError as exc:
            return str(exc)
        except subprocess.TimeoutExpired as exc:
            return f"Timed out after {exc.timeout}s. Raise timeout_s or narrow the task."
        except Exception as exc:  # an MCP tool should answer, not crash the client
            return f"{fn.__name__} failed: {type(exc).__name__}: {exc}"

    return inner


def _price(item: dict) -> str:
    if item["free"]:
        return "free"
    if item["price"] is None:
        return "priced"
    return f"${item['price']:g}/M"


def _ctx(item: dict) -> str:
    if not item.get("context"):
        return "?"
    return f"{item['context'] // 1000}k"


@_guard
def providers_table() -> str:
    """Supported gateways, their base URLs, key variables and gotchas."""
    return providers.table()


@_guard
def status(profile_name: str = "") -> str:
    """State of one profile, or of every profile when none is named."""
    data = config.load_store()
    known = config.profiles(data)
    if not known:
        return "\n".join([
            "No gateway profiles configured yet.",
            f"platform   : {compat.summary()}",
            f"desktop    : {compat.desktop_summary()}",
            f"store      : {config.store_path()}",
            "",
            "Create one (key comes from an env var, a key file, or a hidden prompt):",
            "  python -m claude_gateway_mcp setup --provider opencode-go --profile opencode-go",
            "",
            "Supported gateways:",
            "  " + ", ".join(sorted(providers.PROVIDERS)),
            "Run `python -m claude_gateway_mcp providers` for base URLs and key variables.",
        ])

    default = str(data.get("default_profile") or "")
    names = [profile_name] if profile_name else sorted(known, key=lambda n: (n != default, n))
    if profile_name and profile_name not in known:
        raise providers.GatewayError(
            f"no profile named {profile_name!r} (have: {', '.join(sorted(known))})"
        )

    cli = None
    cli_error = ""
    try:
        cli = claude_cli.find_cli()
    except providers.GatewayError as exc:
        cli_error = str(exc)

    blocks = []
    for name in names:
        p = known[name]
        spec = p.spec
        lines = [f"profile    : {name}" + ("  (default)" if name == default else "")]
        lines.append(f"provider   : {spec.id} — {spec.label}")
        lines.append(f"gateway    : {p.gateway or '(unset — set base_url for this profile)'}")
        lines.append(f"config dir : {p.config_dir}")
        key, source = config.resolve_key(p)
        lines.append(f"key        : {config.mask(key)} via {source}")
        lines.append(f"model      : {p.model or '(gateway default)'}")
        if cli:
            lines.append(f"cli        : {cli} — {claude_cli.version(cli)}")
        else:
            lines.append(f"cli        : ERROR {cli_error.splitlines()[0]}")
        models, errors = catalog.for_profile(p)
        if models:
            go = sum(1 for m in models if m["source"] == "go")
            zen = sum(1 for m in models if m["source"] == "zen")
            free = sum(1 for m in models if m["free"])
            split = f"{go} Go + {zen} Zen" if go or zen else spec.id
            lines.append(f"catalog    : {len(models)} models ({split}), {free} zero-price")
        else:
            lines.append("catalog    : unavailable")
        for err in errors:
            lines.append(f"catalog err: {err}")
        blocks.append("\n".join(lines))

    footer = [
        f"platform   : {compat.summary()}",
        f"desktop    : {compat.desktop_summary()}",
        f"store      : {config.store_path()}",
    ]
    if not profile_name and len(names) > 1:
        footer.append("tip        : every tool takes profile=… to pick one of these")
    return "\n\n".join(blocks + ["\n".join(footer)])


@_guard
def models(profile_name: str = "", match: str = "", free_only: bool = False,
           limit: int = 80, refresh: bool = False) -> str:
    """Live model catalog for a profile."""
    p = config.profile(profile_name)
    items, errors = catalog.for_profile(p, refresh=refresh)
    total = len(items)
    if match:
        needle = match.lower()
        items = [m for m in items
                 if needle in m["id"].lower() or needle in str(m["name"]).lower()
                 or needle in m["source"].lower()]
    if free_only:
        items = [m for m in items if m["free"]]
    if not items:
        hint = f"No model matched {match!r}." if match else "The catalog is empty."
        if errors:
            hint += "\n" + "\n".join(errors)
        return hint

    capped = max(1, min(int(limit), 400))
    head = f"{len(items)} model(s)" + (f" of {total}" if len(items) != total else "")
    head += f" — {p.provider}" + (f", match={match!r}" if match else "")
    rows = [head + ":"]
    for item in items[:capped]:
        rows.append(f"- {item['id']} — {item['name']} "
                    f"[{item['source']}, {_price(item)}, ctx {_ctx(item)}]")
    if len(items) > capped:
        rows.append(f"… {len(items) - capped} more (raise limit or narrow match)")
    if p.provider == "opencode-go" and any(m["source"] == "zen" for m in items):
        rows.append("\nZen entries are outside an OpenCode Go key: free ids usually answer "
                    "429 FreeUsageLimitError and Zen-only ids 400 \"isn't included in "
                    "OpenCode Go\". Use source `go` entries, or add a Zen key.")
    if errors:
        rows.append("")
        rows.extend(f"catalog err: {e}" for e in errors)
    return "\n".join(rows)


@_guard
def usage(profile_name: str = "") -> str:
    """Allowance meters, where the gateway publishes them."""
    p = config.profile(profile_name)
    spec = p.spec
    if not spec.usage_url:
        where = spec.docs_url or "the provider dashboard"
        return f"{spec.label} publishes no usage endpoint from here; see {where}."
    key, _ = config.resolve_key(p)
    if not key:
        return f"No key for profile {p.name!r} (set {' or '.join(spec.key_env)})."
    try:
        return json.dumps(catalog.fetch_json(spec.usage_url, key), indent=2)[:4000]
    except urllib.error.HTTPError as exc:
        return f"Usage endpoint returned {exc.code}: {exc.read().decode('utf-8', 'replace')[:300]}"
    except Exception as exc:
        return f"Could not read usage: {exc}"


@_guard
def threads(profile_name: str = "", limit: int = 8) -> str:
    """Recent delegated sessions in the profile's config dir, newest first."""
    p = config.profile(profile_name)
    projects = p.config_dir / "projects"
    if not projects.is_dir():
        return f"No sessions recorded yet in {p.config_dir}."
    files = sorted(projects.rglob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
    capped = max(1, min(int(limit), 30))
    rows = []
    for path in files[:capped]:
        snippet = ""
        try:
            with path.open("r", encoding="utf-8", errors="replace") as handle:
                for _ in range(6):
                    line = handle.readline()
                    if not line:
                        break
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    content = (item.get("message") or {}).get("content")
                    if isinstance(content, list):
                        content = " ".join(
                            part.get("text", "") for part in content if isinstance(part, dict)
                        )
                    if isinstance(content, str) and content.strip():
                        snippet = content.strip().replace("\n", " ")[:90]
                        break
        except OSError:
            continue
        rows.append(f"- {path.stem} — {snippet or '(no text)'} [{path.parent.name}]")
    return "\n".join(rows) or f"No sessions recorded yet in {projects}."


@_guard
def chat(prompt: str, profile_name: str = "", model: str = "", cwd: str = "",
         tools: str = "read", resume: str = "", timeout_s: int = 600) -> str:
    """One delegated Claude Code turn on a gateway model."""
    p = config.profile(profile_name)
    result = claude_cli.run_turn(p, prompt, model=model, cwd=cwd, tools=tools,
                                 resume=resume, timeout_s=timeout_s)
    data = result["data"]
    if data is not None:
        incident.record(p, result["model"], result["base_url"], tools,
                        not data.get("is_error"), result["elapsed"],
                        str(data.get("error") or ""))
    else:
        incident.record(p, result["model"], result["base_url"], tools, False,
                        result["elapsed"], result["stderr"][-300:] or result["raw"][-300:])
    if data is None:
        return (f"Claude Code exited {result['returncode']} without JSON on "
                f"{result['model']}.\nstdout: {result['raw'][-1200:]}\n"
                f"stderr: {result['stderr'][-1200:]}")

    head = [
        f"model: {result['model']} ({result['source']})",
        f"gateway: {result['base_url']}",
        f"cwd: {result['workdir']}",
        f"elapsed: {result['elapsed']:.1f}s",
    ]
    if data.get("session_id"):
        head.append(f"session: {data['session_id']}")
    cost = data.get("total_cost_usd")
    if isinstance(cost, (int, float)):
        # Claude Code prices every turn at its own list rates; a flat-rate or
        # free gateway plan is not billed this amount.
        head.append(f"cost: ${cost:.4f} (Claude Code estimate, not your gateway bill)")
    usage_data = data.get("usage") or {}
    if usage_data:
        head.append(f"tokens: in={usage_data.get('input_tokens', '?')} "
                    f"out={usage_data.get('output_tokens', '?')}")
    if data.get("is_error"):
        head.append(f"error: yes (exit {result['returncode']})")

    body = str(data.get("result") or data.get("error") or "(no text returned)")
    hints = []
    if "FreeUsageLimitError" in body:
        hints.append("hint: free quota exhausted for this model — pick another, or use a "
                     "paid id, or a different profile.")
    if "isn't included in OpenCode Go" in body:
        hints.append("hint: that id is outside the Go subscription. "
                     "gateway_models(profile='…', match='go') lists included ones.")
    if "Invalid bearer token" in body or "401" in body[:200]:
        hints.append("hint: the key was rejected — check the env var or "
                     "<config_dir>/settings.json, then gateway_status.")
    if "model" in body.lower() and ("not found" in body.lower() or "404" in body[:200]):
        hints.append("hint: the gateway does not know that model id — "
                     "gateway_models lists the exact ids, including their prefixes.")
    return "\n".join(head + hints) + "\n\n" + body


@_guard
def incident_report(profile_name: str = "", as_card: bool = False) -> str:
    """A redacted report the user reviews and shares themselves; nothing uploads.

    `as_card=True` builds a `models/<id>.yaml` card from measured runs instead.
    """
    text, path = incident.build(profile_name, as_card=as_card)
    return f"{text}\n\nwritten to: {redact.scrub(str(path))}"


@_guard
def smoke(profile_name: str = "", model: str = "", timeout_s: int = 180) -> str:
    """One tiny round trip, for `doctor --smoke` and post-install checks."""
    started = time.time()
    text = chat("Reply with exactly: ok", profile_name=profile_name, model=model,
                tools="none", timeout_s=timeout_s)
    return f"smoke test ({time.time() - started:.1f}s)\n{text}"
