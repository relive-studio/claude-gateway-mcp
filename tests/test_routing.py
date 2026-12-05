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

"""Offline tests: catalog normalization, routing, key resolution, profile store."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from claude_gateway_mcp import catalog, claude_cli, compat, config, providers


class CatalogNormalization(unittest.TestCase):
    def test_opencode_shape(self):
        row = {
            "id": "deepseek-v4.1-flash",
            "name": "DeepSeek V4.1 Flash 1017",
            "cost": {"text": {"input": {"price": 0.15}}},
            "limit": {"context": 1_000_000, "output": 384_000},
        }
        item = catalog.entry(row, "opencode", "go")
        self.assertEqual(item["id"], "deepseek-v4.1-flash")
        self.assertEqual(item["price"], 0.15)
        self.assertEqual(item["context"], 1_000_000)
        self.assertEqual(item["output"], 384_000)
        self.assertFalse(item["free"])

    def test_openrouter_per_token_pricing_becomes_per_million(self):
        row = {
            "id": "deepseek/deepseek-chat",
            "name": "DeepSeek: Chat",
            "pricing": {"prompt": "0.00000027", "completion": "0.0000011"},
            "context_length": 163840,
            "top_provider": {"max_completion_tokens": 8192},
        }
        item = catalog.entry(row, "openrouter", "openrouter")
        self.assertAlmostEqual(item["price"], 0.27, places=6)
        self.assertEqual(item["context"], 163840)
        self.assertEqual(item["output"], 8192)
        self.assertFalse(item["free"])

    def test_free_model_is_zero_price(self):
        item = catalog.entry(
            {"id": "big-pickle", "cost": {"text": {"input": {"price": 0}}}}, "opencode", "zen"
        )
        self.assertTrue(item["free"])

    def test_fireworks_ids_survive_untouched(self):
        item = catalog.entry(
            {"id": "accounts/fireworks/models/kimi-k3", "context_length": 256000},
            "fireworks", "fireworks",
        )
        self.assertEqual(item["id"], "accounts/fireworks/models/kimi-k3")
        self.assertIsNone(item["price"])
        self.assertEqual(item["context"], 256000)

    def test_rows_accepts_payload_variants(self):
        self.assertEqual(len(catalog._rows({"data": [{"id": "a"}]})), 1)
        self.assertEqual(len(catalog._rows({"models": [{"id": "a"}]})), 1)
        self.assertEqual(len(catalog._rows([{"id": "a"}])), 1)
        self.assertEqual(catalog._rows({"nope": 1}), [])


class Routing(unittest.TestCase):
    def test_zen_entries_switch_to_the_zen_base(self):
        profile = config.Profile(name="p", provider="opencode-go", config_dir=Path("."))
        self.assertEqual(
            catalog.gateway_for(profile, {"source": "zen"}),
            providers.PROVIDERS["opencode-zen"].base_url,
        )

    def test_go_entries_stay_on_the_profile_base(self):
        profile = config.Profile(name="p", provider="opencode-go", config_dir=Path("."))
        self.assertEqual(catalog.gateway_for(profile, {"source": "go"}), profile.gateway)
        self.assertTrue(profile.gateway.endswith("/inference/go/anthropic"))

    def test_custom_profile_base_drives_the_catalog_url(self):
        profile = config.Profile(
            name="p", provider="custom", config_dir=Path("."), base_url="https://llm.example.com",
        )
        self.assertEqual(
            profile.spec.models_endpoint(profile.gateway), "https://llm.example.com/v1/models"
        )


class KeyResolution(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self._env = {k: os.environ.pop(k, None) for k in
                     ("OPENROUTER_API_KEY", "OPENCODE_GO_API_KEY", "OPENCODE_API_KEY",
                      "GATEWAY_API_KEY")}

    def tearDown(self):
        for key, value in self._env.items():
            if value is not None:
                os.environ[key] = value

    def test_provider_env_var_wins_over_settings_file(self):
        (self.dir / "settings.json").write_text(
            json.dumps({"env": {"ANTHROPIC_AUTH_TOKEN": "from-file"}}), encoding="utf-8"
        )
        profile = config.Profile(
            name="p", provider="openrouter", config_dir=self.dir, model="m",
        )
        self.assertEqual(config.resolve_key(profile), ("from-file", str(self.dir / "settings.json")))
        os.environ["OPENROUTER_API_KEY"] = "from-env"
        self.assertEqual(config.resolve_key(profile), ("from-env", "env OPENROUTER_API_KEY"))

    def test_missing_everything_is_reported_not_raised(self):
        profile = config.Profile(name="p", provider="fireworks", config_dir=self.dir)
        self.assertEqual(config.resolve_key(profile), ("", "missing"))

    def test_mask_never_leaks_the_key(self):
        self.assertNotIn("secretvalue", config.mask("sk-or-v1-secretvalue"))
        self.assertEqual(config.mask(""), "missing")


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["CLAUDE_GATEWAY_HOME"] = self.tmp.name
        self.addCleanup(os.environ.pop, "CLAUDE_GATEWAY_HOME", None)
        os.environ.pop("CLAUDE_GATEWAY_PROFILE", None)

    def test_round_trip_and_default_profile(self):
        self.assertEqual(config.load_store()["profiles"], {})
        config.save_store({
            "default_profile": "work",
            "profiles": {"work": {"provider": "openrouter", "config_dir": "x", "model": "m"}},
        })
        profile = config.profile()
        self.assertEqual(profile.name, "work")
        self.assertEqual(profile.provider, "openrouter")
        self.assertEqual(profile.config_dir, Path("x"))

    def test_default_cwd_is_read_from_the_store(self):
        config.save_store({"default_profile": "", "profiles": {
            "a": {"provider": "custom", "config_dir": "x", "default_cwd": "/work"},
        }})
        self.assertEqual(config.profile("a").default_cwd, "/work")

    def test_workdir_uses_the_profile_default_unless_one_is_passed(self):
        p = config.Profile(name="p", provider="custom", config_dir=Path("."),
                           default_cwd="work")
        self.assertEqual(config.workdir(p), Path("work"))
        self.assertEqual(config.workdir(p, "explicit"), Path("explicit"))

    def test_unknown_profile_lists_the_known_ones(self):
        config.save_store({"default_profile": "", "profiles": {"a": {"provider": "custom"}}})
        with self.assertRaises(providers.GatewayError) as ctx:
            config.profile("b")
        self.assertIn("a", str(ctx.exception))

    def test_write_settings_merges_and_blanks_api_key_when_required(self):
        profile = config.Profile(
            name="p", provider="openrouter", config_dir=Path(self.tmp.name) / "cfg",
            model="anthropic/claude-sonnet-4.5",
        )
        profile.config_dir.mkdir(parents=True)
        (profile.config_dir / "settings.json").write_text(
            json.dumps({"theme": "dark", "env": {"KEEP": "1"}}), encoding="utf-8"
        )
        path = config.write_settings(profile, "sk-or-test")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["theme"], "dark")
        self.assertEqual(doc["env"]["KEEP"], "1")
        self.assertEqual(doc["env"]["ANTHROPIC_API_KEY"], "")
        self.assertEqual(doc["env"]["ANTHROPIC_BASE_URL"], "https://openrouter.ai/api")
        self.assertEqual(doc["model"], "anthropic/claude-sonnet-4.5")


class PlatformCompat(unittest.TestCase):
    def test_launch_leaves_real_executables_alone(self):
        cli = Path("somewhere") / "claude"
        argv = compat.launch(cli, ["--version"])
        self.assertEqual(argv, [str(cli), "--version"])

    def test_windows_shims_are_launched_by_their_shell(self):
        with mock.patch.object(compat, "IS_WINDOWS", True):
            cmd = compat.launch(Path("C:/npm/claude.cmd"), ["-p", "--model", "x"])
            self.assertEqual(cmd[:4], ["cmd.exe", "/d", "/s", "/c"])
            self.assertIn("-p --model x", cmd[-1])
            ps = compat.launch(Path("C:/x/claude.ps1"), ["-p"])
            self.assertEqual(ps[0], "powershell.exe")

    def test_desktop_config_paths_per_os(self):
        home, appdata, xdg = Path("/h"), Path("/r"), Path("/c")
        with mock.patch.multiple(compat, IS_WINDOWS=True, IS_MAC=False, IS_LINUX=False):
            first = compat.desktop_config_candidates(home=home, appdata=appdata)[0]
        self.assertEqual(first, appdata / "Claude" / "claude_desktop_config.json")
        with mock.patch.multiple(compat, IS_WINDOWS=False, IS_MAC=True, IS_LINUX=False):
            first = compat.desktop_config_candidates(home=home)[0]
        self.assertEqual(
            first,
            home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json",
        )
        with mock.patch.multiple(compat, IS_WINDOWS=False, IS_MAC=False, IS_LINUX=True):
            first = compat.desktop_config_candidates(home=home, xdg_config=xdg)[0]
        self.assertEqual(first, xdg / "Claude" / "claude_desktop_config.json")

    def test_write_merges_other_servers_and_backs_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "claude_desktop_config.json"
            path.write_text(
                json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "x"}}}),
                encoding="utf-8",
            )
            written, backup = compat.write_desktop_config(
                "gate", {"command": "py"}, path=path
            )
            doc = json.loads(written.read_text(encoding="utf-8"))
            self.assertEqual(doc["theme"], "dark")
            self.assertIn("other", doc["mcpServers"])
            self.assertEqual(doc["mcpServers"]["gate"], {"command": "py"})
            self.assertTrue(backup and backup.is_file())

    def test_write_refuses_a_file_that_is_not_an_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "claude_desktop_config.json"
            path.write_text("[1, 2]", encoding="utf-8")
            with self.assertRaises(providers.GatewayError):
                compat.write_desktop_config("gate", {"command": "py"}, path=path)
            self.assertEqual(path.read_text(encoding="utf-8"), "[1, 2]")


class ToolScopes(unittest.TestCase):
    def test_none_removes_every_built_in_tool(self):
        self.assertEqual(claude_cli.tool_args("none"), ["--tools", ""])

    def test_read_limits_and_preapproves_the_same_set(self):
        self.assertEqual(
            claude_cli.tool_args("read"),
            ["--tools", "Read,Glob,Grep", "--allowedTools", "Read,Glob,Grep"],
        )

    def test_unknown_scope_falls_back_to_read(self):
        self.assertEqual(claude_cli.tool_args("bogus"), claude_cli.tool_args("read"))

    def test_full_adds_powershell_only_on_windows(self):
        with mock.patch.object(compat, "IS_WINDOWS", True):
            self.assertTrue(claude_cli.tool_args("full")[1].endswith(",Bash,PowerShell"))
        with mock.patch.object(compat, "IS_WINDOWS", False):
            self.assertTrue(claude_cli.tool_args("full")[1].endswith(",Bash"))
            self.assertNotIn("PowerShell", claude_cli.tool_args("full")[1])


if __name__ == "__main__":
    unittest.main()
