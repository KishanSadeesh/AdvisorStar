"""Configuration, LLM factory, and checkpointer for AdvisorStar 2.0 Agent."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langgraph.checkpoint.memory import MemorySaver

logger = logging.getLogger(__name__)

_BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BASE_DIR / ".env")
load_dotenv()

NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
SPRING_BOOT_BASE_URL = os.getenv("SPRING_BOOT_URL", "http://localhost:8080").rstrip("/")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "").strip()

AGENT_MAX_TOOL_CALLS = int(os.getenv("AGENT_MAX_TOOL_CALLS", "8"))
AGENT_MAX_ITERATIONS = int(os.getenv("AGENT_MAX_ITERATIONS", "12"))
HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "6.0"))

_RETIRED_MODELS = {
    "nvidia/llama-3.1-nemotron-nano-8b-v1",
    "nvidia/nemotron-3-ultra-550b-a55b",
    "meta/llama-3.3-70b-instruct",
}


def get_llm_candidates() -> list[Any]:
    """Return ordered list of tool-calling-compatible LLMs honoring existing env config."""
    candidates: list[Any] = []
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()

    if provider == "openai" and os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI

        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        candidates.append(ChatOpenAI(model=model, temperature=0, max_retries=1, timeout=30))
        return candidates

    nvidia_key = os.getenv("NVIDIA_API_KEY")
    if nvidia_key and provider not in ("google", "gemini"):
        from langchain_openai import ChatOpenAI

        model_list = [
            os.getenv("NVIDIA_AGENT_MODEL"),
            os.getenv("NVIDIA_GENERAL_MODEL"),
            os.getenv("NVIDIA_MODEL"),
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "meta/llama-3.1-8b-instruct",
        ]
        seen: set[str] = set()
        for m in model_list:
            if not m or m in _RETIRED_MODELS or m in seen:
                continue
            seen.add(m)
            candidates.append(
                ChatOpenAI(
                    model=m,
                    api_key=nvidia_key,
                    base_url=NVIDIA_BASE_URL,
                    temperature=0,
                    max_retries=1,
                    timeout=30,
                )
            )

    if os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI

        candidates.append(
            ChatOpenAI(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0,
                max_retries=1,
                timeout=30,
            )
        )

    google_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if google_key:
        from langchain_google_genai import ChatGoogleGenerativeAI

        seen_g: set[str] = set()
        for m in [
            os.getenv("GEMINI_MODEL"),
            "gemini-2.5-flash",
            "gemini-2.0-flash",
            "gemini-flash-latest",
        ]:
            if m and m not in seen_g:
                seen_g.add(m)
                candidates.append(
                    ChatGoogleGenerativeAI(
                        model=m,
                        google_api_key=google_key,
                        temperature=0,
                        max_retries=1,
                    )
                )

    if not candidates:
        raise RuntimeError(
            "No LLM API key configured. Set NVIDIA_API_KEY, OPENAI_API_KEY, or GOOGLE_API_KEY in advisorstar-ai/.env."
        )
    return candidates


def invoke_with_tools(messages: list[Any], tools: list[Any], llm_override: Any = None) -> Any:
    """Invoke LLM bound with tools, falling back cleanly across candidates on transient errors."""
    if llm_override is not None:
        return llm_override.bind_tools(tools).invoke(messages)

    last_exc: Exception | None = None
    for model in get_llm_candidates():
        try:
            bound = model.bind_tools(tools)
            return bound.invoke(messages)
        except Exception as exc:
            last_exc = exc
            msg = str(exc).lower()
            retryable = any(
                k in msg
                for k in (
                    "400",
                    "bad request",
                    "503",
                    "unavailable",
                    "overloaded",
                    "high demand",
                    "404",
                    "not_found",
                    "410",
                    "gone",
                    "timeout",
                    "timed out",
                    "429",
                    "rate limit",
                    "tool",
                    "function",
                    "quota",
                    "insufficient",
                    "401",
                )
            )
            model_name = getattr(model, "model_name", None) or getattr(model, "model", None) or "unknown"
            logger.warning(
                "LLM candidate %s (%s) failed (%s); retryable=%s",
                type(model).__name__,
                model_name,
                exc,
                retryable,
            )
            if retryable:
                continue
            raise
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No LLM candidates available.")


def get_checkpointer() -> tuple[Any, str]:
    """Return (checkpointer, backend_name).

    Uses PostgreSQL-backed PostgresSaver when USE_POSTGRES=true and POSTGRES_URI is reachable;
    automatically falls back to MemorySaver for local development.
    """
    use_postgres = os.getenv("USE_POSTGRES", "false").strip().lower() == "true"
    postgres_uri = (os.getenv("POSTGRES_URI") or "").strip()

    if use_postgres and postgres_uri:
        try:
            from langgraph.checkpoint.postgres import PostgresSaver

            cm = PostgresSaver.from_conn_string(postgres_uri)
            saver = cm.__enter__()
            saver.setup()
            logger.info("Using PostgreSQL checkpointer (PostgresSaver).")
            return saver, "postgres"
        except Exception as exc:
            logger.warning("PostgresSaver unavailable (%s); falling back to MemorySaver.", exc)

    logger.info("Using in-memory checkpointer (MemorySaver).")
    return MemorySaver(), "memory"
