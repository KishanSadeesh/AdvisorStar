"""Embedding client factory for pgvector semantic RAG."""

from __future__ import annotations

import logging
import os

from langchain_core.embeddings import Embeddings

logger = logging.getLogger(__name__)


def get_embeddings_client() -> tuple[Embeddings, int]:
    """Return (embeddings_client, embedding_dimension) using configured provider.

    Priority:
      1. Explicit EMBEDDING_PROVIDER env var ('openai', 'google', 'nvidia')
      2. OPENAI_API_KEY (text-embedding-3-small, 1536 dims)
      3. GOOGLE_API_KEY / GEMINI_API_KEY (models/gemini-embedding-001, 768 dims)
      4. NVIDIA_API_KEY (nvidia/nv-embedqa-e5-v5, 1024 dims)
    """
    provider = os.getenv("EMBEDDING_PROVIDER", "").strip().lower()

    if provider == "openai" or (not provider and os.getenv("OPENAI_API_KEY")):
        api_key = os.getenv("OPENAI_API_KEY")
        if api_key:
            from langchain_openai import OpenAIEmbeddings

            model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
            dims = int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))
            logger.info("Using OpenAI embeddings model=%s dims=%d", model, dims)
            return OpenAIEmbeddings(model=model, api_key=api_key, dimensions=dims), dims

    if provider in ("google", "gemini") or (
        not provider and (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))
    ):
        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if api_key:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings

            model = os.getenv("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001")
            dims = int(os.getenv("EMBEDDING_DIMENSIONS", "768"))
            logger.info("Using Google embeddings model=%s dims=%d", model, dims)
            return (
                GoogleGenerativeAIEmbeddings(
                    model=model,
                    google_api_key=api_key,
                    output_dimensionality=dims,
                ),
                dims,
            )

    if provider == "nvidia" or (not provider and os.getenv("NVIDIA_API_KEY")):
        api_key = os.getenv("NVIDIA_API_KEY")
        if api_key:
            from langchain_openai import OpenAIEmbeddings

            model = os.getenv("NVIDIA_EMBEDDING_MODEL", "nvidia/nv-embedqa-e5-v5")
            base_url = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
            dims = int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))
            logger.info("Using NVIDIA embeddings model=%s dims=%d", model, dims)
            return OpenAIEmbeddings(model=model, api_key=api_key, base_url=base_url), dims

    raise RuntimeError(
        "No embedding API key configured. Set OPENAI_API_KEY, GOOGLE_API_KEY, or NVIDIA_API_KEY in advisorstar-ai/.env."
    )
