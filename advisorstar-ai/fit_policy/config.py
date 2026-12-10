import os
from pathlib import Path
from dotenv import load_dotenv
from langgraph.checkpoint.memory import MemorySaver

_THIS_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _THIS_DIR.parent

load_dotenv(_BACKEND_DIR / ".env")
load_dotenv()

if (_BACKEND_DIR / "knowledge").exists():
    KNOWLEDGE_DIR = _BACKEND_DIR / "knowledge"
elif (Path.cwd() / "knowledge").exists():
    KNOWLEDGE_DIR = Path.cwd() / "knowledge"
elif (Path.cwd() / "backend" / "knowledge").exists():
    KNOWLEDGE_DIR = Path.cwd() / "backend" / "knowledge"
else:
    raise FileNotFoundError("Could not locate backend/knowledge directory.")


NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

_NVIDIA_TASK_MODELS = {
    "default": ("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct"),
    "general": ("NVIDIA_GENERAL_MODEL", "meta/llama-3.3-70b-instruct"),
    "extract": ("NVIDIA_EXTRACT_MODEL", "meta/llama-3.1-8b-instruct"),
    "explain": ("NVIDIA_EXPLAIN_MODEL", "meta/llama-3.3-70b-instruct"),
}


_RETIRED_MODELS = {
    "nvidia/llama-3.1-nemotron-nano-8b-v1",
}


def get_llm(task: str = "default"):
    nvidia_key = os.getenv("NVIDIA_API_KEY")
    if nvidia_key:
        from langchain_openai import ChatOpenAI
        env_var, default_model = _NVIDIA_TASK_MODELS.get(task, _NVIDIA_TASK_MODELS["default"])
        model_name = os.getenv(env_var) or os.getenv("NVIDIA_MODEL") or default_model
        if model_name in _RETIRED_MODELS:
            model_name = "nvidia/nemotron-3.5-super-vl-120b-a12b"
        return ChatOpenAI(
            model=model_name,
            api_key=nvidia_key,
            base_url=NVIDIA_BASE_URL,
            temperature=0,
            max_retries=1,
            timeout=25,
        )

    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if provider == "openai" and os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), temperature=0)
    if os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"):
        from langchain_google_genai import ChatGoogleGenerativeAI
        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        return ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            google_api_key=api_key,
            temperature=0,
            max_retries=1,
        )
    if os.getenv("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"), temperature=0)
    raise RuntimeError(
        "No LLM API key configured. Set NVIDIA_API_KEY (or GOOGLE_API_KEY / OPENAI_API_KEY) in backend/.env."
    )


def get_llm_candidates(task: str = "default"):
    """Return primary LLM for the task plus backup models for transient 503/404 spikes."""
    primary = get_llm(task=task)
    candidates = [primary]

    nvidia_key = os.getenv("NVIDIA_API_KEY")
    if nvidia_key:
        from langchain_openai import ChatOpenAI
        backup_models = [
            os.getenv("NVIDIA_EXPLAIN_MODEL"),
            os.getenv("NVIDIA_GENERAL_MODEL"),
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "nvidia/nemotron-3-ultra-550b-a55b",
            "meta/llama-3.3-70b-instruct",
            "meta/llama-3.1-8b-instruct",
        ]
        seen = {primary.model_name}
        for m in backup_models:
            if m and m not in seen:
                seen.add(m)
                candidates.append(
                    ChatOpenAI(
                        model=m,
                        api_key=nvidia_key,
                        base_url=NVIDIA_BASE_URL,
                        temperature=0,
                        max_retries=1,
                        timeout=25,
                    )
                )
        return candidates

    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if api_key and type(primary).__name__ == "ChatGoogleGenerativeAI":
        from langchain_google_genai import ChatGoogleGenerativeAI
        for m in [
            "gemini-3.5-flash-lite",
            "gemini-3.5-flash",
            "gemini-flash-lite-latest",
            "gemini-flash-latest",
            "gemma-4-31b-it",
        ]:
            if m != primary.model:
                candidates.append(
                    ChatGoogleGenerativeAI(model=m, google_api_key=api_key, temperature=0, max_retries=1)
                )
    return candidates


def invoke_llm(messages, schema=None, task: str = "default"):
    """Invoke task-specific LLM (or structured output) with automatic fallback on transient errors."""
    last_exc = None
    is_nvidia = bool(os.getenv("NVIDIA_API_KEY"))
    for model in get_llm_candidates(task=task):
        if schema is not None:
            runnable = (
                model.with_structured_output(schema, method="function_calling")
                if is_nvidia
                else model.with_structured_output(schema)
            )
        else:
            runnable = model
        try:
            return runnable.invoke(messages)
        except Exception as exc:
            last_exc = exc
            msg = str(exc).lower()
            if any(k in msg for k in ("503", "unavailable", "overloaded", "high demand", "404", "not_found", "410", "gone", "timeout", "timed out")):
                continue
            raise
    raise last_exc


LLM = get_llm()


def get_checkpointer():
    use_postgres = os.getenv("USE_POSTGRES", "false").lower() == "true"
    postgres_uri = os.getenv("POSTGRES_URI")
    if use_postgres and postgres_uri:
        from langgraph.checkpoint.postgres import PostgresSaver
        cm = PostgresSaver.from_conn_string(postgres_uri)
        saver = cm.__enter__()
        saver.setup()
        return saver
    return MemorySaver()
