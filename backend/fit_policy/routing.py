from .state import FitPolicyState


def profile_complete(s: FitPolicyState) -> bool:
    if s.get("age") is None:
        return False
    if s.get("customer_type") not in ("individual", "family"):
        return False
    if s.get("customer_type") == "family" and not s.get("family_members"):
        return False
    if s.get("sum_insured") is None:
        return False
    return True


def route_from_state(s: FitPolicyState) -> str:
    if s["has_ped"] is None:
        return "ask_ped"
    if s["has_ped"] is False and not s["acknowledged"]:
        return "retrieve_general_conditions" if not s["general_conditions_shown"] else "await_acknowledge"
    if s["has_ped"]:
        if not s["ped_diseases"]:
            return "ask_disease"
        if s["had_surgery"] is None:
            return "ask_surgery"
        if not s["ped_assessment_shown"]:
            return "retrieve_ped_conditions"
    if not profile_complete(s):
        return "ask_profile"
    return "recommendation_engine"


def route_validation(s: FitPolicyState) -> str:
    if s.get("validation_status") == "passed":
        return "pass"
    if s.get("retry_count", 0) < 2:
        return "retry"
    return "fallback"


def route_after_update(s: FitPolicyState) -> str:
    if s.get("pending_update") == {"done": True}:
        return "end"
    return "controller"
