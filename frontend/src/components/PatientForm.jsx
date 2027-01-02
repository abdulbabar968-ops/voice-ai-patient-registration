import { useEffect, useState } from 'react';
import { ApiError } from '../api/patientsApi.js';
import { cleanPayload, toDateInputValue, todayIso } from '../utils/formatters.js';

const SEX_OPTIONS = ['Male', 'Female', 'Other', 'Decline to Answer'];
const REQUIRED = new Set([
  'first_name', 'last_name', 'date_of_birth', 'sex',
  'phone_number', 'address_line_1', 'city', 'state', 'zip_code',
]);

const IDENTITY_FIELDS = [
  { name: 'first_name', label: 'First name', placeholder: 'Jane', maxLength: 50 },
  { name: 'last_name', label: 'Last name', placeholder: 'Davis', maxLength: 50 },
  { name: 'date_of_birth', label: 'Date of birth', type: 'date', max: todayIso() },
  { name: 'sex', label: 'Sex', type: 'select', options: SEX_OPTIONS },
  { name: 'phone_number', label: 'Phone number', type: 'tel', placeholder: '(415) 555-0123' },
  { name: 'email', label: 'Email', type: 'email', placeholder: 'name@example.com' },
];

const ADDRESS_FIELDS = [
  { name: 'address_line_1', label: 'Street address', placeholder: '742 Market Street', span2: true },
  { name: 'address_line_2', label: 'Apartment / Suite', placeholder: 'Apt 4B (optional)', span2: true },
  { name: 'city', label: 'City', placeholder: 'San Francisco', maxLength: 100 },
  { name: 'state', label: 'State', placeholder: 'CA', maxLength: 2 },
  { name: 'zip_code', label: 'ZIP code', placeholder: '94105' },
  { name: 'preferred_language', label: 'Preferred language' },
];

const OPTIONAL_FIELDS = [
  { name: 'insurance_provider', label: 'Insurance provider', placeholder: 'Blue Shield' },
  { name: 'insurance_member_id', label: 'Member ID', placeholder: 'BS9920148' },
  { name: 'emergency_contact_name', label: 'Emergency contact', placeholder: 'Full name' },
  { name: 'emergency_contact_phone', label: 'Emergency phone', type: 'tel', placeholder: '(415) 555-0199' },
];

const EMPTY = Object.fromEntries(
  [...IDENTITY_FIELDS, ...ADDRESS_FIELDS, ...OPTIONAL_FIELDS].map((f) => [
    f.name,
    f.name === 'preferred_language' ? 'English' : '',
  ])
);

export default function PatientForm({ editingPatient, onSave, onCancelEdit }) {
  const [values, setValues] = useState(EMPTY);
  const [fieldErrors, setFieldErrors] = useState({});
  const [status, setStatus] = useState({ type: '', message: '' });
  const [submitting, setSubmitting] = useState(false);
  const isEdit = Boolean(editingPatient);

  useEffect(() => {
    if (!editingPatient) return setValues(EMPTY);
    const next = { ...EMPTY };
    for (const key of Object.keys(EMPTY)) {
      const val = editingPatient[key];
      if (key === 'date_of_birth') next[key] = toDateInputValue(val);
      else next[key] = val ?? (key === 'preferred_language' ? 'English' : '');
    }
    setValues(next);
    setFieldErrors({});
    setStatus({ type: '', message: '' });
  }, [editingPatient]);

  function onChange({ target: { name, value } }) {
    setValues((prev) => ({ ...prev, [name]: value }));
    if (fieldErrors[name]) setFieldErrors(({ [name]: _, ...rest }) => rest);
  }

  async function onSubmit(event) {
    event.preventDefault();
    setSubmitting(true);
    setFieldErrors({});
    setStatus({ type: '', message: '' });

    const payload = cleanPayload(values, { isEdit });
    if (isEdit) {
      for (const k of REQUIRED) if (payload[k] === null) payload[k] = '';
    }

    try {
      const saved = await onSave(payload, editingPatient?.patient_id || null);
      setStatus({ type: 'success', message: `${isEdit ? 'Updated' : 'Registered'} ${saved.first_name} ${saved.last_name}.` });
      if (!isEdit) setValues(EMPTY);
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors) setFieldErrors(err.fieldErrors);
      setStatus({ type: 'error', message: err.message || 'Could not save patient.' });
    } finally {
      setSubmitting(false);
    }
  }

  const renderField = ({ name, label, type = 'text', options, span2, ...rest }) => {
    const err = fieldErrors[name];
    return (
      <label key={name} className={`field ${span2 ? 'span-2' : ''} ${err ? 'has-error' : ''}`}>
        <span>{label} {REQUIRED.has(name) && <em className="req">*</em>}</span>
        {type === 'select' ? (
          <select name={name} value={values[name]} onChange={onChange} required={REQUIRED.has(name)}>
            <option value="">Select</option>
            {options.map((opt) => <option key={opt} value={opt}>{opt}</option>)}
          </select>
        ) : (
          <input name={name} type={type} value={values[name]} onChange={onChange} required={REQUIRED.has(name)} {...rest} />
        )}
        {err && <small className="field-error">{err}</small>}
      </label>
    );
  };

  return (
    <section className={`card form-card ${isEdit ? 'is-editing' : ''}`}>
      <div className="section-heading">
        <div>
          <p className="kicker">{isEdit ? 'Updating Patient' : 'New Intake'}</p>
          <h2>{isEdit ? `${editingPatient.first_name} ${editingPatient.last_name}` : 'Register Patient'}</h2>
        </div>
        {isEdit
          ? <button type="button" className="btn-ghost" onClick={onCancelEdit}>Cancel</button>
          : <span className="required-note">* Required</span>}
      </div>

      <form className="intake-form" onSubmit={onSubmit} noValidate>
        <div className="form-group-label">Identity &amp; Contact</div>
        <div className="form-grid">{IDENTITY_FIELDS.map(renderField)}</div>

        <div className="form-group-label">Address &amp; Language</div>
        <div className="form-grid">{ADDRESS_FIELDS.map(renderField)}</div>

        <details className="optional-details" open={isEdit}>
          <summary>Insurance &amp; Emergency Contact (Optional)</summary>
          <div className="form-grid details-grid">{OPTIONAL_FIELDS.map(renderField)}</div>
        </details>

        {status.message && (
          <div className={`alert ${status.type}`} role="status" aria-live="polite">
            {status.message}
          </div>
        )}

        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? 'Saving record…' : isEdit ? 'Save Changes' : 'Register Patient'}
        </button>
      </form>
      <p className="privacy-note">Synthetic test data only — do not enter real patient PHI.</p>
    </section>
  );
}
