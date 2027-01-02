import { useEffect, useState } from 'react';
import { ApiError } from '../api/patientsApi.js';
import { cleanPayload } from '../utils/formatters.js';

const SEX_OPTIONS = ['Male', 'Female', 'Other', 'Decline to Answer'];
const REQUIRED = new Set([
  'first_name', 'last_name', 'date_of_birth', 'sex',
  'phone_number', 'address_line_1', 'city', 'state', 'zip_code',
]);

const CORE_FIELDS = [
  { name: 'first_name', label: 'First name', maxLength: 50 },
  { name: 'last_name', label: 'Last name', maxLength: 50 },
  { name: 'date_of_birth', label: 'Date of birth', placeholder: 'MM/DD/YYYY' },
  { name: 'sex', label: 'Sex', type: 'select', options: SEX_OPTIONS },
  { name: 'phone_number', label: 'Phone number', type: 'tel', placeholder: '(415) 555-0123' },
  { name: 'email', label: 'Email', type: 'email', placeholder: 'name@example.com' },
  { name: 'address_line_1', label: 'Street address', span2: true },
  { name: 'address_line_2', label: 'Apartment / Suite', span2: true },
  { name: 'city', label: 'City', maxLength: 100 },
  { name: 'state', label: 'State', placeholder: 'CA', maxLength: 2 },
  { name: 'zip_code', label: 'ZIP code', placeholder: '94105' },
  { name: 'preferred_language', label: 'Preferred language' },
];

const OPTIONAL_FIELDS = [
  { name: 'insurance_provider', label: 'Insurance provider' },
  { name: 'insurance_member_id', label: 'Insurance member ID' },
  { name: 'emergency_contact_name', label: 'Emergency contact name' },
  { name: 'emergency_contact_phone', label: 'Emergency contact phone', type: 'tel', placeholder: '(415) 555-0199' },
];

const EMPTY = Object.fromEntries(
  [...CORE_FIELDS, ...OPTIONAL_FIELDS].map((f) => [f.name, f.name === 'preferred_language' ? 'English' : ''])
);

export default function PatientForm({ editingPatient, onSave, onCancelEdit }) {
  const [values, setValues] = useState(EMPTY);
  const [fieldErrors, setFieldErrors] = useState({});
  const [status, setStatus] = useState({ type: '', message: '' });
  const [submitting, setSubmitting] = useState(false);
  const isEdit = Boolean(editingPatient);

  useEffect(() => {
    if (!editingPatient) return setValues(EMPTY);
    const populated = { ...EMPTY };
    for (const key of Object.keys(EMPTY)) {
      populated[key] = editingPatient[key] ?? (key === 'preferred_language' ? 'English' : '');
    }
    setValues(populated);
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
            <option value="">Select an option</option>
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
    <section className="card">
      <div className="section-heading">
        <div>
          <p className="kicker">{isEdit ? 'Editing record' : 'Registration'}</p>
          <h2>{isEdit ? `${editingPatient.first_name} ${editingPatient.last_name}` : 'New patient'}</h2>
        </div>
        {isEdit
          ? <button type="button" className="btn-ghost" onClick={onCancelEdit}>Cancel edit</button>
          : <span className="required-note">* Required</span>}
      </div>

      <form className="form-grid" onSubmit={onSubmit} noValidate>
        {CORE_FIELDS.map(renderField)}
        <details className="span-2 optional-details" open={isEdit}>
          <summary>Optional insurance &amp; emergency contact</summary>
          <div className="form-grid details-grid">{OPTIONAL_FIELDS.map(renderField)}</div>
        </details>
        <div className="form-footer span-2">
          <button type="submit" className="btn-primary" disabled={submitting}>
            {submitting ? 'Saving…' : isEdit ? 'Save changes' : 'Register patient →'}
          </button>
          {status.message && <p className={`status ${status.type}`} role="status" aria-live="polite">{status.message}</p>}
        </div>
      </form>
      <p className="privacy-note">Demo intake dashboard — use synthetic test data only, never real PHI.</p>
    </section>
  );
}
