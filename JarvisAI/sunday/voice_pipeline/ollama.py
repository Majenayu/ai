"""Ollama (local LLM) configuration with a local-only guard.

In local-only mode the base URL must point at a loopback host; a config that
would send prompts to a remote machine is rejected at construction time,
before any request can be made.
"""

from __future__ import annotations

import ipaddress
import json
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Optional
from urllib.parse import urlparse


class LocalOnlyError(ValueError):
    """Raised when local-only mode would talk to a non-loopback host."""


_LOOPBACK_NAMES = {"localhost", "ip6-localhost"}


def is_loopback_host(host: str) -> bool:
    if host.lower() in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True)
class OllamaConfig:
    model: str
    base_url: str = "http://127.0.0.1:11434"
    local_only: bool = True
    timeout: float = 60.0
    temperature: float = 0.7

    def __post_init__(self) -> None:
        if not self.model.strip():
            raise ValueError("model must not be empty")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(f"invalid Ollama base_url: {self.base_url!r}")
        if self.local_only and not is_loopback_host(parsed.hostname):
            raise LocalOnlyError(
                f"local-only mode refuses non-loopback Ollama host "
                f"{parsed.hostname!r}; disable local_only explicitly to allow it")

    @property
    def host(self) -> str:
        return urlparse(self.base_url).hostname or ""

    def chat_payload(self, messages: list[dict[str, str]], *, stream: bool = False) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "options": {"temperature": self.temperature},
        }

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        opener: Optional[Callable[..., object]] = None,
    ) -> str:
        """POST /api/chat and return the reply text (opener injectable)."""
        body = json.dumps(self.chat_payload(messages)).encode("utf-8")
        request = urllib.request.Request(
            self.base_url.rstrip("/") + "/api/chat", data=body,
            headers={"Content-Type": "application/json"}, method="POST")
        open_fn = opener or urllib.request.urlopen
        with open_fn(request, timeout=self.timeout) as response:  # type: ignore[operator]
            payload = json.loads(response.read().decode("utf-8"))
        return str(payload.get("message", {}).get("content", ""))

    def health_check(
        self, *, opener: Optional[Callable[..., object]] = None
    ) -> bool:
        request = urllib.request.Request(self.base_url.rstrip("/") + "/api/tags")
        open_fn = opener or urllib.request.urlopen
        try:
            with open_fn(request, timeout=min(self.timeout, 5.0)) as response:  # type: ignore[operator]
                return int(getattr(response, "status", 200) or 200) == 200
        except OSError:
            return False
