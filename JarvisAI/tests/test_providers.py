import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from providers import ProviderRouter, list_live_models


class ProviderRouterTests(unittest.TestCase):
    def test_provider_order_skips_missing_keys_and_uses_task_models(self):
        router = ProviderRouter.from_env({
            "PROVIDER_ORDER": "gemini,groq,openrouter",
            "GEMINI_API_KEY": "",
            "GEMINI_MODELS": "gemini-chat",
            "GEMINI_CLASSIFIER_MODELS": "gemini-fast",
            "GROQ_API_KEY": "groq-key",
            "GROQ_MODELS": "groq-chat,groq-chat-backup",
            "GROQ_CLASSIFIER_MODELS": "groq-fast",
            "OPENROUTER_API_KEY": "router-key",
            "OPENROUTER_MODELS": "router-chat",
        })

        chat = [(provider.name, model) for provider, model in router.candidates()]
        classifier = [
            (provider.name, model)
            for provider, model in router.candidates("classifier")
        ]

        self.assertEqual(
            chat,
            [
                ("groq", "groq-chat"),
                ("groq", "groq-chat-backup"),
                ("openrouter", "router-chat"),
            ],
        )
        self.assertEqual(
            classifier,
            [("groq", "groq-fast"), ("openrouter", "router-chat")],
        )

    def test_agent_model_preferences_override_chain_and_fall_back_when_unavailable(self):
        router = ProviderRouter.from_env({
            "PROVIDER_ORDER": "groq,openrouter",
            "GROQ_API_KEY": "groq-key",
            "GROQ_MODELS": "groq-chat",
            "GROQ_CLASSIFIER_MODELS": "groq-fast",
            "OPENROUTER_API_KEY": "router-key",
            "OPENROUTER_MODELS": "router-chat",
        })

        preferred = [
            (provider.name, model)
            for provider, model in router.candidates(
                "chat", preference=["openrouter/router-chat"]
            )
        ]
        fallback = [
            (provider.name, model)
            for provider, model in router.candidates(
                "chat", preference=["groq/removed-model"]
            )
        ]

        self.assertEqual(preferred, [("openrouter", "router-chat")])
        self.assertEqual(
            fallback,
            [("groq", "groq-chat"), ("openrouter", "router-chat")],
        )

    def test_429_cools_provider_for_retry_after_and_does_not_log_key(self):
        now = [100.0]
        router = ProviderRouter.from_env({
            "PROVIDER_ORDER": "groq,openrouter",
            "GROQ_API_KEY": "do-not-log-this",
            "GROQ_MODELS": "groq-model",
            "OPENROUTER_API_KEY": "backup-key",
            "OPENROUTER_MODELS": "backup-model",
        })
        router.clock = lambda: now[0]
        rate_limited = Mock(status_code=429, headers={"retry-after": "45"})

        with patch("providers.requests.post", return_value=rate_limited) as post:
            groq, model = next(router.candidates())
            router.request(groq, model, {"messages": []}, timeout=1)
            available = [
                (provider.name, model)
                for provider, model in router.candidates()
            ]

        self.assertEqual(available, [("openrouter", "backup-model")])
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"],
            "Bearer do-not-log-this",
        )
        self.assertEqual(router.cooldowns["groq"], 145.0)

        now[0] = 146.0
        self.assertEqual(
            [provider.name for provider, _ in router.candidates()],
            ["groq", "openrouter"],
        )

    def test_live_model_listing_uses_official_endpoint(self):
        response = Mock()
        response.json.return_value = {"data": [{"id": "available-model"}]}

        with patch("providers.requests.get", return_value=response) as get:
            models = list_live_models("groq", "key-not-printed")

        self.assertEqual(models, ("available-model",))
        self.assertEqual(
            get.call_args.args[0],
            "https://api.groq.com/openai/v1/models",
        )
        self.assertEqual(
            get.call_args.kwargs["headers"]["Authorization"],
            "Bearer key-not-printed",
        )


if __name__ == "__main__":
    unittest.main()
