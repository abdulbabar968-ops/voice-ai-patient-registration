import { useCallback, useEffect, useState } from 'react';
import {
  createPatient,
  deletePatient,
  fetchPatients,
  fetchPatientTranscripts,
  updatePatient,
} from './api/patientsApi.js';
import PatientForm from './components/PatientForm.jsx';
import PatientTable from './components/PatientTable.jsx';
import TranscriptModal from './components/TranscriptModal.jsx';

const INITIAL_FILTERS = { last_name: '', date_of_birth: '', phone_number: '' };
const VOICE_NUMBER = '+1 (469) 257-3196';

export default function App() {
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [editingPatient, setEditingPatient] = useState(null);
  const [copied, setCopied] = useState(false);
  const [transcriptState, setTranscriptState] = useState({ patient: null, items: [], loading: false, error: '' });

  const loadPatients = useCallback(async (activeFilters) => {
    setLoading(true);
    setListError('');
    try {
      setPatients((await fetchPatients(activeFilters)) || []);
    } catch (err) {
      setListError(err.message || 'Could not load patient records.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => loadPatients(filters), 220);
    return () => clearTimeout(timer);
  }, [filters, loadPatients]);

  async function handleSavePatient(payload, patientId) {
    const saved = patientId ? await updatePatient(patientId, payload) : await createPatient(payload);
    if (patientId) setEditingPatient(null);
    await loadPatients(filters);
    return saved;
  }

  async function handleDeletePatient(patient) {
    if (!window.confirm(`Remove ${patient.first_name} ${patient.last_name} from the active directory?`)) return;
    try {
      await deletePatient(patient.patient_id);
      if (editingPatient?.patient_id === patient.patient_id) setEditingPatient(null);
      await loadPatients(filters);
    } catch (err) {
      window.alert(err.message || 'Delete failed.');
    }
  }

  async function handleViewTranscripts(patient) {
    setTranscriptState({ patient, items: [], loading: true, error: '' });
    try {
      const items = await fetchPatientTranscripts(patient.patient_id);
      setTranscriptState({ patient, items: items || [], loading: false, error: '' });
    } catch (err) {
      setTranscriptState({ patient, items: [], loading: false, error: err.message || 'Could not load transcripts.' });
    }
  }

  function copyPhone() {
    navigator.clipboard?.writeText('+14692573196');
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  const spanishCount = patients.filter((p) => (p.preferred_language || '').toLowerCase().startsWith('span')).length;
  const insuredCount = patients.filter((p) => Boolean(p.insurance_provider)).length;

  return (
    <div className="app-shell">
      <nav className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-mark" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </div>
            <div>
              <div className="brand-name">CareIntake AI</div>
              <div className="brand-sub">Patient Registration Portal</div>
            </div>
          </div>

          <button type="button" className="voice-chip" onClick={copyPhone} title="Click to copy Voice AI intake number">
            <span className="pulse-dot" />
            <span className="voice-label">24/7 Voice AI Line</span>
            <strong>{VOICE_NUMBER}</strong>
            <span className="copy-hint">{copied ? 'Copied' : 'Copy'}</span>
          </button>
        </div>
      </nav>

      <main className="shell">
        <section className="hero-strip">
          <div>
            <h1>Patient Registration</h1>
            <p className="intro">
              Capture U.S. patient demographics automatically via conversational phone intake or manage records directly below.
            </p>
          </div>
          <div className="kpi-row">
            <div className="kpi-card">
              <span className="kpi-label">Active Patients</span>
              <strong className="kpi-value">{patients.length}</strong>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">With Insurance</span>
              <strong className="kpi-value">{insuredCount}</strong>
            </div>
            <div className="kpi-card">
              <span className="kpi-label">Spanish Intake</span>
              <strong className="kpi-value">{spanishCount}</strong>
            </div>
          </div>
        </section>

        <div className="layout">
          <PatientForm
            editingPatient={editingPatient}
            onSave={handleSavePatient}
            onCancelEdit={() => setEditingPatient(null)}
          />
          <PatientTable
            patients={patients}
            loading={loading}
            error={listError}
            filters={filters}
            onFilterChange={(field, val) => setFilters((prev) => ({ ...prev, [field]: val }))}
            onClearFilters={() => setFilters(INITIAL_FILTERS)}
            onEdit={setEditingPatient}
            onDelete={handleDeletePatient}
            onViewTranscripts={handleViewTranscripts}
          />
        </div>
      </main>

      <TranscriptModal
        patient={transcriptState.patient}
        transcripts={transcriptState.items}
        loading={transcriptState.loading}
        error={transcriptState.error}
        onClose={() => setTranscriptState({ patient: null, items: [], loading: false, error: '' })}
      />
    </div>
  );
}
