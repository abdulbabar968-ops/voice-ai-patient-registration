import { formatTimestamp } from '../utils/formatters.js';

export default function TranscriptModal({ patient, transcripts, loading, error, onClose }) {
  if (!patient) return null;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="section-heading">
          <div>
            <p className="kicker">Call history</p>
            <h2>
              {patient.first_name} {patient.last_name}
            </h2>
          </div>
          <button type="button" className="btn-ghost" onClick={onClose}>
            Close
          </button>
        </div>

        {loading && <p className="empty">Loading call transcripts…</p>}
        {error && <p className="status error">{error}</p>}

        {!loading && !error && transcripts.length === 0 && (
          <p className="empty">
            No voice call transcripts stored for this patient yet.
          </p>
        )}

        {!loading &&
          !error &&
          transcripts.map((item) => (
            <div key={item.transcript_id} className="transcript-block">
              <div className="transcript-meta">
                <code>{item.call_sid}</code>
                <span>{formatTimestamp(item.created_at)}</span>
              </div>
              <ul className="transcript-turns">
                {(item.transcript || []).map((turn, idx) => (
                  <li key={idx} className={`turn turn-${turn.role}`}>
                    <strong>{turn.role}:</strong> {turn.text}
                  </li>
                ))}
              </ul>
            </div>
          ))}
      </div>
    </div>
  );
}
