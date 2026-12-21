"""Phase 5: scoped, approval-gated computer use."""

from .commands import CommandResult, CommandRunner, CommandTemplate, default_templates
from .devtools import GitTool
from .documents import OptionalDependencyError, read_document
from .files import ApprovalDenied, FileEntry, FileService
from .scope import ScopeConfig, ScopeError
from .screen import capture_screenshot, ocr_image
from .web import UntrustedContent, fetch_url, wrap_untrusted

__all__ = [
    "ApprovalDenied", "CommandResult", "CommandRunner", "CommandTemplate",
    "FileEntry", "FileService", "GitTool", "OptionalDependencyError",
    "ScopeConfig", "ScopeError", "UntrustedContent", "capture_screenshot",
    "default_templates", "fetch_url", "ocr_image", "read_document",
    "wrap_untrusted",
]
