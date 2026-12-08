import re
from typing import Any, Literal, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field

from ..config import LLM
from ..state import FitPolicyState


class FamilyMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relation: str = Field(description="Relationship to primary proposer, e.g. self, spouse, child, parent")
    age: Optional[int] = Field(default=None, description="Age in years if mentioned")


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


def _heuristic_extract(text: str) -> ScenarioExtraction:
    """Deterministic fallback extractor when no LLM API key is configured."""
    lower = text.lower()
    known_diseases = ["diabetes", "bp", "blood pressure", "hypertension", "heart", "kidney", "cancer", "asthma"]
    found_diseases = [d.title() for d in known_diseases if d in lower]
    if "blood pressure" in lower and "Bp" in found_diseases:
        found_diseases.remove("Bp")

    has_ped: Optional[bool] = None
    if any(p in lower for p in ["no ped", "no pre-existing", "no preexisting", "healthy", "without any disease"]):
        has_ped = False
    elif found_diseases or any(p in lower for p in ["has ped", "pre-existing", "preexisting"]):
        has_ped = True

    had_surgery: Optional[bool] = None
    surgery_type: Optional[str] = None
    surgery_date: Optional[str] = None
    if "no surgery" in lower or "never had surgery" in lower:
        had_surgery = False
    elif "surgery" in lower:
        had_surgery = True
        m_type = re.search(r"([a-zA-Z]+\s+surgery)", lower)
        surgery_type = m_type.group(1).title() if m_type else "Reported Surgery"
        m_year = re.search(r"\b(19\d{2}|20\d{2})\b", lower)
        surgery_date = m_year.group(1) if m_year else "Unspecified"

    age: Optional[int] = None
    m_age = re.search(r"\b(\d{2})\s*(?:year|yr|y/o|years old)\b", lower)
    if m_age:
        age = int(m_age.group(1))

    customer_type: Optional[Literal["individual", "family"]] = None
    family_members: list[FamilyMember] = []
    if any(w in lower for w in ["family", "floater", "spouse", "wife", "husband", "child", "kids"]):
        customer_type = "family"
        family_members = [
            FamilyMember(relation="self", age=age or 35),
            FamilyMember(relation="spouse", age=(age or 35) - 2),
        ]
    elif "individual" in lower or "single" in lower:
        customer_type = "individual"

    sum_insured: Optional[int] = None
    m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|l)\b", lower)
    m_cr = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", lower)
    if m_lakh:
        sum_insured = int(float(m_lakh.group(1)) * 100_000)
    elif m_cr:
        sum_insured = int(float(m_cr.group(1)) * 10_000_000)

    return ScenarioExtraction(
        has_ped=has_ped,
        ped_diseases=found_diseases,
        had_surgery=had_surgery,
        surgery_type=surgery_type,
        surgery_date=surgery_date,
        age=age,
        customer_type=customer_type,
        family_members=family_members,
        sum_insured=sum_insured,
    )


def extract_scenario(state: FitPolicyState) -> dict:
    human_msgs = [m for m in state.get("messages", []) if isinstance(m, HumanMessage)]
    if not human_msgs:
        return {}

    scenario_text = human_msgs[-1].content
    if LLM is not None:
        structured_llm = LLM.with_structured_output(ScenarioExtraction)
        parsed: ScenarioExtraction = structured_llm.invoke([
            SystemMessage(content=(
                "Extract structured health insurance advisor scenario fields. "
                "Convert Lakhs to INR integers (e.g., 10 Lakhs = 1000000). "
                "Leave unknown fields as None or empty list."
            )),
            HumanMessage(content=scenario_text),
        ])
    else:
        parsed = _heuristic_extract(scenario_text)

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
