# relive-relay: an MCP server that delegates tasks to a second Claude Code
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

"""Profiles, key resolution and the per-profile Claude Code config dir.

A *profile* is one gateway + one isolated ``CLAUDE_CONFIG_DIR`` + a default
model. Profiles live in ``gateways.json`` under the gateway home; keys never do.
A key is read, in order, from:

1. ``key_command`` on the profile (stdout, e.g. ``op read op://private/x``),
2. the provider's environment variable (``OPENROUTER_API_KEY``, ...),
3. ``<config_dir>/settings.json`` -> ``env.ANTHROPIC_AUTH_TOKEN``.

Step 3 is what makes this work with a Claude Code install that already points
at a gateway (Craft Anything, a dotfiles setup, a teammate's doc).
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import compat, providers

STORE_NAME = "gateways.json"


@dataclass
class Profile:
    name: str
    provider: str
    config_dir: Path
    model: str = ""
    base_url: str = ""
    default_cwd: str = ""
    key_command: str = ""
    raw: dict = field(default_factory=dict)

    @property
    def spec(self) -> providers.Provider:
        return providers.get(self.provider)

    @property
    def gateway(self) -> str:
        """The value for ANTHROPIC_BASE_URL."""
        return (self.base_url or self.spec.base_url).rstrip("/")


# Names this project used before it was called relive-relay. They are still
# read, so an install made under the old name keeps its profiles and settings.
LEGACY_ENV_PREFIX = "CLAUDE_GATEWAY_"
LEGACY_APP = "claude-gateway-mcp"


def env(name: str, default: str = "") -> str:
    """`RELIVE_RELAY_<name>`, else the legacy `CLAUDE_GATEWAY_<name>`, else `default`."""
    for prefix in ("RELIVE_RELAY_", LEGACY_ENV_PREFIX):
        value = os.environ.get(prefix + name, "").strip()
        if value:
            return value
    return default


def home() -> Path:
    """Gateway home: config + thread memory. `RELIVE_RELAY_HOME` overrides.

    Falls back to the folder of the project's former name when only that one exists.
    """
    chosen = env("HOME")
    if chosen:
        return Path(chosen).expanduser()
    current = compat.data_home("relive-relay")
    legacy = compat.data_home(LEGACY_APP)
    if not current.exists() and legacy.is_dir():
        return legacy
    return current


def store_path() -> Path:
    chosen = env("CONFIG")
    return Path(chosen).expanduser() if chosen else home() / STORE_NAME


def load_store() -> dict:
    path = store_path()
    if not path.is_file():
        return {"default_profile": "", "profiles": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise providers.GatewayError(f"cannot read {path}: {exc}") from None
    if not isinstance(data, dict):
        raise providers.GatewayError(f"{path} is not a JSON object")
    data.setdefault("profiles", {})
    data.setdefault("default_profile", "")
    return data


def save_store(data: dict) -> Path:
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    try:  # config points at key locations; keep it private on POSIX
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def _default_config_dir(name: str) -> Path:
    return home() / "claude" / name


def profiles(data: dict | None = None) -> dict[str, Profile]:
    data = load_store() if data is None else data
    out: dict[str, Profile] = {}
    for name, raw in (data.get("profiles") or {}).items():
        if not isinstance(raw, dict):
            continue
        out[name] = Profile(
            name=name,
            provider=str(raw.get("provider") or ""),
            config_dir=Path(
                raw.get("config_dir") or _default_config_dir(name)
            ).expanduser(),
            model=str(raw.get("model") or ""),
            base_url=str(raw.get("base_url") or ""),
            default_cwd=str(raw.get("default_cwd") or ""),
            key_command=str(raw.get("key_command") or ""),
            raw=raw,
        )
    return out


def is_gateway_url(url: str) -> bool:
    """True for a set base URL that is not Anthropic's own API."""
    url = url.strip().lower()
    return bool(url) and "api.anthropic.com" not in url


def env_profile() -> Profile:
    """Zero-config fallback: the gateway this shell already points at."""
    base = os.environ.get("ANTHROPIC_BASE_URL", "").strip()
    if base:
        return Profile(
            name="env",
            provider="custom",
            # isolated unless the shell explicitly names a config dir
            config_dir=Path(os.environ.get("CLAUDE_CONFIG_DIR")
                            or home() / "claude" / "env"),
            model=os.environ.get("ANTHROPIC_MODEL", "").strip(),
            base_url=base,
        )
    raise providers.GatewayError(
        "no gateway profiles yet. Create one:\n"
        "  python -m relive_relay setup --provider opencode-go --profile opencode-go"
    )


def profile(name: str = "", data: dict | None = None) -> Profile:
    data = load_store() if data is None else data
    known = profiles(data)
    chosen = (name or env("PROFILE")).strip()
    stored = str(data.get("default_profile") or "").strip()
    if not chosen and stored in known:
        chosen = stored  # a stale stored default falls through to the logic below
    if chosen and chosen in known:
        return known[chosen]
    if chosen:
        raise providers.GatewayError(
            f"no profile named {chosen!r} (have: {', '.join(sorted(known)) or 'none'})"
        )
    if len(known) == 1:
        return next(iter(known.values()))
    if not known:
        return env_profile()
    raise providers.GatewayError(
        f"several profiles configured; pass one of: {', '.join(sorted(known))}"
    )


def workdir(p: Profile, cwd: str = "") -> Path:
    """The working directory for one delegated turn.

    A host (Craft Anything, an editor) often passes no cwd at all, so the
    profile's `default_cwd` and `RELIVE_RELAY_CWD` exist to keep the
    delegated turn's file tools somewhere sensible.
    """
    chosen = (cwd or p.default_cwd or env("CWD")).strip()
    return Path(chosen).expanduser() if chosen else Path.cwd()


def resolve_key(p: Profile) -> tuple[str, str]:
    """(key, where it came from). Never logs the value."""
    if p.key_command:
        try:
            out = subprocess.run(
                p.key_command, shell=True, capture_output=True, timeout=60, text=True,
                stdin=subprocess.DEVNULL, errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env=os.environ,
            )
            value = out.stdout.strip()
            if out.returncode == 0 and value:
                return value, "key_command"
        except Exception:
            pass
    for var in p.spec.key_env:
        value = os.environ.get(var, "").strip()
        if value:
            return value, f"env {var}"
    settings = p.config_dir / "settings.json"
    if settings.is_file():
        try:
            env = (json.loads(settings.read_text(encoding="utf-8-sig")) or {}).get("env") or {}
        except (OSError, ValueError):
            env = {}
        value = str(env.get("ANTHROPIC_AUTH_TOKEN") or "").strip()
        if not value and is_gateway_url(str(env.get("ANTHROPIC_BASE_URL") or "")):
            # ANTHROPIC_API_KEY counts only beside a non-Anthropic base URL;
            # otherwise it is the user's Anthropic key and must not leave.
            value = str(env.get("ANTHROPIC_API_KEY") or "").strip()
        if value:
            return value, str(settings)
    if p.name == "env":
        value = os.environ.get("ANTHROPIC_AUTH_TOKEN", "").strip()
        if not value and is_gateway_url(p.base_url):
            value = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if value:
            return value, "env ANTHROPIC_AUTH_TOKEN"
    return "", "missing"


def mask(key: str) -> str:
    if not key:
        return "missing"
    if len(key) <= 14:
        return f"{key[:3]}… (len {len(key)})"
    return f"{key[:10]}… (len {len(key)})"


def ensure_dir(p: Profile) -> Path:
    p.config_dir.mkdir(parents=True, exist_ok=True)
    return p.config_dir


def write_settings(p: Profile, key: str, model: str = "") -> Path:
    """Merge the gateway env into the profile's settings.json, keeping user keys."""
    ensure_dir(p)
    path = p.config_dir / "settings.json"
    doc: dict[str, Any] = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
        except (OSError, ValueError) as exc:
            raise providers.GatewayError(
                f"{path} exists but is not readable JSON ({exc}); fix or move it "
                "first, nothing was changed"
            ) from None
        if not isinstance(loaded, dict):
            raise providers.GatewayError(
                f"{path} is not a JSON object; fix or move it first, nothing was changed"
            )
        doc = loaded
    chosen = (model or p.model or p.spec.model_hint or "").strip()
    env = dict(doc.get("env") or {})
    env.update({
        "ANTHROPIC_BASE_URL": p.gateway,
        "ANTHROPIC_AUTH_TOKEN": key,
        "ANTHROPIC_MODEL": chosen,
        "ANTHROPIC_DEFAULT_MODEL": chosen,
        "ANTHROPIC_DEFAULT_OPUS_MODEL": chosen,
        "ANTHROPIC_DEFAULT_SONNET_MODEL": chosen,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": chosen,
    })
    if p.spec.blank_api_key:
        env["ANTHROPIC_API_KEY"] = ""
    env.update(p.spec.extra_env)
    doc["env"] = {k: v for k, v in env.items() if v is not None}
    if chosen:
        doc["model"] = chosen
    doc.setdefault("$schema", "https://json.schemastore.org/claude-code-settings.json")
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)  # this file holds the key
    except OSError:
        pass
    return path


def thread_memory_path() -> Path:
    return home() / "threads.json"


def remember(cwd: Path, session_id: str) -> None:
    try:
        path = thread_memory_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        data[str(cwd).lower()] = session_id
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def last_thread(cwd: Path) -> str:
    try:
        return json.loads(thread_memory_path().read_text(encoding="utf-8")).get(
            str(cwd).lower(), ""
        )
    except Exception:
        return ""


def host_summary() -> str:
    """Kept for callers that want a one-line platform description."""
    return compat.summary()
