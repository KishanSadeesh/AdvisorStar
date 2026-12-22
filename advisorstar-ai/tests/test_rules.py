import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain.rules import (
    calculate_age_from_dob,
    calculate_waiting_period_rules,
    check_policy_eligibility,
    compare_policy_options,
    normalize_policy_name,
    recommend_policies,
)


def test_normalize_policy_aliases():
    assert normalize_policy_name("Policy A") == "Super Star"
    assert normalize_policy_name("Policy B") == "Star Health Assure"
    assert normalize_policy_name("women care") == "Star Women Care"
    assert normalize_policy_name("Unknown Plan") is None


def test_eligibility_male_excluded_from_women_care():
    res = check_policy_eligibility(
        policy_name="Star Women Care",
        age=40,
        gender="male",
        customer_type="individual",
        sum_insured=1_000_000,
    )
    assert res["verified"] is True
    assert res["eligible"] is False
    assert res["status"] == "Ineligible"
    assert res["human_review_required"] is True


def test_eligibility_unverified_policy():
    res = check_policy_eligibility(policy_name="Imaginary Gold Plan", age=35)
    assert res["verified"] is False
    assert res["eligible"] is False
    assert res["status"] == "Unverified Policy"


def test_recommend_policies_with_ped_flags_underwriting():
    recs = recommend_policies(
        age=48,
        gender="male",
        customer_type="individual",
        sum_insured=1_000_000,
        has_ped=True,
        ped_diseases=["Diabetes"],
        had_surgery=False,
    )
    names = [r["name"] for r in recs]
    assert "Super Star" in names
    assert "Star Health Assure" in names
    assert "Star Women Care" not in names
    assert all(r["eligibility"] == "Subject to Underwriting" for r in recs)


def test_waiting_period_diabetes_includes_quick_shield_on_super_star():
    res = calculate_waiting_period_rules(policy_name="Super Star", disease="diabetes", has_ped=True)
    assert res["verified"] is True
    entry = res["results"][0]
    assert entry["ped_waiting_months"] == 36
    assert any(r["rider_name"] == "Quick Shield" for r in entry["rider_options"])


def test_compare_policies_handles_valid_and_invalid():
    res = compare_policy_options(
        policy_names=["Super Star", "Star Health Assure", "Bogus Plan"],
        age=45,
        sum_insured=1_500_000,
        has_ped=False,
    )
    assert res["verified"] is True
    assert len(res["comparisons"]) == 2
    assert res["unverified_policies"] == ["Bogus Plan"]
    assert all("Not verified" in c["premium"] for c in res["comparisons"])


def test_calculate_age_from_dob():
    from datetime import date

    today = date.today()
    dob = date(today.year - 35, today.month, today.day)
    assert calculate_age_from_dob(dob.isoformat()) == 35
    assert calculate_age_from_dob(None) is None
    assert calculate_age_from_dob("invalid-date") is None


def test_recommend_policies_uses_budget_and_existing_cover_without_inventing_quotes():
    recs = recommend_policies(
        age=38,
        gender="female",
        customer_type="family",
        sum_insured=None,
        pincode="600001",
        annual_premium_budget=25_000,
        existing_insurance=True,
        existing_sum_insured=500_000,
    )
    assert len(recs) >= 1
    top = recs[0]
    assert top["recommended_sum_insured"] is None
    assert top["annual_premium_budget"] == 25_000
    assert top["existing_sum_insured"] == 500_000
    assert "Not verified" in top["premium"]
    assert any("25,000" in r for r in top["reasons"])
    assert any("500,000" in r for r in top["reasons"])
