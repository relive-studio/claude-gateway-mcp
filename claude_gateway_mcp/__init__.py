"""claude-gateway-mcp: a second Claude Code, on someone else's models.

Claude Desktop (or any MCP client) delegates a turn to a *separate* Claude Code
install pointed at an Anthropic-compatible gateway. Claude Desktop keeps its own
Anthropic subscription; only the delegated turn runs on the gateway.
"""

__version__ = "0.1.0"

__all__ = ["__version__"]
