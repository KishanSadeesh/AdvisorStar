"""FastAPI entry point for AdvisorStar 2.0 — Agentic AI-Powered Insurance Advisory Platform.

All advisory requests are routed dynamically through the single tool-calling LangGraph agent.
Legacy 19-node workflow routing has been completely replaced.
"""

from __future__ import annotations

import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from agent import (
    build_agent_graph,
    build_safe_scope_thread_id,
    is_authorized_for_customer_read,
)
from rag.pgvector_store import get_rag_store

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("advisorstar.api")

app = FastAPI(
    title="AdvisorStar — Agentic AI-Powered Insurance Advisory Platform",
    version="2.0.0",
)

AGENT_GRAPH, CHECKPOINT_BACKEND = build_agent_graph()
logger.info("Initialized AdvisorStar 2.0 AgentGraph with checkpointer=%s", CHECKPOINT_BACKEND)


class ChatRequest(BaseModel):
    question: str = Field(default="", max_length=2000)
    thread_id: Optional[str] = None
    resume: Optional[Any] = None
    mode: Optional[str] = None
    advisor_id: Optional[str] = None
    advisor_role: Optional[str] = None
    customer_id: Optional[int] = None


def _verify_internal_key(x_internal_api_key: Optional[str]) -> None:
    expected = os.getenv("INTERNAL_API_KEY", "").strip()
    if expected and x_internal_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Internal-Api-Key header.")


@app.get("/health")
def health():
    rag_status = get_rag_store().health_check()
    return {
        "status": "ok",
        "service": "AdvisorStar 2.0 AI Agent",
        "checkpoint_backend": CHECKPOINT_BACKEND,
        "pgvector_rag": rag_status,
    }


@app.post("/api/chat")
def chat(
    request: ChatRequest,
    x_internal_api_key: Optional[str] = Header(default=None),
    x_advisor_id: Optional[str] = Header(default=None),
    x_advisor_role: Optional[str] = Header(default=None),
):
    _verify_internal_key(x_internal_api_key)

    advisor_id = (request.advisor_id or x_advisor_id or "default-advisor").strip()
    advisor_role = (request.advisor_role or x_advisor_role or "advisor").strip().lower()

    if not is_authorized_for_customer_read(advisor_role):
        raise HTTPException(status_code=403, detail=f"Role '{advisor_role}' is not authorized to access AdvisorStar.")

    question = (request.question or "").strip()
    if not question and request.mode == "fit_policy":
        question = (
            "I want to find a suitable health insurance policy for my customer. "
            "Please ask me for the required details (name/ID, date of birth, gender, pincode, "
            "individual/family, existing insurance and existing sum insured if applicable, "
            "pre-existing diseases, surgery history, annual premium budget, and desired sum insured)."
        )
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    raw_tid = request.thread_id or f"session-{uuid.uuid4().hex[:8]}"
    scoped_tid = build_safe_scope_thread_id(raw_tid, advisor_id=advisor_id, customer_id=request.customer_id)

    config = {
        "configurable": {"thread_id": scoped_tid},
        "recursion_limit": int(os.getenv("AGENT_MAX_ITERATIONS", "12")) * 2 + 4,
    }

    initial_input = {
        "messages": [HumanMessage(content=question)],
        "advisor_id": advisor_id,
        "advisor_role": advisor_role,
        "customer_id": request.customer_id,
    }

    try:
        result = AGENT_GRAPH.invoke(initial_input, config=config)
    except Exception as exc:
        logger.exception("Agent execution failed for thread_id=%s: %s", scoped_tid, exc)
        return {
            "answer": "An unexpected error occurred while processing your request. Please try again.",
            "policies": [],
            "comparisons": [],
            "sources": [],
            "citations": [],
            "missing_info": [str(exc)],
            "follow_up_suggestions": [],
            "execution_trace": [],
            "human_review_required": True,
            "thread_id": scoped_tid,
            "interrupt": None,
            "session_ended": False,
            "checkpoint_backend": CHECKPOINT_BACKEND,
        }

    structured = dict(result.get("structured_response") or {})
    structured["thread_id"] = scoped_tid
    structured["checkpoint_backend"] = CHECKPOINT_BACKEND
    return structured
