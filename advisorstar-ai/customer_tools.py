import os
import re
from typing import Any, Optional

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field

from fit_policy.config import invoke_llm
from fit_policy.state import FitPolicyState, make_initial_state

SPRING_BOOT_BASE_URL = os.getenv("SPRING_BOOT_URL", "http://localhost:8080").rstrip("/")


class CustomerLookupIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_customer_query: bool = Field(
        description="True if the advisor is asking about or recommending a policy for a specific named customer."
    )
    customer_name: Optional[str] = Field(
        default=None,
        description="The customer's name if mentioned (e.g., 'Ravi'), otherwise None.",
    )


def detect_customer_lookup(question: str) -> CustomerLookupIntent:
    """Detect if a question refers to a specific stored customer and extract their name."""
    # Fast path: skip extra LLM round-trip for questions with no customer/policy-lookup cues
    lower = question.lower()
    has_cue = any(w in lower for w in ("for ", "customer ", "client ", "suggest ", "recommend ", "fit policy"))
    if not has_cue:
        return CustomerLookupIntent(is_customer_query=False, customer_name=None)

    try:
        return invoke_llm(
            [
                SystemMessage(
                    content=(
                        "Determine whether the advisor's message asks about a specific named customer "
                        "(e.g., 'Suggest a policy for Ravi', 'Check policy for Priya'). "
                        "If yes, set is_customer_query=True and extract customer_name. "
                        "General insurance questions like 'Explain waiting period for diabetes' or "
                        "anonymous scenarios like '48 year old male with diabetes' are NOT named customer queries."
                    )
                ),
                HumanMessage(content=question),
            ],
            schema=CustomerLookupIntent,
            task="extract",
        )
    except Exception:
        m = re.search(r"\b(?:for|customer)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b", question)
        if m:
            return CustomerLookupIntent(is_customer_query=True, customer_name=m.group(1))
        return CustomerLookupIntent(is_customer_query=False, customer_name=None)


def search_customers_by_name(name: str) -> list[dict[str, Any]]:
    """Call Spring Boot internal customer search endpoint."""
    url = f"{SPRING_BOOT_BASE_URL}/internal/customers/search"
    with httpx.Client(timeout=5.0) as client:
        resp = client.get(url, params={"name": name})
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []


def customer_to_fit_state(customer: dict[str, Any], question: str) -> FitPolicyState:
    """Map a PostgreSQL/Spring Boot customer record into an initial FitPolicyState."""
    state = make_initial_state(question)
    if customer.get("age") is not None:
        state["age"] = int(customer["age"])
    gender_raw = (customer.get("gender") or "").strip().lower()
    if gender_raw in ("male", "female"):
        state["gender"] = gender_raw
    if customer.get("coverageRequired") is not None:
        state["sum_insured"] = int(customer["coverageRequired"])
    state["customer_type"] = "individual"

    ped_raw = (customer.get("ped") or "").strip()
    if ped_raw.lower() in ("", "none", "no", "nil", "n/a"):
        state["has_ped"] = False
        state["ped_diseases"] = []
    else:
        state["has_ped"] = True
        state["ped_diseases"] = [p.strip() for p in re.split(r"[,;/]+", ped_raw) if p.strip()]

    surg_raw = (customer.get("surgeryHistory") or "").strip()
    if surg_raw.lower() in ("", "none", "no", "nil", "n/a"):
        state["had_surgery"] = False
        state["surgery_details"] = None
    else:
        state["had_surgery"] = True
        state["surgery_details"] = {"type": surg_raw, "date": "On record"}

    return state
