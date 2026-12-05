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

"""MCP server: seven gateway_* tools over one or more gateway profiles."""
from __future__ import annotations

from typing import Literal

from . import __version__, report

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

    SERVER = _Server("Claude Gateway")
    # FastMCP 1.x has no version argument and would report the mcp library's
    # own version to the client; report this package's instead.
    if getattr(SERVER, "_mcp_server", None) is not None:
        SERVER._mcp_server.version = __version__
    _api = "1.x"
except ImportError:  # mcp 2.x renamed FastMCP to MCPServer
    from mcp.server.mcpserver import MCPServer as _Server

    SERVER = _Server(name="Claude Gateway", version=__version__)
    _api = "2.x"


def _tool(fn):
    if _api == "1.x":
        SERVER.add_tool(fn)
        return fn
    return SERVER.tool(name=fn.__name__, description=(fn.__doc__ or "").strip())(fn)


@_tool
def gateway_status(profile: str = "") -> str:
    """Gateway state: base URL, isolated config dir, masked key and where it came from, CLI version, catalog size.

    Call this first when something fails. Omit `profile` to see every configured profile.
    """
    return report.status(profile)


@_tool
def gateway_models(profile: str = "", match: str = "", free_only: bool = False,
                   limit: int = 80, refresh: bool = False) -> str:
    """List the model ids this profile can actually use.

    Read them from here before calling gateway_chat: ids are gateway-specific
    (bare for OpenCode, `vendor/model` for OpenRouter, `accounts/fireworks/models/…`
    for Fireworks). `match` filters on id, display name or source; `free_only`
    keeps zero-price ids only.
    """
    return report.models(profile, match, free_only, limit, refresh)


@_tool
def gateway_usage(profile: str = "") -> str:
    """Allowance meters for gateways that publish them (OpenCode Go: rolling, weekly, monthly)."""
    return report.usage(profile)


@_tool
def gateway_chat(prompt: str, profile: str = "", model: str = "", cwd: str = "",
                 tools: Literal["none", "read", "edit", "full"] = "read",
                 resume: str = "", timeout_s: int = 600) -> str:
    """Delegate one Claude Code turn to a gateway model and return its answer.

    This runs a separate `claude` install configured for the profile's gateway,
    so the current conversation keeps its own Anthropic model and billing.

    prompt: the whole task, written as if briefing a fresh engineer.
    model:  an id from gateway_models (default: the profile's model).
    cwd:    working directory for file tools (default: this server's cwd).
    tools:  none (prose only) | read (Read/Glob/Grep) | edit (+Edit/Write) |
            full (+Bash/PowerShell).
    resume: "" (new session), "last" (most recent in cwd), or a session id.
    """
    return report.chat(prompt, profile, model, cwd, tools, resume, timeout_s)


@_tool
def gateway_threads(profile: str = "", limit: int = 8) -> str:
    """Recent delegated sessions in a profile's config dir; ids work with gateway_chat(resume=…)."""
    return report.threads(profile, limit)


@_tool
def gateway_providers() -> str:
    """Supported gateways with base URL, key variable and gotchas — use it to configure a new profile."""
    return report.providers_table()


@_tool
def gateway_report(profile: str = "", as_card: bool = False) -> str:
    """A redacted markdown report of recent runs, for the user to review and post themselves.

    Nothing is uploaded and there is no telemetry: this writes a local file
    under the gateway home. Keys, bearer headers, emails and home paths are
    replaced; prompts and model output are never recorded. `as_card=True`
    builds a `models/<id>.yaml` model card from measured runs instead.
    """
    return report.incident_report(profile, as_card)


def main(transport: str = "stdio", host: str = "127.0.0.1", port: int = 8787) -> None:
    """Run on stdio (default), or streamable HTTP for hosts that join over a URL.

    ChatGPT-style connectors cannot start a local process, so they need
    `--http` plus an HTTPS tunnel; the bind stays on loopback.
    """
    if _api == "1.x":
        settings = getattr(SERVER, "settings", None)
        if settings is not None:
            settings.host = host
            settings.port = port
        SERVER.run(transport=transport)
    elif transport == "stdio":
        SERVER.run("stdio")
    else:
        SERVER.run(transport, host=host, port=port)


if __name__ == "__main__":
    main()
