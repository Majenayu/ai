"""Approved command templates: an allowlist, never a shell.

A template fixes the executable and argument shape; callers may only fill
named placeholders, and placeholder values are rejected if they contain shell
metacharacters, whitespace, or a leading dash (option injection).  Execution
always uses ``subprocess.run([...], shell=False)`` and requires approval.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional

ApprovalCallback = Callable[[str, dict[str, Any]], bool]

_SAFE_VALUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/\\:]*$")
_PLACEHOLDER = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


@dataclass(frozen=True)
class CommandTemplate:
    name: str
    argv: tuple[str, ...]  # may contain {placeholder} segments
    description: str = ""
    timeout: float = 30.0

    @property
    def placeholders(self) -> tuple[str, ...]:
        found: list[str] = []
        for arg in self.argv:
            found.extend(_PLACEHOLDER.findall(arg))
        return tuple(dict.fromkeys(found))

    def render(self, values: Mapping[str, str]) -> list[str]:
        missing = [p for p in self.placeholders if p not in values]
        if missing:
            raise ValueError(f"missing values for placeholders: {missing}")
        extra = [k for k in values if k not in self.placeholders]
        if extra:
            raise ValueError(f"unexpected values: {extra}")
        for key, value in values.items():
            if not _SAFE_VALUE.match(str(value)):
                raise ValueError(f"unsafe value for {key!r}: {value!r}")
        return [
            _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), arg)
            for arg in self.argv
        ]


@dataclass(frozen=True)
class CommandResult:
    template: str
    argv: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


class CommandRunner:
    def __init__(
        self,
        templates: Mapping[str, CommandTemplate],
        approval: Optional[ApprovalCallback] = None,
    ) -> None:
        self.templates = dict(templates)
        self.approval = approval

    def run(self, name: str, values: Optional[Mapping[str, str]] = None) -> CommandResult:
        if name not in self.templates:
            raise KeyError(f"command not in allowlist: {name!r}")
        template = self.templates[name]
        argv = template.render(values or {})
        if self.approval is None or not self.approval(
                "run_command", {"template": name, "argv": argv}):
            raise PermissionError(f"command not approved: {name}")
        completed = subprocess.run(
            argv, shell=False, capture_output=True, text=True,
            timeout=template.timeout,
        )
        return CommandResult(
            template=name, argv=tuple(argv), returncode=completed.returncode,
            stdout=completed.stdout, stderr=completed.stderr,
        )


def default_templates() -> dict[str, CommandTemplate]:
    """Small, read-only starter allowlist.  Extend deliberately, per template."""
    return {
        "python_version": CommandTemplate(
            "python_version", (sys.executable, "--version"),
            "Show the Python interpreter version"),
        "python_module_help": CommandTemplate(
            "python_module_help", (sys.executable, "-m", "{module}", "--help"),
            "Show --help for an installed Python module"),
    }
