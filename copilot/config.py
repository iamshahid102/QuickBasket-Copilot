"""Settings and the chat model for the copilot."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter


def _setting(name: str) -> str:
    """Read one setting from the environment (and .env) and fail clearly if empty."""
    load_dotenv()
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(
            f"Missing setting {name}. Copy .env.example to .env and set {name}."
        )
    return value


def store_today() -> str:
    """Return the store's today date as text, like '2026-12-21'."""
    return _setting("STORE_TODAY")


def _requests_per_minute() -> float:
    """Read REQUESTS_PER_MINUTE as a positive number of requests."""
    load_dotenv()
    raw = os.getenv("REQUESTS_PER_MINUTE", "6").strip() or "6"
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError("REQUESTS_PER_MINUTE must be a number, like 6.") from exc
    if value <= 0:
        raise RuntimeError("REQUESTS_PER_MINUTE must be greater than 0.")
    return value


def get_model() -> BaseChatModel:
    """Create the chat model named in MODEL with retries and a rate limit."""
    api_key = _setting("GOOGLE_API_KEY")
    model_name = _setting("MODEL")
    if ":" not in model_name:
        raise RuntimeError(
            "MODEL must look like google_genai:gemini-3.1-flash-lite (see .env.example)."
        )
    rate_limiter = InMemoryRateLimiter(
        requests_per_second=_requests_per_minute() / 60,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )
    return init_chat_model(
        model_name,
        api_key=api_key,
        max_retries=3,
        rate_limiter=rate_limiter,
    )


def main() -> int:
    """Make one real call to the model and print its reply."""
    try:
        model = get_model()
        reply = model.invoke("Say hello to the QuickBasket support team in one short sentence.")
        print(reply.text)
    except Exception as exc:
        print(f"Model check failed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
