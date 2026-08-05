"""Small terminal helpers for progress output that stays quiet when piped."""
from __future__ import annotations

import os
import sys

_COLORS = {
    "plan": "\033[36m",
    "round": "\033[35m",
    "search": "\033[34m",
    "read": "\033[90m",
    "reflect": "\033[33m",
    "write": "\033[32m",
}
_RESET = "\033[0m"
_LABEL = {
    "plan": "plan",
    "round": "----",
    "search": "search",
    "read": "read",
    "reflect": "think",
    "write": "write",
}


class Console:
    def __init__(self, *, quiet: bool = False, stream=sys.stderr):
        self.quiet = quiet
        self.stream = stream
        self.color = (
            not quiet
            and stream.isatty()
            and os.environ.get("NO_COLOR") is None
            and os.environ.get("TERM") != "dumb"
        )

    def event(self, kind: str, message: str) -> None:
        if self.quiet:
            return
        label = _LABEL.get(kind, kind)
        if self.color:
            tint = _COLORS.get(kind, "")
            self.stream.write(f"  {tint}{label:>6}{_RESET}  {message}\n")
        else:
            self.stream.write(f"  {label:>6}  {message}\n")
        self.stream.flush()

    def note(self, message: str) -> None:
        if not self.quiet:
            self.stream.write(message + "\n")
            self.stream.flush()
