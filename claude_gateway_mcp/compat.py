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

"""Everything that differs between Windows, macOS and Linux lives here.

The Claude Code binary location, the Claude Desktop config path, the per-user
store directory, and how a Windows `.cmd`/`.ps1` shim has to be launched.
Nothing else in the package checks `os.name` or `sys.platform`.

The prompt itself always travels on stdin, never on argv, so no OS ever needs to
quote it — that is what makes the same code path work on all three systems.
"""
from __future__ import annotations

import json
import os
import platform as _platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import providers

IS_WINDOWS = os.name == "nt"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")


def shell_tools() -> str:
    """Claude Code's shell tools on this OS: PowerShell exists only on Windows."""
    return "Bash,PowerShell" if IS_WINDOWS else "Bash"

NAME = (
    "Windows" if IS_WINDOWS
    else "macOS" if IS_MAC
    else "Linux" if IS_LINUX
    else sys.platform
)

INSTALL_HINT = (
    "  Windows (PowerShell) : irm claude.ai/install.ps1 | iex\n"
    "  macOS / Linux / WSL  : curl -fsSL claude.ai/install.sh | bash\n"
    "  any OS with npm      : npm install -g @anthropic-ai/claude-code\n"
)


def _home(home: Path | None = None) -> Path:
    return Path(home).expanduser() if home else Path.home()


def data_home(app: str, home: Path | None = None) -> Path:
    """Per-user data directory for `app` on this OS."""
    if IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA") or _home(home) / "AppData" / "Local")
    elif IS_MAC:
        base = _home(home) / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or _home(home) / ".local" / "share")
    return base / app


def desktop_config_candidates(home=None, appdata=None, xdg_config=None) -> list[Path]:
    """Where Claude Desktop reads `claude_desktop_config.json`, best first."""
    home_dir = _home(home)
    if IS_WINDOWS:
        roaming = (Path(appdata) if appdata
                   else Path(os.environ.get("APPDATA") or home_dir / "AppData" / "Roaming"))
        return [
            roaming / "Claude" / "claude_desktop_config.json",
            home_dir / "AppData" / "Roaming" / "Claude" / "claude_desktop_config.json",
        ]
    if IS_MAC:
        return [
            home_dir / "Library" / "Application Support" / "Claude"
            / "claude_desktop_config.json"
        ]
    config = (Path(xdg_config) if xdg_config
              else Path(os.environ.get("XDG_CONFIG_HOME") or home_dir / ".config"))
    return [
        config / "Claude" / "claude_desktop_config.json",
        config / "claude" / "claude_desktop_config.json",
    ]


def desktop_config_path() -> Path:
    """The Desktop config this machine actually has, or where it would go."""
    candidates = desktop_config_candidates()
    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


def desktop_summary() -> str:
    path = desktop_config_path()
    return f"{path} ({'exists' if path.is_file() else 'not created yet'})"


def is_wsl() -> bool:
    if not IS_LINUX:
        return False
    try:
        text = Path("/proc/version").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "microsoft" in text.lower()


def launch(cli: Path, args: list[str]) -> list[str]:
    """A runnable argv. A Windows .cmd/.bat/.ps1 shim needs its own shell."""
    suffix = cli.suffix.lower()
    if IS_WINDOWS and suffix in (".cmd", ".bat"):
        line = subprocess.list2cmdline([str(cli), *args])
        return ["cmd.exe", "/d", "/s", "/c", line]
    if IS_WINDOWS and suffix == ".ps1":
        return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(cli), *args]
    return [str(cli), *args]


def write_desktop_config(name: str, server: dict,
                         path: Path | None = None) -> tuple[Path, Path | None]:
    """Merge one MCP server into the Desktop config, keeping a timestamped backup."""
    target = Path(path) if path else desktop_config_path()
    doc: dict = {}
    backup = None
    if target.is_file():
        text = target.read_text(encoding="utf-8-sig")
        if text.strip():
            try:
                loaded = json.loads(text)
            except ValueError as exc:
                raise providers.GatewayError(f"{target} is not valid JSON: {exc}") from None
            if not isinstance(loaded, dict):
                raise providers.GatewayError(f"{target} is not a JSON object")
            doc = loaded
        backup = target.with_name(
            f"{target.name}.bak-{time.strftime('%Y-%m-%dT%H-%M-%S')}"
        )
        try:
            shutil.copy2(target, backup)
        except OSError as exc:
            raise providers.GatewayError(f"cannot back up {target}: {exc}") from None
    servers = doc.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
    servers[name] = server
    doc["mcpServers"] = servers
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return target, backup


def os_version() -> str:
    """The product version people know (macOS 26.x), not the kernel's (Darwin 25.x)."""
    if IS_MAC:
        return _platform.mac_ver()[0] or _platform.release()
    return _platform.release()


def summary() -> str:
    return (f"{NAME} {os_version()} ({_platform.machine()}) | "
            f"python {_platform.python_version()}")
