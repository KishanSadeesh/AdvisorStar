import re
import sys
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI
from langchain_core.messages import AIMessage
from langgraph.types import Command
from pydantic import BaseModel

# Ensure advisorstar-ai/ is on sys.path whether started from root or advisorstar-ai/
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from customer_tools import (
    customer_to_fit_state,
    detect_customer_lookup,
    search_customers_by_name,
)
from fit_policy import (
    answer_general_question,
    build_graph,
    is_fit_policy_intent,
    make_initial_state,
)

app = FastAPI(title="AdvisorStar AI API", version="1.0.0")
GRAPH = build_graph()
ACTIVE_INTERRUPTS: dict[str, dict[str, Any]] = {}


class ChatRequest(BaseModel):
    question: str = ""
    thread_id: Optional[str] = None
    resume: Optional[Any] = None
    mode: Optional[str] = None  # e.g. "fit_policy"


def _format_interrupt_prompt(interrupt_val: dict[str, Any]) -> str:
    node = interrupt_val.get("node")
    if node == "ask_ped":
        return interrupt_val.get("question", "Does the customer have any pre-existing disease?")
    if node == "await_acknowledge":
        return "Please confirm you have reviewed the conditions above (reply 'I Understand' to continue)."
    if node == "ask_disease":
        opts = ", ".join(interrupt_val.get("options", []))
        return f"Which pre-existing disease(s) does the customer have? ({opts})"
    if node == "ask_surgery":
        return "Has the customer had any previous surgery? If yes, mention type and year (e.g. 'Bypass surgery in 2022')."
    if node == "ask_profile":
        missing = interrupt_val.get("missing_fields", [])
        hints = []
        if "age" in missing:
            hints.append("age")
        if "customer_type" in missing:
            hints.append("individual or family")
        if "family_members" in missing:
            hints.append("family members & ages")
        if "sum_insured" in missing:
            hints.append("sum insured (e.g. 10L, 15L, 20L)")
        return "Please provide the customer's " + ", ".join(hints) + "."
    if node == "await_followup":
        return "Would you like to update any detail (e.g. 'change sum insured to 20 lakhs'), or reply 'done' to finish?"
    return interrupt_val.get("prompt", "Please reply to continue.")


def _parse_chat_reply_for_interrupt(text: str, interrupt_val: dict[str, Any]) -> Any:
    node = interrupt_val.get("node")
    lower = text.strip().lower()

    if node == "ask_ped":
        return "No" if any(w in lower for w in ("no", "none", "healthy", "nope", "false")) else "Yes"
    if node == "await_acknowledge":
        return "I Understand"
    if node == "ask_disease":
        parts = [p.strip() for p in re.split(r"[,&]|\band\b", text, flags=re.IGNORECASE) if p.strip()]
        return [p.title() for p in parts] if parts else [text.strip()]
    if node == "ask_surgery":
        if any(w in lower for w in ("no", "none", "never", "false")):
            return {"had_surgery": False}
        m_year = re.search(r"\b(19\d{2}|20\d{2})\b", text)
        cleaned = re.sub(r"\b(yes|in|on|around|year|19\d{2}|20\d{2})\b", "", text, flags=re.IGNORECASE).strip(" ,.-")
        return {"had_surgery": True, "type": cleaned or "Reported Surgery", "date": m_year.group(1) if m_year else "Unspecified"}
    if node == "ask_profile":
        missing = interrupt_val.get("missing_fields", [])
        payload: dict[str, Any] = {}
        m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|l)\b", lower)
        m_cr = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", lower)
        if m_lakh:
            payload["sum_insured"] = int(float(m_lakh.group(1)) * 100_000)
        elif m_cr:
            payload["sum_insured"] = int(float(m_cr.group(1)) * 10_000_000)
        if any(w in lower for w in ("family", "floater", "spouse", "wife", "husband", "child")):
            payload["customer_type"] = "family"
        elif "individual" in lower or "single" in lower:
            payload["customer_type"] = "individual"
        m_age = re.search(r"\b(\d{2})\s*(?:years?|yrs?|y/o)\b", lower)
        if not m_age and "age" in missing:
            for m in re.finditer(r"\b(\d{2})\b", lower):
                num = int(m.group(1))
                if 18 <= num <= 99 and not re.search(rf"\b{num}\s*(?:l|lac|lakh|lakhs|cr|crore)\b", lower):
                    m_age = m
                    break
        if m_age:
            payload["age"] = int(m_age.group(1))
        if payload.get("customer_type") == "family":
            base_age = payload.get("age", 35)
            payload["family_members"] = [
                {"relation": "self", "age": base_age},
                {"relation": "spouse", "age": max(18, base_age - 2)},
            ]
        return payload
    if node == "await_followup":
        if any(w in lower for w in ("done", "finish", "end", "exit", "no thanks")):
            return "done"
        patch: dict[str, Any] = {}
        m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|l)\b", lower)
        if m_lakh:
            patch["sum_insured"] = int(float(m_lakh.group(1)) * 100_000)
        m_age = re.search(r"age\s*(?:to|is|=)?\s*(\d{2})", lower)
        if m_age:
            patch["age"] = int(m_age.group(1))
        return patch if patch else "done"
    return text


def _build_graph_response(res: dict[str, Any], thread_id: str, prefix: str = "") -> dict[str, Any]:
    ai_msgs = [m.content for m in res.get("messages", []) if isinstance(m, AIMessage)]
    interrupts = res.get("__interrupt__")
    final_resp = res.get("final_response") or {}
    policies = [
        {
            "name": r.get("name"),
            "score": r.get("match_score"),
            "eligibility": r.get("eligibility"),
            "sum_insured": r.get("recommended_sum_insured"),
            "reasons": r.get("reasons", []),
            "benefits": r.get("benefits", []),
            "conditions": r.get("conditions", []),
            "sources": r.get("sources", []),
        }
        for r in final_resp.get("recommendations", [])
    ]

    if interrupts:
        intr_val = interrupts[0].value
        ACTIVE_INTERRUPTS[thread_id] = intr_val
        latest_ai = ai_msgs[-1] if ai_msgs else ""
        # Avoid duplicating recommendation cards as raw markdown when policies array is already returned
        if policies:
            latest_ai = "Here are the top recommended policies:"
        prompt = _format_interrupt_prompt(intr_val)
        answer = "\n\n".join(p for p in [prefix, latest_ai, prompt] if p)
        return {
            "answer": answer,
            "policies": policies,
            "thread_id": thread_id,
            "interrupt": intr_val,
            "session_ended": False,
        }

    ACTIVE_INTERRUPTS.pop(thread_id, None)
    answer = "\n\n".join(p for p in [prefix, ai_msgs[-1] if ai_msgs else "Session completed."] if p)
    return {
        "answer": answer,
        "policies": policies,
        "thread_id": thread_id,
        "interrupt": None,
        "session_ended": True,
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/chat")
def chat(request: ChatRequest):
    tid = request.thread_id or f"advisor-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": tid}}

    # 1. Resume an active Fit Policy interrupt
    if tid in ACTIVE_INTERRUPTS or request.resume is not None:
        intr_val = ACTIVE_INTERRUPTS.get(tid, {})
        resume_payload = (
            request.resume
            if request.resume is not None
            else _parse_chat_reply_for_interrupt(request.question, intr_val)
        )
        res = GRAPH.invoke(Command(resume=resume_payload), config)
        return _build_graph_response(res, tid)

    # 2. Explicit Fit Policy click-start
    if request.mode == "fit_policy":
        res = GRAPH.invoke(make_initial_state(), config)
        return _build_graph_response(res, tid)

    question = request.question.strip()

    # 3. Check if question targets a named customer in PostgreSQL via Spring Boot
    lookup = detect_customer_lookup(question)
    if lookup.is_customer_query and lookup.customer_name:
        try:
            matches = search_customers_by_name(lookup.customer_name)
        except Exception as exc:
            return {
                "answer": f"Could not look up customer '{lookup.customer_name}' from Spring Boot: {exc}",
                "policies": [],
                "thread_id": tid,
                "interrupt": None,
                "session_ended": True,
            }

        if len(matches) > 1:
            options_text = "\n".join(
                f"- **{c.get('name')}** (ID: {c.get('id')}, Age: {c.get('age')}, City: {c.get('city')}, PED: {c.get('ped') or 'None'})"
                for c in matches
            )
            return {
                "answer": f"Multiple customers matched **{lookup.customer_name}**. Please specify which customer you mean:\n\n{options_text}",
                "policies": [],
                "thread_id": tid,
                "interrupt": None,
                "session_ended": True,
            }

        if len(matches) == 1:
            customer = matches[0]
            state = customer_to_fit_state(customer, question)
            prefix = (
                f"Loaded customer **{customer.get('name')}** "
                f"(Age: {customer.get('age')}, Gender: {customer.get('gender') or 'N/A'}, City: {customer.get('city') or 'N/A'}, "
                f"PED: {customer.get('ped') or 'None'}, Coverage: INR {int(customer.get('coverageRequired') or 0):,})."
            )
            res = GRAPH.invoke(state, config)
            return _build_graph_response(res, tid, prefix=prefix)

        return {
            "answer": f"No customer named **{lookup.customer_name}** was found in the database. Please add them under the **Customers** tab first, or share their age, PED, and coverage directly.",
            "policies": [],
            "thread_id": tid,
            "interrupt": None,
            "session_ended": True,
        }

    # 4. Typed Fit Policy scenario (anonymous profile)
    if is_fit_policy_intent(question):
        res = GRAPH.invoke(make_initial_state(question), config)
        return _build_graph_response(res, tid)

    # 5. General Star Health RAG Q&A
    reply = answer_general_question(question)
    return {
        "answer": reply["answer"],
        "policies": [],
        "sources": reply["sources"],
        "thread_id": tid,
        "interrupt": None,
        "session_ended": True,
    }
