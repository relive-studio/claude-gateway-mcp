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

"""Finding and driving the *other* `claude` binary.

One turn = one non-interactive ``claude -p --output-format json`` run with a
scratch ``CLAUDE_CONFIG_DIR``, so it never touches the user's own Claude Code
login, history or settings. The prompt goes in on **stdin**, never on argv,
which keeps every OS free of shell quoting and of command-line length limits.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import catalog, compat, config, providers

_VERSION_CACHE: dict[str, str] = {}

# Built-in tools a delegated turn gets. `--tools` decides which tools exist at
# all; `--allowedTools` pre-approves them so a headless run never stalls on a
# permission prompt. Passing only `--allowedTools` is not a limit: the default
# tool set (Read, Glob, Grep, web search, sub-agents, ...) would stay available.
ALLOWED = {
    "none": "",
    "read": "Read,Glob,Grep",
    "edit": "Read,Glob,Grep,Edit,Write,MultiEdit",
    "full": "Read,Glob,Grep,Edit,Write,MultiEdit",  # + compat.shell_tools()
}


def _candidates():
    """Every documented install location, best first, on every OS.

    A real executable always wins over a shell shim: shims only add a shell in
    between, and on Windows `.cmd` shims cannot be launched by path at all.
    """
    env = os.environ.get("CLAUDE_GATEWAY_CLI", "").strip()
    if env:
        yield Path(env).expanduser()
    home = Path.home()
    appdata = os.environ.get("APPDATA")
    local = os.environ.get("LOCALAPPDATA")
    if compat.IS_WINDOWS:
        yield home / ".local" / "bin" / "claude.exe"  # native installer
        if appdata:
            yield (Path(appdata) / "npm" / "node_modules" / "@anthropic-ai"
                   / "claude-code" / "bin" / "claude.exe")
        if local:
            yield Path(local) / "Microsoft" / "WinGet" / "Links" / "claude.exe"
            yield Path(local) / "Programs" / "claude" / "claude.exe"
    found = shutil.which("claude")  # PATH: native, Homebrew, npm, snap, WinGet
    if found:
        yield Path(found)
    if compat.IS_WINDOWS:
        if appdata:
            yield Path(appdata) / "npm" / "claude.cmd"
            yield Path(appdata) / "npm" / "claude.ps1"
    else:
        yield home / ".local" / "bin" / "claude"       # native installer
        yield Path("/opt/homebrew/bin/claude")            # Homebrew, Apple silicon
        yield Path("/usr/local/bin/claude")               # Homebrew Intel, npm
        yield home / ".npm-global" / "bin" / "claude"    # npm with a user prefix
        yield home / ".bun" / "bin" / "claude"          # Bun
        yield home / ".claude" / "local" / "claude"      # legacy local npm install
        yield Path("/snap/bin/claude")                    # snap


def find_cli() -> Path:
    tried = []
    for path in _candidates():
        tried.append(str(path))
        if path.is_file():
            return path
    raise providers.GatewayError(
        "Claude Code CLI not found. Install it or set CLAUDE_GATEWAY_CLI "
        "to the binary.\n" + compat.INSTALL_HINT +
        "looked in:\n  " + "\n  ".join(tried)
    )


def version(cli: Path | None = None) -> str:
    path = cli or find_cli()
    cached = _VERSION_CACHE.get(str(path))
    if cached:
        return cached
    try:
        out = subprocess.run(
            compat.launch(path, ["--version"]), stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=90, text=True, errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        text = (out.stdout or out.stderr).strip().splitlines()
        text = text[0] if text else "(no version output)"
    except Exception as exc:
        text = f"(version check failed: {exc})"
    _VERSION_CACHE[str(path)] = text
    return text


def turn_env(p: config.Profile, key: str, model: str, item: dict | None,
             base_url: str) -> dict:
    env = dict(os.environ)
    env.update({
        "CLAUDE_CONFIG_DIR": str(p.config_dir),
        "ANTHROPIC_BASE_URL": base_url,
        "ANTHROPIC_AUTH_TOKEN": key,
        "ANTHROPIC_MODEL": model,
        "ANTHROPIC_DEFAULT_MODEL": model,
        "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
        "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
    })
    # A real ANTHROPIC_API_KEY wins over ANTHROPIC_AUTH_TOKEN inside Claude Code
    # and would send the wrong credential to the gateway.
    env.pop("ANTHROPIC_API_KEY", None)
    if p.spec.blank_api_key:
        env["ANTHROPIC_API_KEY"] = ""
    env.update(p.spec.extra_env)
    if item and item.get("context"):
        env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = str(item["context"])
    return env


_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+\-]*")


def check_id(kind: str, value: str) -> str:
    """Reject a model or session id that is not a plain identifier.

    Both end up in argv, and an npm `.cmd` shim on Windows passes argv through
    cmd.exe, where `&`, `|` or `>` would start another command.
    """
    if value and not _SAFE_ID.fullmatch(value):
        raise providers.GatewayError(
            f"{kind} {value!r} has characters an id never contains; "
            "copy it from gateway_models / gateway_threads"
        )
    return value


def tool_args(tools: str) -> list[str]:
    """Claude Code flags that confine a delegated turn to one tool scope.

    An unknown scope falls back to ``read``, the safe default.
    """
    allowed = ALLOWED.get(tools, ALLOWED["read"])
    if tools == "full":
        allowed += "," + compat.shell_tools()
    if not allowed:
        return ["--tools", ""]
    return ["--tools", allowed, "--allowedTools", allowed]


def run_turn(p: config.Profile, prompt: str, model: str = "", cwd: str = "",
             tools: str = "read", resume: str = "", timeout_s: int = 600) -> dict:
    key, key_source = config.resolve_key(p)
    if not key:
        raise providers.GatewayError(
            f"no key for profile {p.name!r}: set "
            f"{' or '.join(p.spec.key_env)}, or put ANTHROPIC_AUTH_TOKEN in "
            f"{p.config_dir / 'settings.json'}"
        )
    chosen = check_id("model", (model or p.model or p.spec.model_hint or "").strip())
    check_id("session id", resume)
    if not chosen:
        raise providers.GatewayError(
            f"no model for profile {p.name!r}: pass model= or set \"model\" in "
            f"{config.store_path()}"
        )
    work = config.workdir(p, cwd)
    if not work.is_dir():
        raise providers.GatewayError(f"cwd is not a directory: {work}")

    item = catalog.find(p, chosen)
    base = catalog.gateway_for(p, item)
    env = turn_env(p, key, chosen, item, base)
    cli = find_cli()

    args = ["-p", "--output-format", "json", "--model", chosen]
    if resume and resume not in ("new", "last"):
        args += ["--resume", resume]
    elif resume == "last":
        args += ["--continue"]
    args += tool_args(tools)

    started = time.time()
    proc = subprocess.run(
        compat.launch(cli, args), cwd=str(work), env=env,
        input=prompt.encode("utf-8"), capture_output=True,
        timeout=max(30, min(int(timeout_s), 3600)),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    elapsed = time.time() - started
    raw = proc.stdout.decode("utf-8", "replace").strip()
    err = proc.stderr.decode("utf-8", "replace").strip()

    data: dict | None = None
    try:
        loaded = json.loads(raw)
        data = loaded if isinstance(loaded, dict) else None
    except ValueError:
        for line in reversed(raw.splitlines()):
            try:
                loaded = json.loads(line)
            except ValueError:
                continue
            if isinstance(loaded, dict):
                data = loaded
                break

    if data is not None and data.get("session_id"):
        config.remember(work, str(data["session_id"]))
    return {
        "data": data,
        "raw": raw,
        "stderr": err,
        "returncode": proc.returncode,
        "elapsed": elapsed,
        "model": chosen,
        "base_url": base,
        "source": item["source"] if item else p.provider,
        "key_source": key_source,
        "workdir": str(work),
    }
