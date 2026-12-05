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

"""A local run log plus a redacted report the user reviews and shares.

There is **no upload path** in this package. `gateway_report` writes a markdown
file under the gateway home and prints it; the user decides whether to post it.

What is recorded, per turn, is deliberately narrow: model, gateway host, tool
mode, ok, elapsed and a scrubbed error. The prompt and the model's output are
never stored, so they cannot leak into a report.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse

from . import __version__, catalog, claude_cli, compat, config, providers, redact

RUN_LOG = "runs.jsonl"
MAX_RUNS = 50
TOOLS = ("none", "read", "edit", "full")


def runs_path() -> Path:
    return config.home() / RUN_LOG


def _enabled() -> bool:
    return os.environ.get("CLAUDE_GATEWAY_RUN_LOG", "1").strip().lower() not in (
        "0", "false", "off", "no",
    )


def netloc(url: str) -> str:
    """Host only: no path, no query, nothing that identifies a project."""
    try:
        return urlparse(url).netloc or url
    except Exception:
        return url


def record(p: config.Profile, model: str, gateway: str, tools: str,
           ok: bool, elapsed: float, error: str = "") -> None:
    """Append one sanitized run, capped, and silently give up on I/O errors."""
    if not _enabled():
        return
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "profile": p.name,
        "provider": p.provider,
        "gateway": netloc(gateway),
        "model": model,
        "tools": tools,
        "ok": bool(ok),
        "elapsed_ms": int(max(0.0, elapsed) * 1000),
        "error": redact.scrub(str(error or ""))[:300],
    }
    try:
        path = runs_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        lines = path.read_text(encoding="utf-8").splitlines()[-MAX_RUNS:]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def load() -> list[dict]:
    path = runs_path()
    if not path.is_file():
        return []
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines()[-MAX_RUNS:]:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    except OSError:
        return []
    return rows


def _cli_line() -> str:
    try:
        cli = claude_cli.find_cli()
        return f"{cli.name} - {claude_cli.version(cli)}"
    except providers.GatewayError:
        return "(not found)"


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "-" for c in text).strip("-") or "model"


def _states(runs: list[dict], model: str) -> dict[str, str]:
    states = {}
    for tools in TOOLS:
        rows = [r for r in runs if r.get("model") == model and r.get("tools") == tools]
        if any(r.get("ok") for r in rows):
            states[tools] = "ok"
        elif rows:
            states[tools] = "failed"
        else:
            states[tools] = "untested"
    return states


def _catalog_item(p: config.Profile, model: str) -> dict:
    try:
        items, _ = catalog.for_profile(p)
    except Exception:
        return {}
    return next((m for m in items if m.get("id") == model), {})


def card(p: config.Profile, runs: list[dict]) -> str:
    """A `models/<id>.yaml` card built from measured runs, not from guesses."""
    model = p.model or "(unset)"
    states = _states(runs, model)
    item = _catalog_item(p, model)
    lines = [
        f"# model card: {model}",
        "",
        "Measured on this machine. Paste it into `models/<id>.yaml` (or open a PR).",
        "",
        "```yaml",
        f"id: {model}",
        f"gateway: {p.provider}",
        f"measured: {time.strftime('%Y-%m-%d')}",
        "tools:",
    ]
    lines += [f"  {tools}: {state}" for tools, state in states.items()]
    if item.get("context"):
        lines.append(f"context: {item['context']}")
    if item.get("price") is not None:
        lines.append(f"price_usd_per_m_input: {item['price']:g}")
    lines += [
        "quirks: []",
        "```",
        "",
        "Notes:",
        "",
        "- `untested` means nobody ran it, not that it fails.",
        "- If a tool mode failed, add one quirk with the exact error text",
        "  (`gateway_report` already scrubs keys and paths for you).",
        "- Keep the date: model routing changes often.",
    ]
    failed = [r for r in runs if r.get("model") == model and not r.get("ok")]
    if failed:
        lines += ["", "Observed failures:", ""]
        lines += [f"- tools={r['tools']}: {r.get('error') or 'no message'}"
                  for r in failed[-3:]]
    return "\n".join(lines)


def incident(p: config.Profile, key: str, runs: list[dict]) -> str:
    good = [r for r in runs if r.get("ok")]
    bad = [r for r in runs if not r.get("ok")]
    lines = [
        "# claude-gateway-mcp incident report",
        "",
        f"- package: {__version__}",
        f"- platform: {compat.summary()}",
        f"- claude cli: {_cli_line()}",
        f"- profile: {p.name} ({p.provider})",
        f"- gateway: {netloc(p.gateway)}",
        f"- model: {p.model or '(unset)'}",
        f"- key: {'present (len ' + str(len(key)) + ')' if key else 'missing'}",
        "",
        "## what failed",
        "",
    ]
    lines += [        f"- {r['at']} - {r['model']} - tools={r['tools']} - "
        f"{r.get('error') or 'no message'}"
              for r in bad[-5:]] or ["- nothing recorded yet"]
    lines += ["", "## what worked (known-good)", ""]
    seen, good_rows = set(), []
    for r in reversed(good):
        marker = (r.get("model"), r.get("tools"))
        if marker in seen:
            continue
        seen.add(marker)
        good_rows.append(f"- {r['model']} - {r['gateway']} - tools={r['tools']} - "
                         f"{r['elapsed_ms']} ms")
    lines += good_rows[:10] or ["- nothing recorded yet"]
    lines += ["", "## recent runs", "",
              "| when | model | tools | ok | ms | error |",
              "|---|---|---|---|---|---|"]
    for r in runs[-10:]:
        error = (r.get("error") or "").replace("|", "/")[:60]
        lines.append(f"| {r['at']} | {r['model']} | {r['tools']} | "
                     f"{'yes' if r['ok'] else 'no'} | {r['elapsed_ms']} | {error} |")
    lines += [
        "",
        "## before you post",
        "",
        "- [ ] review every line - nothing was uploaded automatically",
        "- [ ] remove anything you consider private",
        "- [ ] say what you expected instead, and how to reproduce it",
        "",
        "Generated from the local run log. Prompts and model output are never",
        "recorded, so they cannot appear here.",
    ]
    return "\n".join(lines)


def build(profile_name: str = "", as_card: bool = False) -> tuple[str, Path]:
    p = config.profile(profile_name)
    key, _source = config.resolve_key(p)
    runs = load()
    text = card(p, runs) if as_card else incident(p, key, runs)
    text = redact.scrub(text, secret=key)
    stamp = time.strftime("%Y-%m-%dT%H-%M-%S")
    name = (f"card-{_slug(p.model or 'model')}-{stamp}.md" if as_card
            else f"incident-{stamp}.md")
    path = config.home() / "reports" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")
    return text, path
