# Security policy

This tool handles gateway API keys and can run a second agent with file and
shell access, so security reports are welcome and taken seriously.

## Reporting a vulnerability

Please **do not open a public issue** for a vulnerability. Use GitHub's private
reporting instead: the repository's **Security** tab, then **Report a
vulnerability**. Only the maintainers can see it.

Useful details: the version (`claude-gateway-mcp --version`), the OS, the
gateway, and the smallest steps that show the problem. Never include a real
key; a placeholder is enough.

## What counts

For example:

- a key reaching argv, a log, an error message, `gateways.json`, a tool
  response or a report;
- a tool scope (`none`, `read`, `edit`) allowing more than it documents;
- the user's own `~/.claude` being read or written without a profile pointing
  there;
- anything that lets a model id, session id or prompt run a command.

Reports are handled on a best-effort basis; the software carries no warranty
(see the README's "Disclaimer and responsibility" and the [LICENSE](LICENSE)).
Problems in a gateway, a model provider, Claude Code, or another MCP server,
skill or plugin belong with that project.

## Supported versions

Only the latest release receives fixes while the project is at `0.x`.
