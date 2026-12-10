from typing import Any
from langgraph.types import interrupt

from ..state import FitPolicyState


def await_followup(state: FitPolicyState) -> dict:
    resp = interrupt({
        "node": "await_followup",
        "prompt": "Provide a field update (e.g. {'sum_insured': 2000000}) or 'done' to finish.",
    })
    if isinstance(resp, str) and resp.strip().lower() in ("done", "exit", "finish", "end"):
        return {"pending_update": {"done": True}}
    if isinstance(resp, dict):
        return {"pending_update": resp}
    return {"pending_update": {"done": True}}


def handle_update(state: FitPolicyState) -> dict:
    patch = state.get("pending_update") or {}
    if patch == {"done": True}:
        return {}

    updates: dict[str, Any] = {
        "pending_update": None,
        "top_recommendations": [],
        "evidence": [],
        "final_response": None,
        "validation_status": "pending",
        "retry_count": 0,
    }

    allowed_fields = {
        "has_ped", "ped_diseases", "had_surgery", "surgery_details",
        "age", "customer_type", "family_members", "sum_insured",
    }
    for k, v in patch.items():
        if k in allowed_fields:
            updates[k] = v

    if "has_ped" in patch:
        updates["general_conditions_shown"] = False
        updates["acknowledged"] = False
        updates["ped_assessment_shown"] = False

    return updates
