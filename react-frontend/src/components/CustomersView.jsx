export default function CustomersView({
  customers,
  form,
  setForm,
  customerStatus,
  customerStatusType,
  onSaveCustomer,
  onFitPolicy,
}) {
  return (
    <section className="customer-layout">
      <div className="surface-card form-card">
        <div className="panel-header">
          <h2>Add Customer</h2>
          <p>Save a profile to run instant policy recommendations.</p>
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
              <label htmlFor="cust-age">Age</label>
              <input
                id="cust-age"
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
            <label htmlFor="cust-ped">Pre-existing disease (PED)</label>
            <input
              id="cust-ped"
              value={form.ped}
              onChange={(e) => setForm({ ...form, ped: e.target.value })}
              placeholder="Diabetes (or leave blank for None)"
            />
          </div>

          <div className="form-field">
            <label htmlFor="cust-coverage">Coverage required (₹)</label>
            <input
              id="cust-coverage"
              required
              type="number"
              min="100000"
              step="100000"
              value={form.coverageRequired}
              onChange={(e) => setForm({ ...form, coverageRequired: e.target.value })}
              placeholder="1500000"
            />
          </div>

          <button className="primary-btn full-width" type="submit">
            Save Customer
          </button>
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
                  <th>Age</th>
                  <th>Gender</th>
                  <th>City</th>
                  <th>PED</th>
                  <th className="num">Coverage</th>
                  <th className="action-col">Action</th>
                </tr>
              </thead>
              <tbody>
                {customers.map((c) => (
                  <tr key={c.id}>
                    <td className="strong-cell">{c.name}</td>
                    <td className="num-inline">{c.age}</td>
                    <td>{c.gender || "—"}</td>
                    <td>{c.city}</td>
                    <td>
                      <span className={`ped-tag ${c.ped && c.ped.toLowerCase() !== "none" ? "has-ped" : ""}`}>
                        {c.ped || "None"}
                      </span>
                    </td>
                    <td className="num">₹{Number(c.coverageRequired || 0).toLocaleString("en-IN")}</td>
                    <td className="action-col">
                      <button
                        type="button"
                        className="secondary-btn sm"
                        onClick={() => onFitPolicy(c)}
                      >
                        Fit Policy
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
