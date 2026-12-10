from langgraph.graph import StateGraph, START, END

from .config import get_checkpointer
from .state import FitPolicyState
from .routing import route_from_state, route_validation, route_after_update
from .nodes import (
    extract_scenario,
    controller,
    ask_ped,
    retrieve_general_conditions,
    show_general_conditions,
    await_acknowledge,
    ask_disease,
    ask_surgery,
    retrieve_ped_conditions,
    show_underwriting_assessment,
    ask_profile,
    recommendation_engine,
    retrieve_evidence,
    generate_explanation,
    validate_response,
    fallback_response,
    present_recommendations,
    await_followup,
    handle_update,
)


def build_graph(checkpointer=None):
    """Build and compile the standalone Fit Policy LangGraph."""
    if checkpointer is None:
        checkpointer = get_checkpointer()

    g = StateGraph(FitPolicyState)

    for name, fn in {
        "extract_scenario": extract_scenario,
        "controller": controller,
        "ask_ped": ask_ped,
        "retrieve_general_conditions": retrieve_general_conditions,
        "show_general_conditions": show_general_conditions,
        "await_acknowledge": await_acknowledge,
        "ask_disease": ask_disease,
        "ask_surgery": ask_surgery,
        "retrieve_ped_conditions": retrieve_ped_conditions,
        "show_underwriting_assessment": show_underwriting_assessment,
        "ask_profile": ask_profile,
        "recommendation_engine": recommendation_engine,
        "retrieve_evidence": retrieve_evidence,
        "generate_explanation": generate_explanation,
        "validate_response": validate_response,
        "fallback_response": fallback_response,
        "present_recommendations": present_recommendations,
        "await_followup": await_followup,
        "handle_update": handle_update,
    }.items():
        g.add_node(name, fn)

    g.add_edge(START, "extract_scenario")
    g.add_edge("extract_scenario", "controller")

    g.add_conditional_edges("controller", route_from_state, {
        "ask_ped": "ask_ped",
        "retrieve_general_conditions": "retrieve_general_conditions",
        "await_acknowledge": "await_acknowledge",
        "ask_disease": "ask_disease",
        "ask_surgery": "ask_surgery",
        "retrieve_ped_conditions": "retrieve_ped_conditions",
        "ask_profile": "ask_profile",
        "recommendation_engine": "recommendation_engine",
    })

    for n in [
        "ask_ped",
        "await_acknowledge",
        "ask_disease",
        "ask_surgery",
        "show_underwriting_assessment",
        "ask_profile",
    ]:
        g.add_edge(n, "controller")

    # No-PED path
    g.add_edge("retrieve_general_conditions", "show_general_conditions")
    g.add_edge("show_general_conditions", "await_acknowledge")

    # PED path
    g.add_edge("retrieve_ped_conditions", "show_underwriting_assessment")

    # Recommendation path
    g.add_edge("recommendation_engine", "retrieve_evidence")
    g.add_edge("retrieve_evidence", "generate_explanation")
    g.add_edge("generate_explanation", "validate_response")
    g.add_conditional_edges("validate_response", route_validation, {
        "pass": "present_recommendations",
        "retry": "generate_explanation",
        "fallback": "fallback_response",
    })
    g.add_edge("fallback_response", "present_recommendations")
    g.add_edge("present_recommendations", "await_followup")
    g.add_edge("await_followup", "handle_update")
    g.add_conditional_edges("handle_update", route_after_update, {
        "controller": "controller",
        "end": END,
    })

    return g.compile(checkpointer=checkpointer)
