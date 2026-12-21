"""Ingest policy PDFs from advisorstar-ai/knowledge/ into PostgreSQL pgvector."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pymupdf
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .metadata import (
    classify_category,
    compute_chunk_hash,
    extract_clause_ref,
    extract_disease_tags,
    infer_document_version,
    infer_policy_name,
)
from .pgvector_store import PgVectorRAGStore

logger = logging.getLogger(__name__)

_BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_KNOWLEDGE_DIR = _BASE_DIR / "knowledge"


def build_chunk_records(
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> list[dict[str, Any]]:
    """Parse PDFs and produce metadata-enriched chunk records ready for pgvector."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " "],
    )
    records: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()

    for pdf_path in sorted(knowledge_dir.glob("*.pdf")):
        doc = pymupdf.open(pdf_path)
        policy_name = infer_policy_name(pdf_path.name)
        first_page_text = doc[0].get_text("text") if len(doc) > 0 else ""
        version = infer_document_version(pdf_path.name, first_page_text)

        for page_idx, page in enumerate(doc, start=1):
            raw_text = page.get_text("text").strip()
            if not raw_text:
                continue
            for chunk_text in splitter.split_text(raw_text):
                cleaned = chunk_text.replace("\x00", "").strip()
                if not cleaned:
                    continue
                chunk_hash = compute_chunk_hash(pdf_path.name, page_idx, cleaned)
                if chunk_hash in seen_hashes:
                    continue
                seen_hashes.add(chunk_hash)
                clause_ref = extract_clause_ref(cleaned)
                category = classify_category(cleaned)
                disease_tags = extract_disease_tags(cleaned)
                records.append({
                    "chunk_hash": chunk_hash,
                    "policy_name": policy_name,
                    "source_file": pdf_path.name,
                    "document_version": version,
                    "page_number": page_idx,
                    "clause_ref": clause_ref,
                    "category": category,
                    "disease_tags": disease_tags,
                    "content": cleaned,
                    "metadata": {
                        "source_file": pdf_path.name,
                        "policy_name": policy_name,
                        "document_version": version,
                        "page_number": page_idx,
                        "clause_ref": clause_ref,
                        "category": category,
                    },
                })
    return records


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    load_dotenv(_BASE_DIR / ".env")
    records = build_chunk_records(DEFAULT_KNOWLEDGE_DIR)
    logger.info("Prepared %d chunks from %s", len(records), DEFAULT_KNOWLEDGE_DIR)
    store = PgVectorRAGStore()
    count = store.upsert_chunks(records)
    logger.info("Ingestion complete: %d chunks upserted into pgvector.", count)


if __name__ == "__main__":
    main()
