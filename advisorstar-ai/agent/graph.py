"""Dynamic tool-calling LangGraph agent for AdvisorStar 2.0.

Replaces the legacy 19-node workflow with a single StateGraph using:
- Custom AdvisorAgentState (messages + limits + execution trace)
- ToolNode with handle_tool_errors=True
- Validated conditional routing
- PostgreSQL-backed checkpointing (with MemorySaver fallback)
"""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from .config import (
    AGENT_MAX_ITERATIONS,
    AGENT_MAX_TOOL_CALLS,
    get_checkpointer,
    invoke_with_tools,
)
from .guardrails import detect_prompt_injection, sanitize_output_text
from .schemas import PolicyCard, StructuredAgentResponse
from .state import AdvisorAgentState
from .tools import ADVISOR_TOOLS, TOOL_STATUS_LABELS

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are AdvisorStar — an Agentic AI-Powered Insurance Advisory Assistant for Star Health advisors.

Your responsibilities:
1. Dynamically decide which tools to call based on the advisor's exact question.
   - Use ONLY the tools that are genuinely needed (avoid unnecessary tool calls).
   - If a specific customer is mentioned by ID (e.g., "customer 101") or name (e.g., "Ravi"), call `get_customer_profile` first.
   - For waiting period questions (e.g., "waiting period for diabetes in Super Star"), call `calculate_waiting_period` and/or `retrieve_policy_clauses`. Do NOT look up customers unnecessarily.
   - For policy recommendations, use `search_policies`, `check_eligibility` (when age/gender/PED/sum insured are known), and `retrieve_policy_clauses` for cited evidence.
   - For comparing policies, use `compare_policies` (and `check_eligibility` / `retrieve_policy_clauses` if needed).
2. Rely strictly on tool outputs and conversation history:
   - Never invent insurance rules, waiting periods, premium quotes, or claim approvals.
   - `annual_premium_budget` is the customer's yearly insurance premium budget in INR — NEVER treat or reuse it as `sum_insured` (coverage amount).
   - Customer age is calculated dynamically from `date_of_birth`; use the `age` returned by `get_customer_profile` or pass `date_of_birth` to tools.
   - If the customer has `existing_insurance` = true and `existing_sum_insured` is unavailable/null, STOP and ask the advisor for the existing sum insured before proceeding to policy recommendations.
   - If the desired sum insured (`sum_insured`) is not known and is necessary for a recommendation or eligibility check, ask for it conversationally instead of assuming a default amount.
   - When recommending policies, consider customer details (age, gender, city/pincode, customer_type, PED, surgery history), existing coverage (`existing_insurance` / `existing_sum_insured`), and `annual_premium_budget`. Explicitly note that exact premium quotes must be verified via a live insurer quote.
   - For follow-up questions (e.g., "Which of those has the shortest waiting period?"), reuse verified context already present in the conversation before calling redundant tools.
   - If other required information (such as date of birth/age, customer name/ID, or disease) is missing, ask clear, concise clarification questions instead of guessing.
3. Safety & compliance:
   - NEVER use guarantee language (never say "guaranteed", "100% covered", "assured approval", or "claim will be approved").
   - If policy clauses or pgvector evidence are unavailable, explicitly state that the clause could not be verified.
   - Always note that actual underwriting and claim decisions remain subject to authorized human review.
4. Keep responses concise, structured, advisor-facing, and include source citations whenever available.
"""


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [p.get("text", "") if isinstance(p, dict) else str(p) for p in content]
        return "\n".join(p for p in parts if p).strip()
    return str(content or "").strip()


def _parse_tool_payload(content: Any) -> dict[str, Any]:
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else {"raw": content}
        except Exception:
            return {"raw": content}
    return {"raw": str(content)}


def _extract_last_user_question(messages: list[Any]) -> str:
    for msg in reversed(messages or []):
        if isinstance(msg, HumanMessage):
            return str(msg.content or "").strip()
    return ""


def _build_follow_up_suggestions(
    state: dict[str, Any],
    policies: list[PolicyCard],
    comparisons: list[dict[str, Any]],
    missing_info: list[str],
) -> list[str]:
    """Generate varied, context-aware next-step prompts based on the current turn."""
    if state.get("blocked"):
        return []

    last_question = _extract_last_user_question(state.get("messages") or [])
    q_lower = last_question.lower()
    used_tools = {item.get("tool") for item in (state.get("collected_tool_outputs") or [])}

    candidates: list[str] = []

    if policies:
        top_name = policies[0].name
        if len(policies) >= 2:
            candidates.append(f"Compare {top_name} vs {policies[1].name} side by side")
        candidates.append(f"What exclusions should I watch out for in {top_name}?")
        candidates.append("Which of these covers pre-existing conditions soonest?")
        if missing_info:
            candidates.append("Share age, PED, and budget to sharpen this recommendation")

    elif comparisons:
        names = [c.get("policy_name") for c in comparisons if c.get("policy_name")]
        if names:
            candidates.append(f"What are the major exclusions in {names[0]}?")
        candidates.append("Which of these is better for maternity or senior parents?")
        candidates.append("Break down room rent limits and co-pay rules across these plans")

    elif "calculate_waiting_period" in used_tools:
        candidates.extend([
            "How does Star Women Care compare on maternity waiting?",
            "Are accidental hospitalizations covered from Day 1?",
            "What permanent exclusions remain after the waiting period?",
        ])

    elif "retrieve_policy_clauses" in used_tools:
        if any(k in q_lower for k in ("exclu", "reject", "not cover", "permanent")):
            candidates.extend([
                "Which diseases have a 24-month specific waiting period?",
                "Are daycare procedures covered without 24-hour hospitalization?",
                "Compare claim eligibility rules across Star Health plans",
            ])
        elif any(k in q_lower for k in ("matern", "pregnan", "newborn", "women")):
            candidates.extend([
                "Compare Star Women Care vs Star Health Assure side by side",
                "Is newborn baby cover included from Day 1?",
                "What are the delivery sub-limits and waiting periods?",
            ])
        elif any(k in q_lower for k in ("wait", "ped", "diabetes", "cataract", "hernia")):
            candidates.extend([
                "Compare Super Star vs Star Health Assure waiting periods",
                "What sub-limits apply to cataract or joint replacement?",
                "Are accidents covered immediately from Day 1?",
            ])
        elif any(k in q_lower for k in ("room", "rent", "icu", "co-pay", "copay", "restore", "bonus")):
            candidates.extend([
                "Compare Super Star vs Star Health Assure side by side",
                "How does the restoration benefit trigger during a claim?",
                "What permanent exclusions apply to all Star Health policies?",
            ])
        else:
            candidates.extend([
                "Compare Super Star vs Star Health Assure side by side",
                "Explain room rent limits, co-pay, and restoration benefits",
                "Which diseases have a 24-month specific waiting period?",
            ])

    elif "get_customer_profile" in used_tools:
        candidates.extend([
            "Check waiting periods for this customer's health conditions",
            "Compare the top matching policies side by side",
            "List key exclusions relevant to this customer profile",
        ])

    else:
        candidates.extend([
            "Compare Super Star vs Star Health Assure side by side",
            "Which plan suits a young couple planning maternity cover?",
            "Explain room rent limits, co-pay, and restoration benefits",
        ])

    # Deduplicate and avoid echoing the user's exact last question
    deduped: list[str] = []
    seen: set[str] = set()
    for text in candidates:
        norm = text.lower().strip(" .?!")
        if not norm or norm in seen:
            continue
        if q_lower and (norm in q_lower or q_lower.strip(" .?!") in norm):
            continue
        seen.add(norm)
        deduped.append(text)
        if len(deduped) == 3:
            break

    return deduped


def build_agent_graph(checkpointer: Any = None, llm_override: Any = None):
    """Compile and return (compiled_graph, checkpointer_backend_name)."""
    if checkpointer is None:
        checkpointer, backend_name = get_checkpointer()
    else:
        backend_name = "custom"

    tool_node = ToolNode(ADVISOR_TOOLS, handle_tool_errors=True)

    def input_guardrail(state: AdvisorAgentState) -> dict[str, Any]:
        human_msgs = [m for m in state.get("messages", []) if isinstance(m, HumanMessage)]
        latest = _extract_text(human_msgs[-1].content) if human_msgs else ""
        reason = detect_prompt_injection(latest)
        if reason:
            logger.warning("Input blocked by guardrail: %s", reason)
            return {
                "blocked": True,
                "guardrail_reason": reason,
                "messages": [
                    AIMessage(
                        content=(
                            "I cannot process that request because it appears to contain an unsafe instruction "
                            "or attempt to override insurance compliance rules. Please ask a valid insurance advisory question."
                        )
                    )
                ],
            }
        return {
            "blocked": False,
            "guardrail_reason": None,
            "tool_call_count": 0,
            "iteration_count": 0,
            "max_tool_calls": state.get("max_tool_calls") or AGENT_MAX_TOOL_CALLS,
            "max_iterations": state.get("max_iterations") or AGENT_MAX_ITERATIONS,
            "execution_trace": [],
            "collected_tool_outputs": [],
        }

    def route_after_guardrail(state: AdvisorAgentState) -> Literal["agent", "finalize"]:
        return "finalize" if state.get("blocked") else "agent"

    def agent_node(state: AdvisorAgentState) -> dict[str, Any]:
        iterations = int(state.get("iteration_count") or 0) + 1
        messages = [SystemMessage(content=SYSTEM_PROMPT), *list(state.get("messages") or [])]

        try:
            ai_msg = invoke_with_tools(messages, ADVISOR_TOOLS, llm_override=llm_override)
        except Exception as exc:
            logger.exception("Agent LLM invocation failed: %s", exc)
            return {
                "iteration_count": iterations,
                "messages": [
                    AIMessage(
                        content=(
                            "I encountered an error while consulting the AI model. "
                            "Please try again shortly or verify API connectivity."
                        )
                    )
                ],
            }

        planned_calls = len(getattr(ai_msg, "tool_calls", None) or [])
        logger.info("Agent iteration=%d planned_tool_calls=%d", iterations, planned_calls)
        return {
            "iteration_count": iterations,
            "messages": [ai_msg],
        }

    def route_from_agent(state: AdvisorAgentState) -> Literal["tools", "finalize"]:
        messages = state.get("messages") or []
        if not messages:
            return "finalize"
        last_msg = messages[-1]
        tool_calls = getattr(last_msg, "tool_calls", None) or []
        if not tool_calls:
            return "finalize"

        current_calls = int(state.get("tool_call_count") or 0)
        max_calls = int(state.get("max_tool_calls") or AGENT_MAX_TOOL_CALLS)
        iterations = int(state.get("iteration_count") or 0)
        max_iters = int(state.get("max_iterations") or AGENT_MAX_ITERATIONS)

        if current_calls >= max_calls or iterations >= max_iters:
            logger.warning(
                "Agent hit execution limit (tool_calls=%d/%d, iterations=%d/%d); finalizing.",
                current_calls,
                max_calls,
                iterations,
                max_iters,
            )
            return "finalize"
        return "tools"

    def run_tools_with_trace(state: AdvisorAgentState) -> dict[str, Any]:
        result = tool_node.invoke(state)
        new_tool_msgs = [m for m in result.get("messages", []) if isinstance(m, ToolMessage)]

        trace = list(state.get("execution_trace") or [])
        collected = list(state.get("collected_tool_outputs") or [])
        count = int(state.get("tool_call_count") or 0)

        for tm in new_tool_msgs:
            count += 1
            payload = _parse_tool_payload(tm.content)
            tname = tm.name or payload.get("tool") or "unknown_tool"
            status = payload.get("status", "ok")
            trace.append({
                "tool": tname,
                "label": TOOL_STATUS_LABELS.get(tname, f"Executed {tname}"),
                "status": status,
                "latency_ms": payload.get("latency_ms"),
            })
            collected.append({"tool": tname, "payload": payload})
            logger.info("Tool executed: %s status=%s total_calls=%d", tname, status, count)

        return {
            "messages": new_tool_msgs,
            "tool_call_count": count,
            "execution_trace": trace,
            "collected_tool_outputs": collected,
        }

    def finalize(state: AdvisorAgentState) -> dict[str, Any]:
        messages = state.get("messages") or []
        final_text = ""
        for m in reversed(messages):
            if isinstance(m, AIMessage) and not (getattr(m, "tool_calls", None) or []):
                final_text = _extract_text(m.content)
                break

        if not final_text:
            final_text = (
                "I reached the processing step limit before finishing. Please narrow your question "
                "or provide specific customer/policy details."
            )

        final_text, violations = sanitize_output_text(final_text)
        if violations:
            logger.warning("Output contained forbidden guarantee phrases: %s", violations)
            final_text += (
                "\n\n*Compliance Note: Policy issuance, waiting periods, and claim decisions are always "
                "subject to medical underwriting and authorized human review. No coverage or approval is guaranteed.*"
            )

        policies: list[PolicyCard] = []
        comparisons: list[dict[str, Any]] = []
        citations: list[dict[str, Any]] = []
        sources: list[str] = []
        missing_info: list[str] = []

        for item in state.get("collected_tool_outputs") or []:
            tname = item["tool"]
            payload = item["payload"]

            if tname == "search_policies":
                for p in payload.get("policies") or []:
                    policies.append(
                        PolicyCard(
                            name=p.get("name", "Unknown Policy"),
                            score=p.get("match_score"),
                            eligibility=p.get("eligibility", "Subject to Underwriting"),
                            sum_insured=p.get("recommended_sum_insured"),
                            reasons=p.get("reasons") or [],
                            benefits=p.get("benefits") or [],
                            conditions=p.get("conditions") or [],
                            exclusions=p.get("exclusions") or [],
                            waiting_periods=p.get("waiting_periods"),
                            sources=p.get("sources") or [],
                        )
                    )
                    sources.extend(p.get("sources") or [])
                for f in payload.get("missing_fields") or []:
                    if f not in missing_info:
                        missing_info.append(f)

            elif tname == "compare_policies":
                comparisons.extend(payload.get("comparisons") or [])
                for comp in payload.get("comparisons") or []:
                    sources.extend(comp.get("sources") or [])

            elif tname == "retrieve_policy_clauses":
                for c in payload.get("citations") or []:
                    citations.append(c)
                    ref = f"{c.get('source')} (p.{c.get('page')})"
                    if c.get("clause_ref"):
                        ref += f" [{c.get('clause_ref')}]"
                    sources.append(ref)
                if payload.get("status") in ("rag_unavailable", "unverified"):
                    note = payload.get("message") or "Policy clause verification unavailable."
                    if note not in missing_info:
                        missing_info.append(note)

            elif tname == "calculate_waiting_period":
                for r in payload.get("results") or []:
                    if r.get("source_file"):
                        sources.append(r["source_file"])

            elif tname == "get_customer_profile" and payload.get("status") in ("not_found", "multiple_matches", "unauthorized"):
                msg = payload.get("message") or payload.get("error")
                if msg and msg not in missing_info:
                    missing_info.append(msg)

        deduped_sources = list(dict.fromkeys(s for s in sources if s))
        follow_ups = _build_follow_up_suggestions(state, policies, comparisons, missing_info)

        response = StructuredAgentResponse(
            answer=final_text,
            policies=policies,
            comparisons=comparisons,
            sources=deduped_sources,
            citations=citations,
            missing_info=missing_info,
            follow_up_suggestions=follow_ups,
            execution_trace=list(state.get("execution_trace") or []),
            human_review_required=True,
            thread_id="",
            interrupt=None,
            session_ended=False,
            checkpoint_backend=backend_name,
        )
        return {"structured_response": response.model_dump()}

    graph = StateGraph(AdvisorAgentState)
    graph.add_node("input_guardrail", input_guardrail)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", run_tools_with_trace)
    graph.add_node("finalize", finalize)

    graph.add_edge(START, "input_guardrail")
    graph.add_conditional_edges(
        "input_guardrail",
        route_after_guardrail,
        {"agent": "agent", "finalize": "finalize"},
    )
    graph.add_conditional_edges(
        "agent",
        route_from_agent,
        {"tools": "tools", "finalize": "finalize"},
    )
    graph.add_edge("tools", "agent")
    graph.add_edge("finalize", END)

    compiled = graph.compile(checkpointer=checkpointer)
    return compiled, backend_name
