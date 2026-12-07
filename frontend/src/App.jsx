import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

const STATUS_COLORS = {
  CREATED: '#888', ANALYZING: '#888', PLANNED: '#888', EXECUTING: '#b58900',
  NEEDS_CLARIFICATION: '#cb4b16', AWAITING_APPROVAL: '#268bd2',
  MERGED: '#859900', ROLLED_BACK: '#dc322f', FAILED: '#dc322f',
}

function TaskList({ tasks }) {
  if (!tasks?.length) return <p className="muted">No tasks yet — planning will build the dependency graph.</p>
  return (
    <ul className="tasks">
      {tasks.map((t) => (
        <li key={t.id} className={`task ${t.status}`}>
          <span className="task-name">{t.name}</span>
          <span className="task-meta">
            {t.agent} · depends on: {t.depends_on?.length ? t.depends_on.join(', ') : '—'} ·
            attempts: {t.attempts} · <b>{t.status}</b>
          </span>
          {t.output?.note && <div className="task-note">{t.output.note}</div>}
          {t.output?.changes && <div className="task-note">Changes: {t.output.changes.join(' | ')}</div>}
          {t.error && <div className="task-error">{t.error}</div>}
        </li>
      ))}
    </ul>
  )
}

export default function App() {
  const [requirement, setRequirement] = useState('')
  const [scenarios, setScenarios] = useState({})
  const [workflows, setWorkflows] = useState([])
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [clarifyDays, setClarifyDays] = useState('30')
  const [shortUrl, setShortUrl] = useState(null)
  const [shortInput, setShortInput] = useState('https://example.com')

  const refresh = useCallback(async () => {
    try {
      const list = await api.listWorkflows()
      setWorkflows(list)
      if (selected) {
        const fresh = await api.getWorkflow(selected.id)
        setSelected(fresh)
      }
    } catch (e) { setError(e.message) }
  }, [selected])

  useEffect(() => { api.scenarios().then(setScenarios).catch(() => {}) }, [])
  useEffect(() => { refresh() }, [])
  useEffect(() => {
    // Poll while the selected workflow is still running.
    if (!selected || ['MERGED', 'ROLLED_BACK', 'FAILED'].includes(selected.status)) return
    const t = setInterval(refresh, 2000)
    return () => clearInterval(t)
  }, [selected, refresh])

  async function start(scenario) {
    setBusy(true); setError('')
    try {
      const wf = await api.createWorkflow(scenario ? { scenario } : { requirement })
      setSelected(wf); setRequirement('')
      await refresh()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  async function act(fn) {
    setBusy(true); setError('')
    try { setSelected(await fn()); await refresh() }
    catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const active = selected && !['MERGED', 'ROLLED_BACK', 'FAILED'].includes(selected.status)

  return (
    <div className="app">
      <header>
        <h1>Agentic Software Engineering Platform</h1>
        <p>AI Engineering Orchestrator — requirement → plan → code → test → review → human approval → merge</p>
      </header>

      {error && <div className="error">Error: {error} (is the orchestrator running on :8000?)</div>}

      <section className="card">
        <h2>1 · Submit a requirement</h2>
        <textarea value={requirement} onChange={(e) => setRequirement(e.target.value)}
          placeholder="e.g. Add URL expiration support to the existing application." rows={3} />
        <div className="row">
          <button disabled={busy || !requirement.trim()} onClick={() => start(null)}>Start workflow</button>
          <span className="muted">or run a seeded demo scenario:</span>
          {Object.keys(scenarios).map((s) => (
            <button key={s} disabled={busy} onClick={() => start(s)} className="secondary">
              {s} — {scenarios[s].slice(0, 48)}…
            </button>
          ))}
        </div>
      </section>

      <div className="grid">
        <section className="card">
          <h2>Workflows</h2>
          {workflows.length === 0 && <p className="muted">None yet.</p>}
          <ul className="wf-list">
            {workflows.map((w) => (
              <li key={w.id} className={selected?.id === w.id ? 'selected' : ''} onClick={() => setSelected(w)}>
                <span className="dot" style={{ background: STATUS_COLORS[w.status] || '#888' }} />
                <span>{w.requirement.slice(0, 70)}</span>
                <b>{w.status}</b>
              </li>
            ))}
          </ul>
        </section>

        <section className="card">
          <h2>2 · Workflow detail</h2>
          {!selected && <p className="muted">Select a workflow to see agent steps, the task dependency graph, test results and the approval gate.</p>}
          {selected && (
            <>
              <p><b>{selected.requirement}</b></p>
              <p>Status: <b style={{ color: STATUS_COLORS[selected.status] }}>{selected.status}</b>
                {' '}· scenario: {selected.scenario} · id: <code>{selected.id}</code></p>

              {selected.status === 'NEEDS_CLARIFICATION' && (
                <div className="clarify">
                  <h3>The Requirement Agent needs clarification</h3>
                  {selected.clarification_questions.map((q) => <p key={q}>• {q}</p>)}
                  <label>Default expiration (days):{' '}
                    <input value={clarifyDays} onChange={(e) => setClarifyDays(e.target.value)} size={4} />
                  </label>{' '}
                  <button disabled={busy} onClick={() => act(() => api.clarify(selected.id, { default_expiration: `${clarifyDays} days`, customizable: true }))}>
                    Send clarification &amp; resume
                  </button>
                </div>
              )}

              <h3>Task dependency graph</h3>
              <TaskList tasks={selected.tasks} />

              {selected.status === 'AWAITING_APPROVAL' && (
                <div className="approve">
                  <h3>Human approval gate</h3>
                  <p>All tasks passed. Nothing merges until you approve. Rejecting discards the isolated workspace (rollback).</p>
                  <button disabled={busy} onClick={() => act(() => api.approve(selected.id))}>Approve &amp; merge</button>{' '}
                  <button disabled={busy} className="danger" onClick={() => act(() => api.reject(selected.id, 'Rejected from dashboard'))}>Reject &amp; roll back</button>
                </div>
              )}

              {selected.result?.merged_files && (
                <p>Merged files: {selected.result.merged_files.join(', ')}</p>
              )}

              <h3>Audit log</h3>
              <ol className="audit">
                {(selected.audit_log || []).map((a, i) => (
                  <li key={i}><code>{a.ts.slice(11, 19)}</code> <b>{a.agent}</b> — {a.action}: {a.result}</li>
                ))}
              </ol>
            </>
          )}
        </section>
      </div>

      <section className="card">
        <h2>3 · URL shortener smoke check</h2>
        <div className="row">
          <input value={shortInput} onChange={(e) => setShortInput(e.target.value)} size={40} />
          <button onClick={async () => { try { setShortUrl(await api.shorten(shortInput)) } catch (e) { setError(e.message) } }}>
            Shorten (via :8080)
          </button>
        </div>
        {shortUrl && <p>Short URL: <a href={shortUrl.shortUrl} target="_blank" rel="noreferrer">{shortUrl.shortUrl}</a> · code <code>{shortUrl.shortCode}</code></p>}
      </section>
      <footer className="muted">Demo prototype — Schwab Internal assignment. Keep the repository private; no assignment material is published here.</footer>
    </div>
  )
}
