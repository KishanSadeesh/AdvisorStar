"""Metadata extraction helpers for pgvector policy document chunks."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

_DISEASE_PATTERNS: dict[str, re.Pattern[str]] = {
    "diabetes": re.compile(r"\b(diabetes|diabetic|mellitus|insulin|blood\s+sugar)\b", re.IGNORECASE),
    "hypertension": re.compile(r"\b(hypertension|blood\s+pressure|\bbp\b)\b", re.IGNORECASE),
    "heart": re.compile(r"\b(heart|cardiac|coronary|bypass|angioplasty|stent|myocardial)\b", re.IGNORECASE),
    "asthma": re.compile(r"\b(asthma|bronchial|copd|respiratory)\b", re.IGNORECASE),
    "kidney": re.compile(r"\b(kidney|renal|dialysis|nephr)\b", re.IGNORECASE),
    "cancer": re.compile(r"\b(cancer|carcinoma|tumor|tumour|oncology|malignan|chemotherapy)\b", re.IGNORECASE),
    "cataract": re.compile(r"\bcataract\b", re.IGNORECASE),
    "hernia": re.compile(r"\bhernia\b", re.IGNORECASE),
    "piles": re.compile(r"\b(piles|haemorrhoid|hemorrhoid|fistula|fissure)\b", re.IGNORECASE),
    "maternity": re.compile(r"\b(maternity|pregnancy|delivery|newborn|antenatal|postnatal)\b", re.IGNORECASE),
    "thyroid": re.compile(r"\bthyroid\b", re.IGNORECASE),
    "joint": re.compile(r"\b(joint\s+replacement|knee\s+replacement|osteoarthritis|arthritis)\b", re.IGNORECASE),
}

_CLAUSE_RE = re.compile(
    r"\b((?:clause|section|exclu(?:sion)?|code|benefit|part)\s*(?:[-–:]\s*)?(?:[A-Z]{0,6}\d+(?:\.\d+)*|[IVXLCDM]+\b))",
    re.IGNORECASE,
)

_VERSION_RE = re.compile(r"\b(v(?:er(?:sion)?)?\.?\s*\d+(?:\.\d+)*|20\d{2})\b", re.IGNORECASE)


def infer_policy_name(filename: str) -> str:
    lower = filename.lower()
    if "women" in lower:
        return "Star Women Care"
    if "super_star" in lower or "flexi" in lower or filename == "Policy.pdf":
        return "Super Star"
    if "assure" in lower:
        return "Star Health Assure"
    return Path(filename).stem.replace("_", " ").title()


def infer_document_version(filename: str, sample_text: str = "") -> str:
    m = _VERSION_RE.search(filename)
    if m:
        return m.group(1).strip()
    m_text = re.search(r"\b(?:UIN|Version|Rev(?:ision)?)[\s:.-]*([A-Za-z0-9./-]{3,24})", sample_text)
    if m_text:
        return m_text.group(1).strip()
    return "v1.0"


def extract_clause_ref(text: str) -> str | None:
    m = _CLAUSE_RE.search(text)
    if m:
        return " ".join(m.group(1).split())
    return None


def classify_category(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ("exclusion", "not covered", "shall not be liable", "permanent exclusion", "cosmetic")):
        return "exclusion"
    if any(k in lower for k in ("waiting period", "30 days", "31st day", "24 months", "36 months", "quick shield")):
        return "waiting_period"
    if any(k in lower for k in ("underwriting", "medical examination", "proposal", "disclosure", "loading")):
        return "underwriting"
    if any(k in lower for k in ("eligibility", "entry age", "minimum age", "maximum age", "family floater")):
        return "eligibility"
    if any(k in lower for k in ("benefit", "room rent", "restoration", "bonus", "sum insured", "ambulance", "day care")):
        return "benefit"
    return "general"


def extract_disease_tags(text: str) -> list[str]:
    return [tag for tag, pat in _DISEASE_PATTERNS.items() if pat.search(text)]


def compute_chunk_hash(source_file: str, page_number: int, content: str) -> str:
    digest = hashlib.sha256(f"{source_file}|{page_number}|{content}".encode("utf-8")).hexdigest()
    return digest
