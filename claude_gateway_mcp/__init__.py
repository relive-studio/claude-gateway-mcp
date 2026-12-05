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

"""claude-gateway-mcp: a second Claude Code, on someone else's models.

Claude Desktop (or any MCP client) delegates a turn to a *separate* Claude Code
install pointed at an Anthropic-compatible gateway. Claude Desktop keeps its own
Anthropic subscription; only the delegated turn runs on the gateway.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
