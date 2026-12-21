"""Pure pgvector semantic RAG store (cosine similarity + metadata filtering).

No BM25, no hybrid retrieval. Uses PostgreSQL + pgvector (`<=>` cosine distance).
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from functools import lru_cache
from typing import Any, Optional

import psycopg
from pgvector.psycopg import register_vector

from .embeddings import get_embeddings_client

logger = logging.getLogger(__name__)

DEFAULT_TABLE = "policy_document_chunks"


class PgVectorUnavailableError(RuntimeError):
    """Raised when PostgreSQL or the pgvector extension is unavailable."""


class PgVectorRAGStore:
    """PostgreSQL + pgvector semantic retriever with strict metadata filtering."""

    def __init__(
        self,
        postgres_uri: Optional[str] = None,
        table_name: str = DEFAULT_TABLE,
        embeddings: Any = None,
        embedding_dim: Optional[int] = None,
        connect_timeout: int = 5,
    ):
        self.postgres_uri = (postgres_uri or os.getenv("POSTGRES_URI") or "").strip()
        self.table_name = table_name
        self.connect_timeout = connect_timeout
        self._embeddings = embeddings
        self._embedding_dim = embedding_dim

    def _ensure_embeddings(self) -> tuple[Any, int]:
        if self._embeddings is None or self._embedding_dim is None:
            self._embeddings, self._embedding_dim = get_embeddings_client()
        return self._embeddings, self._embedding_dim

    def _connect(self) -> psycopg.Connection:
        if not self.postgres_uri:
            raise PgVectorUnavailableError(
                "POSTGRES_URI is not configured. Set POSTGRES_URI in advisorstar-ai/.env to enable pgvector RAG."
            )
        try:
            conn = psycopg.connect(self.postgres_uri, connect_timeout=self.connect_timeout)
        except Exception as exc:
            raise PgVectorUnavailableError(f"Failed to connect to PostgreSQL for pgvector RAG: {exc}") from exc

        try:
            conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            row = conn.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'").fetchone()
            if not row:
                conn.close()
                raise PgVectorUnavailableError(
                    "The 'vector' (pgvector) extension is not installed/enabled in PostgreSQL. "
                    "Install pgvector for PostgreSQL 18 and run: CREATE EXTENSION IF NOT EXISTS vector;"
                )
            register_vector(conn)
            return conn
        except PgVectorUnavailableError:
            raise
        except Exception as exc:
            conn.close()
            raise PgVectorUnavailableError(f"pgvector initialization failed: {exc}") from exc

    def ensure_schema(self) -> None:
        """Create the pgvector extension, table, HNSW cosine index, and metadata indexes."""
        _, dim = self._ensure_embeddings()
        if not self.postgres_uri:
            raise PgVectorUnavailableError("POSTGRES_URI is not configured.")

        try:
            with psycopg.connect(self.postgres_uri, connect_timeout=self.connect_timeout) as conn:
                conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
                register_vector(conn)
                conn.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {self.table_name} (
                        id BIGSERIAL PRIMARY KEY,
                        chunk_hash TEXT UNIQUE NOT NULL,
                        policy_name TEXT NOT NULL,
                        source_file TEXT NOT NULL,
                        document_version TEXT NOT NULL,
                        page_number INT NOT NULL,
                        clause_ref TEXT,
                        category TEXT NOT NULL,
                        disease_tags TEXT[] NOT NULL DEFAULT '{{}}',
                        content TEXT NOT NULL,
                        metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                        embedding vector({int(dim)}) NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
                conn.execute(
                    f"""
                    CREATE INDEX IF NOT EXISTS idx_{self.table_name}_embedding_hnsw
                    ON {self.table_name}
                    USING hnsw (embedding vector_cosine_ops)
                    """
                )
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_{self.table_name}_policy ON {self.table_name} (policy_name)"
                )
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_{self.table_name}_category ON {self.table_name} (category)"
                )
                conn.execute(
                    f"CREATE INDEX IF NOT EXISTS idx_{self.table_name}_disease_tags ON {self.table_name} USING gin (disease_tags)"
                )
                conn.commit()
                logger.info("Ensured pgvector schema table=%s dim=%d", self.table_name, dim)
        except PgVectorUnavailableError:
            raise
        except Exception as exc:
            raise PgVectorUnavailableError(f"Could not initialize pgvector schema: {exc}") from exc

    def _embed_with_retry(self, embeddings: Any, texts: list[str], max_retries: int = 5) -> list[list[float]]:
        """Call embed_documents with backoff on HTTP 429 / RESOURCE_EXHAUSTED free-tier limits."""
        for attempt in range(max_retries + 1):
            try:
                return embeddings.embed_documents(texts)
            except Exception as exc:
                msg = str(exc)
                is_rate_limit = "429" in msg or "RESOURCE_EXHAUSTED" in msg or "rate limit" in msg.lower()
                if not is_rate_limit or attempt >= max_retries:
                    raise
                match = re.search(r"retry\s+in\s+(\d+(?:\.\d+)?)s", msg, re.IGNORECASE)
                delay = (float(match.group(1)) + 2.0) if match else 60.0
                logger.warning("Embedding rate limit hit; waiting %.1fs before retry %d/%d", delay, attempt + 1, max_retries)
                time.sleep(delay)
        raise RuntimeError("Unreachable retry loop exit")

    def upsert_chunks(self, records: list[dict[str, Any]], batch_size: int = 32, skip_existing: bool = True) -> int:
        """Embed and upsert document chunks idempotently by chunk_hash."""
        if not records:
            return 0
        embeddings, dim = self._ensure_embeddings()
        self.ensure_schema()

        inserted = 0
        with self._connect() as conn:
            if skip_existing:
                existing_hashes = {
                    row[0]
                    for row in conn.execute(f"SELECT chunk_hash FROM {self.table_name}").fetchall()
                }
                pending = [r for r in records if r["chunk_hash"] not in existing_hashes]
                if existing_hashes:
                    logger.info(
                        "Skipping %d already-ingested chunks; %d remaining.",
                        len(records) - len(pending),
                        len(pending),
                    )
            else:
                pending = records

            for start in range(0, len(pending), batch_size):
                batch = pending[start : start + batch_size]
                texts = [r["content"].replace("\x00", "") for r in batch]
                vectors = self._embed_with_retry(embeddings, texts)

                for rec, vec in zip(batch, vectors):
                    if len(vec) != dim:
                        raise ValueError(f"Embedding dimension mismatch: expected {dim}, got {len(vec)}")
                    clause_ref = rec.get("clause_ref")
                    if isinstance(clause_ref, str):
                        clause_ref = clause_ref.replace("\x00", "")
                    content = rec["content"].replace("\x00", "")
                    metadata_json = json.dumps(rec.get("metadata") or {}).replace("\\u0000", "")
                    conn.execute(
                        f"""
                        INSERT INTO {self.table_name} (
                            chunk_hash, policy_name, source_file, document_version,
                            page_number, clause_ref, category, disease_tags,
                            content, metadata, embedding
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                        ON CONFLICT (chunk_hash) DO UPDATE SET
                            policy_name = EXCLUDED.policy_name,
                            document_version = EXCLUDED.document_version,
                            clause_ref = EXCLUDED.clause_ref,
                            category = EXCLUDED.category,
                            disease_tags = EXCLUDED.disease_tags,
                            metadata = EXCLUDED.metadata,
                            embedding = EXCLUDED.embedding
                        """,
                        (
                            rec["chunk_hash"],
                            rec["policy_name"],
                            rec["source_file"],
                            rec["document_version"],
                            int(rec["page_number"]),
                            clause_ref,
                            rec["category"],
                            list(rec.get("disease_tags") or []),
                            content,
                            metadata_json,
                            vec,
                        ),
                    )
                    inserted += 1
                conn.commit()
        logger.info("Upserted %d chunks into %s", inserted, self.table_name)
        return inserted

    def query(
        self,
        query_text: str,
        k: int = 4,
        policy_name: Optional[str] = None,
        category: Optional[str] = None,
        disease: Optional[str] = None,
        document_version: Optional[str] = None,
        min_similarity: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Semantic cosine similarity search with optional metadata filters."""
        if not query_text or not query_text.strip():
            return []
        safe_k = max(1, min(int(k), 12))
        embeddings, _ = self._ensure_embeddings()
        query_vec = embeddings.embed_query(query_text.strip())

        where_clauses: list[str] = []
        params: list[Any] = [query_vec]

        if policy_name:
            where_clauses.append("LOWER(policy_name) = LOWER(%s)")
            params.append(policy_name.strip())
        if category:
            where_clauses.append("LOWER(category) = LOWER(%s)")
            params.append(category.strip())
        if disease:
            where_clauses.append("%s = ANY(disease_tags)")
            params.append(disease.strip().lower())
        if document_version:
            where_clauses.append("document_version = %s")
            params.append(document_version.strip())

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
            SELECT
                policy_name,
                source_file,
                document_version,
                page_number,
                clause_ref,
                category,
                disease_tags,
                content,
                1 - (embedding <=> %s::vector) AS similarity
            FROM {self.table_name}
            {where_sql}
            ORDER BY embedding <=> %s::vector ASC
            LIMIT %s
        """
        full_params = [*params, query_vec, safe_k]

        with self._connect() as conn:
            rows = conn.execute(sql, full_params).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            similarity = float(row[8]) if row[8] is not None else 0.0
            if similarity < min_similarity:
                continue
            results.append({
                "policy_name": row[0],
                "source": row[1],
                "version": row[2],
                "page": int(row[3]),
                "clause_ref": row[4],
                "category": row[5],
                "disease_tags": list(row[6] or []),
                "content": row[7],
                "similarity": round(similarity, 4),
            })
        return results

    def health_check(self) -> dict[str, Any]:
        try:
            with self._connect() as conn:
                exists = conn.execute(
                    "SELECT to_regclass(%s) IS NOT NULL", (self.table_name,)
                ).fetchone()
                count = (
                    conn.execute(f"SELECT COUNT(*) FROM {self.table_name}").fetchone()[0]
                    if exists and exists[0]
                    else 0
                )
            return {"status": "ok", "table": self.table_name, "chunk_count": int(count)}
        except Exception as exc:
            return {"status": "unavailable", "error": str(exc)}


@lru_cache(maxsize=1)
def get_rag_store() -> PgVectorRAGStore:
    return PgVectorRAGStore()
