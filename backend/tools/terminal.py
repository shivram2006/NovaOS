"""Allowlisted terminal runner with argument validation, timeout, and output cap (Part G1).

No general shell (`shell=False`) is ever exposed to agents.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

from backend.core.errors import NovaOSError

ALLOWED_COMMANDS: dict[str, set[str]] = {
    "git": {"status", "log", "diff", "--version"},
    "python": {"--version"},
    "node": {"--version"},
    "ffmpeg": {"-version"},
}

_FORBIDDEN_TOKENS = ("&&", "||", ";", "|", "`", "$(", ">", "<", "\n", "\r")


class CommandBlockedError(NovaOSError):
    """Raised when an agent attempts a command or argument outside the allowlist."""


@dataclass(frozen=True)
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    truncated: bool


def run_allowlisted_command(
    program: str,
    args: list[str],
    *,
    timeout_seconds: float = 10.0,
    max_output_bytes: int = 32_000,
) -> CommandResult:
    """Execute an allowlisted binary with `shell=False`, timeout, and output truncation."""
    prog = program.strip().lower()
    if prog not in ALLOWED_COMMANDS:
        raise CommandBlockedError(f"Command '{program}' is not in the agent allowlist.")

    allowed_sub = ALLOWED_COMMANDS[prog]
    if not args or args[0] not in allowed_sub:
        raise CommandBlockedError(
            f"Subcommand '{args[0] if args else ''}' is not allowed for '{prog}'."
        )
    for arg in args:
        if any(tok in arg for tok in _FORBIDDEN_TOKENS):
            raise CommandBlockedError(f"Forbidden shell metacharacter detected in argument: {arg}")

    proc = subprocess.run(  # noqa: S603 - strict allowlist with shell=False
        [prog, *args],
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        shell=False,
        check=False,
    )
    out = proc.stdout
    err = proc.stderr
    truncated = False
    if len(out) > max_output_bytes:
        out = out[:max_output_bytes]
        truncated = True
    if len(err) > max_output_bytes:
        err = err[:max_output_bytes]
        truncated = True
    return CommandResult(
        command=[prog, *args],
        returncode=proc.returncode,
        stdout=out,
        stderr=err,
        truncated=truncated,
    )
