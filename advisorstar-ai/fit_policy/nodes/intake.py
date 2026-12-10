import json
from typing import Any, Literal, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..config import invoke_llm
from ..state import FitPolicyState


def _coerce_null_str(v: Any) -> Any:
    if isinstance(v, str) and v.strip().lower() in ("none", "null", "n/a", ""):
        return None
    return v


class FamilyMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relation: str = Field(description="Relationship to primary proposer, e.g. self, spouse, child, parent")
    age: Optional[int] = Field(default=None, description="Age in years if mentioned")

    @field_validator("age", mode="before")
    @classmethod
    def _clean_age(cls, v: Any) -> Any:
        return _coerce_null_str(v)


class ScenarioExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    has_ped: Optional[bool] = Field(default=None, description="Whether customer has any pre-existing disease")
    ped_diseases: list[str] = Field(default_factory=list, description="List of pre-existing diseases")
    had_surgery: Optional[bool] = Field(default=None, description="Whether customer had previous surgery")
    surgery_type: Optional[str] = Field(default=None, description="Type of surgery if any")
    surgery_date: Optional[str] = Field(default=None, description="Year or date of surgery if any")
    age: Optional[int] = Field(default=None, description="Primary customer age in years")
    customer_type: Optional[Literal["individual", "family"]] = Field(default=None)
    family_members: list[FamilyMember] = Field(default_factory=list, description="List of family members")
    sum_insured: Optional[int] = Field(default=None, description="Sum insured in INR, e.g. 1000000 for 10 Lakhs")

    @field_validator(
        "has_ped", "had_surgery", "surgery_type", "surgery_date", "age", "customer_type", "sum_insured",
        mode="before",
    )
    @classmethod
    def _clean_null_strings(cls, v: Any) -> Any:
        return _coerce_null_str(v)


def extract_scenario(state: FitPolicyState) -> dict:
    human_msgs = [m for m in state.get("messages", []) if isinstance(m, HumanMessage)]
    if not human_msgs:
        return {}

    scenario_text = human_msgs[-1].content
    parsed: ScenarioExtraction = invoke_llm([
        SystemMessage(content=(
            "Extract structured health insurance advisor scenario fields. "
            "Convert Lakhs to INR integers (e.g., 10 Lakhs = 1000000). "
            "Leave unknown fields as None or empty list."
        )),
        HumanMessage(content=scenario_text),
    ], schema=ScenarioExtraction, task="extract")

    updates: dict[str, Any] = {}
    if state.get("has_ped") is None and parsed.has_ped is not None:
        updates["has_ped"] = parsed.has_ped
    if not state.get("ped_diseases") and parsed.ped_diseases:
        updates["ped_diseases"] = parsed.ped_diseases
    if state.get("had_surgery") is None and parsed.had_surgery is not None:
        updates["had_surgery"] = parsed.had_surgery
    if state.get("surgery_details") is None and parsed.had_surgery:
        updates["surgery_details"] = {
            "type": parsed.surgery_type or "Reported Surgery",
            "date": parsed.surgery_date or "Unspecified",
        }
    if state.get("age") is None and parsed.age is not None:
        updates["age"] = parsed.age
    if state.get("customer_type") is None and parsed.customer_type is not None:
        updates["customer_type"] = parsed.customer_type
    if not state.get("family_members") and parsed.family_members:
        updates["family_members"] = [m.model_dump() for m in parsed.family_members]
    if state.get("sum_insured") is None and parsed.sum_insured is not None:
        updates["sum_insured"] = parsed.sum_insured

    return updates


def controller(state: FitPolicyState) -> dict:
    """Pure Python state inspector; routing is performed by route_from_state."""
    return {}
