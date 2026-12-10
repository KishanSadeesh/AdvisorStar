import re
import sys
import uuid
from pathlib import Path
from typing import Any

import streamlit as st
from langchain_core.messages import AIMessage
from langgraph.types import Command

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "advisorstar-ai"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fit_policy import answer_general_question, build_graph, is_fit_policy_intent, make_initial_state


st.set_page_config(page_title="AdvisorStar", page_icon="🛡️", layout="centered")


@st.cache_resource
def load_graph():
    return build_graph()


def init_session():
    if "thread_id" not in st.session_state:
        st.session_state.thread_id = f"advisor-{uuid.uuid4().hex[:8]}"
    if "graph_result" not in st.session_state:
        st.session_state.graph_result = None
    if "chat_log" not in st.session_state:
        st.session_state.chat_log = [
            {
                "role": "assistant",
                "content": (
                    "Hello! I'm **AdvisorStar**, your Star Health advisor assistant.\n\n"
                    "- Ask me any **general Star Health question** (waiting periods, disease coverage, exclusions, policy features).\n"
                    "- Or click **Fit Policy Finder** / describe a customer scenario to get **top 3 policy recommendations**."
                ),
            }
        ]
    if "seen_ai_count" not in st.session_state:
        st.session_state.seen_ai_count = 0
    if "session_ended" not in st.session_state:
        st.session_state.session_ended = False


def reset_session():
    st.session_state.thread_id = f"advisor-{uuid.uuid4().hex[:8]}"
    st.session_state.graph_result = None
    st.session_state.chat_log = [
        {
            "role": "assistant",
                "content": (
                    "Hello! I'm **AdvisorStar**, your Star Health advisor assistant.\n\n"
                    "- Ask me any **general Star Health question** (waiting periods, disease coverage, exclusions, policy features).\n"
                    "- Or click **Fit Policy Finder** / describe a customer scenario to get **top 3 policy recommendations**."
                ),
        }
    ]
    st.session_state.seen_ai_count = 0
    st.session_state.session_ended = False


def _format_interrupt_prompt(interrupt_val: dict) -> str:
    node = interrupt_val.get("node")
    if node == "ask_ped":
        return interrupt_val.get("question", "Does the customer have any pre-existing disease?")
    if node == "await_acknowledge":
        return "Please confirm you've reviewed the conditions above (reply **I Understand** or **OK** to continue)."
    if node == "ask_disease":
        opts = ", ".join(interrupt_val.get("options", []))
        return f"Which pre-existing disease(s) does the customer have? ({opts})"
    if node == "ask_surgery":
        return "Has the customer had any previous surgery? If yes, please mention the surgery type and year (e.g., *Bypass surgery in 2022*)."
    if node == "ask_profile":
        missing = interrupt_val.get("missing_fields", [])
        hints = []
        if "age" in missing:
            hints.append("customer's **age**")
        if "customer_type" in missing:
            hints.append("**individual or family**")
        if "family_members" in missing:
            hints.append("**family members & ages** (e.g. *self 34, spouse 32*)")
        if "sum_insured" in missing:
            hints.append("**sum insured** (e.g. *10L, 15L, 20L, 25L, 50L*)")
        return "Could you share the " + ", ".join(hints) + "?"
    if node == "await_followup":
        return "Would you like to adjust anything (e.g. *change sum insured to 20 lakhs*, *update age to 45*), or type **done** to finish?"
    return interrupt_val.get("prompt", "Please reply to continue.")


def _parse_chat_reply_for_interrupt(text: str, interrupt_val: dict) -> Any:
    node = interrupt_val.get("node")
    lower = text.strip().lower()

    if node == "ask_ped":
        if any(w in lower for w in ["no", "none", "healthy", "nope", "nah", "false"]):
            return "No"
        return "Yes"

    if node == "await_acknowledge":
        return "I Understand"

    if node == "ask_disease":
        parts = [p.strip() for p in re.split(r"[,&]|\band\b", text, flags=re.IGNORECASE) if p.strip()]
        return [p.title() for p in parts] if parts else [text.strip()]

    if node == "ask_surgery":
        if any(w in lower for w in ["no", "none", "never", "nah", "false"]):
            return {"had_surgery": False}
        m_year = re.search(r"\b(19\d{2}|20\d{2})\b", text)
        date_val = m_year.group(1) if m_year else "Unspecified"
        cleaned_type = re.sub(r"\b(yes|in|on|around|year|19\d{2}|20\d{2})\b", "", text, flags=re.IGNORECASE).strip(" ,.-")
        return {
            "had_surgery": True,
            "type": cleaned_type or "Reported Surgery",
            "date": date_val,
        }

    if node == "ask_profile":
        missing = interrupt_val.get("missing_fields", [])
        payload: dict[str, Any] = {}

        m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|l)\b", lower)
        m_cr = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", lower)
        if m_lakh:
            payload["sum_insured"] = int(float(m_lakh.group(1)) * 100_000)
        elif m_cr:
            payload["sum_insured"] = int(float(m_cr.group(1)) * 10_000_000)
        elif "sum_insured" in missing and len(missing) == 1:
            m_num = re.search(r"\b(\d+)\b", lower.replace(",", ""))
            if m_num:
                val = int(m_num.group(1))
                payload["sum_insured"] = val * 100_000 if val < 500 else val

        if any(w in lower for w in ["family", "floater", "spouse", "wife", "husband", "child", "kids"]):
            payload["customer_type"] = "family"
        elif "individual" in lower or "single" in lower or "self only" in lower:
            payload["customer_type"] = "individual"

        m_age = re.search(r"\b(\d{2})\s*(?:years?|yrs?|y/o)\b", lower)
        if not m_age and "age" in missing:
            for m in re.finditer(r"\b(\d{2})\b", lower):
                num = int(m.group(1))
                if 18 <= num <= 99 and not re.search(rf"\b{num}\s*(?:l|lac|lakh|lakhs|cr|crore)\b", lower):
                    m_age = m
                    break
        if m_age:
            payload["age"] = int(m_age.group(1))

        # Family members
        if payload.get("customer_type") == "family" or "family_members" in missing:
            members = []
            for rel in ["self", "spouse", "wife", "husband", "son", "daughter", "child", "father", "mother"]:
                m_rel = re.search(rf"{rel}\s*[:\-]?\s*(\d{{1,2}})", lower)
                if m_rel:
                    members.append({"relation": rel, "age": int(m_rel.group(1))})
            if not members and payload.get("customer_type") == "family":
                base_age = payload.get("age", 35)
                members = [{"relation": "self", "age": base_age}, {"relation": "spouse", "age": max(18, base_age - 2)}]
            if members:
                payload["family_members"] = members

        return payload

    if node == "await_followup":
        if any(w in lower for w in ["done", "finish", "end", "exit", "no thanks", "that's all", "nothing else"]):
            return "done"
        patch: dict[str, Any] = {}
        m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|l)\b", lower)
        m_cr = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", lower)
        if m_lakh:
            patch["sum_insured"] = int(float(m_lakh.group(1)) * 100_000)
        elif m_cr:
            patch["sum_insured"] = int(float(m_cr.group(1)) * 10_000_000)
        m_age = re.search(r"age\s*(?:to|is|=)?\s*(\d{2})", lower)
        if m_age:
            patch["age"] = int(m_age.group(1))
        if "individual" in lower:
            patch["customer_type"] = "individual"
        elif "family" in lower:
            patch["customer_type"] = "family"
        return patch if patch else "done"

    return text


def invoke_and_append(payload, user_display_text: str | None = None):
    if user_display_text:
        st.session_state.chat_log.append({"role": "user", "content": user_display_text})

    graph = load_graph()
    config = {"configurable": {"thread_id": st.session_state.thread_id}}
    try:
        res = graph.invoke(payload, config)
    except Exception as exc:
        st.session_state.chat_log.append({"role": "assistant", "content": f"Error: {exc}"})
        return

    st.session_state.graph_result = res

    ai_msgs = [m for m in res.get("messages", []) if isinstance(m, AIMessage)]
    new_ai_msgs = ai_msgs[st.session_state.seen_ai_count:]
    for msg in new_ai_msgs:
        st.session_state.chat_log.append({"role": "assistant", "content": msg.content})
    st.session_state.seen_ai_count = len(ai_msgs)

    interrupts = res.get("__interrupt__")
    if interrupts:
        prompt = _format_interrupt_prompt(interrupts[0].value)
        st.session_state.chat_log.append({"role": "assistant", "content": prompt})
    elif res.get("final_response") is not None:
        st.session_state.session_ended = True
        st.session_state.chat_log.append({
            "role": "assistant",
            "content": "Session complete. Click **New Chat** in the sidebar anytime to start another case.",
        })


def render_quick_replies(interrupt_val: dict):
    """Compact optional quick-reply chips below the latest assistant bubble."""
    node = interrupt_val.get("node")

    if node == "ask_ped":
        c1, c2, _ = st.columns([1, 1, 4])
        if c1.button("Yes", key="qr_ped_yes", use_container_width=True):
            invoke_and_append(Command(resume="Yes"), "Yes")
            st.rerun()
        if c2.button("No", key="qr_ped_no", use_container_width=True):
            invoke_and_append(Command(resume="No"), "No")
            st.rerun()

    elif node == "await_acknowledge":
        if st.button("I Understand", key="qr_ack", type="primary"):
            invoke_and_append(Command(resume="I Understand"), "I Understand")
            st.rerun()

    elif node == "ask_surgery":
        c1, _ = st.columns([1, 5])
        if c1.button("No prior surgery", key="qr_no_surg", use_container_width=True):
            invoke_and_append(Command(resume={"had_surgery": False}), "No prior surgery")
            st.rerun()

    elif node == "ask_profile":
        missing = interrupt_val.get("missing_fields", [])
        if missing == ["sum_insured"]:
            opts = [1_000_000, 1_500_000, 2_000_000, 2_500_000, 5_000_000]
            cols = st.columns(len(opts))
            for col, val in zip(cols, opts):
                label = f"{val // 100_000} Lakhs"
                if col.button(label, key=f"qr_si_{val}", use_container_width=True):
                    invoke_and_append(Command(resume={"sum_insured": val}), label)
                    st.rerun()

    elif node == "await_followup":
        c1, c2, _ = st.columns([1.5, 1.5, 3])
        if c1.button("Try 20 Lakhs", key="qr_20l", use_container_width=True):
            invoke_and_append(Command(resume={"sum_insured": 2_000_000}), "Update sum insured to 20 Lakhs")
            st.rerun()
        if c2.button("Done", key="qr_done", type="primary", use_container_width=True):
            invoke_and_append(Command(resume="done"), "Done")
            st.rerun()


def main():
    init_session()

    with st.sidebar:
        st.title("AdvisorStar")
        st.caption("Advisor-Facing LangGraph Assistant")

        if st.button("New Chat", use_container_width=True):
            reset_session()
            st.rerun()

        if st.session_state.graph_result:
            res = st.session_state.graph_result
            st.divider()
            st.markdown("**Collected Profile**")
            st.json({
                "has_ped": res.get("has_ped"),
                "ped_diseases": res.get("ped_diseases"),
                "had_surgery": res.get("had_surgery"),
                "age": res.get("age"),
                "customer_type": res.get("customer_type"),
                "sum_insured": res.get("sum_insured"),
            })

    st.title("🛡️ AdvisorStar")

    for entry in st.session_state.chat_log:
        with st.chat_message(entry["role"]):
            st.markdown(entry["content"])

    res = st.session_state.graph_result

    if res is None:
        if st.button("Fit Policy Finder", type="primary"):
            invoke_and_append(make_initial_state(), "Start Fit Policy Finder")
            st.rerun()
    else:
        interrupts = res.get("__interrupt__")
        if interrupts:
            render_quick_replies(interrupts[0].value)


    user_text = st.chat_input(
        "Ask any Star Health question, or describe a customer to find a policy..."
    )
    if user_text:
        if res is None or st.session_state.session_ended:
            if is_fit_policy_intent(user_text):
                if st.session_state.session_ended:
                    st.session_state.thread_id = f"advisor-{uuid.uuid4().hex[:8]}"
                    st.session_state.seen_ai_count = 0
                    st.session_state.session_ended = False
                invoke_and_append(make_initial_state(user_text), user_text)
            else:
                st.session_state.chat_log.append({"role": "user", "content": user_text})
                try:
                    reply = answer_general_question(user_text, st.session_state.chat_log)
                    st.session_state.chat_log.append({"role": "assistant", "content": reply["answer"]})
                except Exception as exc:
                    st.session_state.chat_log.append({
                        "role": "assistant",
                        "content": f"Temporary LLM error: {exc}. Please try again in a moment.",
                    })
        else:
            interrupts = res.get("__interrupt__")
            if interrupts:
                resume_val = _parse_chat_reply_for_interrupt(user_text, interrupts[0].value)
                invoke_and_append(Command(resume=resume_val), user_text)
        st.rerun()


if __name__ == "__main__":
    main()
