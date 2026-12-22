"""Configuration and model initialization for QuickBasket Support Copilot."""

import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter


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


if __name__ == "__main__":
    try:
        chat_model = get_model()
        reply = chat_model.invoke("Reply with 'QuickBasket config OK.' and nothing else.")
        print(reply.content)
    except Exception as exc:
        raise SystemExit(f"Config check failed: {exc}") from exc
