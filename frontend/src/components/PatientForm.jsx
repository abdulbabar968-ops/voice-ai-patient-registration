import { useEffect, useState } from 'react';
import { ApiError } from '../api/patientsApi.js';
import { cleanPayload } from '../utils/formatters.js';

const EMPTY_FORM = {
  first_name: '',
  last_name: '',
  date_of_birth: '',
  sex: '',
  phone_number: '',
  email: '',
  address_line_1: '',
  address_line_2: '',
  city: '',
  state: '',
  zip_code: '',
  preferred_language: 'English',
  insurance_provider: '',
  insurance_member_id: '',
  emergency_contact_name: '',
  emergency_contact_phone: '',
};

const REQUIRED_KEYS = new Set([
  'first_name',
  'last_name',
  'date_of_birth',
  'sex',
  'phone_number',
  'address_line_1',
  'city',
  'state',
  'zip_code',
]);

export default function PatientForm({ editingPatient, onSave, onCancelEdit }) {
  const [values, setValues] = useState(EMPTY_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [status, setStatus] = useState({ type: '', message: '' });
  const [submitting, setSubmitting] = useState(false);

  const isEdit = Boolean(editingPatient);

  useEffect(() => {
    if (editingPatient) {
      const next = { ...EMPTY_FORM };
      for (const key of Object.keys(EMPTY_FORM)) {
        next[key] = editingPatient[key] ?? (key === 'preferred_language' ? 'English' : '');
      }
      setValues(next);
      setFieldErrors({});
      setStatus({ type: '', message: '' });
    } else {
      setValues(EMPTY_FORM);
    }
  }, [editingPatient]);

  function handleChange(event) {
    const { name, value } = event.target;
    setValues((prev) => ({ ...prev, [name]: value }));
    if (fieldErrors[name]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[name];
        return next;
      });
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setSubmitting(true);
    setFieldErrors({});
    setStatus({ type: '', message: '' });

    const payload = cleanPayload(values, { isEdit });
    if (isEdit) {
      // Never send null for unchanged required fields if user kept them empty accidentally
      for (const key of REQUIRED_KEYS) {
        if (payload[key] === null) payload[key] = '';
      }
    }

    try {
      const saved = await onSave(payload, editingPatient?.patient_id || null);
      setStatus({
        type: 'success',
        message: isEdit
          ? `Updated ${saved.first_name} ${saved.last_name}.`
          : `Registered ${saved.first_name} ${saved.last_name}.`,
      });
      if (!isEdit) {
        setValues(EMPTY_FORM);
      }
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors) {
        setFieldErrors(err.fieldErrors);
      }
      setStatus({ type: 'error', message: err.message || 'Could not save patient.' });
    } finally {
      setSubmitting(false);
    }
  }

  function renderField(name, label, props = {}) {
    const err = fieldErrors[name];
    return (
      <label className={`field ${props.span2 ? 'span-2' : ''} ${err ? 'has-error' : ''}`}>
        <span>
          {label} {REQUIRED_KEYS.has(name) && <em className="req">*</em>}
        </span>
        <input
          name={name}
          value={values[name]}
          onChange={handleChange}
          placeholder={props.placeholder}
          type={props.type || 'text'}
          maxLength={props.maxLength}
          required={REQUIRED_KEYS.has(name)}
        />
        {err && <small className="field-error">{err}</small>}
      </label>
    );
  }

  return (
    <section className="card">
      <div className="section-heading">
        <div>
          <p className="kicker">{isEdit ? 'Editing record' : 'Registration'}</p>
          <h2>{isEdit ? `${editingPatient.first_name} ${editingPatient.last_name}` : 'New patient'}</h2>
        </div>
        {isEdit ? (
          <button type="button" className="btn-ghost" onClick={onCancelEdit}>
            Cancel edit
          </button>
        ) : (
          <span className="required-note">* Required</span>
        )}
      </div>

      <form className="form-grid" onSubmit={handleSubmit} noValidate>
        {renderField('first_name', 'First name', { maxLength: 50 })}
        {renderField('last_name', 'Last name', { maxLength: 50 })}
        {renderField('date_of_birth', 'Date of birth', { placeholder: 'MM/DD/YYYY' })}

        <label className={`field ${fieldErrors.sex ? 'has-error' : ''}`}>
          <span>
            Sex <em className="req">*</em>
          </span>
          <select name="sex" value={values.sex} onChange={handleChange} required>
            <option value="">Select an option</option>
            <option value="Male">Male</option>
            <option value="Female">Female</option>
            <option value="Other">Other</option>
            <option value="Decline to Answer">Decline to Answer</option>
          </select>
          {fieldErrors.sex && <small className="field-error">{fieldErrors.sex}</small>}
        </label>

        {renderField('phone_number', 'Phone number', {
          type: 'tel',
          placeholder: '(415) 555-0123',
        })}
        {renderField('email', 'Email', { type: 'email', placeholder: 'name@example.com' })}
        {renderField('address_line_1', 'Street address', { span2: true })}
        {renderField('address_line_2', 'Apartment / Suite', { span2: true })}
        {renderField('city', 'City', { maxLength: 100 })}
        {renderField('state', 'State', { placeholder: 'CA', maxLength: 2 })}
        {renderField('zip_code', 'ZIP code', { placeholder: '94105' })}
        {renderField('preferred_language', 'Preferred language')}

        <details className="span-2 optional-details" open={isEdit}>
          <summary>Optional insurance &amp; emergency contact</summary>
          <div className="form-grid details-grid">
            {renderField('insurance_provider', 'Insurance provider')}
            {renderField('insurance_member_id', 'Insurance member ID')}
            {renderField('emergency_contact_name', 'Emergency contact name')}
            {renderField('emergency_contact_phone', 'Emergency contact phone', {
              type: 'tel',
              placeholder: '(415) 555-0199',
            })}
          </div>
        </details>

        <div className="form-footer span-2">
          <button type="submit" className="btn-primary" disabled={submitting}>
            {submitting ? 'Saving…' : isEdit ? 'Save changes' : 'Register patient →'}
          </button>
          {status.message && (
            <p className={`status ${status.type}`} role="status" aria-live="polite">
              {status.message}
            </p>
          )}
        </div>
      </form>

      <p className="privacy-note">
        Demo intake dashboard — use synthetic test data only, never real PHI.
      </p>
    </section>
  );
}
