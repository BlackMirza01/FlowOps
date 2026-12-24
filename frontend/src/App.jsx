import { useEffect, useState } from 'react'
import './App.css'

const TOKEN_KEY = 'flowops_token'

async function api(path, { token, method = 'GET', body } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  })
  const text = await res.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = { raw: text }
  }
  if (!res.ok) {
    throw new Error(data?.detail || data?.error || res.statusText)
  }
  return data
}

function Login({ onLogin }) {
  const [email, setEmail] = useState('ops@bottega.local')
  const [password, setPassword] = useState('password123')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = await api('/auth/login', {
        method: 'POST',
        body: { email, password },
      })
      onLogin(data.access_token, data.user)
    } catch (err) {
      setError(err.message || 'Login failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-shell">
      <form className="login-panel" onSubmit={submit}>
        <p className="brand">FlowOps</p>
        <h1>Ops desk</h1>
        <p className="lede">Sign in to review runs, approvals, and KPI snapshots.</p>
        <label>
          Email
          <input value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
          />
        </label>
        {error ? <p className="error">{error}</p> : null}
        <button type="submit" disabled={busy}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </div>
  )
}

function statusClass(status) {
  if (status === 'success') return 'pill ok'
  if (status === 'failed') return 'pill bad'
  if (status === 'waiting_approval') return 'pill wait'
  return 'pill'
}

function Dashboard({ token, user, onLogout }) {
  const [summary, setSummary] = useState(null)
  const [runs, setRuns] = useState([])
  const [approvals, setApprovals] = useState([])
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState(null)
  const [runBusy, setRunBusy] = useState('')

  async function refresh() {
    setError('')
    try {
      const [s, r, a] = await Promise.all([
        api('/ops/summary', { token }),
        api('/ops/runs?limit=20', { token }),
        api('/ops/approvals', { token }),
      ])
      setSummary(s)
      setRuns(r)
      setApprovals(a)
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 8000)
    return () => clearInterval(id)
  }, [token])

  async function decide(invoiceId, approve) {
    setBusyId(invoiceId)
    try {
      await api(`/ops/approvals/${invoiceId}`, {
        token,
        method: 'POST',
        body: { approve },
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusyId(null)
    }
  }

  async function trigger(workflowId, payload = {}) {
    setRunBusy(workflowId)
    setError('')
    try {
      await api(`/workflows/${workflowId}/run`, {
        token,
        method: 'POST',
        body: { payload, trigger: 'dashboard' },
      })
      await refresh()
    } catch (err) {
      setError(err.message)
    } finally {
      setRunBusy('')
    }
  }

  const kpis = summary?.kpis || {}

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <p className="brand">FlowOps</p>
          <h1>Back-office runs</h1>
        </div>
        <div className="topbar-actions">
          <span className="mono user">{user?.email}</span>
          <button type="button" className="ghost" onClick={refresh}>
            Refresh
          </button>
          <button type="button" className="ghost" onClick={onLogout}>
            Sign out
          </button>
        </div>
      </header>

      {error ? <p className="banner error">{error}</p> : null}

      <section className="kpi-row" aria-label="KPI cards">
        {[
          ['Posted invoices', kpis.invoices_posted],
          ['Awaiting approval', kpis.invoices_pending_approval],
          ['Hot leads', kpis.hot_leads],
          ['Open tickets', kpis.open_tickets],
          ['Orders fulfilled', kpis.orders_fulfilled],
          ['Revenue', kpis.revenue != null ? Number(kpis.revenue).toFixed(2) : '—'],
        ].map(([label, value]) => (
          <article key={label} className="kpi">
            <p>{label}</p>
            <strong className="mono">{value ?? '—'}</strong>
          </article>
        ))}
      </section>

      <div className="grid">
        <section className="panel">
          <div className="panel-head">
            <h2>Invoice approvals</h2>
            <p>Amounts over 1,000 wait here before posting to accounting.</p>
          </div>
          {approvals.length === 0 ? (
            <p className="empty">No invoices waiting.</p>
          ) : (
            <ul className="approval-list">
              {approvals.map((inv) => (
                <li key={inv.id}>
                  <div>
                    <strong className="mono">{inv.invoice_number}</strong>
                    <span>
                      {inv.amount.toFixed(2)} {inv.currency}
                    </span>
                  </div>
                  <div className="row-actions">
                    <button
                      type="button"
                      disabled={busyId === inv.id}
                      onClick={() => decide(inv.id, true)}
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      className="ghost danger"
                      disabled={busyId === inv.id}
                      onClick={() => decide(inv.id, false)}
                    >
                      Reject
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>Trigger a run</h2>
            <p>Handy shortcuts for demos — same pipelines the webhooks hit.</p>
          </div>
          <div className="trigger-grid">
            <button
              type="button"
              disabled={!!runBusy}
              onClick={() =>
                trigger('w1_invoice', {
                  xml: `<Invoice><InvoiceNumber>INV-UI-${Date.now().toString().slice(-5)}</InvoiceNumber><Vendor>Nordic Paper Co</Vendor><Amount>420.00</Amount><Currency>EUR</Currency></Invoice>`,
                })
              }
            >
              {runBusy === 'w1_invoice' ? 'Running…' : 'W1 Invoice'}
            </button>
            <button
              type="button"
              disabled={!!runBusy}
              onClick={() =>
                trigger('w2_leads', {
                  email: `lead${Date.now().toString().slice(-4)}@fabrika.example`,
                  name: 'Dashboard Lead',
                  company: 'Fabrika',
                  source: 'webinar',
                })
              }
            >
              {runBusy === 'w2_leads' ? 'Running…' : 'W2 Lead'}
            </button>
            <button type="button" disabled={!!runBusy} onClick={() => trigger('w3_nurture', {})}>
              {runBusy === 'w3_nurture' ? 'Running…' : 'W3 Nurture'}
            </button>
            <button
              type="button"
              disabled={!!runBusy}
              onClick={() =>
                trigger('w4_support', {
                  subject: 'Billing charge question',
                  body: 'I have a payment and invoice question about a billing charge.',
                })
              }
            >
              {runBusy === 'w4_support' ? 'Running…' : 'W4 Support'}
            </button>
            <button
              type="button"
              disabled={!!runBusy}
              onClick={() =>
                trigger('w5_orders', {
                  order_id: `ORD-UI-${Date.now().toString().slice(-6)}`,
                  email: 'customer@example.com',
                  sku: 'TOTE-02',
                  qty: 1,
                  amount: 32,
                  payment_ok: true,
                })
              }
            >
              {runBusy === 'w5_orders' ? 'Running…' : 'W5 Order'}
            </button>
            <button type="button" disabled={!!runBusy} onClick={() => trigger('w6_reporting', {})}>
              {runBusy === 'w6_reporting' ? 'Running…' : 'W6 Digest'}
            </button>
          </div>
        </section>
      </div>

      <section className="panel runs">
        <div className="panel-head">
          <h2>Recent runs</h2>
          <p>Each pipeline writes a run_log with step detail.</p>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Workflow</th>
                <th>Status</th>
                <th>Trigger</th>
                <th>Started</th>
                <th>Error</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td className="mono">{run.id}</td>
                  <td className="mono">{run.workflow_id}</td>
                  <td>
                    <span className={statusClass(run.status)}>{run.status}</span>
                  </td>
                  <td>{run.trigger}</td>
                  <td className="mono">{run.started_at?.replace('T', ' ').slice(0, 19) || '—'}</td>
                  <td className="err-cell">{run.error_message || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY) || '')
  const [user, setUser] = useState(null)

  useEffect(() => {
    if (!token) return
    api('/auth/me', { token })
      .then(setUser)
      .catch(() => {
        localStorage.removeItem(TOKEN_KEY)
        setToken('')
      })
  }, [token])

  if (!token) {
    return (
      <Login
        onLogin={(t, u) => {
          localStorage.setItem(TOKEN_KEY, t)
          setToken(t)
          setUser(u)
        }}
      />
    )
  }

  return (
    <Dashboard
      token={token}
      user={user}
      onLogout={() => {
        localStorage.removeItem(TOKEN_KEY)
        setToken('')
        setUser(null)
      }}
    />
  )
}
