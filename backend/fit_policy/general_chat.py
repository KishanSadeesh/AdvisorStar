import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from . import config
from .rag import RAG


_FIT_POLICY_PATTERNS = [
    r"\bfit\s*policy\b",
    r"\brecommend\b",
    r"\bsuggest\s+(?:a\s+)?policy\b",
    r"\bbest\s+policy\b",
    r"\bwhich\s+policy\b",
    r"\b\d{2}\s*(?:year|yr|y/o|years\s+old)\b",
    r"\b\d+(?:\.\d+)?\s*(?:lakh|lakhs|lac|crore|cr)\b",
    r"\bsum\s+insured\b",
    r"\bfamily\s+of\b",
]


def is_fit_policy_intent(text: str) -> bool:
    """Return True when the advisor's message is a customer policy-matching scenario."""
    lower = text.strip().lower()
    return any(re.search(pat, lower) for pat in _FIT_POLICY_PATTERNS)


def answer_general_question(question: str, chat_history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """
    Answer general Star Health advisor questions using RAG over backend/knowledge/*.pdf and the configured LLM.
    """
    hits = RAG.query(question, k=4)
    if not hits:
        return {
            "answer": (
                "I couldn't find a matching clause in the Star Health knowledge base for that question. "
                "Please rephrase or refer to the policy wordings."
            ),
            "sources": [],
        }

    sources = list(dict.fromkeys(f"{h['source']} (p.{h['page']})" for h in hits))

    context = "\n\n".join(
        f"[{h['policy_name']} | {h['source']} p.{h['page']}]\n{h['content']}"
        for h in hits
    )
    history_snippet = ""
    if chat_history:
        recent = chat_history[-4:]
        history_snippet = "\n".join(f"{m['role'].title()}: {m['content']}" for m in recent)

    msg = config.invoke_llm([
        SystemMessage(content=(
            "You are AdvisorStar, an advisor-facing Star Health insurance assistant. "
            "Answer the advisor's general question using ONLY the provided knowledge base excerpts. "
            "Keep the tone factual and professional. Do NOT use guarantee language (never say guaranteed, "
            "100% covered, or assured approval). Always mention that exact terms depend on the selected policy wording, "
            "and list the cited sources."
        )),
        HumanMessage(content=(
            (f"Recent chat:\n{history_snippet}\n\n" if history_snippet else "")
            + f"Advisor Question: {question}\n\n"
            + f"Knowledge Base Excerpts:\n{context}"
        )),
    ], task="general")
    raw = msg.content
    if isinstance(raw, list):
        parts = [
            p.get("text", "") if isinstance(p, dict) else str(p)
            for p in raw
        ]
        answer_text = "\n".join(t for t in parts if t).strip()
    else:
        answer_text = str(raw).strip()
    if "source" not in answer_text.lower():
        answer_text += f"\n\n**Sources:** {', '.join(sources)}"
    return {"answer": answer_text, "sources": sources}
