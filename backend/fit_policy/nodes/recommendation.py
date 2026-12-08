from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict

from ..config import LLM
from ..rag import RAG
from ..state import FitPolicyState


def recommendation_engine(state: FitPolicyState) -> dict:
    """
    Deterministic suitability matrix aligned with Advisor_Knowledge_Base.pdf (Section 6)
    and policy eligibility rules in backend/knowledge/.
    """
    age = state.get("age") or 30
    ctype = state.get("customer_type") or "individual"
    sum_insured = state.get("sum_insured") or 1_000_000
    has_ped = bool(state.get("has_ped"))
    had_surgery = bool(state.get("had_surgery"))

    if age < 30 and ctype == "individual":
        candidates = [
            ("Super Star", 94, "Strong fit for young adults; customizable covers, Freeze Your Age, and restoration."),
            ("Young Star", 89, "Designed for ages 18-30 with affordable entry premiums and upgrade path."),
            ("Star Comprehensive", 84, "Broad all-round hospitalization coverage for long-term continuity."),
        ]
    elif 30 <= age <= 45 and ctype == "individual":
        candidates = [
            ("Super Star", 95, "Top individual fit for ages 30-45 with no room-rent capping and unlimited restoration options."),
            ("Star Flexi", 88, "Flexible sum insured options (7.5L-100L) and loyalty bonus multipliers."),
            ("Star Comprehensive", 85, "Established comprehensive individual protection with broad inpatient benefits."),
        ]
    elif 30 <= age <= 45 and ctype == "family":
        candidates = [
            ("Super Star", 95, "Ideal family floater with automatic restoration and customizable family benefits."),
            ("Family Health Optima", 89, "Tailored family floater structure for multi-member households."),
            ("Star Comprehensive", 85, "Strong family coverage across hospitalization and maternity/wellness options."),
        ]
    else:  # age > 45 (or family outside 30-45)
        candidates = [
            ("Super Star", 93, "Broad entry-age eligibility and customizable long-term protection for age 45+."),
            ("Star Health Assure", 90, "Balanced mid-to-high sum insured options and strong family/senior suitability."),
            ("Star Comprehensive", 84, "Comprehensive coverage suitable for mature age brackets."),
        ]

    recommendations = []
    for name, base_score, rule_reason in candidates:
        score = base_score
        if sum_insured >= 2_000_000 and name in ("Super Star", "Star Health Assure", "Star Flexi"):
            score = min(99, score + 2)
        if has_ped and name in ("Super Star", "Star Health Assure"):
            score = min(99, score + 1)
        if had_surgery and score > 80:
            rule_reason += " Subject to medical underwriting review for prior surgery."

        recommendations.append({
            "name": name,
            "match_score": score,
            "eligibility": "Subject to Underwriting" if has_ped else "Eligible",
            "recommended_sum_insured": sum_insured,
            "rule_reasons": [rule_reason],
            "reasons": [],
            "benefits": [],
            "conditions": [],
            "sources": [],
        })

    recommendations.sort(key=lambda r: r["match_score"], reverse=True)
    return {"top_recommendations": recommendations[:3]}


def retrieve_evidence(state: FitPolicyState) -> dict:
    recs = state.get("top_recommendations", [])
    has_ped = bool(state.get("has_ped"))
    diseases = " ".join(state.get("ped_diseases", []))

    all_evidence: list[dict] = []
    updated_recs: list[dict] = []

    for rec in recs:
        policy = rec["name"]
        query = f"{policy} benefits room rent restoration waiting period {diseases if has_ped else '30 days'}"
        hits = RAG.query(query, k=3, policy_filter=policy)
        if not hits:
            hits = RAG.query(query, k=3, policy_filter=None)

        sources = list(dict.fromkeys(f"{h['source']} (p.{h['page']})" for h in hits))
        for h in hits:
            all_evidence.append({"policy": policy, **h})

        rec_copy = dict(rec)
        rec_copy["sources"] = sources
        updated_recs.append(rec_copy)

    return {"evidence": all_evidence, "top_recommendations": updated_recs}


class PolicyExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    reasons: list[str]
    benefits: list[str]
    conditions: list[str]


class ExplanationBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policies: list[PolicyExplanation]


def generate_explanation(state: FitPolicyState) -> dict:
    recs = state.get("top_recommendations", [])
    evidence = state.get("evidence", [])
    has_ped = bool(state.get("has_ped"))

    if LLM is not None:
        evidence_text = "\n".join(
            f"[{e['policy']} | {e['source']} p.{e['page']}] {e['content'][:450]}"
            for e in evidence
        )
        structured_llm = LLM.with_structured_output(ExplanationBatch)
        result: ExplanationBatch = structured_llm.invoke([
            SystemMessage(content=(
                "You are an insurance advisor assistant. Generate factual, advisor-facing reasons, "
                "benefits, and conditions for each recommended policy using ONLY the provided evidence. "
                "Do NOT use guarantee or sales language (never say guaranteed, assured approval, 100% covered). "
                "Cite policy conditions accurately."
            )),
            HumanMessage(content=(
                f"Customer profile: age={state.get('age')}, type={state.get('customer_type')}, "
                f"sum_insured={state.get('sum_insured')}, has_ped={has_ped}, diseases={state.get('ped_diseases')}.\n"
                f"Policies to explain: {[r['name'] for r in recs]}\n\n"
                f"Evidence:\n{evidence_text}"
            )),
        ])
        by_name = {p.name.lower(): p for p in result.policies}
        updated_recs = []
        for r in recs:
            rec_copy = dict(r)
            exp = by_name.get(r["name"].lower())
            if exp:
                rec_copy["reasons"] = exp.reasons
                rec_copy["benefits"] = exp.benefits
                rec_copy["conditions"] = exp.conditions
            updated_recs.append(rec_copy)
    else:
        by_policy: dict[str, list[dict]] = {}
        for e in evidence:
            by_policy.setdefault(e["policy"], []).append(e)

        updated_recs = []
        for r in recs:
            rec_copy = dict(r)
            pol_ev = by_policy.get(r["name"], [])
            snippets = [ev["content"].replace("\n", " ")[:180].strip() + "..." for ev in pol_ev[:2]]
            rec_copy["reasons"] = r["rule_reasons"] + [
                f"Matched for Sum Insured INR {r['recommended_sum_insured']:,} ({r['eligibility']})."
            ]
            rec_copy["benefits"] = snippets or ["Hospitalization coverage as per policy wording."]
            rec_copy["conditions"] = [
                "Initial 30-day waiting period applies (Day-1 cover for accidents).",
                "PED and specific disease waiting periods apply per policy wording."
                if has_ped else "Specific disease waiting periods (24/36 months) apply per policy wording.",
            ]
            updated_recs.append(rec_copy)

    return {"top_recommendations": updated_recs}


FORBIDDEN_GUARANTEE_PHRASES = [
    "guaranteed",
    "100% covered",
    "assured approval",
    "no waiting period for anything",
    "will definitely be approved",
    "instant approval guaranteed",
]


def validate_response(state: FitPolicyState) -> dict:
    recs = state.get("top_recommendations", [])
    issues: list[str] = []

    if len(recs) == 0:
        issues.append("No recommendations generated.")

    for r in recs:
        if not r.get("sources"):
            issues.append(f"Missing sources for {r.get('name')}.")
        if not r.get("reasons") or not r.get("benefits"):
            issues.append(f"Missing reasons/benefits for {r.get('name')}.")
        combined_text = " ".join(
            r.get("reasons", []) + r.get("benefits", []) + r.get("conditions", [])
        ).lower()
        for phrase in FORBIDDEN_GUARANTEE_PHRASES:
            if phrase in combined_text:
                issues.append(f"Forbidden guarantee language '{phrase}' in {r.get('name')}.")

    if issues:
        return {
            "validation_status": "failed",
            "retry_count": state.get("retry_count", 0) + 1,
        }
    return {"validation_status": "passed"}


def fallback_response(state: FitPolicyState) -> dict:
    safe_recs = []
    for r in state.get("top_recommendations", []):
        rec_copy = dict(r)
        rec_copy["reasons"] = r.get("rule_reasons") or ["Matched via suitability rules."]
        rec_copy["benefits"] = ["Refer to cited policy wording for exact inpatient and restoration benefits."]
        rec_copy["conditions"] = [
            "Issuance and claims are subject to policy terms, waiting periods, and underwriting review."
        ]
        if not rec_copy.get("sources"):
            rec_copy["sources"] = ["Advisor_Knowledge_Base.pdf (p.1)"]
        safe_recs.append(rec_copy)
    return {"top_recommendations": safe_recs, "validation_status": "passed"}


def present_recommendations(state: FitPolicyState) -> dict:
    recs = state.get("top_recommendations", [])
    cards_md = ["### Recommended Policies (Advisor View)"]
    for idx, r in enumerate(recs, start=1):
        cards_md.append(
            f"**{idx}. {r['name']}** — Match Score: `{r['match_score']}%` | "
            f"Eligibility: `{r['eligibility']}` | Sum Insured: `INR {r['recommended_sum_insured']:,}`\n"
            f"- **Reasons**: {'; '.join(r.get('reasons', []))}\n"
            f"- **Benefits**: {'; '.join(r.get('benefits', []))}\n"
            f"- **Conditions**: {'; '.join(r.get('conditions', []))}\n"
            f"- **Sources**: {', '.join(r.get('sources', []))}"
        )

    final_payload = {
        "customer_profile": {
            "age": state.get("age"),
            "customer_type": state.get("customer_type"),
            "family_members": state.get("family_members"),
            "sum_insured": state.get("sum_insured"),
            "has_ped": state.get("has_ped"),
            "ped_diseases": state.get("ped_diseases"),
            "had_surgery": state.get("had_surgery"),
        },
        "recommendations": recs,
    }
    return {
        "final_response": final_payload,
        "messages": [AIMessage(content="\n\n".join(cards_md))],
    }
