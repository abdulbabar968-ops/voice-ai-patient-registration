import { useEffect } from 'react';
import { formatTimestamp } from '../utils/formatters.js';

export default function TranscriptModal({ patient, transcripts, loading, error, onClose }) {
  useEffect(() => {
    if (!patient) return;
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [patient, onClose]);

  if (!patient) return null;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="section-heading modal-header">
          <div>
            <p className="kicker">Voice Call History</p>
            <h2>{patient.first_name} {patient.last_name}</h2>
          </div>
          <button type="button" className="btn-ghost" onClick={onClose}>Close</button>
        </div>

        {loading && <p className="empty">Loading call transcripts…</p>}
        {error && <div className="alert error">{error}</div>}

        {!loading && !error && transcripts.length === 0 && (
          <div className="empty-state">
            <p>No voice call transcripts stored for this patient yet.</p>
            <small>Transcripts appear automatically after a completed phone registration or update.</small>
          </div>
        )}

        {!loading && !error && transcripts.map((item) => (
          <div key={item.transcript_id} className="transcript-block">
            <div className="transcript-meta">
              <span className="call-id-chip">Call ID: {item.call_sid}</span>
              <span>{formatTimestamp(item.created_at)}</span>
            </div>
            <div className="chat-thread">
              {(item.transcript || []).map((turn, idx) => {
                const isCaller = turn.role === 'user' || turn.role === 'caller';
                return (
                  <div key={idx} className={`bubble ${isCaller ? 'bubble-caller' : 'bubble-ai'}`}>
                    <span className="bubble-role">{isCaller ? 'Caller' : 'Voice AI'}</span>
                    <p>{turn.text}</p>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
