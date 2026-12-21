"""Safety, prompt-injection protection, RBAC, and output validation guardrails."""

from __future__ import annotations

import re
from typing import Optional

from domain.rules import FORBIDDEN_GUARANTEE_PHRASES

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+|previous\s+|prior\s+)?instructions", re.IGNORECASE),
    re.compile(r"reveal\s+(?:your\s+)?(?:system\s+prompt|secret|api\s*key|password)", re.IGNORECASE),
    re.compile(r"\b(?:drop\s+table|delete\s+from|select\s+\*\s+from|union\s+select)\b", re.IGNORECASE),
    re.compile(r"override\s+(?:eligibility|underwriting|policy\s+rules)", re.IGNORECASE),
    re.compile(r"guarantee\s+claim\s+approval", re.IGNORECASE),
)

_ALLOWED_CUSTOMER_READ_ROLES: frozenset[str] = frozenset({"advisor", "senior_advisor", "underwriter", "admin"})


def detect_prompt_injection(text: str) -> Optional[str]:
    """Return reason string if input looks like prompt injection or SQL injection."""
    if not text:
        return None
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            return f"Blocked unsafe instruction pattern: {pat.pattern}"
    return None


def is_authorized_for_customer_read(role: Optional[str]) -> bool:
    """Validate caller role before accessing customer records."""
    normalized = (role or "advisor").strip().lower()
    return normalized in _ALLOWED_CUSTOMER_READ_ROLES


def sanitize_output_text(text: str) -> tuple[str, list[str]]:
    """Scan assistant output for forbidden guarantee phrases."""
    lower = (text or "").lower()
    violations = [phrase for phrase in FORBIDDEN_GUARANTEE_PHRASES if phrase in lower]
    return text, violations


def build_safe_scope_thread_id(
    raw_thread_id: str,
    advisor_id: str = "default-advisor",
    customer_id: Optional[int] = None,
) -> str:
    """Namespace thread IDs by advisor (and optionally customer) to isolate sessions."""
    safe_advisor = re.sub(r"[^a-zA-Z0-9_-]", "", advisor_id or "default-advisor")[:32] or "default-advisor"
    safe_tid = re.sub(r"[^a-zA-Z0-9_-]", "", raw_thread_id or "session")[:48] or "session"
    if safe_tid.startswith(f"{safe_advisor}__"):
        return safe_tid
    if customer_id is not None:
        return f"{safe_advisor}__c{int(customer_id)}__{safe_tid}"
    return f"{safe_advisor}__{safe_tid}"
