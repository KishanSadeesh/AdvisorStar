import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rag.metadata import (
    classify_category,
    compute_chunk_hash,
    extract_clause_ref,
    extract_disease_tags,
    infer_document_version,
    infer_policy_name,
)
from rag.pgvector_store import PgVectorRAGStore, PgVectorUnavailableError


def test_metadata_extraction():
    assert infer_policy_name("SUPER_STAR_POLICY.pdf") == "Super Star"
    assert infer_policy_name("ASSURE_POLICY.pdf") == "Star Health Assure"
    assert infer_policy_name("Star Women Care Insurance Policy.pdf") == "Star Women Care"
    assert infer_document_version("SUPER_STAR_POLICY.pdf", "UIN: SHAHLIP25036V012425") == "SHAHLIP25036V012425"
    assert extract_clause_ref("Under Clause 4.1 waiting period applies for 36 months.") == "Clause 4.1"
    assert classify_category("Permanent exclusions include cosmetic surgery.") == "exclusion"
    assert classify_category("The initial waiting period is 30 days.") == "waiting_period"
    assert "diabetes" in extract_disease_tags("Diabetes Mellitus and Hypertension")
    assert "hypertension" in extract_disease_tags("Diabetes Mellitus and Hypertension")
    assert compute_chunk_hash("a.pdf", 1, "hello") == compute_chunk_hash("a.pdf", 1, "hello")


def test_pgvector_raises_clear_error_without_postgres_uri():
    class DummyEmbeddings:
        def embed_query(self, text):
            return [0.1, 0.2]

    store = PgVectorRAGStore(postgres_uri="", embeddings=DummyEmbeddings(), embedding_dim=2)
    with pytest.raises(PgVectorUnavailableError):
        store.query("diabetes waiting period")
