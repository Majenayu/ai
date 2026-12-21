"""Scoped file operations.  Reads are free inside scope; every write needs
an approval callback returning True.  With no callback, writes are denied."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Union

from .scope import ScopeConfig

ApprovalCallback = Callable[[str, dict[str, Any]], bool]

MAX_READ_BYTES = 2_000_000


class ApprovalDenied(PermissionError):
    """Raised when a write is not approved (or no approver is configured)."""


@dataclass(frozen=True)
class FileEntry:
    path: str
    name: str
    is_dir: bool
    size: int


class FileService:
    def __init__(
        self,
        scope: ScopeConfig,
        approval: Optional[ApprovalCallback] = None,
        *,
        max_read_bytes: int = MAX_READ_BYTES,
    ) -> None:
        self.scope = scope
        self.approval = approval
        self.max_read_bytes = max_read_bytes

    def _approve(self, action: str, details: dict[str, Any]) -> None:
        if self.approval is None or not self.approval(action, details):
            raise ApprovalDenied(f"write not approved: {action}")

    # -- reads ---------------------------------------------------------------
    def list_dir(self, path: Union[str, Path] = ".") -> list[FileEntry]:
        target = self.scope.check(path)
        if not target.is_dir():
            raise NotADirectoryError(target)
        entries = []
        for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if self.scope.is_credential_path(child.resolve()):
                continue  # never even surface credential files
            entries.append(FileEntry(
                path=str(child), name=child.name, is_dir=child.is_dir(),
                size=child.stat().st_size if child.is_file() else 0,
            ))
        return entries

    def search_files(
        self, query: str, *, root: Union[str, Path] = ".", content: bool = False,
        limit: int = 100,
    ) -> list[FileEntry]:
        """Find files by name substring, or by text content if requested."""
        base = self.scope.check(root)
        needle = query.lower()
        results: list[FileEntry] = []
        for child in base.rglob("*"):
            if len(results) >= limit:
                break
            if not child.is_file() or self.scope.is_credential_path(child.resolve()):
                continue
            matched = needle in child.name.lower()
            if not matched and content:
                try:
                    text = child.read_bytes()[: self.max_read_bytes].decode(
                        "utf-8", errors="ignore")
                except OSError:
                    continue
                matched = needle in text.lower()
            if matched:
                results.append(FileEntry(str(child), child.name, False, child.stat().st_size))
        return results

    def read_text(self, path: Union[str, Path]) -> str:
        target = self.scope.check(path)
        if not target.is_file():
            raise FileNotFoundError(target)
        data = target.read_bytes()
        if len(data) > self.max_read_bytes:
            raise ValueError(
                f"file too large to read ({len(data)} > {self.max_read_bytes} bytes)")
        return data.decode("utf-8", errors="replace")

    # -- writes (approval required) --------------------------------------------
    def create_file(
        self, path: Union[str, Path], content: str, *, overwrite: bool = False
    ) -> Path:
        target = self.scope.check(path)
        if target.exists() and not overwrite:
            raise FileExistsError(target)
        self._approve("create_file", {"path": str(target), "bytes": len(content.encode()),
                                      "overwrite": overwrite})
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        return target

    def edit_file(
        self, path: Union[str, Path], old: str, new: str, *, count: int = 1
    ) -> Path:
        """Replace *old* with *new*; fails unless it occurs (count<0 = all)."""
        target = self.scope.check(path)
        text = self.read_text(target)
        occurrences = text.count(old)
        if occurrences == 0:
            raise ValueError("text to replace not found")
        if count > 0 and occurrences < count:
            raise ValueError(f"only {occurrences} occurrence(s), expected {count}")
        self._approve("edit_file", {"path": str(target), "occurrences": occurrences})
        target.write_text(text.replace(old, new, -1 if count < 0 else count),
                          encoding="utf-8", newline="\n")
        return target

    def move(self, source: Union[str, Path], destination: Union[str, Path]) -> Path:
        src, dst = self.scope.check(source), self.scope.check(destination)
        if not src.exists():
            raise FileNotFoundError(src)
        if dst.exists():
            raise FileExistsError(dst)
        self._approve("move", {"source": str(src), "destination": str(dst)})
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return dst

    def copy(self, source: Union[str, Path], destination: Union[str, Path]) -> Path:
        src, dst = self.scope.check(source), self.scope.check(destination)
        if not src.is_file():
            raise FileNotFoundError(src)
        if dst.exists():
            raise FileExistsError(dst)
        self._approve("copy", {"source": str(src), "destination": str(dst)})
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        return dst
