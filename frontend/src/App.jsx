import { useCallback, useEffect, useState } from 'react';
import {
  API_BASE_URL,
  checkHealth,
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

export default function App() {
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [editingPatient, setEditingPatient] = useState(null);
  const [apiOnline, setApiOnline] = useState(null);

  const [transcriptState, setTranscriptState] = useState({
    patient: null,
    items: [],
    loading: false,
    error: '',
  });

  const loadPatients = useCallback(async (activeFilters) => {
    setLoading(true);
    setListError('');
    try {
      const data = await fetchPatients(activeFilters);
      setPatients(data || []);
    } catch (err) {
      setListError(err.message || 'Could not load patient records.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    checkHealth()
      .then(() => setApiOnline(true))
      .catch(() => setApiOnline(false));
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadPatients(filters);
    }, 220);
    return () => clearTimeout(timer);
  }, [filters, loadPatients]);

  function handleFilterChange(field, value) {
    setFilters((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSavePatient(payload, patientId) {
    const saved = patientId
      ? await updatePatient(patientId, payload)
      : await createPatient(payload);
    if (patientId) setEditingPatient(null);
    await loadPatients(filters);
    return saved;
  }

  async function handleDeletePatient(patient) {
    const confirmed = window.confirm(
      `Soft-delete ${patient.first_name} ${patient.last_name} from the active patient directory?`
    );
    if (!confirmed) return;
    try {
      await deletePatient(patient.patient_id);
      if (editingPatient?.patient_id === patient.patient_id) {
        setEditingPatient(null);
      }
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
      setTranscriptState({
        patient,
        items: [],
        loading: false,
        error: err.message || 'Could not load transcripts.',
      });
    }
  }

  return (
    <main className="shell">
      <header className="page-header">
        <div className="header-top">
          <span className="eyebrow">Voice AI Intake Desk</span>
          <span className={`api-pill ${apiOnline === true ? 'online' : apiOnline === false ? 'offline' : ''}`}>
            <span className="api-dot" />
            {apiOnline === true
              ? `API Online (${API_BASE_URL})`
              : apiOnline === false
                ? `API Offline (${API_BASE_URL})`
                : 'Checking API…'}
          </span>
        </div>
        <h1>Patient Registration</h1>
        <p className="intro">
          Patients registered over the phone by the Voice AI agent appear here in real time.
          You can also register, search, update, soft-delete records, and inspect call transcripts.
        </p>
      </header>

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
          onFilterChange={handleFilterChange}
          onClearFilters={() => setFilters(INITIAL_FILTERS)}
          onEdit={setEditingPatient}
          onDelete={handleDeletePatient}
          onViewTranscripts={handleViewTranscripts}
        />
      </div>

      <footer className="page-footer">
        <span>Decoupled React + Vite Frontend</span>
        <span>·</span>
        <a href={`${API_BASE_URL}/docs`} target="_blank" rel="noreferrer">
          FastAPI Swagger Docs ↗
        </a>
        <span>·</span>
        <a href={`${API_BASE_URL}/voice/config`} target="_blank" rel="noreferrer">
          Voice Prompt &amp; Tools ↗
        </a>
      </footer>

      <TranscriptModal
        patient={transcriptState.patient}
        transcripts={transcriptState.items}
        loading={transcriptState.loading}
        error={transcriptState.error}
        onClose={() =>
          setTranscriptState({ patient: null, items: [], loading: false, error: '' })
        }
      />
    </main>
  );
}
