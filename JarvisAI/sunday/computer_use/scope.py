"""Filesystem scope: allowed roots + hard credential-path denial.

Every path is fully resolved (symlinks and ``..`` collapsed) *before* the
checks, so traversal and symlink escapes cannot bypass the scope.  Credential
locations are denied even when they sit inside an allowed root.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Union


class ScopeError(PermissionError):
    """Raised when a path is outside scope or is a credential path."""


_DENIED_DIR_NAMES = {
    ".ssh", ".aws", ".gnupg", ".azure", ".kube", ".docker",
    "credentials", "secrets", ".password-store", "keychains",
    "user data", ".mozilla", "login keychain",
}
_RESERVED_NAMES = (
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
_DENIED_FILE_PATTERNS = (
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.keystore",
    "id_rsa*", "id_ed25519*", "id_ecdsa*", "id_dsa*",
    "*credentials*", "*secret*", "*.kdbx", ".netrc", ".npmrc", ".pypirc",
    "login data", "login data*", "cookies", "cookies*", "web data", "web data*",
    "logins.json", "key4.db", "key3.db", "cert9.db", "signons.sqlite",
    ".git-credentials", "auth.json", "*.ppk", "wallet.dat", "*passwd*",
    "credentials.json", "token.json", "*.keytab",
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
        """Resolve *path* (relative paths are taken against the first root).

        Windows tricks are rejected before resolution: UNC paths, drive-
        relative paths, alternate data streams (``file.txt:stream``),
        trailing dots/spaces, reserved device names and 8.3 short names.
        Backslashes are treated as separators on every platform so mixed
        slash traversal cannot slip past a non-Windows check.
        """
        raw = str(path)
        if raw != raw.rstrip(" .") and raw.strip() not in (".", ".."):
            raise ScopeError("trailing dots/spaces in path are not allowed")
        raw = raw.strip()
        if raw.startswith("\\\\") or raw.startswith("//"):
            raise ScopeError("UNC paths are not allowed")
        if re.match(r"^[A-Za-z]:(?![\\/])", raw):
            raise ScopeError("drive-relative paths are not allowed")
        drive = re.match(r"^([A-Za-z]):[\\/]", raw)
        if drive and not any(
            root.drive.lower().startswith(drive.group(1).lower())
            for root in self.allowed_roots
        ):
            raise ScopeError("path is on a drive outside the allowed roots")
        normalized = raw.replace("\\", "/")
        parts = [part for part in normalized.split("/") if part not in ("", ".")]
        for part in parts:
            if ":" in part and not re.match(r"^[A-Za-z]:$", part):
                raise ScopeError("alternate data streams are not allowed")
            if part != part.rstrip(". ") and part not in ("..",):
                raise ScopeError("trailing dots/spaces in path components are not allowed")
            stem = part.split(".")[0].upper()
            if stem in _RESERVED_NAMES:
                raise ScopeError(f"reserved device name not allowed: {part}")
            if re.search(r"~\d", part):
                raise ScopeError("8.3 short names are not allowed")
        candidate = Path(normalized).expanduser()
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
