// Talks to the orchestrator (FastAPI). In dev the Vite proxy handles /api;
// in production set VITE_ORCHESTRATOR_URL to the Render service URL.
const BASE = import.meta.env.VITE_ORCHESTRATOR_URL || ''
const SHORTENER = import.meta.env.VITE_SHORTENER_URL || 'http://localhost:8080'

async function req(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail || `HTTP ${res.status}`)
  }
  return res.json()
}

export const api = {
  health: () => req('/health'),
  scenarios: () => req('/api/scenarios'),
  listWorkflows: () => req('/api/workflows'),
  getWorkflow: (id) => req(`/api/workflows/${id}`),
  createWorkflow: (body) => req('/api/workflows', { method: 'POST', body: JSON.stringify(body) }),
  clarify: (id, answers) => req(`/api/workflows/${id}/clarify`, { method: 'POST', body: JSON.stringify({ answers }) }),
  approve: (id) => req(`/api/workflows/${id}/approve`, { method: 'POST' }),
  reject: (id, reason) => req(`/api/workflows/${id}/reject`, { method: 'POST', body: JSON.stringify({ reason }) }),
  // URL shortener smoke check (direct, not via the orchestrator)
  shorten: async (originalUrl) => {
    const res = await fetch(`${SHORTENER}/api/urls`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ originalUrl }),
    })
    if (!res.ok) throw new Error(`shortener HTTP ${res.status}`)
    return res.json()
  },
}
