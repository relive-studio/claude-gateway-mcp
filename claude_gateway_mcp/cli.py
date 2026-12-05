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

"""CLI: serve (default), providers, setup, doctor, report, desktop-json.

`setup` and `doctor` never import `mcp`, so a machine can be configured before
the MCP dependency is installed.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from . import __version__, compat, config, providers, report


def _key_from_args(args) -> tuple[str, str]:
    if args.key_file:
        path = Path(args.key_file).expanduser()
        try:
            return path.read_text(encoding="utf-8-sig").strip(), str(path)
        except OSError as exc:
            raise providers.GatewayError(f"cannot read --key-file {path}: {exc}") from None
    spec = providers.get(args.provider)
    if args.key_env:
        value = os.environ.get(args.key_env, "").strip()
        if not value:
            raise providers.GatewayError(f"{args.key_env} is empty")
        return value, f"env {args.key_env}"
    for var in spec.key_env:
        value = os.environ.get(var, "").strip()
        if value:
            return value, f"env {var}"
    if not sys.stdin.isatty():
        return "", "none (no --key-file, no key env, not a terminal)"
    try:
        typed = getpass.getpass(f"{spec.label} API key (hidden, blank to skip): ").strip()
    except (EOFError, KeyboardInterrupt):
        typed = ""
    return typed, "prompt" if typed else "none"


def cmd_setup(args) -> int:
    spec = providers.get(args.provider)
    name = args.profile or args.provider
    base_url = ""
    if args.provider == "custom":
        base_url = (args.base_url or "").strip()
        if not base_url:
            raise providers.GatewayError(
                "--provider custom needs --base-url (e.g. https://llm.example.com)"
            )
    elif args.base_url:
        base_url = args.base_url.strip()

    data = config.load_store()
    existing = (data.get("profiles") or {}).get(name)
    if existing and not args.force:
        raise providers.GatewayError(
            f"profile {name!r} already exists in {config.store_path()}. "
            "Pass --force to rewrite it."
        )

    config_dir = (Path(args.config_dir).expanduser() if args.config_dir
                  else config.home() / "claude" / name)
    model = (args.model or spec.model_hint or "").strip()
    profile = config.Profile(name=name, provider=spec.id, config_dir=config_dir,
                             model=model, base_url=base_url)
    key, key_source = (("", "skipped (--no-key)") if args.no_key
                       else _key_from_args(args))

    written = config.write_settings(profile, key, model) if key else None
    entry = {
        "provider": spec.id,
        "config_dir": str(config_dir),
        "model": model,
    }
    if base_url:
        entry["base_url"] = base_url
    if args.default_cwd:
        entry["default_cwd"] = str(Path(args.default_cwd).expanduser())
    data.setdefault("profiles", {})[name] = entry
    if not data.get("default_profile"):
        data["default_profile"] = name
    store = config.save_store(data)

    print(f"profile    : {name}  ({spec.label})")
    print(f"gateway    : {profile.gateway}")
    print(f"config dir : {config_dir}")
    if written:
        print(f"settings   : {written}  (key written, never printed)")
    print(f"key        : {config.mask(key)} via {key_source}")
    print(f"model      : {model or '(gateway default — pass model= per call)'}")
    print(f"store      : {store}")
    if not key:
        print("\nNo key stored. Provide one later with any of:")
        print(f"  • set {spec.key_env[0]} in the environment")
        print(f"  • put ANTHROPIC_AUTH_TOKEN in {config_dir / 'settings.json'}")
        print("  • re-run setup with --key-file <path>")
    cli_ok = ""
    try:
        from . import claude_cli
        cli = claude_cli.find_cli()
        cli_ok = f"{cli} — {claude_cli.version(cli)}"
    except Exception as exc:
        cli_ok = f"not found ({exc.__class__.__name__})"
    print(f"claude cli : {cli_ok}")
    print("\nNext:")
    print(f"  python -m claude_gateway_mcp doctor --profile {name}")
    print(f"  python -m claude_gateway_mcp doctor --profile {name} --smoke")
    print("  python -m claude_gateway_mcp desktop-json   # paste into claude_desktop_config.json")
    print("  python -m claude_gateway_mcp report         # redacted report to review and post")
    return 0


def cmd_providers(_args) -> int:
    print(providers.table())
    return 0


def cmd_doctor(args) -> int:
    print(report.status(args.profile))
    if args.smoke:
        print("\n" + "-" * 60)
        print(report.smoke(args.profile, args.model or "", args.timeout))
    return 0


def cmd_report(args) -> int:
    print(report.incident_report(args.profile, args.card))
    return 0


def cmd_desktop_json(args) -> int:
    python = sys.executable.replace("\\", "/")
    root = str(Path(__file__).resolve().parent.parent).replace("\\", "/")
    env = {"PYTHONPATH": root}
    if args.profile:
        env["CLAUDE_GATEWAY_PROFILE"] = args.profile
    if args.home:
        env["CLAUDE_GATEWAY_HOME"] = str(Path(args.home).expanduser()).replace("\\", "/")
    if args.wsl:
        # Claude Desktop runs on Windows; it can only start a Linux command
        # through wsl.exe. PYTHONPATH would be a Windows path, so the package is
        # expected to be installed inside WSL instead.
        entry = {
            "command": "wsl.exe",
            "args": ["-e", "python3", "-m", "claude_gateway_mcp", "serve"],
            "env": {k: v for k, v in env.items() if k != "PYTHONPATH"},
        }
    else:
        entry = {
            "command": python,
            "args": ["-m", "claude_gateway_mcp", "serve"],
            "env": env,
        }
    print(json.dumps({"mcpServers": {args.name: entry}}, indent=2))
    target = compat.desktop_config_path()
    print(f"\n# target ({compat.NAME}): {target} "
          f"({'exists' if target.is_file() else 'not created yet'})")
    if compat.is_wsl() and not args.wsl:
        print("# WSL: Claude Desktop runs on Windows and cannot start a Linux path;")
        print("#      re-run with --wsl for a wsl.exe command.")
    if args.wsl:
        print("# install the package inside WSL (`pip install -e .`) — PYTHONPATH")
        print("# cannot cross over from Windows.")
    if args.write and args.wsl and compat.is_wsl():
        raise providers.GatewayError(
            "--write from inside WSL would edit a Linux file that Claude Desktop "
            "(on Windows) never reads. Paste the block above into "
            "%APPDATA%\Claude\claude_desktop_config.json on Windows instead."
        )
    if args.write:
        path, backup = compat.write_desktop_config(args.name, entry)
        print(f"merged into : {path}")
        print(f"backup      : {backup if backup else '(new file, nothing to back up)'}")
        print("restart Claude Desktop to pick it up.")
    if args.claude_code:
        pairs = " ".join(f"--env {k}={v}" for k, v in env.items())
        print("\n# Claude Code:")
        print(f'claude mcp add {args.name} --scope user {pairs} -- '
              f'"{python}" -m claude_gateway_mcp serve')
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claude-gateway-mcp",
        description="Run a second Claude Code on a third-party Anthropic-compatible "
                    "gateway, and call it from Claude Desktop over MCP.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="run the MCP server (stdio by default)")
    serve.add_argument("--http", action="store_true",
                       help="serve streamable HTTP for remote hosts (ChatGPT)")
    serve.add_argument("--host", default="127.0.0.1",
                       help="HTTP bind address; keep loopback unless you tunnel it")
    serve.add_argument("--port", type=int, default=8787)

    providers_cmd = sub.add_parser("providers", help="print supported gateways")
    providers_cmd.set_defaults(func=cmd_providers)

    setup = sub.add_parser("setup", help="create a profile and its isolated Claude Code config")
    setup.add_argument("--provider", required=True, choices=sorted(providers.PROVIDERS))
    setup.add_argument("--profile", default="", help="profile name (default: the provider id)")
    setup.add_argument("--config-dir", default="", help="CLAUDE_CONFIG_DIR for this profile")
    setup.add_argument("--model", default="", help="default model id")
    setup.add_argument("--base-url", default="", help="override base URL (required for custom)")
    setup.add_argument("--key-file", default="", help="read the key from a file (kept out of argv)")
    setup.add_argument("--key-env", default="", help="read the key from this env var")
    setup.add_argument("--default-cwd", default="",
                       help="working dir for delegated turns when a host passes none")
    setup.add_argument("--no-key", action="store_true", help="configure everything except the key")
    setup.add_argument("--force", action="store_true", help="overwrite an existing profile")
    setup.set_defaults(func=cmd_setup)

    doctor = sub.add_parser("doctor", help="print profile state (and optionally a smoke test)")
    doctor.add_argument("--profile", default="")
    doctor.add_argument("--model", default="")
    doctor.add_argument("--smoke", action="store_true", help="one tiny round trip through the gateway")
    doctor.add_argument("--timeout", type=int, default=180)
    doctor.set_defaults(func=cmd_doctor)

    rep = sub.add_parser("report", help="build a redacted report (or model card) you share yourself")
    rep.add_argument("--profile", default="")
    rep.add_argument("--card", action="store_true",
                     help="a models/<id>.yaml card built from measured runs")
    rep.set_defaults(func=cmd_report)

    desktop = sub.add_parser("desktop-json", help="print a ready claude_desktop_config.json block")
    desktop.add_argument("--name", default="claude-gateway")
    desktop.add_argument("--profile", default="")
    desktop.add_argument("--home", default="")
    desktop.add_argument("--write", action="store_true",
                         help="merge it into the Desktop config (timestamped backup first)")
    desktop.add_argument("--wsl", action="store_true",
                         help="emit a wsl.exe command (Desktop on Windows, project in WSL)")
    desktop.add_argument("--claude-code", action="store_true", help="also print the `claude mcp add` line")
    desktop.set_defaults(func=cmd_desktop_json)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command in (None, "serve"):
        from .server import main as serve
        serve("streamable-http" if getattr(args, "http", False) else "stdio",
              getattr(args, "host", "127.0.0.1"), getattr(args, "port", 8787))
        return 0
    # Human-facing commands print model names and answers that may hold any
    # Unicode; a legacy console code page (cp1252) must degrade, not crash.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        return args.func(args)
    except providers.GatewayError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
