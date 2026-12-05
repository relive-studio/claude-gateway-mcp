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

"""Redaction and run-log tests: a report must never carry a secret."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from claude_gateway_mcp import config, incident, redact


class Redaction(unittest.TestCase):
    def test_tokens_headers_and_emails_are_replaced(self):
        secret = "oc_sk_test_ABCDEFGH"
        text = (f"failed with {secret} under C:\\Users\\bob\\cfg for "
                "bob@example.com; Authorization: Bearer abc123456")
        out = redact.scrub(text, secret=secret)
        self.assertNotIn(secret, out)
        self.assertNotIn("bob", out)
        self.assertIn("<redacted", out)
        self.assertIn("<email>", out)

    def test_home_directory_becomes_tilde(self):
        out = redact.scrub(f"config at {Path.home() / 'cfg'}")
        self.assertTrue(out.startswith("config at ~"), out)

    def test_env_assignment_value_is_replaced(self):
        out = redact.scrub("ANTHROPIC_AUTH_TOKEN=oc_sk_test_ABCDEFGH")
        self.assertNotIn("oc_sk_test", out)
        self.assertIn("<redacted>", out)


class RunLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {
            "CLAUDE_GATEWAY_HOME": self.tmp.name,
            "CLAUDE_GATEWAY_RUN_LOG": "1",
        }, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _profile(self):
        return config.Profile(
            name="craft-go", provider="opencode-go",
            config_dir=Path(self.tmp.name) / "config",
            model="deepseek-v4.1-flash",
            base_url="https://g.example/v1/x?token=abc",
        )

    def test_record_and_report_are_redacted(self):
        p = self._profile()
        incident.record(p, "deepseek-v4.1-flash",
                        "https://g.example/v1/x?token=abc", "read", False,
                        1.25, "HTTP 429 sk-abcdef123456")
        incident.record(p, "deepseek-v4.1-flash",
                        "https://g.example/v1/x", "read", True, 2.0)
        text = incident.incident(p, "", incident.load())
        self.assertIn("known-good", text)
        self.assertIn("deepseek-v4.1-flash", text)
        self.assertNotIn("sk-abcdef123456", text)
        self.assertNotIn("token=abc", text)
        self.assertNotIn(str(Path.home()), text)

    def test_card_marks_unrun_modes_untested(self):
        p = self._profile()
        incident.record(p, p.model, "https://g.example", "read", True, 1.0)
        with mock.patch.object(incident.catalog, "for_profile",
                               return_value=([], [])):
            text = incident.card(p, incident.load())
        self.assertIn("read: ok", text)
        self.assertIn("edit: untested", text)

    def test_run_log_is_capped(self):
        p = self._profile()
        for _ in range(incident.MAX_RUNS + 10):
            incident.record(p, "m", "https://g", "none", True, 0.1)
        self.assertEqual(len(incident.load()), incident.MAX_RUNS)

    def test_run_log_can_be_disabled(self):
        p = self._profile()
        with mock.patch.dict(os.environ, {"CLAUDE_GATEWAY_RUN_LOG": "0"}):
            incident.record(p, "m", "https://g", "none", True, 0.1)
        self.assertEqual(incident.load(), [])

    def test_netloc_keeps_only_the_host(self):
        self.assertEqual(incident.netloc("https://opencode.ai/a?b=1#c"),
                         "opencode.ai")
