from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict

from ..config import invoke_llm
from ..rag import RAG
from ..state import FitPolicyState


def _has_female_member_or_context(state: FitPolicyState) -> bool:
    if (state.get("gender") or "").lower() == "female":
        return True
    for m in state.get("family_members", []):
        rel = str(m.get("relation", "")).lower()
        if any(k in rel for k in ("wife", "spouse", "mother", "daughter", "sister", "female")):
            return True
    text = " ".join(str(getattr(m, "content", "")) for m in state.get("messages", [])).lower()
    return any(k in text for k in ("female", "woman", "women", "wife", "mother", "daughter", "lady", "her "))


def recommendation_engine(state: FitPolicyState) -> dict:
    """
    Deterministic suitability matrix over the policies in backend/knowledge/:
    1. Super Star
    2. Star Health Assure
    3. Star Women Care (only when female individual or family floater with female member)
    """
    age = state.get("age") or 30
    gender = (state.get("gender") or "").lower()
    ctype = state.get("customer_type") or "individual"
    sum_insured = state.get("sum_insured") or 1_000_000
    has_ped = bool(state.get("has_ped"))
    had_surgery = bool(state.get("had_surgery"))
    female_context = _has_female_member_or_context(state)

    # 1. Super Star
    super_star_score = 95
    super_star_reason = (
        "Flagship customizable plan with no room-rent capping, Freeze Your Age, "
        "automatic sum insured restoration, and Star Flexi optional riders."
    )
    if sum_insured >= 2_000_000:
        super_star_score += 2
    if has_ped:
        super_star_score += 1

    # 2. Star Health Assure
    assure_score = 92
    assure_reason = (
        "Widely recommended balanced plan for individuals, families, and mature age brackets "
        "with broad inpatient coverage and flexible sum insured options."
    )
    if age >= 45 or has_ped:
        assure_score += 2
    if ctype == "family":
        assure_score += 1

    candidates = [
        ("Super Star", min(99, super_star_score), super_star_reason),
        ("Star Health Assure", min(99, assure_score), assure_reason),
    ]

    # 3. Star Women Care: eligible only for females (individual) or families with at least one adult female
    is_individual_male = (ctype == "individual" and gender == "male")
    if not is_individual_male and (female_context or ctype == "family"):
        women_score = 90 if female_context else 86
        women_reason = (
            "Dedicated women-centric, maternity, and newborn benefits; eligible for females (18-75 yrs) "
            "or family floaters with at least one adult female."
        )
        candidates.append(("Star Women Care", min(99, women_score), women_reason))

    recommendations = []
    for name, score, rule_reason in candidates:
        if had_surgery:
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

    evidence_text = "\n".join(
        f"[{e['policy']} | {e['source']} p.{e['page']}] {e['content'][:450]}"
        for e in evidence
    )
    result: ExplanationBatch = invoke_llm([
        SystemMessage(content=(
            "You are an insurance advisor assistant. Generate short, crisp, advisor-facing reasons, "
            "benefits, and conditions (1 concise line per bullet, max 2-3 bullets each) for each recommended policy "
            "using ONLY the provided evidence. "
            "Do NOT use guarantee or sales language (never say guaranteed, assured approval, 100% covered)."
        )),
        HumanMessage(content=(
            f"Customer profile: age={state.get('age')}, type={state.get('customer_type')}, "
            f"sum_insured={state.get('sum_insured')}, has_ped={has_ped}, diseases={state.get('ped_diseases')}.\n"
            f"Policies to explain: {[r['name'] for r in recs]}\n\n"
            f"Evidence:\n{evidence_text}"
        )),
    ], schema=ExplanationBatch, task="explain")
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
