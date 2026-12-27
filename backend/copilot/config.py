"""Configuration and model initialization for QuickBasket Support Copilot."""

import os
import sys

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from pinecone import Pinecone


def store_today(load_env: bool = True) -> str:
    """Return the store's current date (STORE_TODAY) as an ISO date string."""
    if load_env:
        load_dotenv()
    today = os.getenv("STORE_TODAY", "").strip()
    if not today:
        raise RuntimeError("Missing STORE_TODAY in environment or .env.")
    return today


def get_model(load_env: bool = True) -> BaseChatModel:
    """Initialize and return the configured chat model with rate limiting and retries."""
    if load_env:
        load_dotenv()

    model_name = os.getenv("MODEL", "").strip()
    if not model_name:
        raise RuntimeError("Missing MODEL in environment or .env.")

    api_key = (
        os.getenv("GROQ_API_KEY", "").strip()
        or os.getenv("Groq_API_KEY", "").strip()
    )
    if not api_key:
        raise RuntimeError("Missing GROQ_API_KEY API key in environment or .env.")
    os.environ.setdefault("GROQ_API_KEY", api_key)

    rpm_raw = os.getenv("REQUESTS_PER_MINUTE", "6").strip()
    try:
        rpm = float(rpm_raw)
    except ValueError as exc:
        raise RuntimeError(f"Invalid REQUESTS_PER_MINUTE value: {rpm_raw!r}") from exc
    if rpm <= 0:
        raise RuntimeError("REQUESTS_PER_MINUTE must be greater than 0.")

    rate_limiter = InMemoryRateLimiter(
        requests_per_second=rpm / 60.0,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )

    kwargs: dict[str, object] = {
        "rate_limiter": rate_limiter,
        "max_retries": 3,
    }
    if ":" not in model_name:
        kwargs["model_provider"] = "groq"

    return init_chat_model(model_name, **kwargs)


def get_embeddings(load_env: bool = True) -> Embeddings:
    """Initialize and return the configured Gemini embeddings model (P3)."""
    if load_env:
        load_dotenv()

    model_name = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001").strip()
    if not model_name:
        raise RuntimeError("Missing EMBEDDING_MODEL in environment or .env.")

    dim_raw = os.getenv("EMBEDDING_DIM", "768").strip()
    try:
        dim = int(dim_raw)
    except ValueError as exc:
        raise RuntimeError(f"Invalid EMBEDDING_DIM value: {dim_raw!r}") from exc

    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GOOGLE_API_KEY in environment or .env.")

    return GoogleGenerativeAIEmbeddings(
        model=model_name,
        google_api_key=api_key,
        output_dimensionality=dim,
    )


def get_vector_client(load_env: bool = True) -> Pinecone:
    """Initialize and return the Pinecone vector client from environment settings (P3)."""
    if load_env:
        load_dotenv()

    api_key = os.getenv("PINECONE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing PINECONE_API_KEY in environment or .env.")

    return Pinecone(api_key=api_key)


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "rag":
            embeddings = get_embeddings()
            vec = embeddings.embed_query("QuickBasket delivery check")
            print(len(vec))
            client = get_vector_client()
            client.list_indexes()
            print("Pinecone OK")
        else:
            chat_model = get_model()
            reply = chat_model.invoke("Reply with 'QuickBasket config OK.' and nothing else.")
            print(reply.content)
    except Exception as exc:
        raise SystemExit(f"Config check failed: {exc}") from exc
