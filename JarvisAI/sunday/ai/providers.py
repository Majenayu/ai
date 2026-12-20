"""Provider configuration and OpenAI-compatible chat-completion routing."""

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import time
from urllib.parse import urljoin

import requests


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
)


def _csv(value):
    return tuple(part.strip() for part in value.split(",") if part.strip())


@dataclass(frozen=True)
class Provider:
    name: str
    api_key: str
    endpoint: str
    models: tuple[str, ...]
    classifier_models: tuple[str, ...]
    requires_key: bool = True
    # Models used by the task planner; empty means "use the chat models".
    planner_models: tuple[str, ...] = ()

    def models_for(self, task: str) -> tuple[str, ...]:
        if task == "classifier":
            return self.classifier_models
        if task == "planner":
            return self.planner_models or self.models
        return self.models


class ProviderRouter:
    def __init__(self, providers, order, clock=time.monotonic, cooldown_cache_path=None):
        self.providers = {provider.name: provider for provider in providers}
        self.order = tuple(name.strip().lower() for name in order if name.strip())
        self.clock = clock
        self.cooldown_cache_path = Path(cooldown_cache_path) if cooldown_cache_path else None
        self.cooldowns = {}
        self._load_cooldowns()

    def _load_cooldowns(self):
        if self.cooldown_cache_path is None or not self.cooldown_cache_path.is_file():
            return
        try:
            data = json.loads(self.cooldown_cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        wall_now = time.time()
        mono_now = self.clock()
        for name, until_wall in data.items():
            if isinstance(name, str) and isinstance(until_wall, (int, float)):
                remaining = float(until_wall) - wall_now
                if remaining > 0:
                    self.cooldowns[name] = mono_now + remaining

    def _save_cooldowns(self):
        if self.cooldown_cache_path is None:
            return
        wall_now = time.time()
        mono_now = self.clock()
        active = {
            name: wall_now + (until_mono - mono_now)
            for name, until_mono in self.cooldowns.items()
            if until_mono > mono_now
        }
        try:
            self.cooldown_cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cooldown_cache_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(active, indent=2), encoding="utf-8")
            os.replace(tmp, self.cooldown_cache_path)
        except OSError:
            pass

    @classmethod
    def from_env(cls, environ=None):
        base_dir = Path(__file__).resolve().parents[2]
        if environ is None:
            from sunday.config import SundayConfig

            env = SundayConfig.load(base_dir).environ
            cache_path = base_dir / "provider_cooldowns.json"
        else:
            env = environ
            cache_path = None
        groq_models = _csv(env.get("GROQ_MODELS", ""))
        gemini_models = _csv(env.get("GEMINI_MODELS", "gemini-3.5-flash-lite"))
        openrouter_models = _csv(
            env.get(
                "OPENROUTER_MODELS",
                "openrouter/free,google/gemma-4-26b-a4b-it:free",
            )
        )
        ollama_host = env.get("OLLAMA_HOST", "http://127.0.0.1:11434").strip()
        ollama_models = _csv(env.get("OLLAMA_MODEL", ""))
        ollama_endpoint = f"{ollama_host.rstrip('/')}/v1/chat/completions"
        providers = (
            Provider(
                "groq",
                env.get("GROQ_API_KEY", "").strip(),
                GROQ_URL,
                groq_models,
                _csv(env.get("GROQ_CLASSIFIER_MODELS", "")) or groq_models,
                planner_models=_csv(env.get("GROQ_PLANNER_MODELS", "")),
            ),
            Provider(
                "gemini",
                env.get("GEMINI_API_KEY", "").strip(),
                GEMINI_URL,
                gemini_models,
                _csv(env.get("GEMINI_CLASSIFIER_MODELS", "")) or gemini_models,
                planner_models=_csv(env.get("GEMINI_PLANNER_MODELS", "")),
            ),
            Provider(
                "openrouter",
                env.get("OPENROUTER_API_KEY", "").strip(),
                OPENROUTER_URL,
                openrouter_models,
                _csv(env.get("OPENROUTER_CLASSIFIER_MODELS", "")) or openrouter_models,
                planner_models=_csv(env.get("OPENROUTER_PLANNER_MODELS", "")),
            ),
            Provider(
                "ollama",
                "",
                ollama_endpoint,
                ollama_models,
                ollama_models,
                requires_key=False,
                planner_models=_csv(env.get("OLLAMA_PLANNER_MODEL", "")),
            ),
        )
        order = list(_csv(env.get("PROVIDER_ORDER", "groq,gemini,openrouter")))
        if ollama_models and "ollama" not in [item.lower() for item in order]:
            order.append("ollama")
        return cls(providers, order, cooldown_cache_path=cache_path)

    def candidates(self, task="chat", preference=None):
        """Return configured, keyed, non-cooled provider/model pairs in order."""
        if preference:
            selected = []
            models_by_provider = {
                name: set(provider.models_for(task))
                for name, provider in self.providers.items()
            }
            for selection in preference:
                if not isinstance(selection, str) or "/" not in selection:
                    continue
                name, model = selection.split("/", 1)
                provider = self.providers.get(name.casefold())
                if (
                    provider is not None
                    and (not provider.requires_key or provider.api_key)
                    and model in models_by_provider[name.casefold()]
                    and self.cooldowns.get(name.casefold(), 0) <= self.clock()
                    and (provider, model) not in selected
                ):
                    selected.append((provider, model))
            if selected:
                yield from selected
                return
        for name in self.order:
            provider = self.providers.get(name)
            if provider is None or (provider.requires_key and not provider.api_key):
                continue
            if self.cooldowns.get(name, 0) > self.clock():
                continue
            for model in provider.models_for(task):
                yield provider, model

    def request(self, provider, model, payload, timeout):
        headers = {
            "Content-Type": "application/json",
        }
        if provider.api_key:
            headers["Authorization"] = f"Bearer {provider.api_key}"
        if provider.name == "openrouter":
            headers.update({
                "HTTP-Referer": "https://github.com/Majenayu/ai",
                "X-Title": "Sunday Assistant",
            })
        response = requests.post(
            provider.endpoint,
            headers=headers,
            json={**payload, "model": model},
            timeout=timeout,
        )
        if response.status_code == 429:
            self.cooldowns[provider.name] = self.clock() + self._retry_after(
                response.headers
            )
            self._save_cooldowns()
        return response

    @staticmethod
    def _retry_after(headers):
        value = headers.get("Retry-After") or headers.get("retry-after")
        if not value:
            return 60.0
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            try:
                retry_time = parsedate_to_datetime(value)
                if retry_time.tzinfo is None:
                    retry_time = retry_time.replace(tzinfo=timezone.utc)
                return max(
                    0.0,
                    (retry_time - datetime.now(timezone.utc)).total_seconds(),
                )
            except (TypeError, ValueError, OverflowError):
                return 60.0

    def cooling_down_names(self):
        now = self.clock()
        return tuple(
            name
            for name in self.configured_provider_names()
            if self.cooldowns.get(name, 0) > now
        )

    def active_provider_names(self):
        return tuple(
            provider.name
            for provider, _ in self.candidates()
        )

    def configured_provider_names(self):
        return tuple(
            name
            for name in self.order
            if (provider := self.providers.get(name)) is not None
            and (provider.api_key or (not provider.requires_key and bool(provider.models)))
        )


def list_live_models(provider_name, api_key, timeout=3.0):
    """Fetch the account-visible model IDs from a provider's official endpoint."""
    roots = {
        "groq": "https://api.groq.com/openai/v1/",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "openrouter": "https://openrouter.ai/api/v1/",
    }
    if provider_name not in roots:
        raise ValueError(f"Unknown provider: {provider_name}")
    response = requests.get(
        urljoin(roots[provider_name], "models"),
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=timeout,
    )
    response.raise_for_status()
    return tuple(
        item["id"]
        for item in response.json().get("data", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    )


if __name__ == "__main__":
    router = ProviderRouter.from_env()
    for name in router.order:
        provider = router.providers.get(name)
        if provider is None or not provider.api_key:
            print(f"{name}: skipped (no API key configured)")
            continue
        try:
            model_ids = list_live_models(name, provider.api_key)
            print(f"{name}: " + ", ".join(model_ids))
        except requests.exceptions.RequestException as error:
            print(f"{name}: model list unavailable ({error})")
