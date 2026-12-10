from langgraph.types import Command
from IPython.display import Image, display


from fit_policy import build_graph, make_initial_state


def run_demo():
    graph = build_graph()
    display(Image(graph.get_graph().draw_mermaid_png()))
    config_a = {"configurable": {"thread_id": "advisor-session-no-ped"}}

    res = graph.invoke(make_initial_state(), config_a)
    print("A1. Interrupt:", res["__interrupt__"][0].value)

    res = graph.invoke(Command(resume="No"), config_a)
    print("A2. Interrupt:", res["__interrupt__"][0].value)

    res = graph.invoke(Command(resume="I Understand"), config_a)
    print("A3. Interrupt:", res["__interrupt__"][0].value)

    res = graph.invoke(
        Command(resume={
            "age": 34,
            "customer_type": "family",
            "family_members": [{"relation": "self", "age": 34}, {"relation": "spouse", "age": 32}],
            "sum_insured": 1_000_000,
        }),
        config_a,
    )
    print("A4. Initial Recommendations:", [r["name"] for r in res["final_response"]["recommendations"]])
    print("    Sum Insured:", res["final_response"]["customer_profile"]["sum_insured"])

    res = graph.invoke(Command(resume={"sum_insured": 2_000_000}), config_a)
    print("A5. Updated Sum Insured:", res["final_response"]["customer_profile"]["sum_insured"])

    res = graph.invoke(Command(resume="done"), config_a)
    print("A6. Session A ended cleanly. __interrupt__ present?", "__interrupt__" in res)

    # Scenario B: Typed-start -> PED (Diabetes + prior surgery) -> skips answered questions
    config_b = {"configurable": {"thread_id": "advisor-session-ped-typed"}}
    typed_prompt = "48 year old individual with Diabetes, had bypass surgery in 2022, needs 15 lakh cover"

    res_b = graph.invoke(make_initial_state(typed_prompt), config_b)
    print("\nB1. Extracted & reached recommendations:", res_b.get("final_response") is not None)
    print("B2. Customer Profile:", res_b["final_response"]["customer_profile"])
    for rec in res_b["final_response"]["recommendations"]:
        print(f"    - {rec['name']} ({rec['match_score']}%) | {rec['eligibility']} | Sources: {rec['sources']}")

    graph.invoke(Command(resume="done"), config_b)
    print("B3. Session B ended cleanly.")


if __name__ == "__main__":
    run_demo()
