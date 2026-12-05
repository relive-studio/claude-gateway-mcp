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

"""Live model catalogs, normalized across providers.

The three endpoint shapes differ enough that guessing is worse than asking, so
each provider names a ``catalog`` kind and this module normalizes just those:

* ``opencode``  -- ``cost.text.input.price``, ``limit.context``, ids bare
* ``openrouter``-- ``pricing.prompt`` in dollars *per token*, ids vendor-prefixed
* ``fireworks`` -- OpenAI-ish list, ids ``accounts/fireworks/models/<name>``

Every entry becomes the same dict, which is what the tools and the router use:

    {id, name, source, free, price, context, output}
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

from . import __version__, config, providers

UA = f"claude-gateway-mcp/{__version__} (+https://github.com; claude-desktop)"
_CACHE: dict[str, dict[str, Any]] = {}
_TTL = 120


def fetch_json(url: str, key: str = "", timeout: int = 40) -> Any:
    headers = {
        "Accept": "application/json",
        "User-Agent": UA,
        "anthropic-version": "2023-06-01",
    }
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _rows(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("data", "models", "items"):
            value = payload.get(key)
            if isinstance(value, list):
                return [r for r in value if isinstance(r, dict)]
    return []


def _price(model: dict, catalog: str) -> float | None:
    if catalog == "opencode":
        value = ((((model.get("cost") or {}).get("text") or {}).get("input") or {}) or {}).get("price")
        return float(value) if isinstance(value, (int, float)) else None
    pricing = model.get("pricing")
    if isinstance(pricing, dict):
        raw = pricing.get("prompt")
        if isinstance(raw, str) and raw.strip():
            try:
                return round(float(raw) * 1_000_000, 6)
            except ValueError:
                pass
        if isinstance(raw, (int, float)):
            return float(raw)
    for key in ("input_price_per_million", "price_per_million", "price"):
        value = model.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _context(model: dict) -> int | None:
    limit = model.get("limit") or {}
    top = model.get("top_provider") or {}
    for value in (
        limit.get("context"),
        model.get("context_length"),
        model.get("contextLength"),
        model.get("context_window"),
        top.get("context_length"),
    ):
        if isinstance(value, int) and value > 0:
            return value
    return None


def _output(model: dict) -> int | None:
    limit = model.get("limit") or {}
    top = model.get("top_provider") or {}
    for value in (
        limit.get("output"),
        model.get("max_output_tokens"),
        model.get("max_completion_tokens"),
        top.get("max_completion_tokens"),
    ):
        if isinstance(value, int) and value > 0:
            return value
    return None


def entry(model: dict, catalog: str, source: str) -> dict:
    price = _price(model, catalog)
    return {
        "id": str(model.get("id") or model.get("name") or "").strip(),
        "name": str(model.get("name") or model.get("display_name") or model.get("id") or ""),
        "source": source,
        "free": price == 0,
        "price": price,
        "context": _context(model),
        "output": _output(model),
    }


def _load(p: config.Profile) -> tuple[list[dict], list[str]]:
    spec = p.spec
    key, _source = config.resolve_key(p)
    models: list[dict] = []
    errors: list[str] = []
    seen: set[str] = set()

    def take(url: str, source: str) -> None:
        if not url:
            return
        try:
            for row in _rows(fetch_json(url, key)):
                item = entry(row, spec.catalog, source)
                if item["id"] and item["id"] not in seen:
                    models.append(item)
                    seen.add(item["id"])
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:200]
            errors.append(f"{source}: HTTP {exc.code} {body}".strip())
        except Exception as exc:
            errors.append(f"{source}: {exc}")

    if p.provider == "opencode-go":
        take(spec.models_url, "go")
        take(providers.PROVIDERS["opencode-zen"].models_url, "zen")
    elif p.provider == "opencode-zen":
        take(spec.models_url, "zen")
    else:
        take(spec.models_endpoint(p.gateway), p.provider)
    return models, errors


def for_profile(p: config.Profile, refresh: bool = False) -> tuple[list[dict], list[str]]:
    """Cached ``(models, errors)`` for one profile."""
    cached = _CACHE.get(p.name)
    if cached and not refresh and time.time() - cached["at"] < _TTL:
        return cached["models"], cached["errors"]
    models, errors = _load(p)
    _CACHE[p.name] = {"models": models, "errors": errors, "at": time.time()}
    return models, errors


def find(p: config.Profile, model_id: str) -> dict | None:
    models, _ = for_profile(p)
    return next((m for m in models if m["id"] == model_id), None)


def gateway_for(p: config.Profile, item: dict | None) -> str:
    """OpenCode splits its subscription and pay-per-token catalogs by base URL."""
    if p.provider == "opencode-go" and item and item["source"] == "zen":
        return providers.PROVIDERS["opencode-zen"].base_url
    return p.gateway
