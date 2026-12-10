import re
from pathlib import Path
from typing import Any, Optional

import pymupdf
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

from .config import KNOWLEDGE_DIR


def infer_policy_name(filename: str) -> str:
    lower = filename.lower()
    if "women" in lower:
        return "Star Women Care"
    if "super_star" in lower or "flexi" in lower or filename == "Policy.pdf":
        return "Super Star"
    if "assure" in lower:
        return "Star Health Assure"
    if "advisor_knowledge_base" in lower:
        return "Advisor Knowledge Base"
    if "instructions" in lower:
        return "Fit Policy Instructions"
    return Path(filename).stem


class KnowledgeRetriever:
    """Hybrid-ready local PDF RAG retriever over backend/knowledge/*.pdf."""

    def __init__(self, knowledge_dir: Path, chunk_size: int = 900, chunk_overlap: int = 150):
        self.knowledge_dir = knowledge_dir
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", " "],
        )
        self.chunks: list[dict[str, Any]] = []
        self._bm25: Optional[BM25Okapi] = None
        self._build_index()

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return re.findall(r"[a-z0-9]+", text.lower())

    @staticmethod
    def _expand_query(query_text: str) -> str:
        lower = query_text.lower()
        expansions = []
        if re.search(r"\bbp\b|blood\s+pressure|hypertension", lower):
            expansions.append("hypertension blood pressure quick shield")
        if "diabetes" in lower or "sugar" in lower:
            expansions.append("diabetes mellitus quick shield")
        if any(w in lower for w in ("immediate", "day 1", "day1", "31st", "waive", "no waiting", "quick")):
            expansions.append("quick shield 31st day waived off initial waiting period 30 days")
        if "heart" in lower or "cardiac" in lower:
            expansions.append("coronary artery stent bypass")
        return f"{query_text} {' '.join(expansions)}".strip()

    def _build_index(self) -> None:
        for pdf_path in sorted(self.knowledge_dir.glob("*.pdf")):
            doc = pymupdf.open(pdf_path)
            policy_name = infer_policy_name(pdf_path.name)
            for page_idx, page in enumerate(doc, start=1):
                raw_text = page.get_text("text").strip()
                if not raw_text:
                    continue
                for chunk_text in self.splitter.split_text(raw_text):
                    self.chunks.append({
                        "content": chunk_text,
                        "source": pdf_path.name,
                        "page": page_idx,
                        "policy_name": policy_name,
                    })
        tokenized_corpus = [self._tokenize(c["content"]) for c in self.chunks]
        self._bm25 = BM25Okapi(tokenized_corpus)

    def query(
        self,
        query_text: str,
        k: int = 4,
        policy_filter: Optional[str] = None,
        exclude_instructions: bool = True,
    ) -> list[dict[str, Any]]:
        expanded = self._expand_query(query_text)
        tokens = self._tokenize(expanded)
        scores = self._bm25.get_scores(tokens)
        ranked_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)

        results: list[dict[str, Any]] = []
        for idx in ranked_indices:
            chunk = self.chunks[idx]
            if exclude_instructions and chunk["source"] == "INSTRUCTIONS.pdf":
                continue
            if policy_filter and policy_filter.lower() not in chunk["policy_name"].lower():
                continue
            if scores[idx] <= 0 and len(results) > 0:
                break
            results.append({
                "source": chunk["source"],
                "page": chunk["page"],
                "policy_name": chunk["policy_name"],
                "score": round(float(scores[idx]), 3),
                "content": chunk["content"],
            })
            if len(results) >= k:
                break
        return results


RAG = KnowledgeRetriever(KNOWLEDGE_DIR)
