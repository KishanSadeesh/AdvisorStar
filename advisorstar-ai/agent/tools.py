"""Six custom LangGraph agent tools for AdvisorStar 2.0.

All tools reuse deterministic business rules (domain/rules.py), pure pgvector RAG
(rag/pgvector_store.py), and authenticated Spring Boot REST APIs (customer_tools.py).
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from customer_tools import get_customer_by_id, search_customers_by_name
from domain.rules import (
    calculate_waiting_period_rules,
    check_policy_eligibility,
    compare_policy_options,
    normalize_policy_name,
    recommend_policies,
)
from rag.pgvector_store import PgVectorUnavailableError, get_rag_store

logger = logging.getLogger(__name__)

# User-facing status labels for transparent execution trace
TOOL_STATUS_LABELS: dict[str, str] = {
    "get_customer_profile": "Retrieving customer details",
    "search_policies": "Searching suitable policies",
    "retrieve_policy_clauses": "Checking policy clauses and disease coverage",
    "check_eligibility": "Validating eligibility rules",
    "calculate_waiting_period": "Verifying waiting periods",
    "compare_policies": "Comparing policy benefits",
}


class GetCustomerProfileInput(BaseModel):
    customer_id: Optional[int] = Field(default=None, ge=1, description="Numeric PostgreSQL customer ID (e.g. 101).")
    name: Optional[str] = Field(default=None, min_length=1, max_length=120, description="Customer name to search (e.g. 'Ravi').")


class SearchPoliciesInput(BaseModel):
    age: Optional[int] = Field(default=None, ge=0, le=120, description="Primary customer age in years.")
    gender: Optional[str] = Field(default=None, description="Customer gender ('male' or 'female') if known.")
    customer_type: str = Field(default="individual", description="'individual' or 'family'.")
    sum_insured: Optional[int] = Field(default=None, ge=100_000, description="Desired sum insured in INR (e.g. 1000000 for 10 lakh).")
    has_ped: bool = Field(default=False, description="True if customer has pre-existing diseases.")
    ped_diseases: list[str] = Field(default_factory=list, description="List of declared pre-existing diseases.")
    had_surgery: bool = Field(default=False, description="True if customer had prior surgery.")
    family_members: list[dict[str, Any]] = Field(default_factory=list, description="Optional list of family members [{relation, age}].")


class RetrievePolicyClausesInput(BaseModel):
    query: str = Field(..., min_length=3, max_length=500, description="Semantic query for policy clauses, exclusions, or waiting periods.")
    policy_name: Optional[str] = Field(default=None, description="Optional policy filter ('Super Star', 'Star Health Assure', 'Star Women Care').")
    category: Optional[str] = Field(
        default=None,
        description="Optional metadata category filter: waiting_period, exclusion, eligibility, benefit, underwriting, general.",
    )
    disease: Optional[str] = Field(default=None, description="Optional disease metadata tag (e.g. diabetes, hypertension, heart, cataract).")
    k: int = Field(default=4, ge=1, le=8, description="Maximum number of policy excerpts to retrieve.")


class CheckEligibilityInput(BaseModel):
    policy_name: str = Field(..., min_length=2, description="Policy name or alias (e.g. 'Super Star', 'Star Health Assure', 'Star Women Care').")
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[str] = Field(default=None)
    customer_type: str = Field(default="individual")
    sum_insured: Optional[int] = Field(default=None, ge=100_000)
    has_ped: bool = Field(default=False)
    ped_diseases: list[str] = Field(default_factory=list)
    had_surgery: bool = Field(default=False)
    family_members: list[dict[str, Any]] = Field(default_factory=list)


class CalculateWaitingPeriodInput(BaseModel):
    policy_name: Optional[str] = Field(default=None, description="Policy name to evaluate; omit to check all catalog policies.")
    disease: Optional[str] = Field(default=None, description="Specific disease/condition (e.g. 'diabetes', 'cataract', 'hypertension').")
    has_ped: Optional[bool] = Field(default=None, description="Whether the disease is pre-existing.")
    optional_riders: list[str] = Field(default_factory=list, description="Optional riders such as ['Quick Shield'].")


class ComparePoliciesInput(BaseModel):
    policy_names: list[str] = Field(..., min_length=2, max_length=4, description="List of 2-4 policy names to compare.")
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[str] = Field(default=None)
    customer_type: str = Field(default="individual")
    sum_insured: Optional[int] = Field(default=None, ge=100_000)
    has_ped: bool = Field(default=False)
    ped_diseases: list[str] = Field(default_factory=list)


@tool(args_schema=GetCustomerProfileInput)
def get_customer_profile(customer_id: Optional[int] = None, name: Optional[str] = None) -> dict[str, Any]:
    """Retrieve an authorized customer profile from PostgreSQL via Spring Boot REST APIs using customer_id or name.

    Use this tool whenever the advisor asks about a specific stored customer (e.g., 'customer 101' or 'Ravi').
    Do NOT call this tool for anonymous or general policy questions.
    """
    start = time.perf_counter()
    if customer_id is None and not (name and name.strip()):
        return {
            "tool": "get_customer_profile",
            "status": "error",
            "error": "Provide either customer_id or name to look up a customer.",
        }

    try:
        if customer_id is not None:
            logger.info("Tool get_customer_profile lookup by id=%s", customer_id)
            customer = get_customer_by_id(customer_id)
            if not customer:
                return {
                    "tool": "get_customer_profile",
                    "status": "not_found",
                    "message": f"No customer with ID {customer_id} was found.",
                    "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                }
            return {
                "tool": "get_customer_profile",
                "status": "ok",
                "customer": customer,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
            }

        logger.info("Tool get_customer_profile lookup by name=%s", name)
        matches = search_customers_by_name(name.strip())
        if not matches:
            return {
                "tool": "get_customer_profile",
                "status": "not_found",
                "message": f"No customer named '{name.strip()}' was found.",
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
            }
        if len(matches) > 1:
            return {
                "tool": "get_customer_profile",
                "status": "multiple_matches",
                "matches": matches,
                "message": f"Multiple customers matched '{name.strip()}'. Ask the advisor to specify customer ID.",
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
            }
        return {
            "tool": "get_customer_profile",
            "status": "ok",
            "customer": matches[0],
            "latency_ms": round((time.perf_counter() - start) * 1000, 1),
        }
    except PermissionError as exc:
        logger.warning("Unauthorized customer lookup: %s", exc)
        return {
            "tool": "get_customer_profile",
            "status": "unauthorized",
            "error": str(exc),
        }
    except Exception as exc:
        logger.exception("Customer lookup failed: %s", exc)
        return {
            "tool": "get_customer_profile",
            "status": "error",
            "error": f"Unable to retrieve customer details from Spring Boot backend: {exc}",
        }


@tool(args_schema=SearchPoliciesInput)
def search_policies(
    age: Optional[int] = None,
    gender: Optional[str] = None,
    customer_type: str = "individual",
    sum_insured: Optional[int] = None,
    has_ped: bool = False,
    ped_diseases: Optional[list[str]] = None,
    had_surgery: bool = False,
    family_members: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Search and rank suitable health insurance policies using deterministic suitability rules.

    Use this tool when recommending policies for a customer profile or scenario.
    """
    try:
        recs = recommend_policies(
            age=age,
            gender=gender,
            customer_type=customer_type,
            sum_insured=sum_insured,
            has_ped=has_ped,
            ped_diseases=ped_diseases or [],
            had_surgery=had_surgery,
            family_members=family_members or [],
        )
        return {
            "tool": "search_policies",
            "status": "ok" if recs else "no_matches",
            "policies": recs,
            "missing_fields": [
                field
                for field, value in (("age", age), ("sum_insured", sum_insured))
                if value is None
            ],
        }
    except Exception as exc:
        logger.exception("search_policies failed: %s", exc)
        return {"tool": "search_policies", "status": "error", "error": str(exc), "policies": []}


@tool(args_schema=RetrievePolicyClausesInput)
def retrieve_policy_clauses(
    query: str,
    policy_name: Optional[str] = None,
    category: Optional[str] = None,
    disease: Optional[str] = None,
    k: int = 4,
) -> dict[str, Any]:
    """Retrieve verified policy clauses, exclusions, waiting periods, and conditions using pgvector semantic RAG.

    Use this tool to gather cited source evidence from official policy PDFs stored in pgvector.
    """
    canonical_policy = normalize_policy_name(policy_name) if policy_name else None
    try:
        store = get_rag_store()
        hits = store.query(
            query_text=query,
            k=k,
            policy_name=canonical_policy or policy_name,
            category=category,
            disease=disease,
        )
        if not hits:
            return {
                "tool": "retrieve_policy_clauses",
                "status": "unverified",
                "message": "No matching verified clauses found in the pgvector policy knowledge base.",
                "clauses": [],
                "citations": [],
            }
        citations = [
            {
                "policy_name": h["policy_name"],
                "source": h["source"],
                "version": h["version"],
                "page": h["page"],
                "clause_ref": h.get("clause_ref"),
                "category": h.get("category"),
                "similarity": h.get("similarity"),
            }
            for h in hits
        ]
        return {
            "tool": "retrieve_policy_clauses",
            "status": "ok",
            "clauses": hits,
            "citations": citations,
        }
    except PgVectorUnavailableError as exc:
        logger.warning("pgvector RAG unavailable: %s", exc)
        return {
            "tool": "retrieve_policy_clauses",
            "status": "rag_unavailable",
            "error": str(exc),
            "message": "Policy document vector store (pgvector) is currently unavailable; clauses cannot be verified right now.",
            "clauses": [],
            "citations": [],
        }
    except Exception as exc:
        logger.exception("retrieve_policy_clauses failed: %s", exc)
        return {
            "tool": "retrieve_policy_clauses",
            "status": "error",
            "error": str(exc),
            "clauses": [],
            "citations": [],
        }


@tool(args_schema=CheckEligibilityInput)
def check_eligibility(
    policy_name: str,
    age: Optional[int] = None,
    gender: Optional[str] = None,
    customer_type: str = "individual",
    sum_insured: Optional[int] = None,
    has_ped: bool = False,
    ped_diseases: Optional[list[str]] = None,
    had_surgery: bool = False,
    family_members: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Validate a customer against deterministic insurance eligibility rules for a specific policy."""
    try:
        result = check_policy_eligibility(
            policy_name=policy_name,
            age=age,
            gender=gender,
            customer_type=customer_type,
            sum_insured=sum_insured,
            has_ped=has_ped,
            ped_diseases=ped_diseases or [],
            had_surgery=had_surgery,
            family_members=family_members or [],
        )
        return {"tool": "check_eligibility", "status": "ok" if result["verified"] else "unverified", **result}
    except Exception as exc:
        logger.exception("check_eligibility failed: %s", exc)
        return {"tool": "check_eligibility", "status": "error", "error": str(exc)}


@tool(args_schema=CalculateWaitingPeriodInput)
def calculate_waiting_period(
    policy_name: Optional[str] = None,
    disease: Optional[str] = None,
    has_ped: Optional[bool] = None,
    optional_riders: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Calculate deterministic initial, specific-disease, and PED waiting periods for a policy and disease."""
    try:
        result = calculate_waiting_period_rules(
            policy_name=policy_name,
            disease=disease,
            has_ped=has_ped,
            optional_riders=optional_riders or [],
        )
        return {"tool": "calculate_waiting_period", "status": "ok" if result["verified"] else "unverified", **result}
    except Exception as exc:
        logger.exception("calculate_waiting_period failed: %s", exc)
        return {"tool": "calculate_waiting_period", "status": "error", "error": str(exc)}


@tool(args_schema=ComparePoliciesInput)
def compare_policies(
    policy_names: list[str],
    age: Optional[int] = None,
    gender: Optional[str] = None,
    customer_type: str = "individual",
    sum_insured: Optional[int] = None,
    has_ped: bool = False,
    ped_diseases: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Compare 2 to 4 policies side-by-side on coverage, exclusions, waiting periods, suitability, and premium status."""
    try:
        result = compare_policy_options(
            policy_names=policy_names,
            age=age,
            gender=gender,
            customer_type=customer_type,
            sum_insured=sum_insured,
            has_ped=has_ped,
            ped_diseases=ped_diseases or [],
        )
        return {"tool": "compare_policies", "status": "ok" if result["verified"] else "unverified", **result}
    except Exception as exc:
        logger.exception("compare_policies failed: %s", exc)
        return {"tool": "compare_policies", "status": "error", "error": str(exc)}


ADVISOR_TOOLS = [
    get_customer_profile,
    search_policies,
    retrieve_policy_clauses,
    check_eligibility,
    calculate_waiting_period,
    compare_policies,
]
