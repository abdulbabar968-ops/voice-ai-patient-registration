/**
 * Decoupled REST API client for the FastAPI backend.
 * Expects consistent JSON envelope: { data: ..., error: null | string | Record<string, string> }
 */
export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
).replace(/\/+$/, '');

export class ApiError extends Error {
  constructor(message, { status = 0, fieldErrors = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

  let payload = null;
  try {
    payload = await response.json();
  } catch {
    throw new ApiError(`Unexpected response (${response.status}).`, {
      status: response.status,
    });
  }

  if (!response.ok || payload?.error) {
    const err = payload?.error;
    if (err && typeof err === 'object' && !Array.isArray(err)) {
      const summary = Object.entries(err)
        .map(([k, v]) => `${k}: ${v}`)
        .join(' · ');
      throw new ApiError(summary || 'Validation failed.', {
        status: response.status,
        fieldErrors: err,
      });
    }
    throw new ApiError(
      typeof err === 'string' ? err : `Request failed (${response.status}).`,
      { status: response.status }
    );
  }

  return payload.data;
}

export function checkHealth() {
  return request('/health');
}

export function fetchPatients(filters = {}) {
  const params = new URLSearchParams();
  if (filters.last_name?.trim()) params.set('last_name', filters.last_name.trim());
  if (filters.date_of_birth?.trim()) params.set('date_of_birth', filters.date_of_birth.trim());
  if (filters.phone_number?.trim()) params.set('phone_number', filters.phone_number.trim());
  const qs = params.toString();
  return request(qs ? `/patients?${qs}` : '/patients');
}

export function createPatient(data) {
  return request('/patients', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export function updatePatient(patientId, data) {
  return request(`/patients/${patientId}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  });
}

export function deletePatient(patientId) {
  return request(`/patients/${patientId}`, {
    method: 'DELETE',
  });
}

export function fetchPatientTranscripts(patientId) {
  return request(`/patients/${patientId}/transcripts`);
}
