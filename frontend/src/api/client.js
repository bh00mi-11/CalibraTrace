const API_BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    throw new Error(data?.detail || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  health: () => request("/health"),
  listInstruments: () => request("/api/instruments"),
  listCertificates: () => request("/api/certificates"),
  uploadCertificate: (payload) =>
    request("/api/certificates/upload", { method: "POST", body: JSON.stringify(payload) }),
  confirmCertificate: (id, payload) =>
    request(`/api/certificates/${id}/confirm`, { method: "POST", body: JSON.stringify(payload) }),
  listInvestigations: () => request("/api/investigations"),
  createInvestigation: (payload) =>
    request("/api/investigations", { method: "POST", body: JSON.stringify(payload) }),
  runInvestigation: (id, stopAfterAssessments = null) => {
    const qs = stopAfterAssessments ? `?stop_after_assessments=${stopAfterAssessments}` : "";
    return request(`/api/investigations/${id}/run${qs}`, { method: "POST" });
  },
  interruptInvestigation: (id) =>
    request(`/api/investigations/${id}/interrupt`, { method: "POST" }),
  resumeInvestigation: (id) =>
    request(`/api/investigations/${id}/resume`, { method: "POST" }),
  getInvestigation: (id) => request(`/api/investigations/${id}`),
  getInvestigationBatches: (id) => request(`/api/investigations/${id}/batches`),
  getInvestigationReport: (id) => request(`/api/investigations/${id}/report`),
  reviewInvestigationReport: (id, payload) =>
    request(`/api/investigations/${id}/review`, { method: "POST", body: JSON.stringify(payload) }),
};
