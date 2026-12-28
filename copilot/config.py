"""Settings, chat model, embeddings and Pinecone client for the copilot."""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pinecone import Pinecone


def staff_password() -> str:
    """Return the optional shared staff password, empty when disabled."""
    load_dotenv()
    return os.getenv("STAFF_PASSWORD", "").strip()


def _setting(name: str) -> str:
    """Read one setting from the environment (and .env) and fail clearly if empty."""
    load_dotenv()
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(
            f"Missing setting {name}. Copy .env.example to .env and set {name}."
        )
    return value


def _int_setting(name: str) -> int:
    """Read one setting as a positive whole number."""
    raw = _setting(name)
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a whole number, like 768.") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be greater than 0.")
    return value


def redact_secrets(text: str) -> str:
    """Replace configured API key values in text with [KEY] (L4, G18)."""
    for name in ("GOOGLE_API_KEY", "PINECONE_API_KEY", "GEMINI_API_KEY"):
        secret = os.getenv(name, "").strip()
        if secret:
            text = text.replace(secret, "[KEY]")
    return text


def _safe_error_text(exc: Exception) -> str:
    """Hide configured API keys from an error message printed by a check."""
    text = str(exc)
    for name in ("GOOGLE_API_KEY", "PINECONE_API_KEY"):
        secret = os.getenv(name, "").strip()
        if secret:
            text = text.replace(secret, "[hidden]")
    return text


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
            "MODEL must look like google_genai:<model-name> (see .env.example)."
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
        request_timeout=20,
    )


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Create the embedding model and dimension named in the settings."""
    api_key = _setting("GOOGLE_API_KEY")
    model_name = _setting("EMBEDDING_MODEL")
    if model_name.startswith("fastembed:"):
        raise RuntimeError(
            "FastEmbed is the backup embedding model and is not installed. "
            "Use a Gemini embedding model in EMBEDDING_MODEL."
        )
    return GoogleGenerativeAIEmbeddings(
        model=model_name,
        api_key=api_key,
        output_dimensionality=_int_setting("EMBEDDING_DIM"),
        request_options={"timeout": 20},
    )


def get_vector_client() -> Pinecone:
    """Create a Pinecone client from the API key in the settings."""
    return Pinecone(api_key=_setting("PINECONE_API_KEY"))


def _check_rag() -> int:
    """Check one embedding call and the Pinecone connection."""
    try:
        embeddings = get_embeddings()
        vector = embeddings.embed_query("QuickBasket help center check")
        client = get_vector_client()
        list(client.list_indexes())
        print(f"Embedding length: {len(vector)}")
        print("Pinecone OK")
    except Exception as exc:
        print(f"RAG check failed: {_safe_error_text(exc)}")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the model check, or the RAG check with the 'rag' argument."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        if args[0] == "rag":
            return _check_rag()
        print("Usage: python -m copilot.config [rag]")
        return 1
    try:
        model = get_model()
        reply = model.invoke("Say hello to the QuickBasket support team in one short sentence.")
        print(reply.text)
    except Exception as exc:
        print(f"Model check failed: {_safe_error_text(exc)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
