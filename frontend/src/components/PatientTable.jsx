import { formatPhone } from '../utils/formatters.js';

export default function PatientTable({
  patients,
  loading,
  error,
  filters,
  onFilterChange,
  onClearFilters,
  onEdit,
  onDelete,
  onViewTranscripts,
}) {
  const hasFilters = Boolean(
    filters.last_name || filters.date_of_birth || filters.phone_number
  );

  return (
    <section className="card records-card">
      <div className="section-heading">
        <div>
          <p className="kicker">Persistent directory</p>
          <h2>Registered patients</h2>
        </div>
        <span className="count">{patients.length}</span>
      </div>

      <div className="filters-grid">
        <label className="field">
          <span>Last name</span>
          <input
            type="search"
            value={filters.last_name}
            onChange={(e) => onFilterChange('last_name', e.target.value)}
            placeholder="e.g. Doe"
          />
        </label>
        <label className="field">
          <span>Date of birth</span>
          <input
            type="text"
            value={filters.date_of_birth}
            onChange={(e) => onFilterChange('date_of_birth', e.target.value)}
            placeholder="MM/DD/YYYY"
          />
        </label>
        <label className="field">
          <span>Phone number</span>
          <input
            type="tel"
            value={filters.phone_number}
            onChange={(e) => onFilterChange('phone_number', e.target.value)}
            placeholder="4155550123"
          />
        </label>
        {hasFilters && (
          <button type="button" className="btn-ghost clear-btn" onClick={onClearFilters}>
            Clear
          </button>
        )}
      </div>

      {error && <p className="status error">{error}</p>}

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Patient</th>
              <th>DOB</th>
              <th>Phone</th>
              <th>Location</th>
              <th>Language</th>
              <th className="actions-col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={6} className="empty">
                  Loading patient records…
                </td>
              </tr>
            ) : patients.length === 0 ? (
              <tr>
                <td colSpan={6} className="empty">
                  No active patient records match this filter.
                </td>
              </tr>
            ) : (
              patients.map((patient) => (
                <tr key={patient.patient_id}>
                  <td>
                    <div className="patient-name">
                      {patient.first_name} {patient.last_name}
                    </div>
                    <div className="patient-sub">{patient.sex}</div>
                  </td>
                  <td>{patient.date_of_birth}</td>
                  <td>{formatPhone(patient.phone_number)}</td>
                  <td>
                    {patient.city}, {patient.state} {patient.zip_code}
                  </td>
                  <td>{patient.preferred_language || 'English'}</td>
                  <td className="actions-cell">
                    <button
                      type="button"
                      className="btn-sm"
                      onClick={() => onViewTranscripts(patient)}
                      title="View call transcripts"
                    >
                      Calls
                    </button>
                    <button
                      type="button"
                      className="btn-sm"
                      onClick={() => onEdit(patient)}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn-sm btn-danger"
                      onClick={() => onDelete(patient)}
                      aria-label={`Remove ${patient.first_name} ${patient.last_name}`}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
