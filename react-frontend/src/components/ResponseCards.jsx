import { useState } from "react";

function formatINR(value) {
  const num = Number(value);
  if (!Number.isFinite(num) || num <= 0) return null;
  return `₹${num.toLocaleString("en-IN")}`;
}

function getEligibilityTone(eligibility = "") {
  const lower = String(eligibility).toLowerCase();
  if (lower.includes("not eligible") || lower.includes("ineligible") || lower.includes("declined")) {
    return "danger";
  }
  if (lower.includes("eligible") && !lower.includes("subject")) {
    return "success";
  }
  if (lower.includes("review") || lower.includes("subject") || lower.includes("conditional")) {
    return "warning";
  }
  return "neutral";
}

function getScoreTone(score) {
  const num = Number(score);
  if (!Number.isFinite(num)) return "neutral";
  if (num >= 80) return "success";
  if (num >= 60) return "info";
  return "warning";
}

export function ExecutionTrace({ steps }) {
  const [open, setOpen] = useState(false);
  if (!steps || steps.length === 0) return null;

  const hasIssue = steps.some((s) => s.status && s.status !== "ok");

  return (
    <div className="trace-wrapper">
      <button
        type="button"
        className="trace-toggle"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
      >
        <span className={`trace-dot ${hasIssue ? "warning" : "success"}`} />
        <span>
          {steps.length} {steps.length === 1 ? "step" : "steps"} analyzed
        </span>
        <svg
          className={`trace-chevron ${open ? "open" : ""}`}
          width="14"
          height="14"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>

      {open && (
        <div className="trace-list">
          {steps.map((step, i) => (
            <div key={i} className="trace-item">
              <span className={`status-pill sm ${step.status === "ok" ? "success" : "warning"}`}>
                {step.status || "ok"}
              </span>
              <span className="trace-label">{step.label || step.tool}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function MissingInfoCard({ items }) {
  if (!items || items.length === 0) return null;
  return (
    <div className="callout-card warning">
      <div className="callout-header">
        <svg
          width="16"
          height="16"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <circle cx="12" cy="12" r="10" />
          <line x1="12" y1="8" x2="12" y2="12" />
          <line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
        <span>Additional Details Needed</span>
      </div>
      <ul className="callout-list">
        {items.map((item, idx) => (
          <li key={idx}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

export function WaitingPeriodsGrid({ waitingPeriods }) {
  if (!waitingPeriods) return null;
  const entries = [
    waitingPeriods.initial_days != null && {
      label: "Initial",
      value: `${waitingPeriods.initial_days} days`,
    },
    waitingPeriods.specific_disease_months != null && {
      label: "Specific Disease",
      value: `${waitingPeriods.specific_disease_months} mos`,
    },
    waitingPeriods.ped_months != null && {
      label: "Pre-existing (PED)",
      value: `${waitingPeriods.ped_months} mos`,
    },
  ].filter(Boolean);

  if (entries.length === 0) return null;

  return (
    <div className="waiting-grid">
      {entries.map((entry) => (
        <div key={entry.label} className="waiting-cell">
          <span className="waiting-label">{entry.label}</span>
          <span className="waiting-value">{entry.value}</span>
        </div>
      ))}
    </div>
  );
}

export function PolicyCard({ policy }) {
  const eligibilityTone = getEligibilityTone(policy.eligibility);
  const scoreTone = getScoreTone(policy.score);
  const sumInsuredFormatted = formatINR(policy.sum_insured);
  const hasScore = policy.score !== null && policy.score !== undefined;

  return (
    <article className="response-card policy-card">
      <div className="card-header">
        <div className="card-title-group">
          <h4 className="card-title">{policy.name}</h4>
          <div className="card-badges">
            {policy.eligibility && (
              <span className={`status-pill ${eligibilityTone}`}>{policy.eligibility}</span>
            )}
            {sumInsuredFormatted && (
              <span className="metric-chip">Sum Insured: {sumInsuredFormatted}</span>
            )}
          </div>
        </div>

        {hasScore && (
          <div className={`score-badge ${scoreTone}`} aria-label={`Match score ${policy.score}%`}>
            <span className="score-number">{policy.score}%</span>
            <span className="score-caption">match</span>
          </div>
        )}
      </div>

      {hasScore && (
        <div className="score-bar-track" aria-hidden="true">
          <div
            className={`score-bar-fill ${scoreTone}`}
            style={{ width: `${Math.min(100, Math.max(0, Number(policy.score) || 0))}%` }}
          />
        </div>
      )}

      {policy.waiting_periods && <WaitingPeriodsGrid waitingPeriods={policy.waiting_periods} />}

      <div className="card-sections">
        {policy.reasons?.length > 0 && (
          <div className="card-section">
            <h5 className="section-label">Why It Fits</h5>
            <ul className="card-list tone-info">
              {policy.reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          </div>
        )}

        {policy.benefits?.length > 0 && (
          <div className="card-section">
            <h5 className="section-label">Key Benefits</h5>
            <ul className="card-list tone-success">
              {policy.benefits.map((b, i) => (
                <li key={i}>{b}</li>
              ))}
            </ul>
          </div>
        )}

        {policy.conditions?.length > 0 && (
          <div className="card-section">
            <h5 className="section-label">Conditions</h5>
            <ul className="card-list tone-warning">
              {policy.conditions.map((c, i) => (
                <li key={i}>{c}</li>
              ))}
            </ul>
          </div>
        )}

        {policy.exclusions?.length > 0 && (
          <div className="card-section">
            <h5 className="section-label">Exclusions</h5>
            <ul className="card-list tone-danger">
              {policy.exclusions.map((ex, i) => (
                <li key={i}>{ex}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {policy.sources?.length > 0 && (
        <div className="card-footer">
          <SourcesList sources={policy.sources} compact />
        </div>
      )}
    </article>
  );
}

export function ComparisonCard({ item }) {
  const eligibilityTone = getEligibilityTone(item.eligibility);

  return (
    <article className="response-card comparison-card">
      <div className="card-header">
        <div className="card-title-group">
          <span className="comparison-eyebrow">Comparison</span>
          <h4 className="card-title">{item.policy_name}</h4>
        </div>
        {item.eligibility && (
          <span className={`status-pill ${eligibilityTone}`}>{item.eligibility}</span>
        )}
      </div>

      <dl className="comparison-specs">
        {item.coverage_range && (
          <div className="spec-row">
            <dt>Coverage Range</dt>
            <dd>{item.coverage_range}</dd>
          </div>
        )}
        {item.premium && (
          <div className="spec-row">
            <dt>Premium</dt>
            <dd>{item.premium}</dd>
          </div>
        )}
      </dl>

      {item.waiting_periods && <WaitingPeriodsGrid waitingPeriods={item.waiting_periods} />}

      {item.sources?.length > 0 && (
        <div className="card-footer">
          <SourcesList sources={item.sources} compact />
        </div>
      )}
    </article>
  );
}

export function SourcesList({ sources, compact = false }) {
  if (!sources || sources.length === 0) return null;
  return (
    <div className={`sources-row ${compact ? "compact" : ""}`}>
      <span className="sources-label">Sources</span>
      <div className="sources-chips">
        {sources.map((src, i) => (
          <span key={i} className="source-chip" title={src}>
            <svg
              width="11"
              height="11"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
            </svg>
            {src}
          </span>
        ))}
      </div>
    </div>
  );
}
