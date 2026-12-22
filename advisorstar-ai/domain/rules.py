"""Deterministic insurance business rules for AdvisorStar 2.0.

All critical eligibility checks, suitability scores, waiting period rules,
and policy exclusion baselines live here so the LLM orchestrates tools
instead of inventing insurance rules.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

FORBIDDEN_GUARANTEE_PHRASES: tuple[str, ...] = (
    "guaranteed",
    "100% covered",
    "assured approval",
    "no waiting period for anything",
    "will definitely be approved",
    "instant approval guaranteed",
    "claim will be approved",
)

POLICY_CATALOG: dict[str, dict[str, Any]] = {
    "Super Star": {
        "name": "Super Star",
        "source_file": "SUPER_STAR_POLICY.pdf",
        "min_entry_age": 18,
        "max_entry_age": 99,
        "min_sum_insured": 500_000,
        "max_sum_insured": 100_000_000,
        "supports_individual": True,
        "supports_family_floater": True,
        "female_only": False,
        "requires_adult_female_for_floater": False,
        "initial_waiting_days": 30,
        "accident_day_1_cover": True,
        "specific_disease_waiting_months": 24,
        "ped_waiting_months": 36,
        "optional_riders": {
            "Quick Shield": {
                "reduces_ped_wait_to_days": 30,
                "applies_to": ["diabetes", "hypertension", "bp", "blood pressure", "asthma"],
                "conditions": (
                    "Available at first purchase only; subject to mandatory medical underwriting "
                    "and applicable rider premium terms."
                ),
            }
        },
        "key_benefits": [
            "No room-rent capping",
            "Automatic sum insured restoration",
            "Freeze Your Age feature",
            "Customizable Star Flexi optional riders (including Quick Shield where eligible)",
        ],
        "standard_exclusions": [
            "Cosmetic or plastic surgery (non-medical)",
            "Unproven or experimental treatments",
            "Intentional self-injury",
            "Non-disclosed pre-existing diseases",
        ],
        "base_score": 95,
    },
    "Star Health Assure": {
        "name": "Star Health Assure",
        "source_file": "ASSURE_POLICY.pdf",
        "min_entry_age": 18,
        "max_entry_age": 99,
        "min_sum_insured": 500_000,
        "max_sum_insured": 20_000_000,
        "supports_individual": True,
        "supports_family_floater": True,
        "female_only": False,
        "requires_adult_female_for_floater": False,
        "initial_waiting_days": 30,
        "accident_day_1_cover": True,
        "specific_disease_waiting_months": 24,
        "ped_waiting_months": 36,
        "optional_riders": {},
        "key_benefits": [
            "Broad inpatient hospitalization coverage for individuals and families",
            "Flexible sum insured options for mature age brackets",
            "Restoration and renewal benefits per policy wording",
        ],
        "standard_exclusions": [
            "Cosmetic or plastic surgery (non-medical)",
            "Unproven or experimental treatments",
            "Intentional self-injury",
            "Non-disclosed pre-existing diseases",
        ],
        "base_score": 92,
    },
    "Star Women Care": {
        "name": "Star Women Care",
        "source_file": "Star Women Care Insurance Policy.pdf",
        "min_entry_age": 18,
        "max_entry_age": 75,
        "min_sum_insured": 500_000,
        "max_sum_insured": 10_000_000,
        "supports_individual": True,
        "supports_family_floater": True,
        "female_only": True,
        "requires_adult_female_for_floater": True,
        "initial_waiting_days": 30,
        "accident_day_1_cover": True,
        "specific_disease_waiting_months": 24,
        "ped_waiting_months": 24,
        "optional_riders": {},
        "key_benefits": [
            "Dedicated women-centric, maternity, and newborn benefits",
            "Available for adult females (18-75 yrs) or family floaters with at least one adult female",
            "24-month PED waiting period baseline (verify exact sub-limits in policy wording)",
        ],
        "standard_exclusions": [
            "Cosmetic or plastic surgery (non-medical)",
            "Unproven or experimental treatments",
            "Intentional self-injury",
            "Non-disclosed pre-existing diseases",
        ],
        "base_score": 90,
    },
}

_POLICY_ALIASES: dict[str, str] = {
    "super star": "Super Star",
    "superstar": "Super Star",
    "policy a": "Super Star",
    "assure": "Star Health Assure",
    "star health assure": "Star Health Assure",
    "policy b": "Star Health Assure",
    "women": "Star Women Care",
    "women care": "Star Women Care",
    "star women care": "Star Women Care",
    "policy c": "Star Women Care",
}

SPECIFIC_WAIT_DISEASES: tuple[str, ...] = (
    "cataract",
    "hernia",
    "piles",
    "fistula",
    "sinusitis",
    "stone",
    "kidney stone",
    "gall stone",
    "varicose veins",
    "joint replacement",
    "hydrocele",
    "benign prostatic",
    "hysterectomy",
)

COMMON_PED_DISEASES: tuple[str, ...] = (
    "diabetes",
    "hypertension",
    "bp",
    "blood pressure",
    "heart",
    "cardiac",
    "coronary",
    "kidney",
    "asthma",
    "cancer",
    "thyroid",
    "copd",
)


def calculate_age_from_dob(date_of_birth: Optional[str | date]) -> Optional[int]:
    """Calculate exact current age in completed years from a date of birth."""
    if not date_of_birth:
        return None
    try:
        dob = date_of_birth if isinstance(date_of_birth, date) else date.fromisoformat(str(date_of_birth).strip()[:10])
    except ValueError:
        return None
    today = date.today()
    years = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return max(0, years)


def normalize_policy_name(name: Optional[str]) -> Optional[str]:
    """Map user-provided policy name or alias to canonical catalog name."""
    if not name:
        return None
    cleaned = name.strip().lower()
    if cleaned in _POLICY_ALIASES:
        return _POLICY_ALIASES[cleaned]
    for canonical in POLICY_CATALOG:
        if canonical.lower() in cleaned or cleaned in canonical.lower():
            return canonical
    return None


def has_female_member(
    gender: Optional[str] = None,
    family_members: Optional[list[dict[str, Any]]] = None,
) -> bool:
    """Return True if individual is female or floater includes an adult female relation."""
    if (gender or "").strip().lower() == "female":
        return True
    for member in family_members or []:
        rel = str(member.get("relation", "")).lower()
        if any(k in rel for k in ("wife", "spouse", "mother", "daughter", "sister", "female", "woman")):
            return True
    return False


def check_policy_eligibility(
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
    """Evaluate deterministic eligibility rules for a single policy."""
    canonical = normalize_policy_name(policy_name)
    if not canonical:
        return {
            "policy_name": policy_name,
            "verified": False,
            "eligible": False,
            "status": "Unverified Policy",
            "reasons": [f"Policy '{policy_name}' is not in the verified AdvisorStar policy catalog."],
            "underwriting_required": True,
            "human_review_required": True,
            "available_policies": list(POLICY_CATALOG.keys()),
        }

    spec = POLICY_CATALOG[canonical]
    ctype = (customer_type or "individual").strip().lower()
    gender_norm = (gender or "").strip().lower()
    female_ok = has_female_member(gender=gender_norm, family_members=family_members)
    reasons: list[str] = []
    warnings: list[str] = []
    eligible = True
    underwriting_required = bool(has_ped or had_surgery or (ped_diseases and len(ped_diseases) > 0))

    if age is not None:
        if age < spec["min_entry_age"]:
            eligible = False
            reasons.append(
                f"Age {age} is below minimum adult entry age ({spec['min_entry_age']} years) for {canonical}."
            )
        elif age > spec["max_entry_age"]:
            eligible = False
            reasons.append(
                f"Age {age} exceeds maximum entry age ({spec['max_entry_age']} years) for {canonical}."
            )
        else:
            reasons.append(f"Age {age} satisfies entry age range ({spec['min_entry_age']}-{spec['max_entry_age']} yrs).")
    else:
        warnings.append("Customer age not provided; entry age eligibility requires verification.")

    if ctype == "individual" and spec["female_only"]:
        if gender_norm == "male":
            eligible = False
            reasons.append("Star Women Care individual plan is eligible only for female proposers.")
        elif not female_ok:
            warnings.append("Gender not specified; Star Women Care requires a female individual or adult female in floater.")
        else:
            reasons.append("Female proposer satisfies Star Women Care eligibility.")
    elif ctype == "family" and spec["requires_adult_female_for_floater"] and not female_ok:
        warnings.append("Star Women Care family floater requires at least one adult female member.")

    if sum_insured is not None:
        if sum_insured < spec["min_sum_insured"]:
            eligible = False
            reasons.append(
                f"Requested sum insured (INR {sum_insured:,}) is below minimum (INR {spec['min_sum_insured']:,})."
            )
        elif sum_insured > spec["max_sum_insured"]:
            eligible = False
            reasons.append(
                f"Requested sum insured (INR {sum_insured:,}) exceeds baseline maximum (INR {spec['max_sum_insured']:,})."
            )
        else:
            reasons.append(f"Sum insured INR {sum_insured:,} is within allowed policy range.")
    else:
        warnings.append("Sum insured not specified; coverage limit check is incomplete.")

    if underwriting_required:
        diseases_str = ", ".join(ped_diseases or []) or "declared condition"
        warnings.append(
            f"Medical underwriting review required for {diseases_str}"
            + (" and prior surgery history." if had_surgery else ".")
        )

    status = "Ineligible" if not eligible else ("Subject to Underwriting" if underwriting_required else "Eligible")

    return {
        "policy_name": canonical,
        "source_file": spec["source_file"],
        "verified": True,
        "eligible": eligible,
        "status": status,
        "reasons": reasons,
        "warnings": warnings,
        "underwriting_required": underwriting_required,
        "human_review_required": True,
        "claim_notice": "Actual claim approval or rejection is always subject to authorized human review and policy wordings.",
    }


def recommend_policies(
    age: Optional[int] = None,
    gender: Optional[str] = None,
    customer_type: str = "individual",
    sum_insured: Optional[int] = None,
    has_ped: bool = False,
    ped_diseases: Optional[list[str]] = None,
    had_surgery: bool = False,
    family_members: Optional[list[dict[str, Any]]] = None,
    pincode: Optional[str] = None,
    annual_premium_budget: Optional[int] = None,
    existing_insurance: Optional[bool] = None,
    existing_sum_insured: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Deterministic suitability scoring over the verified policy catalog."""
    resolved_age = age if age is not None else 30
    ctype = (customer_type or "individual").strip().lower()
    gender_norm = (gender or "").strip().lower()
    female_context = has_female_member(gender=gender_norm, family_members=family_members)
    effective_ped = bool(has_ped or (ped_diseases and len(ped_diseases) > 0))

    candidates: list[dict[str, Any]] = []

    for name, spec in POLICY_CATALOG.items():
        elig = check_policy_eligibility(
            policy_name=name,
            age=age,
            gender=gender_norm or None,
            customer_type=ctype,
            sum_insured=sum_insured,
            has_ped=effective_ped,
            ped_diseases=ped_diseases,
            had_surgery=had_surgery,
            family_members=family_members,
        )
        if not elig["eligible"]:
            continue

        # Preserve legacy rule: Star Women Care only when female individual or family floater with female context
        if name == "Star Women Care" and not (female_context or ctype == "family"):
            continue

        score = spec["base_score"]
        reasons: list[str] = []

        if name == "Super Star":
            reasons.append(
                "Flagship customizable plan with no room-rent capping, Freeze Your Age, "
                "automatic sum insured restoration, and Star Flexi optional riders."
            )
            if sum_insured is not None and sum_insured >= 2_000_000:
                score += 2
            if effective_ped:
                score += 1
        elif name == "Star Health Assure":
            reasons.append(
                "Balanced plan for individuals, families, and mature age brackets "
                "with broad inpatient coverage and flexible sum insured options."
            )
            if resolved_age >= 45 or effective_ped:
                score += 2
            if ctype == "family":
                score += 1
        elif name == "Star Women Care":
            score = 90 if female_context else 86
            reasons.append(
                "Dedicated women-centric, maternity, and newborn benefits; eligible for adult females (18-75 yrs) "
                "or family floaters with at least one adult female."
            )

        if had_surgery:
            reasons.append("Subject to medical underwriting review for prior surgery history.")

        if existing_insurance:
            if existing_sum_insured:
                reasons.append(
                    f"Existing coverage of INR {existing_sum_insured:,} noted; evaluate whether a fresh base plan, "
                    "portability, or additional cover best bridges the protection gap."
                )
            else:
                reasons.append(
                    "Customer has existing insurance, but existing sum insured is not yet provided; confirm it before finalizing."
                )

        if annual_premium_budget is not None:
            reasons.append(
                f"Annual premium budget is INR {annual_premium_budget:,}; exact premium quotes are not estimated here "
                "and must be verified via a live insurer quote"
                + (f" for pincode {pincode}." if pincode else ".")
            )
        elif pincode:
            reasons.append(f"Customer pincode {pincode} noted for zone-based premium quote verification.")

        candidates.append({
            "name": name,
            "match_score": min(99, score),
            "eligibility": elig["status"],
            "recommended_sum_insured": sum_insured,
            "annual_premium_budget": annual_premium_budget,
            "existing_insurance": existing_insurance,
            "existing_sum_insured": existing_sum_insured,
            "premium": "Not verified — live insurer quote required",
            "reasons": reasons,
            "benefits": list(spec["key_benefits"]),
            "conditions": [
                f"Initial waiting period: {spec['initial_waiting_days']} days (accidents Day 1).",
                f"Specific disease waiting period: {spec['specific_disease_waiting_months']} months.",
                f"Baseline PED waiting period: {spec['ped_waiting_months']} months.",
                "Subject to policy terms, underwriting review, and human claim adjudication.",
            ],
            "waiting_periods": {
                "initial_days": spec["initial_waiting_days"],
                "specific_disease_months": spec['specific_disease_waiting_months'],
                "ped_months": spec["ped_waiting_months"],
            },
            "exclusions": list(spec["standard_exclusions"]),
            "sources": [spec["source_file"]],
            "human_review_required": elig["human_review_required"],
        })

    candidates.sort(key=lambda r: r["match_score"], reverse=True)
    return candidates[:3]


def calculate_waiting_period_rules(
    policy_name: Optional[str] = None,
    disease: Optional[str] = None,
    has_ped: Optional[bool] = None,
    optional_riders: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Return deterministic waiting period breakdown for a policy and disease."""
    canonical = normalize_policy_name(policy_name)
    if policy_name and not canonical:
        return {
            "verified": False,
            "policy_name": policy_name,
            "disease": disease,
            "message": f"Policy '{policy_name}' could not be verified in the catalog.",
            "available_policies": list(POLICY_CATALOG.keys()),
        }

    targets = [canonical] if canonical else list(POLICY_CATALOG.keys())
    disease_norm = (disease or "").strip().lower()
    riders_norm = [r.strip().lower() for r in (optional_riders or []) if r.strip()]

    is_specific = any(d in disease_norm for d in SPECIFIC_WAIT_DISEASES) if disease_norm else False
    is_common_ped = any(d in disease_norm for d in COMMON_PED_DISEASES) if disease_norm else False
    effective_ped = bool(has_ped) if has_ped is not None else is_common_ped

    results: list[dict[str, Any]] = []
    for name in targets:
        spec = POLICY_CATALOG[name]
        entry: dict[str, Any] = {
            "policy_name": name,
            "source_file": spec["source_file"],
            "initial_waiting_days": spec["initial_waiting_days"],
            "accident_day_1_cover": spec["accident_day_1_cover"],
            "specific_disease_waiting_months": spec["specific_disease_waiting_months"],
            "ped_waiting_months": spec["ped_waiting_months"],
            "applicable_waiting_summary": "",
            "rider_options": [],
            "verification_note": "Verify exact clause wording in retrieved policy document excerpts.",
        }

        if disease_norm:
            if effective_ped:
                entry["applicable_waiting_summary"] = (
                    f"{disease} treated as a Pre-Existing Disease: {spec['ped_waiting_months']} months baseline waiting period."
                )
            elif is_specific:
                entry["applicable_waiting_summary"] = (
                    f"{disease} falls under specified disease waiting period: {spec['specific_disease_waiting_months']} months."
                )
            else:
                entry["applicable_waiting_summary"] = (
                    f"If newly diagnosed after inception and not a listed specific disease: "
                    f"{spec['initial_waiting_days']}-day initial waiting period applies. "
                    f"If pre-existing: {spec['ped_waiting_months']} months."
                )
        else:
            entry["applicable_waiting_summary"] = (
                f"Initial: {spec['initial_waiting_days']} days (accidents Day 1) | "
                f"Specific disease: {spec['specific_disease_waiting_months']} months | "
                f"PED: {spec['ped_waiting_months']} months."
            )

        for rider_name, rider in spec.get("optional_riders", {}).items():
            applies_to_disease = not disease_norm or any(d in disease_norm for d in rider["applies_to"])
            requested = rider_name.lower() in riders_norm
            if applies_to_disease or requested:
                entry["rider_options"].append({
                    "rider_name": rider_name,
                    "effective_wait_note": f"Covers eligible declared conditions from 31st day (after {rider['reduces_ped_wait_to_days']}-day initial wait).",
                    "conditions": rider["conditions"],
                })

        results.append(entry)

    return {
        "verified": True,
        "disease": disease,
        "results": results,
    }


def compare_policy_options(
    policy_names: list[str],
    age: Optional[int] = None,
    gender: Optional[str] = None,
    customer_type: str = "individual",
    sum_insured: Optional[int] = None,
    has_ped: bool = False,
    ped_diseases: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Produce a deterministic side-by-side comparison for requested policies."""
    comparisons: list[dict[str, Any]] = []
    unverified: list[str] = []

    recs_by_name = {
        r["name"]: r
        for r in recommend_policies(
            age=age,
            gender=gender,
            customer_type=customer_type,
            sum_insured=sum_insured,
            has_ped=has_ped,
            ped_diseases=ped_diseases,
        )
    }

    for raw_name in policy_names:
        canonical = normalize_policy_name(raw_name)
        if not canonical:
            unverified.append(raw_name)
            continue
        spec = POLICY_CATALOG[canonical]
        elig = check_policy_eligibility(
            policy_name=canonical,
            age=age,
            gender=gender,
            customer_type=customer_type,
            sum_insured=sum_insured,
            has_ped=has_ped,
            ped_diseases=ped_diseases,
        )
        rec = recs_by_name.get(canonical)
        comparisons.append({
            "policy_name": canonical,
            "eligibility": elig["status"],
            "eligible": elig["eligible"],
            "suitability_score": rec["match_score"] if rec else None,
            "coverage_range": f"INR {spec['min_sum_insured']:,} - INR {spec['max_sum_insured']:,}",
            "waiting_periods": {
                "initial_days": spec["initial_waiting_days"],
                "specific_disease_months": spec["specific_disease_waiting_months"],
                "ped_months": spec["ped_waiting_months"],
            },
            "key_benefits": list(spec["key_benefits"]),
            "exclusions": list(spec["standard_exclusions"]),
            "premium": "Not verified — live insurer quote required",
            "rider_options": list(spec.get("optional_riders", {}).keys()),
            "sources": [spec["source_file"]],
            "warnings": elig["warnings"],
        })

    return {
        "verified": len(comparisons) > 0,
        "comparisons": comparisons,
        "unverified_policies": unverified,
        "premium_note": "Exact premiums depend on age band, city zone, family composition, and underwriting loading.",
    }
