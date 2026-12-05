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

"""Offline regression tests for the pre-release review findings."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from relive_relay import claude_cli, cli, compat, config, providers, redact


def _profile(config_dir: Path, name: str = "p") -> config.Profile:
    return config.Profile(name=name, provider="custom", config_dir=config_dir,
                          model="m", base_url="https://llm.example.com")


class BearerRedaction(unittest.TestCase):
    def test_authorization_bearer_value_is_removed(self):
        out = redact.scrub("Authorization: Bearer opaqueGatewayKey123456")
        self.assertNotIn("opaqueGatewayKey123456", out)

    def test_bare_bearer_value_is_removed(self):
        out = redact.scrub("sent bearer eyJhbGciOiJIUzI1NiJ9.payload.sig")
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9", out)


class SettingsAreNeverClobbered(unittest.TestCase):
    def test_unparsable_settings_raise_and_stay_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            original = '{ // a comment\n "theme": "dark" }'
            path.write_text(original, encoding="utf-8")
            with self.assertRaises(providers.GatewayError):
                config.write_settings(_profile(Path(tmp)), "k")
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_existing_keys_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"theme": "dark"}', encoding="utf-8")
            config.write_settings(_profile(Path(tmp)), "k")
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(doc["theme"], "dark")
            self.assertEqual(doc["env"]["ANTHROPIC_AUTH_TOKEN"], "k")


class AnthropicKeyNeverLeaves(unittest.TestCase):
    def _resolve(self, env: dict) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "settings.json").write_text(json.dumps({"env": env}),
                                                    encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                return config.resolve_key(_profile(Path(tmp)))[0]

    def test_api_key_without_gateway_base_is_ignored(self):
        self.assertEqual(self._resolve({"ANTHROPIC_API_KEY": "sk-ant-real"}), "")

    def test_api_key_beside_anthropic_base_is_ignored(self):
        self.assertEqual(self._resolve({
            "ANTHROPIC_API_KEY": "sk-ant-real",
            "ANTHROPIC_BASE_URL": "https://api.anthropic.com",
        }), "")

    def test_api_key_beside_gateway_base_is_used(self):
        self.assertEqual(self._resolve({
            "ANTHROPIC_API_KEY": "gw-key",
            "ANTHROPIC_BASE_URL": "https://llm.example.com",
        }), "gw-key")


class EnvFallbackIsIsolated(unittest.TestCase):
    def test_env_profile_does_not_default_to_home_claude(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"ANTHROPIC_BASE_URL": "https://llm.example.com",
                   "RELIVE_RELAY_HOME": tmp}
            with mock.patch.dict(os.environ, env, clear=True):
                p = config.env_profile()
            self.assertNotEqual(p.config_dir, Path.home() / ".claude")
            self.assertTrue(str(p.config_dir).startswith(tmp))


class StaleDefaultProfile(unittest.TestCase):
    def test_single_profile_wins_over_a_stale_default(self):
        data = {"default_profile": "gone",
                "profiles": {"go": {"provider": "opencode-go",
                                    "config_dir": "/tmp/x", "model": "m"}}}
        with mock.patch.dict(os.environ, {"RELIVE_RELAY_PROFILE": ""}):
            self.assertEqual(config.profile("", data).name, "go")


class IdsAreValidated(unittest.TestCase):
    def test_real_ids_pass(self):
        for good in ("deepseek-v4.1-flash", "deepseek/deepseek-chat:free",
                     "accounts/fireworks/models/kimi-k3", "last",
                     "a914ba46-7397-4da7-8008-e731d9e6cdec"):
            self.assertEqual(claude_cli.check_id("model", good), good)

    def test_shell_metacharacters_are_rejected(self):
        for bad in ("x&calc", "m|more", "m>out", "m ^x", "\"m\""):
            with self.assertRaises(providers.GatewayError):
                claude_cli.check_id("model", bad)


class CliEntryPoints(unittest.TestCase):
    def test_bare_invocation_serves_stdio(self):
        # a stand-in module, so this runs without the `mcp` package installed
        fake = mock.MagicMock()
        with mock.patch.dict(sys.modules, {"relive_relay.server": fake}):
            self.assertEqual(cli.main([]), 0)
        serve = fake.main
        serve.assert_called_once_with("stdio", "127.0.0.1", 8787)

    def test_wsl_write_from_inside_wsl_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(compat, "is_wsl", return_value=True), \
                mock.patch.object(compat, "write_desktop_config") as write, \
                mock.patch("sys.stdout"):
            code = cli.main(["--home", tmp, "desktop-json", "--wsl", "--write"]) \
                if False else cli.main(["desktop-json", "--wsl", "--write"])
        self.assertEqual(code, 2)
        write.assert_not_called()


class OsVersionLabel(unittest.TestCase):
    def test_mac_reports_product_version_not_darwin(self):
        with mock.patch.object(compat, "IS_MAC", True),                 mock.patch.object(compat._platform, "mac_ver", return_value=("26.6.2", ("", "", ""), "arm64")),                 mock.patch.object(compat._platform, "release", return_value="25.6.0"):
            self.assertEqual(compat.os_version(), "26.6.2")

    def test_other_os_reports_release(self):
        with mock.patch.object(compat, "IS_MAC", False),                 mock.patch.object(compat._platform, "release", return_value="6.8.0"):
            self.assertEqual(compat.os_version(), "6.8.0")


class GuidedInit(unittest.TestCase):
    def test_refuses_without_a_terminal(self):
        with mock.patch("sys.stdin") as stdin,                 contextlib.redirect_stderr(io.StringIO()):
            stdin.isatty.return_value = False
            self.assertEqual(cli.main(["init"]), 2)

    def test_scripted_run_creates_a_profile_and_prints_a_config(self):
        answers = iter(["opencode-go", "go", "n", "3"])  # gateway, name, no smoke, "other"
        with tempfile.TemporaryDirectory() as tmp,                 mock.patch.dict(os.environ, {"RELIVE_RELAY_HOME": tmp,
                                             "RELIVE_RELAY_PROFILE": ""}),                 mock.patch("sys.stdin") as stdin,                 mock.patch("builtins.input", lambda _q: next(answers)),                 mock.patch("getpass.getpass", return_value="oc_sk_test_ABCDEFGH"),                 mock.patch.object(compat, "write_desktop_config") as write,                 contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.isatty.return_value = True
            self.assertEqual(cli.main(["init"]), 0)
            store = json.loads((Path(tmp) / "gateways.json").read_text(encoding="utf-8"))
            settings = Path(store["profiles"]["go"]["config_dir"]) / "settings.json"
            self.assertTrue(settings.is_file())
        text = out.getvalue()
        self.assertEqual(store["profiles"]["go"]["provider"], "opencode-go")
        self.assertNotIn("oc_sk_test_ABCDEFGH", text)        # the key is never printed
        self.assertIn('"relive-relay"', text)
        write.assert_not_called()                             # "other" writes nothing


class ServerEntry(unittest.TestCase):
    def test_installed_package_needs_no_pythonpath(self):
        with mock.patch.object(cli, "needs_pythonpath", return_value=False):
            entry = cli.server_entry("go")
        self.assertNotIn("PYTHONPATH", entry["env"])
        self.assertEqual(entry["args"], ["-m", "relive_relay", "serve"])

    def test_source_tree_gets_pythonpath(self):
        with mock.patch.object(cli, "needs_pythonpath", return_value=True):
            self.assertIn("PYTHONPATH", cli.server_entry()["env"])

    def test_claude_code_command_has_no_key(self):
        argv = cli.claude_code_command("relive-relay", cli.server_entry("go"))
        self.assertEqual(argv[:6], ["claude", "mcp", "add", "relive-relay", "--scope", "user"])
        self.assertIn("RELIVE_RELAY_PROFILE=go", argv)
        self.assertFalse(any("KEY" in a or "TOKEN" in a for a in argv))


if __name__ == "__main__":
    unittest.main()


class FormerNameStillWorks(unittest.TestCase):
    """Installs made under the project's former name keep their settings."""

    def _clean_env(self, **extra):
        names = [k for k in os.environ if k.startswith(("RELIVE_RELAY_", "CLAUDE_GATEWAY_"))]
        return mock.patch.dict(os.environ, {**{k: "" for k in names}, **extra})

    def test_new_env_name_wins_over_legacy(self):
        with self._clean_env(RELIVE_RELAY_PROFILE="new", CLAUDE_GATEWAY_PROFILE="old"):
            self.assertEqual(config.env("PROFILE"), "new")

    def test_legacy_env_name_is_read(self):
        with self._clean_env(CLAUDE_GATEWAY_PROFILE="old"):
            self.assertEqual(config.env("PROFILE"), "old")
        with self._clean_env():
            self.assertEqual(config.env("RUN_LOG", "1"), "1")

    def test_legacy_data_folder_is_used_only_when_alone(self):
        with tempfile.TemporaryDirectory() as tmp, self._clean_env(), \
                mock.patch.object(compat, "data_home", lambda app: Path(tmp) / app):
            self.assertEqual(config.home(), Path(tmp) / "relive-relay")
            (Path(tmp) / config.LEGACY_APP).mkdir()
            self.assertEqual(config.home(), Path(tmp) / config.LEGACY_APP)
            (Path(tmp) / "relive-relay").mkdir()
            self.assertEqual(config.home(), Path(tmp) / "relive-relay")
