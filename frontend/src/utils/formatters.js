export function formatPhone(raw) {
  if (!raw) return '—';
  const digits = String(raw).replace(/\D/g, '');
  if (digits.length === 10) {
    return `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`;
  }
  return raw;
}

export function formatTimestamp(iso) {
  if (!iso) return '—';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleString('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function todayIso() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function toDateInputValue(dob) {
  if (!dob) return '';
  if (/^\d{4}-\d{2}-\d{2}$/.test(dob)) return dob;
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(dob).trim());
  return match ? `${match[3]}-${match[1]}-${match[2]}` : '';
}

export function cleanPayload(formValues, { isEdit = false } = {}) {
  const payload = {};
  for (const [key, raw] of Object.entries(formValues)) {
    const val = typeof raw === 'string' ? raw.trim() : raw;
    if (val === '' || val === undefined) {
      if (isEdit) payload[key] = null;
      continue;
    }
    payload[key] = val;
  }
  return payload;
}
