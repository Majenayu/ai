"""Filesystem scope: allowed roots + hard credential-path denial.

Every path is fully resolved (symlinks and ``..`` collapsed) *before* the
checks, so traversal and symlink escapes cannot bypass the scope.  Credential
locations are denied even when they sit inside an allowed root.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Union


class ScopeError(PermissionError):
    """Raised when a path is outside scope or is a credential path."""


_DENIED_DIR_NAMES = {
    ".ssh", ".aws", ".gnupg", ".azure", ".kube", ".docker",
    "credentials", "secrets", ".password-store", "keychains",
}
_DENIED_FILE_PATTERNS = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.keystore",
    "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*",
    "*credentials*", "*secret*", "*.kdbx", ".netrc", ".npmrc", ".pypirc",
    "login data", "cookies", "web data",  # browser credential stores
)


@dataclass(frozen=True)
class ScopeConfig:
    allowed_roots: tuple[Path, ...]
    extra_denied_patterns: tuple[str, ...] = ()

    def __init__(
        self,
        allowed_roots: Iterable[Union[str, Path]],
        extra_denied_patterns: Iterable[str] = (),
    ) -> None:
        roots = tuple(Path(r).expanduser().resolve() for r in allowed_roots)
        if not roots:
            raise ValueError("at least one allowed root is required")
        object.__setattr__(self, "allowed_roots", roots)
        object.__setattr__(self, "extra_denied_patterns", tuple(extra_denied_patterns))

    def resolve(self, path: Union[str, Path]) -> Path:
        """Resolve *path* (relative paths are taken against the first root)."""
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.allowed_roots[0] / candidate
        return candidate.resolve()

    def is_credential_path(self, resolved: Path) -> bool:
        parts_lower = [p.lower() for p in resolved.parts]
        if any(part in _DENIED_DIR_NAMES for part in parts_lower):
            return True
        name = resolved.name.lower()
        patterns = _DENIED_FILE_PATTERNS + tuple(
            p.lower() for p in self.extra_denied_patterns)
        return any(fnmatch.fnmatch(name, pat) for pat in patterns)

    def check(self, path: Union[str, Path]) -> Path:
        """Return the resolved path, or raise :class:`ScopeError`."""
        resolved = self.resolve(path)
        if self.is_credential_path(resolved):
            raise ScopeError(f"credential/secret path denied: {resolved.name}")
        for root in self.allowed_roots:
            if resolved == root or root in resolved.parents:
                return resolved
        raise ScopeError(f"path outside allowed roots: {resolved}")

    def is_allowed(self, path: Union[str, Path]) -> bool:
        try:
            self.check(path)
        except ScopeError:
            return False
        return True
