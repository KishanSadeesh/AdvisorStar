import { useEffect, useRef, useState } from "react";
import api from "./services/api";
import FormattedMessage from "./components/FormattedMessage";
import {
  ComparisonCard,
  ExecutionTrace,
  MissingInfoCard,
  PolicyCard,
  SourcesList,
} from "./components/ResponseCards";
import CustomersView from "./components/CustomersView";
import "./App.css";

function BrandMark() {
  return (
    <div className="brand-mark" aria-hidden="true">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
        <path
          d="M12 2.5L4.5 6v5.5c0 4.9 3.2 9.4 7.5 10.9 4.3-1.5 7.5-6 7.5-10.9V6L12 2.5z"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinejoin="round"
        />
        <path
          d="M12 7.8l1.25 2.55 2.8.4-2.02 1.98.48 2.79L12 14.2l-2.51 1.32.48-2.79-2.02-1.98 2.8-.4L12 7.8z"
          fill="currentColor"
        />
      </svg>
    </div>
  );
}

function App() {
  const [activeTab, setActiveTab] = useState("assistant");

  // Chat state
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [threadId, setThreadId] = useState(null);
  const [activeInterrupt, setActiveInterrupt] = useState(null);
  const [loadingChat, setLoadingChat] = useState(false);

  // Customers state
  const emptyForm = {
    name: "",
    dateOfBirth: "",
    gender: "Male",
    city: "",
    pincode: "",
    customerType: "individual",
    ped: "",
    surgeryHistory: "",
    existingInsurance: false,
    existingSumInsured: "",
    annualPremiumBudget: "",
  };
  const [customers, setCustomers] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [editingCustomerId, setEditingCustomerId] = useState(null);
  const [customerStatus, setCustomerStatus] = useState("");
  const [customerStatusType, setCustomerStatusType] = useState("success");

  const threadEndRef = useRef(null);
  const inputRef = useRef(null);

  const fetchCustomers = async () => {
    try {
      const res = await api.get("/api/customers");
      setCustomers(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
      console.error("Failed to fetch customers:", err);
    }
  };

  useEffect(() => {
    let active = true;
    api
      .get("/api/customers")
      .then((res) => {
        if (active) {
          setCustomers(Array.isArray(res.data) ? res.data : []);
        }
      })
      .catch((err) => {
        console.error("Failed to fetch customers:", err);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (activeTab === "assistant") {
      threadEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [messages, loadingChat, activeTab]);

  const resetChat = () => {
    setMessages([]);
    setThreadId(null);
    setActiveInterrupt(null);
    setQuestion("");
    inputRef.current?.focus();
  };

  const sendToAI = async ({
    text = "",
    mode = null,
    resume = null,
    displayText = null,
    customerId = null,
  }) => {
    const shownText = displayText ?? text;
    if (shownText) {
      setMessages((prev) => [...prev, { role: "user", content: shownText }]);
    }
    setLoadingChat(true);
    try {
      const payload = { question: text };
      if (threadId) payload.thread_id = threadId;
      if (mode) payload.mode = mode;
      if (resume !== null) payload.resume = resume;
      if (customerId !== null) payload.customer_id = customerId;

      const res = await api.post("/api/chat", payload);
      const data = typeof res.data === "string" ? JSON.parse(res.data) : res.data;

      if (data.session_ended) {
        setThreadId(null);
        setActiveInterrupt(null);
      } else {
        setThreadId(data.thread_id || threadId);
        setActiveInterrupt(data.interrupt || null);
      }

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.answer || "No response received.",
          policies: Array.isArray(data.policies) ? data.policies : [],
          comparisons: Array.isArray(data.comparisons) ? data.comparisons : [],
          sources: Array.isArray(data.sources) ? data.sources : [],
          missing_info: Array.isArray(data.missing_info) ? data.missing_info : [],
          follow_up_suggestions: Array.isArray(data.follow_up_suggestions)
            ? data.follow_up_suggestions
            : [],
          execution_trace: Array.isArray(data.execution_trace) ? data.execution_trace : [],
          human_review_required: Boolean(data.human_review_required),
        },
      ]);
    } catch (err) {
      console.error(err);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          isError: true,
          content: "Could not reach the AdvisorStar backend. Please verify the server is running and try again.",
          policies: [],
          comparisons: [],
          sources: [],
          missing_info: [],
          follow_up_suggestions: [],
          execution_trace: [],
          human_review_required: false,
        },
      ]);
    } finally {
      setLoadingChat(false);
    }
  };

  const handleChatSubmit = (e) => {
    e.preventDefault();
    if (!question.trim() || loadingChat) return;
    const text = question.trim();
    setQuestion("");
    sendToAI({ text });
  };

  const handleSaveCustomer = async (e) => {
    e.preventDefault();
    setCustomerStatus("");
    try {
      const hasExisting = Boolean(form.existingInsurance);
      const parsedExistingSi =
        hasExisting && form.existingSumInsured !== ""
          ? Number(form.existingSumInsured)
          : null;
      const payload = {
        name: form.name.trim(),
        dateOfBirth: form.dateOfBirth,
        gender: form.gender,
        city: form.city.trim(),
        pincode: form.pincode.trim(),
        customerType: form.customerType,
        ped: form.ped.trim() || "None",
        surgeryHistory: form.surgeryHistory.trim() || null,
        existingInsurance: hasExisting,
        existingSumInsured: parsedExistingSi,
        annualPremiumBudget: Number(form.annualPremiumBudget),
      };
      const res = editingCustomerId
        ? await api.put(`/api/customers/${editingCustomerId}`, payload)
        : await api.post("/api/customers", payload);
      setCustomerStatusType("success");
      setCustomerStatus(
        `${editingCustomerId ? "Updated" : "Saved"} ${res.data.name} (ID: ${res.data.id}).`
      );
      setEditingCustomerId(null);
      setForm(emptyForm);
      fetchCustomers();
    } catch (err) {
      console.error(err);
      setCustomerStatusType("error");
      const msg = err.response?.data?.error;
      setCustomerStatus(
        msg || "Failed to save customer. Please check the backend and database."
      );
    }
  };

  const handleEditCustomer = (c) => {
    setEditingCustomerId(c.id);
    setCustomerStatus("");
    setForm({
      name: c.name || "",
      dateOfBirth: c.dateOfBirth || "",
      gender: c.gender || "Male",
      city: c.city || "",
      pincode: c.pincode || "",
      customerType: c.customerType || "individual",
      ped: c.ped && c.ped.toLowerCase() !== "none" ? c.ped : "",
      surgeryHistory: c.surgeryHistory || "",
      existingInsurance: Boolean(c.existingInsurance),
      existingSumInsured:
        c.existingSumInsured !== null && c.existingSumInsured !== undefined
          ? String(c.existingSumInsured)
          : "",
      annualPremiumBudget:
        c.annualPremiumBudget !== null && c.annualPremiumBudget !== undefined
          ? String(c.annualPremiumBudget)
          : "",
    });
  };

  const handleCancelEdit = () => {
    setEditingCustomerId(null);
    setForm(emptyForm);
    setCustomerStatus("");
  };

  const renderQuickReplies = () => {
    if (!activeInterrupt) return null;
    const node = activeInterrupt.node;

    if (node === "ask_ped") {
      return (
        <div className="quick-replies">
          <button
            type="button"
            className="pill-btn"
            onClick={() => sendToAI({ text: "Yes", resume: "Yes" })}
          >
            Yes
          </button>
          <button
            type="button"
            className="pill-btn"
            onClick={() => sendToAI({ text: "No", resume: "No" })}
          >
            No
          </button>
        </div>
      );
    }
    if (node === "await_acknowledge") {
      return (
        <div className="quick-replies">
          <button
            type="button"
            className="pill-btn"
            onClick={() => sendToAI({ text: "I Understand", resume: "I Understand" })}
          >
            I Understand
          </button>
        </div>
      );
    }
    if (node === "ask_surgery") {
      return (
        <div className="quick-replies">
          <button
            type="button"
            className="pill-btn"
            onClick={() =>
              sendToAI({ text: "No prior surgery", resume: { had_surgery: false } })
            }
          >
            No prior surgery
          </button>
        </div>
      );
    }
    if (node === "await_followup") {
      return (
        <div className="quick-replies">
          <button
            type="button"
            className="pill-btn"
            onClick={() =>
              sendToAI({
                text: "Update sum insured to 20 Lakhs",
                resume: { sum_insured: 2000000 },
              })
            }
          >
            Try 20 Lakhs
          </button>
          <button
            type="button"
            className="pill-btn"
            onClick={() => sendToAI({ text: "Done", resume: "done" })}
          >
            Done
          </button>
        </div>
      );
    }
    return null;
  };

  const hasConversation = messages.length > 0;

  return (
    <div className="app-layout">
      <header className="app-header">
        <div className="header-inner">
          <div className="brand-group">
            <BrandMark />
            <div className="brand-text">
              <h1>AdvisorStar</h1>
              <span className="brand-subtitle">Insurance Advisory</span>
            </div>
          </div>

          <div className="header-actions">
            {activeTab === "assistant" && hasConversation && (
              <button
                type="button"
                className="ghost-btn"
                onClick={resetChat}
                title="Start a new conversation"
              >
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M12 5v14M5 12h14" />
                </svg>
                New Chat
              </button>
            )}

            <nav className="segmented-tabs" aria-label="Primary navigation">
              <button
                type="button"
                className={`tab-btn ${activeTab === "assistant" ? "active" : ""}`}
                onClick={() => setActiveTab("assistant")}
              >
                Assistant
              </button>
              <button
                type="button"
                className={`tab-btn ${activeTab === "customers" ? "active" : ""}`}
                onClick={() => setActiveTab("customers")}
              >
                Customers
                {customers.length > 0 && (
                  <span className="tab-count">{customers.length}</span>
                )}
              </button>
            </nav>
          </div>
        </div>
      </header>

      <main className="app-main">
        {activeTab === "assistant" ? (
          <div className={`assistant-shell ${hasConversation ? "has-messages" : "is-empty"}`}>
            {!hasConversation ? (
              <div className="empty-state">
                <h2>How can I help advise today?</h2>
                <p>
                  Ask about policy fit, waiting periods, exclusions, side-by-side comparisons,
                  or a saved customer profile.
                </p>
              </div>
            ) : (
              <div className="chat-thread" role="log" aria-live="polite">
                {messages.map((m, idx) =>
                  m.role === "user" ? (
                    <div key={idx} className="msg-row user">
                      <div className="user-bubble">{m.content}</div>
                    </div>
                  ) : (
                    <div key={idx} className="msg-row assistant">
                      <div className="assistant-avatar" aria-hidden="true">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
                          <path
                            d="M12 3l2.1 5.9L20 11l-5.9 2.1L12 19l-2.1-5.9L4 11l5.9-2.1L12 3z"
                            fill="currentColor"
                          />
                        </svg>
                      </div>

                      <div className={`assistant-surface ${m.isError ? "is-error" : ""}`}>
                        {m.execution_trace?.length > 0 && (
                          <ExecutionTrace steps={m.execution_trace} />
                        )}

                        <FormattedMessage text={m.content} />

                        {m.missing_info?.length > 0 && (
                          <MissingInfoCard items={m.missing_info} />
                        )}

                        {m.policies?.length > 0 && (
                          <div className="cards-grid">
                            {m.policies.map((p) => (
                              <PolicyCard key={p.name} policy={p} />
                            ))}
                          </div>
                        )}

                        {m.comparisons?.length > 0 && (
                          <div className="cards-grid">
                            {m.comparisons.map((c) => (
                              <ComparisonCard key={c.policy_name} item={c} />
                            ))}
                          </div>
                        )}

                        {m.sources?.length > 0 && (!m.policies || m.policies.length === 0) && (
                          <div className="response-footer-sources">
                            <SourcesList sources={m.sources} />
                          </div>
                        )}

                        {m.follow_up_suggestions?.length > 0 && (
                          <div className="follow-up-row">
                            {m.follow_up_suggestions.map((s, i) => (
                              <button
                                key={i}
                                type="button"
                                className="follow-up-chip"
                                disabled={loadingChat}
                                onClick={() => sendToAI({ text: s })}
                              >
                                {s}
                              </button>
                            ))}
                          </div>
                        )}

                        {m.human_review_required && (
                          <div className="advisory-note">
                            <svg
                              width="13"
                              height="13"
                              viewBox="0 0 24 24"
                              fill="none"
                              stroke="currentColor"
                              strokeWidth="2"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            >
                              <circle cx="12" cy="12" r="10" />
                              <line x1="12" y1="16" x2="12" y2="12" />
                              <line x1="12" y1="8" x2="12.01" y2="8" />
                            </svg>
                            <span>
                              Final underwriting and claim decisions require authorized human
                              review.
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  )
                )}

                {loadingChat && (
                  <div className="msg-row assistant">
                    <div className="assistant-avatar thinking" aria-hidden="true">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
                        <path
                          d="M12 3l2.1 5.9L20 11l-5.9 2.1L12 19l-2.1-5.9L4 11l5.9-2.1L12 3z"
                          fill="currentColor"
                        />
                      </svg>
                    </div>
                    <div className="assistant-surface typing-card">
                      <span className="typing-dots" aria-hidden="true">
                        <i />
                        <i />
                        <i />
                      </span>
                      <span>Reviewing policy details…</span>
                    </div>
                  </div>
                )}

                <div ref={threadEndRef} />
              </div>
            )}

            <div className="composer-region">
              {renderQuickReplies()}

              <form className="composer-box" onSubmit={handleChatSubmit}>
                <input
                  ref={inputRef}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask about a policy, waiting period, or customer (e.g. “Suggest a policy for Ravi”)…"
                  aria-label="Ask AdvisorStar a question"
                  disabled={loadingChat}
                />
                <button
                  className="send-btn"
                  type="submit"
                  disabled={loadingChat || !question.trim()}
                  aria-label="Send message"
                >
                  <svg
                    width="16"
                    height="16"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <line x1="12" y1="19" x2="12" y2="5" />
                    <polyline points="5 12 12 5 19 12" />
                  </svg>
                </button>
              </form>
            </div>
          </div>
        ) : (
          <CustomersView
            customers={customers}
            form={form}
            setForm={setForm}
            editingCustomerId={editingCustomerId}
            customerStatus={customerStatus}
            customerStatusType={customerStatusType}
            onSaveCustomer={handleSaveCustomer}
            onEditCustomer={handleEditCustomer}
            onCancelEdit={handleCancelEdit}
            onFitPolicy={(c) => {
              setActiveTab("assistant");
              sendToAI({
                text: `Find suitable policies for customer ${c.id} (${c.name})`,
                customerId: c.id,
              });
            }}
          />
        )}
      </main>
    </div>
  );
}

export default App;
