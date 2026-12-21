"""Developer toolset: read-only git inspection freely, patch/commit only
with an approval callback.  All git invocations use argument lists."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Optional, Sequence, Union

from .scope import ScopeConfig

ApprovalCallback = Callable[[str, dict[str, Any]], bool]


class GitTool:
    def __init__(
        self,
        repo_path: Union[str, Path],
        scope: ScopeConfig,
        approval: Optional[ApprovalCallback] = None,
        *,
        timeout: float = 30.0,
    ) -> None:
        self.repo = scope.check(repo_path)
        self.scope = scope
        self.approval = approval
        self.timeout = timeout

    def _git(self, args: Sequence[str], *, input_text: Optional[str] = None) -> str:
        if shutil.which("git") is None:
            raise RuntimeError("git executable not found on PATH")
        completed = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            shell=False, capture_output=True, text=True,
            timeout=self.timeout, input=input_text,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"git {' '.join(args)} failed: {completed.stderr.strip()}")
        return completed.stdout

    def _approve(self, action: str, details: dict[str, Any]) -> None:
        if self.approval is None or not self.approval(action, details):
            raise PermissionError(f"git action not approved: {action}")

    # -- read-only -------------------------------------------------------------
    def status(self) -> str:
        return self._git(["status", "--porcelain=v1", "--branch"])

    def diff(self, *, staged: bool = False) -> str:
        args = ["diff", "--no-color"]
        if staged:
            args.append("--cached")
        return self._git(args)

    def recent_log(self, count: int = 5) -> str:
        return self._git(["log", "--oneline", "-n", str(max(1, min(count, 50)))])

    # -- approval-gated writes ----------------------------------------------------
    def apply_patch(self, patch_text: str) -> str:
        """Validate with ``git apply --check`` first, then apply on approval."""
        if not patch_text.strip():
            raise ValueError("patch text is empty")
        self._git(["apply", "--check", "-"], input_text=patch_text)
        self._approve("git_apply_patch", {"repo": str(self.repo),
                                          "bytes": len(patch_text.encode())})
        self._git(["apply", "-"], input_text=patch_text)
        return self.status()

    def commit(self, message: str, paths: Sequence[Union[str, Path]]) -> str:
        if not message.strip():
            raise ValueError("commit message must not be empty")
        if not paths:
            raise ValueError("explicit paths are required; refusing to stage everything")
        checked = [self.scope.check(p) for p in paths]
        relative = [str(p.relative_to(self.repo)) for p in checked]
        self._approve("git_commit", {"repo": str(self.repo), "message": message,
                                     "paths": relative})
        self._git(["add", "--", *relative])
        return self._git(["commit", "-m", message, "--", *relative])
