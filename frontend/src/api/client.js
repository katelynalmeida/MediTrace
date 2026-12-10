const rawApiBase = import.meta.env.VITE_API_BASE_URL || '/api';
const API_BASE = rawApiBase.replace(/\/+$/, '');

export function getStoredToken() {
  return localStorage.getItem('meditrace_token');
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem('meditrace_token', token);
  } else {
    localStorage.removeItem('meditrace_token');
  }
}

export function getRecordFileUrl(recordId, download = false) {
  const params = new URLSearchParams();
  if (download) params.set('download', 'true');
  const q = params.toString();
  return `${API_BASE}/records/${recordId}/file${q ? `?${q}` : ''}`;
}

export async function fetchSignedRecordFileUrl(recordId, download = false) {
  const query = download ? '?download=true' : '';
  const res = await apiRequest(`/records/${recordId}/file-url${query}`);
  const origin = API_BASE.replace(/\/api$/, '');
  return `${origin}${res.url}`;
}

export async function getRecordStatus(recordId) {
  return apiRequest(`/records/${recordId}/status`);
}

export async function reprocessRecord(recordId) {
  return apiRequest(`/records/${recordId}/reprocess`, { method: 'POST' });
}

export async function apiRequest(path, options = {}) {
  const token = getStoredToken();
  const headers = { ...(options.headers || {}) };

  const isFormData = options.body instanceof FormData;
  if (!isFormData && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 204) {
    return null;
  }

  const text = await response.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }

  if (!response.ok) {
    const message = data.detail || data.message || `Request failed (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }

  return data;
}
