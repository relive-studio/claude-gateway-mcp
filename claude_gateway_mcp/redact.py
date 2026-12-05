"""Scrub anything a user might not want to share.

Nothing here uploads: it only turns text into something safe to paste into an
issue. The rules are deliberately blunt — a token-like string, a bearer header,
an email, a home directory and the live key all become placeholders.
"""
from __future__ import annotations

import re
from pathlib import Path

# Token-shaped strings from the gateways this tool knows about. Deliberately
# short and anchored so an ordinary word never becomes "<redacted>".
_TOKEN = re.compile(r"\b(?:oc_sk_|sk-|fw_|fc-|pk_|api_|or-)[A-Za-z0-9_\-]{6,}")
_HEADER = re.compile(
    r"(?i)\b(bearer|x-api-key|authorization|anthropic_auth_token)\b\s*[:=]?\s*"
    r"(?:bearer\s+)?\S+"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_WIN_HOME = re.compile(r"(?i)([A-Za-z]:\\Users\\)[^\\\s\"']+")
_POSIX_HOME = re.compile(r"(/(?:home|Users)/)[^/\s\"'`]+")
_ENV_ASSIGN = re.compile(
    r"(?im)^(\s*(?:[A-Z_]*KEY|TOKEN|SECRET)[A-Z_]*\s*=\s*)\S+"
)


def scrub(text: str, secret: str = "", home: Path | None = None) -> str:
    """Return `text` with keys, tokens, emails and user names replaced."""
    if not text:
        return ""
    out = str(text)
    if secret:
        out = out.replace(secret, "<redacted-key>")
    for base in {str(home or Path.home()), str(Path.home())}:
        out = out.replace(base, "~")
        out = out.replace(base.replace("\\", "/"), "~")
    out = _WIN_HOME.sub(r"\1<user>", out)
    out = _POSIX_HOME.sub(r"\1<user>", out)
    out = _EMAIL.sub("<email>", out)
    out = _ENV_ASSIGN.sub(r"\1<redacted>", out)
    out = _TOKEN.sub("<redacted>", out)
    out = _HEADER.sub(r"\1 <redacted>", out)
    return out
