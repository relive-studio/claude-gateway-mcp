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

"""Known Anthropic-compatible gateways.

Every supported provider speaks Anthropic's Messages API at
``<base_url>/v1/messages``, which is exactly what Claude Code appends to
``ANTHROPIC_BASE_URL``. That is the whole trick: no proxy, no shim.

``models_url`` is the catalog the server reads for model ids. It is *not*
always ``base_url + /v1/models`` -- OpenCode serves its catalog under a
different prefix than its inference base -- so each provider states it.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class GatewayError(RuntimeError):
    """Something the user can fix: missing profile, missing key, bad provider."""


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    base_url: str
    key_env: tuple[str, ...]
    catalog: str
    models_url: str = ""
    usage_url: str = ""
    docs_url: str = ""
    model_hint: str = ""
    blank_api_key: bool = False
    extra_env: dict[str, str] = field(default_factory=dict)
    notes: str = ""

    def models_endpoint(self, base_url: str = "") -> str:
        """Catalog URL for this provider, optionally for a custom profile base."""
        if self.catalog == "custom" and base_url:
            return base_url.rstrip("/") + "/v1/models"
        return self.models_url


PROVIDERS: dict[str, Provider] = {
    "opencode-go": Provider(
        id="opencode-go",
        label="OpenCode Go",
        base_url="https://opencode.ai/inference/go/anthropic",
        models_url="https://opencode.ai/inference/go/v1/models",
        usage_url="https://opencode.ai/inference/go/v1/usage",
        key_env=("OPENCODE_GO_API_KEY", "OPENCODE_API_KEY"),
        catalog="opencode",
        docs_url="https://opencode.ai/docs/console/go/",
        model_hint="deepseek-v4.1-flash",
        notes=(
            "Flat-rate subscription. Model ids are the catalog ids as printed "
            "(deepseek-v4.1-flash, glm-5.4, kimi-k3, ...)."
        ),
    ),
    "opencode-zen": Provider(
        id="opencode-zen",
        label="OpenCode Zen",
        base_url="https://opencode.ai/inference/anthropic",
        models_url="https://opencode.ai/inference/v1/models",
        key_env=("OPENCODE_ZEN_API_KEY", "OPENCODE_API_KEY"),
        catalog="opencode",
        docs_url="https://opencode.ai/docs/console/models/",
        model_hint="",
        notes=(
            "Pay-per-token, a handful of ids are free. A Go key does not cover "
            "Zen: free ids can answer 429 FreeUsageLimitError and Zen-only ids "
            "400 \"isn't included in OpenCode Go\"."
        ),
    ),
    "openrouter": Provider(
        id="openrouter",
        label="OpenRouter",
        base_url="https://openrouter.ai/api",
        models_url="https://openrouter.ai/api/v1/models",
        key_env=("OPENROUTER_API_KEY",),
        catalog="openrouter",
        docs_url="https://openrouter.ai/docs/guides/coding-agents/claude-code-integration",
        model_hint="anthropic/claude-sonnet-4.5",
        blank_api_key=True,
        extra_env={"CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY": "1"},
        notes=(
            "Base URL is openrouter.ai/api with NO /v1 (Claude Code appends "
            "/v1/messages). ANTHROPIC_API_KEY must be an empty string or the "
            "bearer key is ignored. Ids are vendor-prefixed (openai/gpt-..., "
            "deepseek/...)."
        ),
    ),
    "fireworks": Provider(
        id="fireworks",
        label="Fireworks AI",
        base_url="https://api.fireworks.ai/inference",
        models_url="https://api.fireworks.ai/inference/v1/models",
        key_env=("FIREWORKS_API_KEY",),
        catalog="fireworks",
        docs_url="https://docs.fireworks.ai/nexus/harnesses",
        model_hint="accounts/fireworks/models/kimi-k3",
        extra_env={"CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY": "1"},
        notes=(
            "Base URL has no /v1. Ids are account paths: "
            "accounts/fireworks/models/<name>. Serverless and on-demand only "
            "(not direct-route deployments)."
        ),
    ),
    "custom": Provider(
        id="custom",
        label="Any Anthropic-compatible gateway",
        base_url="",
        key_env=("GATEWAY_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
        catalog="custom",
        docs_url="",
        notes=(
            "Pass base_url per profile (LiteLLM, a company gateway, a "
            "self-hosted router, ...). The catalog is read from "
            "<base_url>/v1/models when the gateway serves one."
        ),
    ),
}


def get(provider_id: str) -> Provider:
    try:
        return PROVIDERS[provider_id]
    except KeyError:
        known = ", ".join(sorted(PROVIDERS))
        raise GatewayError(f"unknown provider {provider_id!r} (known: {known})") from None


def table() -> str:
    """Human-readable provider reference, also used by `claude-gateway-mcp providers`."""
    rows = []
    for p in PROVIDERS.values():
        rows.append(f"{p.id}")
        rows.append(f"  label   : {p.label}")
        rows.append(f"  base    : {p.base_url or '(per profile)'}")
        rows.append(f"  models  : {p.models_endpoint() or '(per profile)'}")
        rows.append(f"  key env : {', '.join(p.key_env)}")
        if p.docs_url:
            rows.append(f"  docs    : {p.docs_url}")
        if p.notes:
            rows.append(f"  notes   : {p.notes}")
        rows.append("")
    return "\n".join(rows).rstrip()
