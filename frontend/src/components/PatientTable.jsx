import { formatPhone, todayIso } from '../utils/formatters.js';

function initials(first, last) {
  return `${(first || '?')[0]}${(last || '')[0] || ''}`.toUpperCase();
}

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
  const hasFilters = Boolean(filters.last_name || filters.date_of_birth || filters.phone_number);

  return (
    <section className="card records-card">
      <div className="section-heading">
        <div>
          <p className="kicker">Persistent Directory</p>
          <h2>Registered Patients</h2>
        </div>
        <span className="count">{patients.length} {patients.length === 1 ? 'record' : 'records'}</span>
      </div>

      <div className="filters-grid">
        <label className="field">
          <span>Last name</span>
          <input
            type="search"
            value={filters.last_name}
            onChange={(e) => onFilterChange('last_name', e.target.value)}
            placeholder="Search last name…"
          />
        </label>
        <label className="field">
          <span>Date of birth</span>
          <input
            type="date"
            max={todayIso()}
            value={filters.date_of_birth}
            onChange={(e) => onFilterChange('date_of_birth', e.target.value)}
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
            Reset
          </button>
        )}
      </div>

      {error && <div className="alert error">{error}</div>}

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
              <tr><td colSpan={6} className="empty">Loading patient records…</td></tr>
            ) : patients.length === 0 ? (
              <tr><td colSpan={6} className="empty">No active patient records match this filter.</td></tr>
            ) : (
              patients.map((patient) => (
                <tr key={patient.patient_id}>
                  <td>
                    <div className="patient-cell">
                      <span className="avatar">{initials(patient.first_name, patient.last_name)}</span>
                      <div>
                        <div className="patient-name">{patient.first_name} {patient.last_name}</div>
                        <div className="patient-sub">{patient.sex}{patient.insurance_provider ? ` · ${patient.insurance_provider}` : ''}</div>
                      </div>
                    </div>
                  </td>
                  <td className="mono">{patient.date_of_birth}</td>
                  <td className="mono">{formatPhone(patient.phone_number)}</td>
                  <td>
                    <div>{patient.city}, {patient.state}</div>
                    <div className="patient-sub">{patient.zip_code}</div>
                  </td>
                  <td><span className="lang-pill">{patient.preferred_language || 'English'}</span></td>
                  <td className="actions-cell">
                    <button type="button" className="btn-sm btn-calls" onClick={() => onViewTranscripts(patient)}>
                      Calls
                    </button>
                    <button type="button" className="btn-sm" onClick={() => onEdit(patient)}>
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
