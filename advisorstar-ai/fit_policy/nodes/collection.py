from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import interrupt

from ..rag import RAG
from ..state import FitPolicyState


def ask_ped(state: FitPolicyState) -> dict:
    answer = interrupt({
        "node": "ask_ped",
        "question": "Does the customer have any pre-existing disease?",
        "options": ["Yes", "No"],
    })
    if isinstance(answer, bool):
        has_ped = answer
    elif isinstance(answer, dict) and "has_ped" in answer:
        has_ped = bool(answer["has_ped"])
    else:
        has_ped = str(answer).strip().lower() in ("yes", "y", "true", "1")
    return {"has_ped": has_ped}


def retrieve_general_conditions(state: FitPolicyState) -> dict:
    queries = [
        "initial waiting period 30 days accidental hospitalization day 1",
        "specific disease waiting period cataract hernia piles 24 months",
        "permanent exclusions cosmetic plastic surgery unproven treatments",
    ]
    seen = set()
    conditions: list[dict] = []
    for q in queries:
        for hit in RAG.query(q, k=2):
            key = (hit["source"], hit["page"], hit["content"][:60])
            if key not in seen:
                seen.add(key)
                conditions.append(hit)
    return {"retrieved_conditions": conditions}


def show_general_conditions(state: FitPolicyState) -> dict:
    citations = [f"{c['source']} (p.{c['page']})" for c in state.get("retrieved_conditions", [])]
    summary = (
        "Policy can be issued (subject to proposal acceptance). Key standard conditions from policy knowledge base:\n"
        "- Initial Waiting Period: 30 days from policy commencement (accidental hospitalization covered from Day 1).\n"
        "- Specific Disease Waiting Period: Specified conditions (e.g., Cataract, Hernia, Piles) carry 24-month waiting periods depending on plan.\n"
        "- Permanent Exclusions: Cosmetic/plastic surgery (non-medical), family planning, unproven/experimental treatments, intentional self-injury.\n"
        f"Sources: {', '.join(dict.fromkeys(citations))}"
    )
    return {
        "general_conditions_shown": True,
        "messages": [AIMessage(content=summary)],
    }


def await_acknowledge(state: FitPolicyState) -> dict:
    resp = interrupt({
        "node": "await_acknowledge",
        "prompt": "Please confirm you have reviewed the general waiting periods and exclusions.",
        "button": "I Understand",
    })
    ack = True if resp in (True, "I Understand", "understand", "ok", "yes") else bool(resp)
    return {"acknowledged": ack}


def ask_disease(state: FitPolicyState) -> dict:
    resp = interrupt({
        "node": "ask_disease",
        "question": "Select pre-existing disease(s):",
        "options": ["Diabetes", "BP", "Heart", "Kidney", "Cancer", "Asthma", "Other"],
        "multi_select": True,
    })
    if isinstance(resp, list):
        diseases = [str(d).strip() for d in resp if str(d).strip()]
    elif isinstance(resp, dict) and "ped_diseases" in resp:
        diseases = list(resp["ped_diseases"])
    else:
        diseases = [d.strip() for d in str(resp).split(",") if d.strip()]
    return {"ped_diseases": diseases}


def ask_surgery(state: FitPolicyState) -> dict:
    resp = interrupt({
        "node": "ask_surgery",
        "question": "Has the customer had any previous surgery?",
        "options": ["Yes", "No"],
        "details_fields": ["type", "date"],
    })
    if isinstance(resp, dict):
        had_surgery = bool(resp.get("had_surgery", False))
        details = {"type": resp.get("type", "Unspecified"), "date": resp.get("date", "Unspecified")} if had_surgery else None
    elif isinstance(resp, bool):
        had_surgery = resp
        details = {"type": "Reported Surgery", "date": "Unspecified"} if had_surgery else None
    else:
        had_surgery = str(resp).strip().lower() in ("yes", "y", "true", "1")
        details = {"type": "Reported Surgery", "date": "Unspecified"} if had_surgery else None
    return {"had_surgery": had_surgery, "surgery_details": details}


def retrieve_ped_conditions(state: FitPolicyState) -> dict:
    diseases = ", ".join(state.get("ped_diseases", []))
    surgery_type = (state.get("surgery_details") or {}).get("type", "")
    queries = [
        f"pre-existing disease PED waiting period {diseases}",
        f"medical underwriting documents submission {diseases} {surgery_type}",
        "permanent exclusions PED definition",
    ]
    seen = set()
    conditions: list[dict] = []
    for q in queries:
        for hit in RAG.query(q, k=2):
            key = (hit["source"], hit["page"], hit["content"][:60])
            if key not in seen:
                seen.add(key)
                conditions.append(hit)
    return {"retrieved_conditions": conditions}


def show_underwriting_assessment(state: FitPolicyState) -> dict:
    diseases = ", ".join(state.get("ped_diseases", [])) or "Declared PED"
    surgery_note = (
        f"Surgery history: {state['surgery_details']}"
        if state.get("had_surgery")
        else "No prior surgery reported."
    )
    citations = [f"{c['source']} (p.{c['page']})" for c in state.get("retrieved_conditions", [])]
    fixed_wording = (
        "UNDERWRITING ASSESSMENT (Advisor Notice)\n"
        f"- Declared Conditions: {diseases} | {surgery_note}\n"
        "- Policy issuance is subject to medical underwriting review and proposal acceptance; "
        "no guarantee of issuance or claim approval is implied.\n"
        "- Pre-existing diseases are subject to the applicable PED waiting period (e.g., 12/24/36 months depending on policy & optional riders).\n"
        "- Required documents: Medical reports, diagnosis reports, surgery discharge summaries (if applicable), and current prescriptions.\n"
        f"Sources: {', '.join(dict.fromkeys(citations))}"
    )
    return {
        "ped_assessment_shown": True,
        "messages": [AIMessage(content=fixed_wording)],
    }


def ask_profile(state: FitPolicyState) -> dict:
    missing = []
    if state.get("age") is None:
        missing.append("age")
    if state.get("customer_type") not in ("individual", "family"):
        missing.append("customer_type")
    if state.get("customer_type") == "family" and not state.get("family_members"):
        missing.append("family_members")
    if state.get("sum_insured") is None:
        missing.append("sum_insured")

    resp = interrupt({
        "node": "ask_profile",
        "missing_fields": missing,
        "sum_insured_options": [1_000_000, 1_500_000, 2_000_000, 2_500_000, 5_000_000],
        "prompt": f"Provide customer profile fields: {', '.join(missing)}",
    })

    updates: dict[str, Any] = {}
    if isinstance(resp, dict):
        if "age" in resp and resp["age"] is not None:
            updates["age"] = int(resp["age"])
        if "customer_type" in resp and resp["customer_type"] in ("individual", "family"):
            updates["customer_type"] = resp["customer_type"]
        if "family_members" in resp and resp["family_members"]:
            updates["family_members"] = resp["family_members"]
        if "sum_insured" in resp and resp["sum_insured"] is not None:
            updates["sum_insured"] = int(resp["sum_insured"])
    return updates
