"""Start the real MCP server over stdio and list its tools.

Offline: no key, no network, no gateway call. Skipped when the optional `mcp`
package is not installed, so the core suite still runs without it.
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
import sys
import unittest
from pathlib import Path

from claude_gateway_mcp import __version__

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = {
    "gateway_status", "gateway_models", "gateway_usage", "gateway_chat",
    "gateway_threads", "gateway_providers", "gateway_report",
}


@unittest.skipUnless(importlib.util.find_spec("mcp"), "mcp is not installed")
class StdioServer(unittest.TestCase):
    def test_lists_every_tool_and_reports_its_own_version(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        env = dict(os.environ, PYTHONPATH=str(ROOT), CLAUDE_GATEWAY_RUN_LOG="0")
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "claude_gateway_mcp", "serve"], env=env,
        )

        async def probe():
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    init = await session.initialize()
                    info = (getattr(init, "server_info", None)
                            or getattr(init, "serverInfo"))
                    tools = await session.list_tools()
                    listed = await session.call_tool("gateway_providers", {})
                    return info.version, {t.name for t in tools.tools}, listed

        version, names, listed = asyncio.run(asyncio.wait_for(probe(), 60))
        self.assertEqual(version, __version__)
        self.assertEqual(names, EXPECTED)
        self.assertIn("opencode-go", listed.content[0].text)


if __name__ == "__main__":
    unittest.main()
