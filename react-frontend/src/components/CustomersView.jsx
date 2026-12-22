function calculateAgeFromDob(dateOfBirth) {
  if (!dateOfBirth) return null;
  const dob = new Date(dateOfBirth);
  if (Number.isNaN(dob.getTime())) return null;
  const today = new Date();
  let age = today.getFullYear() - dob.getFullYear();
  const monthDiff = today.getMonth() - dob.getMonth();
  if (monthDiff < 0 || (monthDiff === 0 && today.getDate() < dob.getDate())) {
    age -= 1;
  }
  return age >= 0 ? age : null;
}

function formatINR(value) {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (!Number.isFinite(num) || num <= 0) return "—";
  return `₹${num.toLocaleString("en-IN")}`;
}

export default function CustomersView({
  customers,
  form,
  setForm,
  editingCustomerId,
  customerStatus,
  customerStatusType,
  onSaveCustomer,
  onEditCustomer,
  onCancelEdit,
  onFitPolicy,
}) {
  const computedAge = calculateAgeFromDob(form.dateOfBirth);

  return (
    <section className="customer-layout">
      <div className="surface-card form-card">
        <div className="panel-header">
          <h2>{editingCustomerId ? "Edit Customer" : "Add Customer"}</h2>
          <p>
            {editingCustomerId
              ? `Updating customer ID ${editingCustomerId}.`
              : "Save a profile to run instant policy recommendations."}
          </p>
        </div>

        <form onSubmit={onSaveCustomer} className="customer-form">
          <div className="form-field">
            <label htmlFor="cust-name">Full name</label>
            <input
              id="cust-name"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="e.g. Ravi Kumar"
            />
          </div>

          <div className="form-row-2">
            <div className="form-field">
              <label htmlFor="cust-dob">
                Date of birth{computedAge !== null ? ` (${computedAge} yrs)` : ""}
              </label>
              <input
                id="cust-dob"
                required
                type="date"
                max={new Date().toISOString().split("T")[0]}
                value={form.dateOfBirth}
                onChange={(e) => setForm({ ...form, dateOfBirth: e.target.value })}
              />
            </div>

            <div className="form-field">
              <label htmlFor="cust-gender">Gender</label>
              <select
                id="cust-gender"
                value={form.gender}
                onChange={(e) => setForm({ ...form, gender: e.target.value })}
              >
                <option value="Male">Male</option>
                <option value="Female">Female</option>
              </select>
            </div>
          </div>

          <div className="form-row-2">
            <div className="form-field">
              <label htmlFor="cust-city">City</label>
              <input
                id="cust-city"
                required
                value={form.city}
                onChange={(e) => setForm({ ...form, city: e.target.value })}
                placeholder="Chennai"
              />
            </div>

            <div className="form-field">
              <label htmlFor="cust-pincode">Pincode</label>
              <input
                id="cust-pincode"
                required
                type="text"
                inputMode="numeric"
                pattern="\d{6}"
                maxLength={6}
                title="Enter a valid 6-digit Indian pincode"
                value={form.pincode}
                onChange={(e) =>
                  setForm({
                    ...form,
                    pincode: e.target.value.replace(/\D/g, "").slice(0, 6),
                  })
                }
                placeholder="600001"
              />
            </div>
          </div>

          <div className="form-field">
            <label htmlFor="cust-type">Customer type</label>
            <select
              id="cust-type"
              required
              value={form.customerType}
              onChange={(e) => setForm({ ...form, customerType: e.target.value })}
            >
              <option value="individual">Individual</option>
              <option value="family">Family</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="cust-ped">Pre-existing disease (PED)</label>
            <input
              id="cust-ped"
              value={form.ped}
              onChange={(e) => setForm({ ...form, ped: e.target.value })}
              placeholder="Diabetes (or leave blank for None)"
            />
          </div>

          <div className="form-field">
            <label htmlFor="cust-surgery">Surgery history</label>
            <input
              id="cust-surgery"
              value={form.surgeryHistory}
              onChange={(e) => setForm({ ...form, surgeryHistory: e.target.value })}
              placeholder="Optional prior surgery details"
            />
          </div>

          <div className="form-field checkbox-field">
            <label className="checkbox-label" htmlFor="cust-existing-insurance">
              <input
                id="cust-existing-insurance"
                type="checkbox"
                checked={Boolean(form.existingInsurance)}
                onChange={(e) =>
                  setForm({
                    ...form,
                    existingInsurance: e.target.checked,
                    existingSumInsured: e.target.checked ? form.existingSumInsured : "",
                  })
                }
              />
              <span>Has existing health insurance</span>
            </label>
          </div>

          {form.existingInsurance && (
            <div className="form-field">
              <label htmlFor="cust-existing-si">Existing sum insured (₹, optional)</label>
              <input
                id="cust-existing-si"
                type="number"
                min="1"
                step="50000"
                value={form.existingSumInsured}
                onChange={(e) =>
                  setForm({ ...form, existingSumInsured: e.target.value })
                }
                placeholder="Leave blank if not known yet"
              />
              <span className="field-hint">
                If left blank, AdvisorStar will ask for it before recommending.
              </span>
            </div>
          )}

          <div className="form-field">
            <label htmlFor="cust-budget">Annual premium budget (₹)</label>
            <input
              id="cust-budget"
              required
              type="number"
              min="1"
              step="1000"
              value={form.annualPremiumBudget}
              onChange={(e) =>
                setForm({ ...form, annualPremiumBudget: e.target.value })
              }
              placeholder="e.g. 25000"
            />
            <span className="field-hint">
              Yearly premium budget in INR (not sum insured).
            </span>
          </div>

          <div className="form-actions">
            <button className="primary-btn full-width" type="submit">
              {editingCustomerId ? "Update Customer" : "Save Customer"}
            </button>
            {editingCustomerId && (
              <button
                type="button"
                className="secondary-btn full-width"
                onClick={onCancelEdit}
              >
                Cancel
              </button>
            )}
          </div>
        </form>

        {customerStatus && (
          <div className={`form-status ${customerStatusType === "error" ? "error" : "success"}`}>
            {customerStatus}
          </div>
        )}
      </div>

      <div className="surface-card table-card">
        <div className="panel-header row">
          <div>
            <h2>Customer Records</h2>
            <p>
              {customers.length} {customers.length === 1 ? "profile" : "profiles"} saved
            </p>
          </div>
        </div>

        {customers.length === 0 ? (
          <div className="empty-table">
            <p>No customer records yet.</p>
            <span>Add a customer profile on the left to get started.</span>
          </div>
        ) : (
          <div className="table-scroll">
            <table className="customer-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Age / DOB</th>
                  <th>Type</th>
                  <th>City / Pincode</th>
                  <th>PED</th>
                  <th>Existing Cover</th>
                  <th className="num">Premium Budget</th>
                  <th className="action-col">Action</th>
                </tr>
              </thead>
              <tbody>
                {customers.map((c) => {
                  const displayAge =
                    c.age !== null && c.age !== undefined
                      ? c.age
                      : calculateAgeFromDob(c.dateOfBirth);
                  const existingLabel = c.existingInsurance
                    ? c.existingSumInsured
                      ? formatINR(c.existingSumInsured)
                      : "Yes (Unknown)"
                    : "No";

                  return (
                    <tr key={c.id}>
                      <td className="strong-cell">
                        <div>{c.name}</div>
                        <span className="cell-sub">{c.gender || "—"}</span>
                      </td>
                      <td className="num-inline">
                        <div>{displayAge !== null ? `${displayAge} yrs` : "—"}</div>
                        {c.dateOfBirth && <span className="cell-sub">{c.dateOfBirth}</span>}
                      </td>
                      <td className="capitalize-cell">{c.customerType || "—"}</td>
                      <td>
                        <div>{c.city}</div>
                        {c.pincode && <span className="cell-sub">{c.pincode}</span>}
                      </td>
                      <td>
                        <span
                          className={`ped-tag ${
                            c.ped && c.ped.toLowerCase() !== "none" ? "has-ped" : ""
                          }`}
                        >
                          {c.ped || "None"}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`ped-tag ${
                            c.existingInsurance && !c.existingSumInsured ? "has-ped" : ""
                          }`}
                        >
                          {existingLabel}
                        </span>
                      </td>
                      <td className="num">{formatINR(c.annualPremiumBudget)}</td>
                      <td className="action-col">
                        <div className="table-actions">
                          <button
                            type="button"
                            className="secondary-btn sm"
                            onClick={() => onEditCustomer(c)}
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            className="secondary-btn sm"
                            onClick={() => onFitPolicy(c)}
                          >
                            Fit Policy
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
