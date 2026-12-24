import { useState } from 'react'
import { api, today } from './api'
import { MoneyInput } from './ui'

const blank = { name: '', type: 'card', status: 'active', limit: null, balance: null, overdue: null, min_due: null, apr: null, disputed: false }
const FIELDS = { limit: 'Credit limit', balance: 'Balance', overdue: 'Overdue', min_due: 'Minimum due or EMI' }

export default function Editor({ latest, money, done }) {
  const fresh = () => ({ cash: latest?.cash ?? money?.cash ?? null, essentials: latest?.essentials ?? money?.essentials ?? null, buffer: latest?.buffer ?? money?.buffer ?? null,
    accounts: latest?.accounts ?? [blank], enquiries: latest?.enquiries ?? [], source: 'manual', report_date: today() })
  const [f, setF] = useState(fresh), [round, setRound] = useState(0), [notes, setNotes] = useState([]), [error, setError] = useState(''), [password, setPassword] = useState('')
  const edit = (list, i, k, v) => setF({ ...f, [list]: f[list].map((x, j) => j === i ? { ...x, [k]: v } : x) })
  const fill = draft => {
    setNotes(draft.warnings || []); setError('')
    setF({ ...f, source: 'pdf', enquiries: draft.enquiries, accounts: draft.accounts.map(a => {
      const old = latest?.accounts.find(x => x.name === a.name)
      return { ...blank, ...a, apr: a.apr ?? old?.apr ?? null, disputed: old?.disputed ?? false } }) })
    setRound(round + 1)
  }
  const upload = e => {
    const file = e.target.files[0]; if (!file) return
    const data = new FormData(); data.append('file', file); data.append('password', password); e.target.value = ''
    api('/parse', 'POST', data).then(fill).catch(x => setError(x.message))
  }
  const submit = e => {
    e.preventDefault()
    if (['cash', 'essentials', 'buffer'].some(k => f[k] == null)) return setError('Enter your cash, essential costs and safety buffer. Use 0 if none.')
    api('/reports', 'POST', f).then(() => done()).catch(x => setError(x.message))
  }
  const sample = latest ? 'demo_month2' : 'demo_month1'
  return <form onSubmit={submit} className="editor">
    <section className="block sources">
      <label className="button">Upload PDF<input type="file" accept="application/pdf" onChange={upload} hidden /></label>
      <button type="button" className="ghost" onClick={() => api('/sample/' + sample).then(fill).catch(x => setError(x.message))}>
        {latest ? 'Use next month’s synthetic report' : 'Use a synthetic report'}</button>
      <input type="password" placeholder="PDF password, if any" aria-label="PDF password" value={password} onChange={e => setPassword(e.target.value)} />
      <span>Or type below. Blank means unknown.</span>
    </section>
    {notes.map(n => <p className="note" key={n}>{n}</p>)}
    <section className="block">
      <div className="grid"><label className="field"><span>Report date</span><input type="date" required value={f.report_date} onChange={e => setF({ ...f, report_date: e.target.value })} /></label>
        <MoneyInput label="Cash available" value={f.cash} onChange={v => setF({ ...f, cash: v })} />
        <MoneyInput label="Essential costs" value={f.essentials} onChange={v => setF({ ...f, essentials: v })} />
        <MoneyInput label="Safety buffer" value={f.buffer} onChange={v => setF({ ...f, buffer: v })} /></div>
    </section>
    {f.accounts.map((a, i) => <section className="block account" key={round + '-' + i}>
      <div className="grid">
        <label className="field name"><span>Account name</span><input required value={a.name} onChange={e => edit('accounts', i, 'name', e.target.value)} /></label>
        {[['type', 'Type', ['card', 'loan']], ['status', 'Status', ['active', 'overdue', 'closed']]].map(([k, l, o]) =>
          <label key={k} className="field"><span>{l}</span><select value={a[k]} onChange={e => edit('accounts', i, k, e.target.value)}>{o.map(x => <option key={x}>{x}</option>)}</select></label>)}
        {Object.entries(FIELDS).filter(([k]) => !(k === 'limit' && a.type === 'loan')).map(([k, l]) => <MoneyInput key={k} label={l} value={a[k]} onChange={v => edit('accounts', i, k, v)} />)}
        <label className="field"><span>Interest, % a year</span><input type="number" min="0" max="100" step="0.01" value={a.apr ?? ''} onChange={e => edit('accounts', i, 'apr', e.target.value === '' ? null : Number(e.target.value))} /></label>
      </div>
      <label className="check"><input type="checkbox" checked={a.disputed} onChange={e => edit('accounts', i, 'disputed', e.target.checked)} />I checked my records and this entry is wrong</label>
      {a.type === 'card' && a.status !== 'closed' && !a.limit && <p className="note">Without a credit limit, this card is left out of usage figures.</p>}
      {f.accounts.length > 1 && <button type="button" className="link" onClick={() => { setF({ ...f, accounts: f.accounts.filter((_, k) => k !== i) }); setRound(round + 1) }}>Remove account</button>}
    </section>)}
    {f.enquiries.map((q, i) => <section className="block enquiry" key={i}>
      <label className="field"><span>Enquiry by</span><input required value={q.lender} onChange={e => edit('enquiries', i, 'lender', e.target.value)} /></label>
      <label className="check"><input type="checkbox" checked={q.recognised} onChange={e => edit('enquiries', i, 'recognised', e.target.checked)} />I recognise it</label>
      <button type="button" className="link" onClick={() => setF({ ...f, enquiries: f.enquiries.filter((_, k) => k !== i) })}>Remove</button>
    </section>)}
    {error && <p className="note bad" role="alert">{error}</p>}
    <div className="actions">
      <button>{latest ? 'Save as new report' : 'Build my path'}</button>
      <button type="button" className="ghost" onClick={() => setF({ ...f, accounts: [...f.accounts, blank] })}>Add account</button>
      <button type="button" className="ghost" onClick={() => setF({ ...f, enquiries: [...f.enquiries, { lender: '', recognised: true }] })}>Add enquiry</button>
    </div>
  </form>
}
