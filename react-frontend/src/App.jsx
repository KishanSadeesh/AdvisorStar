import { useEffect, useState } from "react";
import api from "./services/api";
import "./App.css";

function renderInlineBold(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={i}>{part.slice(2, -2)}</strong>
    ) : (
      part
    )
  );
}

function FormattedMessage({ text }) {
  const lines = String(text || "").split("\n");
  return (
    <div>
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} style={{ height: 6 }} />;
        if (trimmed.startsWith("### ")) {
          return (
            <h4 key={idx} style={{ margin: "6px 0" }}>
              {renderInlineBold(trimmed.slice(4))}
            </h4>
          );
        }
        if (/^[-•*]\s+/.test(trimmed)) {
          return (
            <div key={idx} style={{ paddingLeft: 14 }}>
              • {renderInlineBold(trimmed.replace(/^[-•*]\s+/, ""))}
            </div>
          );
        }
        return <div key={idx}>{renderInlineBold(line)}</div>;
      })}
    </div>
  );
}

const QUICK_CARDS = [
  {
    title: "Fit Policy",
    subtitle: "Find suitable policies",
    action: { mode: "fit_policy", display: "Start Fit Policy Finder" },
  },
  {
    title: "Disease Coverage",
    subtitle: "Check disease conditions",
    action: { question: "What are the disease coverage waiting periods for diabetes, cataract, and hernia?" },
  },
  {
    title: "Waiting Period",
    subtitle: "Understand waiting periods",
    action: { question: "Explain initial, specific disease, and PED waiting periods in Star Health policies." },
  },
  {
    title: "Claim Eligibility",
    subtitle: "Review claim conditions",
    action: { question: "What are the permanent exclusions and claim eligibility rules?" },
  },
];

function App() {
  const [activeTab, setActiveTab] = useState("assistant");

  // Chat state
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Welcome to AdvisorStar. Ask a general Star Health question, click Fit Policy, or ask about a saved customer (e.g., \"Suggest a policy for Ravi\").",
      policies: [],
    },
  ]);
  const [question, setQuestion] = useState("");
  const [threadId, setThreadId] = useState(null);
  const [activeInterrupt, setActiveInterrupt] = useState(null);
  const [loadingChat, setLoadingChat] = useState(false);

  // Customers state
  const [customers, setCustomers] = useState([]);
  const [form, setForm] = useState({
    name: "",
    age: "",
    gender: "Male",
    city: "",
    ped: "",
    coverageRequired: "1500000",
  });
  const [customerStatus, setCustomerStatus] = useState("");

  const fetchCustomers = async () => {
    try {
      const res = await api.get("/api/customers");
      setCustomers(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
      console.error("Failed to fetch customers:", err);
    }
  };

  useEffect(() => {
    fetchCustomers();
  }, []);

  const resetChat = () => {
    setMessages([
      {
        role: "assistant",
        content:
          "Welcome to AdvisorStar. Ask a general Star Health question, click Fit Policy, or ask about a saved customer (e.g., \"Suggest a policy for Ravi\").",
        policies: [],
      },
    ]);
    setThreadId(null);
    setActiveInterrupt(null);
    setQuestion("");
  };

  const sendToAI = async ({ text = "", mode = null, resume = null, displayText = null }) => {
    const shownText = displayText ?? text;
    if (shownText) {
      setMessages((prev) => [...prev, { role: "user", content: shownText, policies: [] }]);
    }
    setLoadingChat(true);
    try {
      const payload = { question: text };
      if (threadId) payload.thread_id = threadId;
      if (mode) payload.mode = mode;
      if (resume !== null) payload.resume = resume;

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
        },
      ]);
    } catch (err) {
      console.error(err);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Server Error: could not reach Spring Boot / AI backend.", policies: [] },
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
      const payload = {
        name: form.name.trim(),
        age: Number(form.age),
        gender: form.gender,
        city: form.city.trim(),
        ped: form.ped.trim() || "None",
        coverageRequired: Number(form.coverageRequired),
      };
      const res = await api.post("/api/customers", payload);
      setCustomerStatus(`Saved customer ${res.data.name} (ID: ${res.data.id}).`);
      setForm({ name: "", age: "", gender: "Male", city: "", ped: "", coverageRequired: "1500000" });
      fetchCustomers();
    } catch (err) {
      console.error(err);
      setCustomerStatus("Failed to save customer. Check Spring Boot & PostgreSQL.");
    }
  };

  const renderQuickReplies = () => {
    if (!activeInterrupt) return null;
    const node = activeInterrupt.node;

    if (node === "ask_ped") {
      return (
        <div className="quick-replies">
          <button className="pill-btn" onClick={() => sendToAI({ text: "Yes", resume: "Yes" })}>Yes</button>
          <button className="pill-btn" onClick={() => sendToAI({ text: "No", resume: "No" })}>No</button>
        </div>
      );
    }
    if (node === "await_acknowledge") {
      return (
        <div className="quick-replies">
          <button className="pill-btn" onClick={() => sendToAI({ text: "I Understand", resume: "I Understand" })}>
            I Understand
          </button>
        </div>
      );
    }
    if (node === "ask_surgery") {
      return (
        <div className="quick-replies">
          <button
            className="pill-btn"
            onClick={() => sendToAI({ text: "No prior surgery", resume: { had_surgery: false } })}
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
            className="pill-btn"
            onClick={() => sendToAI({ text: "Update sum insured to 20 Lakhs", resume: { sum_insured: 2000000 } })}
          >
            Try 20 Lakhs
          </button>
          <button className="pill-btn" onClick={() => sendToAI({ text: "Done", resume: "done" })}>
            Done
          </button>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-title">
          <h1>AdvisorStar</h1>
          <p>Advisor-Facing Star Health Policy Assistant</p>
        </div>
        <div className="tab-bar">
          <button
            className={`tab-btn ${activeTab === "assistant" ? "active" : ""}`}
            onClick={() => setActiveTab("assistant")}
          >
            AI Assistant
          </button>
          <button
            className={`tab-btn ${activeTab === "customers" ? "active" : ""}`}
            onClick={() => setActiveTab("customers")}
          >
            Customers
          </button>
        </div>
      </header>

      {activeTab === "assistant" ? (
        <section>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <strong>How can I help?</strong>
            <button className="secondary-btn" onClick={resetChat}>
              New Chat
            </button>
          </div>

          <div className="quick-grid">
            {QUICK_CARDS.map((card) => (
              <button
                key={card.title}
                className="quick-card"
                onClick={() => {
                  if (card.action.mode) {
                    sendToAI({ mode: card.action.mode, displayText: card.action.display });
                  } else {
                    sendToAI({ text: card.action.question });
                  }
                }}
              >
                <strong>{card.title}</strong>
                <span>{card.subtitle}</span>
              </button>
            ))}
          </div>

          <div className="chat-box">
            {messages.map((m, idx) => (
              <div key={idx} className={`chat-msg ${m.role}`}>
                <FormattedMessage text={m.content} />
                {m.policies && m.policies.length > 0 && (
                  <div className="policy-grid">
                    {m.policies.map((p) => (
                      <div key={p.name} className="policy-card">
                        <h4>{p.name}</h4>
                        <div className="policy-meta">
                          Match: <strong>{p.score}%</strong> | {p.eligibility} | Sum Insured: INR{" "}
                          {Number(p.sum_insured || 0).toLocaleString("en-IN")}
                        </div>
                        {p.reasons?.length > 0 && (
                          <>
                            <strong>Reasons</strong>
                            <ul>{p.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
                          </>
                        )}
                        {p.benefits?.length > 0 && (
                          <>
                            <strong>Benefits</strong>
                            <ul>{p.benefits.map((b, i) => <li key={i}>{b}</li>)}</ul>
                          </>
                        )}
                        {p.conditions?.length > 0 && (
                          <>
                            <strong>Conditions</strong>
                            <ul>{p.conditions.map((c, i) => <li key={i}>{c}</li>)}</ul>
                          </>
                        )}
                        {p.sources?.length > 0 && (
                          <div style={{ fontSize: 12, color: "#6b7280" }}>
                            Sources: {p.sources.join(", ")}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {loadingChat && <div className="chat-msg assistant">Thinking...</div>}
          </div>

          {renderQuickReplies()}

          <form className="chat-input-row" onSubmit={handleChatSubmit}>
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask your insurance question or type 'Suggest a policy for Ravi'..."
            />
            <button className="primary-btn" type="submit" disabled={loadingChat}>
              Send
            </button>
          </form>
        </section>
      ) : (
        <section className="customer-layout">
          <div className="panel">
            <h3 style={{ marginTop: 0 }}>Add Customer</h3>
            <form onSubmit={handleSaveCustomer}>
              <div className="form-field">
                <label>Customer name</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="Ravi"
                />
              </div>
              <div className="form-field">
                <label>Age</label>
                <input
                  required
                  type="number"
                  min="18"
                  max="99"
                  value={form.age}
                  onChange={(e) => setForm({ ...form, age: e.target.value })}
                  placeholder="45"
                />
              </div>
              <div className="form-field">
                <label>Gender</label>
                <select
                  value={form.gender}
                  onChange={(e) => setForm({ ...form, gender: e.target.value })}
                >
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                </select>
              </div>
              <div className="form-field">
                <label>City</label>
                <input
                  required
                  value={form.city}
                  onChange={(e) => setForm({ ...form, city: e.target.value })}
                  placeholder="Chennai"
                />
              </div>
              <div className="form-field">
                <label>Pre-existing disease (PED)</label>
                <input
                  value={form.ped}
                  onChange={(e) => setForm({ ...form, ped: e.target.value })}
                  placeholder="Diabetes (or None)"
                />
              </div>
              <div className="form-field">
                <label>Coverage required (₹)</label>
                <input
                  required
                  type="number"
                  min="100000"
                  step="100000"
                  value={form.coverageRequired}
                  onChange={(e) => setForm({ ...form, coverageRequired: e.target.value })}
                  placeholder="1500000"
                />
              </div>
              <button className="primary-btn" type="submit" style={{ width: "100%" }}>
                Save Customer
              </button>
            </form>
            {customerStatus && <p style={{ fontSize: 13, marginTop: 10 }}>{customerStatus}</p>}
          </div>

          <div className="panel">
            <h3 style={{ marginTop: 0 }}>Customer Records</h3>
            {customers.length === 0 ? (
              <p style={{ color: "#6b7280" }}>No customers found in PostgreSQL yet.</p>
            ) : (
              <table className="customer-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Age</th>
                    <th>Gender</th>
                    <th>City</th>
                    <th>PED</th>
                    <th>Coverage (₹)</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {customers.map((c) => (
                    <tr key={c.id}>
                      <td>{c.name}</td>
                      <td>{c.age}</td>
                      <td>{c.gender || "N/A"}</td>
                      <td>{c.city}</td>
                      <td>{c.ped || "None"}</td>
                      <td>{Number(c.coverageRequired || 0).toLocaleString("en-IN")}</td>
                      <td>
                        <button
                          className="secondary-btn"
                          onClick={() => {
                            setActiveTab("assistant");
                            sendToAI({ text: `Suggest a policy for ${c.name}` });
                          }}
                        >
                          Fit Policy
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

export default App;
