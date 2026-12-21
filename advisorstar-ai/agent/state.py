"""State definition for the AdvisorStar 2.0 dynamic tool-calling agent."""

from __future__ import annotations

from typing import Annotated, Any, Optional, TypedDict

from langgraph.graph.message import add_messages


class AdvisorAgentState(TypedDict, total=False):
    messages: Annotated[list[Any], add_messages]

    # Request / authorization context (scoped per session)
    advisor_id: str
    advisor_role: str
    customer_id: Optional[int]

    # Loop & safety controls
    tool_call_count: int
    iteration_count: int
    max_tool_calls: int
    max_iterations: int

    # Guardrail flags
    blocked: bool
    guardrail_reason: Optional[str]

    # Execution transparency (actual tool executions only)
    execution_trace: list[dict[str, Any]]
    collected_tool_outputs: list[dict[str, Any]]

    # Final structured output
    structured_response: Optional[dict[str, Any]]
