import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/big-shoulders'
import '@fontsource-variable/figtree'
import './style.css'
import { api, inr, niceDate } from './api'
import Start, { loadDemo } from './Start'
import Climb, { Pack } from './Climb'
import { Backdrop } from './Mountain'
import Editor from './Editor'
import Proof, { Dues } from './Proof'
import Assistant from './Assistant'
import { AddScore, DisputePanel, How, Move, Remind, TryAny, Undo } from './Panels'

const PAGES = { path: 'The climb', report: 'My report', proof: 'Proof' }
const Logo = () => <span className="logo">CredPilot</span>

function Auth({ done }) {
  const [form, setForm] = useState({ email: '', password: '' }), [mode, setMode] = useState('register'), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const run = job => { setBusy(true); setError(''); job().then(done).catch(e => setError(e.message)).finally(() => setBusy(false)) }
  const demo = () => run(async () => {
    const random = [...crypto.getRandomValues(new Uint8Array(9))].map(b => b.toString(16).padStart(2, '0')).join('')
    await api('/register', 'POST', { email: `demo-${random}@example.com`, password: random })
    await loadDemo()
  })
  return <Backdrop className="auth">
    <section className="pitch"><Logo />
      <div><h1>Your score is a mountain. Here is the next step up.</h1>
        <p>CredPilot reads your report, works out what each move costs and how far it could lift you, and checks your next report to see if it worked.</p></div>
    </section>
    <section className="entry">
      <h2>{mode === 'register' ? 'Create your account' : 'Welcome back'}</h2>
      <form onSubmit={e => { e.preventDefault(); run(() => api('/' + mode, 'POST', form)) }}>
        <label className="field"><span>Email</span><input type="email" required value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} /></label>
        <label className="field"><span>Password, at least 8 characters</span><input type="password" required minLength="8" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} /></label>
        <button disabled={busy}>{mode === 'register' ? 'Create account' : 'Sign in'}</button>
      </form>
      <button className="link" onClick={() => setMode(mode === 'register' ? 'login' : 'register')}>{mode === 'register' ? 'I already have an account' : 'Create a new account'}</button>
      <hr /><button className="ghost" disabled={busy} onClick={demo}>Explore with a synthetic borrower</button>
      <p className="fine">Use synthetic data only.</p>
      {error && <p className="note bad" role="alert">{error}</p>}
    </section>
  </Backdrop>
}

const stageOf = d => d.done.length || d.disputes.length ? (d.next.kind === 'prove' ? 4 : 3) : d.reports > 1 ? 4 : 2
function Stages({ d }) {
  const stage = stageOf(d)
  const list = [['Profile', 'report'], ['Diagnosis', 'path'], ['Plan', 'path'], ['Act', 'path'], ['Prove', 'proof']]
  return <ol className="stepline top" aria-label="Where you are">{list.map(([l, to], i) =>
    <li key={l} className={i < stage ? 'done' : i === stage ? 'on' : ''}><a href={'#' + to}>{l}</a></li>)}</ol>
}

function App() {
  const [d, setD] = useState(null), [auth, setAuth] = useState(null), [error, setError] = useState('')
  const [page, setPage] = useState(location.hash.slice(1)), [panel, setPanel] = useState(null), [toast, setToast] = useState(''), [version, setVersion] = useState(0), [due, setDue] = useState([])
  const load = () => api('/journey').then(x => { setD(x); setAuth(true); setError('')
      api('/reminders').then(r => setDue(r.reminders.filter(q => q.state !== 'Upcoming'))).catch(() => {}) })
    .catch(e => e.status === 401 ? (setAuth(false), setD(null)) : setError(e.message))
  useEffect(() => { load(); window.onhashchange = () => { setPage(location.hash.slice(1)); window.scrollTo(0, 0) } }, [])
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(''), 5000); return () => clearTimeout(t) }, [toast])
  if (auth === false) return <Auth done={() => { location.hash = 'path'; load() }} />
  if (!d) return <p className="loading">{error || 'Loading your path…'}</p>
  const at = PAGES[page] ? page : 'path'
  const close = () => setPanel(null)
  const done = message => { close(); setToast(message); setVersion(v => v + 1); load() }
  const open = a => a.type === 'report' ? (location.hash = 'report') : setPanel(a)
  const out = () => api('/logout', 'POST').then(() => { location.hash = ''; setD(null); setAuth(false) })
  return <>
    <header className={'bar' + (d.latest && at === 'path' ? ' over' : '')}><Logo />
      {d.latest && <nav>{Object.entries(PAGES).map(([k, l]) => <a key={k} href={'#' + k} aria-current={at === k ? 'page' : undefined}>{l}</a>)}</nav>}
      <button className="link" onClick={out}>Sign out</button></header>
    {!d.latest ? <Backdrop className="onboard"><main>{error && <p className="note bad" role="alert">{error}</p>}<Start d={d} done={() => { location.hash = 'path'; load() }} /></main></Backdrop>
      : at === 'path' ? <main className="full">
        {(error || due.length > 0) && <div className="alerts">{error && <p className="note bad" role="alert">{error}</p>}
          {due.map(r => <p key={r.id} className="note bad">{r.state}: {inr(r.min_due)} to {r.account}, due {niceDate(r.due_date)}. <a href="#report">Mark it paid</a></p>)}</div>}
        <Climb d={d} open={open} stage={stageOf(d)} />
      </main> : <main>
        {error && <p className="note bad" role="alert">{error}</p>}
        <Stages d={d} />
        {due.map(r => <p key={r.id} className="note bad">{r.state}: {inr(r.min_due)} to {r.account}, due {niceDate(r.due_date)}. <a href="#report">Mark it paid</a></p>)}
        {at === 'report' && <><section className="intro"><h1>My report</h1><p>Latest report dated {niceDate(d.report_date)}. Saving keeps the old one, so progress can be compared.</p></section>
          <Editor key={version} latest={d.latest} done={() => { setVersion(v => v + 1); setToast('New report saved. Your climb and proof are updated.'); load().then(() => { location.hash = 'proof' }) }} />
          <Dues key={'dues' + version} reload={load} open={open} /></>}
        {at === 'proof' && <Proof d={d} reload={load} open={open} />}
      </main>}
    {d.latest && <button className="fab" onClick={() => setPanel({ type: 'ask' })}>Ask your guide</button>}
    {['route', 'supplies', 'long', 'hazards'].includes(panel?.type) && <Pack type={panel.type} d={d} open={open} close={close} />}
    {panel?.type === 'move' && <Move d={d} move={panel.move} close={close} done={done} open={open} />}
    {panel?.type === 'try' && <TryAny d={d} close={close} done={done} />}
    {panel?.type === 'score' && <AddScore close={close} done={done} />}
    {panel?.type === 'undo' && <Undo entry={panel.entry} close={close} done={done} />}
    {panel?.type === 'remind' && <Remind d={d} account={panel.account} close={close} done={done} />}
    {panel?.type === 'dispute' && <DisputePanel d={d} account={panel.account} close={close} reload={load} />}
    {panel?.type === 'how' && <How close={close} />}
    {panel?.type === 'ask' && <Assistant close={close} />}
    {toast && <p className="toast" role="status">{toast}</p>}
  </>
}
createRoot(document.getElementById('root')).render(<App />)
