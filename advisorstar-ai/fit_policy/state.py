from typing import Annotated, Literal, Optional, TypedDict
from langchain_core.messages import HumanMessage
from langgraph.graph.message import add_messages


class FitPolicyState(TypedDict):
    messages: Annotated[list, add_messages]

    # PED
    has_ped: Optional[bool]
    ped_diseases: list[str]
    had_surgery: Optional[bool]
    surgery_details: Optional[dict]          # {type, date}

    # profile
    age: Optional[int]
    gender: Optional[Literal["male", "female"]]
    customer_type: Optional[Literal["individual", "family"]]
    family_members: list[dict]               # [{relation, age}]
    sum_insured: Optional[int]

    # flow flags
    general_conditions_shown: bool
    acknowledged: bool
    ped_assessment_shown: bool
    pending_update: Optional[dict]           # {"sum_insured": 2000000}

    # outputs
    retrieved_conditions: list[dict]
    top_recommendations: list[dict]          # name, match_score, reasons, benefits, conditions, sources
    evidence: list[dict]
    final_response: Optional[dict]
    validation_status: Literal["pending", "passed", "failed"]
    retry_count: int


def make_initial_state(scenario_text: Optional[str] = None) -> FitPolicyState:
    """Create a clean initial state for either click-start or typed-start."""
    messages = [HumanMessage(content=scenario_text)] if scenario_text else []
    return {
        "messages": messages,
        "has_ped": None,
        "ped_diseases": [],
        "had_surgery": None,
        "surgery_details": None,
        "age": None,
        "gender": None,
        "customer_type": None,
        "family_members": [],
        "sum_insured": None,
        "general_conditions_shown": False,
        "acknowledged": False,
        "ped_assessment_shown": False,
        "pending_update": None,
        "retrieved_conditions": [],
        "top_recommendations": [],
        "evidence": [],
        "final_response": None,
        "validation_status": "pending",
        "retry_count": 0,
    }
