# AdvisorStar

**AdvisorStar** is an advisor-facing conversational assistant that helps insurance advisors find the most suitable health insurance policies for a customer based on their age, family structure, pre-existing diseases (PED), surgery history, and coverage needs.

Instead of generic sales text, every recommendation is backed by policy rules and real citations from the policy PDFs stored in `backend/knowledge/`.

---

## How It Works

You can start a conversation in two ways:
1. **Guided Start (Click-Start):** Click **Fit Policy Finder** and answer step-by-step in chat.
2. **Direct Scenario (Typed-Start):** Type the customer's details in one message (for example: *"48 year old individual with Diabetes, had bypass surgery in 2022, needs 15 lakh cover"*). AdvisorStar extracts what you already shared and skips unnecessary questions.

### Conversation Flow

1. **Pre-Existing Disease (PED) Check**
   - **If No PED:** AdvisorStar looks up standard waiting periods (30-day initial wait, Day-1 accident cover, specific disease waiting periods) and permanent exclusions from the policy documents, then asks you to confirm (`I Understand`).
   - **If Has PED:** AdvisorStar asks for the condition(s) and any prior surgery history, retrieves disease-specific waiting period and underwriting notes, and displays a clear underwriting notice (no guarantee of issuance is implied).

2. **Customer Profile**
   - Collects any missing details: age, individual or family (with member ages), and desired sum insured (e.g., 10L, 15L, 20L, 25L, 50L).

3. **Policy Matching & Evidence-Backed Explanations**
   - Ranks the **top 3 policies** with match scores using deterministic suitability rules.
   - Pulls supporting benefits, conditions, and exact PDF page references for each policy.
   - Checks the final response to ensure sources are present and no forbidden guarantee language is used.

4. **Follow-Up Edits (No Restart Needed)**
   - After viewing recommendations, you can adjust a detail in chat (e.g., *"change sum insured to 20 lakhs"*) and AdvisorStar updates only the recommendations without restarting the conversation.
   - Type **done** (or click **Done**) to end the session.

---

## Project Structure

- `frontend/app.py` — Conversational Streamlit chat interface (**AdvisorStar**)
- `backend/fit_policy/` — Modular LangGraph workflow, state, RAG retriever, routing, and nodes
- `backend/knowledge/` — Official policy brochures, wordings, and advisor knowledge base PDFs
- `backend/main.py` — Command-line demo running sample No-PED and PED flows
- `backend/fit_policy_langgraph.ipynb` — Standalone notebook version of the workflow

---

## Running Locally

### 1. Start the Chatbot UI (Streamlit)
```powershell
.\.venv\Scripts\streamlit.exe run frontend\app.py
```

### 2. Optional: Enable LLM Mode
- Add your API key in `backend/.env` (e.g., `OPENAI_API_KEY=...` or `GOOGLE_API_KEY=...`).
- In the sidebar, toggle **Use LLM (OpenAI/Gemini)** on. When toggled off (or without an API key), AdvisorStar runs using built-in deterministic extraction and evidence-grounded responses.

### 3. Run the CLI Demo (Optional)
```powershell
.\.venv\Scripts\python.exe backend\main.py
```
