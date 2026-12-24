import { useEffect, useState } from 'react'
import { api, inr, niceDate, range, today } from './api'

function Trend({ rows }) {
  const pts = rows.filter(r => r.overall != null)
  if (pts.length < 2) return <p>Add a second report to see your trend.</p>
  const top = Math.max(100, ...pts.map(r => r.overall))
  const x = i => 30 + i * 540 / (pts.length - 1), y = v => 150 - v / top * 120
  return <svg viewBox="0 0 600 180" className="trend" role="img" aria-label={'Card usage by report: ' + pts.map(r => `${r.date} ${r.overall}%`).join(', ')}>
    <line x1="20" x2="580" y1={y(30)} y2={y(30)} className="guide" /><text x="580" y={y(30) - 5} textAnchor="end">30% guide</text>
    <polyline points={pts.map((r, i) => `${x(i)},${y(r.overall)}`).join(' ')} />
    {pts.map((r, i) => <g key={r.id}><circle cx={x(i)} cy={y(r.overall)} r="6" /><text x={x(i)} y={y(r.overall) - 12} textAnchor="middle" className="val">{r.overall}%</text>
      <text x={x(i)} y="172" textAnchor="middle">{r.date}</text></g>)}
  </svg>
}

export function Dues({ reload, open }) {
  const [data, setData] = useState({ reminders: [], payments: [] }), [error, setError] = useState('')
  const load = () => api('/reminders').then(setData).catch(e => setError(e.message))
  useEffect(() => { load() }, [])
  const send = (path, method, body) => api(path, method, body).then(() => { setError(''); load(); reload() }).catch(e => setError(e.message))
  return <section className="block"><div className="head"><div><h2>Due dates</h2><p>Paying on time counts towards your estimate.</p></div>
      <button className="ghost" onClick={() => open({ type: 'remind' })}>Add reminder</button></div>
    {data.reminders.length === 0 && <p>No reminders yet.</p>}
    {data.reminders.map(r => <form className="due" key={r.id + r.due_date + r.outstanding} onSubmit={e => { e.preventDefault(); send(`/reminders/${r.id}/pay`, 'POST', Object.fromEntries(new FormData(e.target))) }}>
      <div><b>{r.account}</b><small className={r.state === 'Upcoming' ? '' : 'bad'}>{r.state}: {inr(r.min_due)} due {niceDate(r.due_date)}</small></div>
      <input name="amount" type="number" min="1" defaultValue={r.min_due || ''} aria-label="Amount paid" required />
      <input name="paid_on" type="date" defaultValue={today()} aria-label="Date paid" required />
      <button>Mark paid</button><button type="button" className="link" onClick={() => send('/reminders/' + r.id, 'DELETE')}>Delete</button></form>)}
    {data.payments.length > 0 && <details><summary>Payment history</summary>{data.payments.map(p => <p key={p.id}>{niceDate(p.paid_on)}: {inr(p.amount)} to {p.account}, {p.late ? 'late' : 'on time'}</p>)}</details>}
    {error && <p className="note bad">{error}</p>}
  </section>
}

export default function Proof({ d, reload, open }) {
  const [past, setPast] = useState([]), [error, setError] = useState(''), [asking, setAsking] = useState(null)
  useEffect(() => { api('/history').then(setPast).catch(e => setError(e.message)) }, [d])
  const p = d.progress
  return <>
    <section className="intro"><h1>Did it work?</h1><p>A payment or a dispute counts as proven only when a newer report shows it.</p>
      <button onClick={() => { location.hash = 'report' }}>Add a newer report</button></section>
    {p ? <section className="block"><h2>Since your previous report</h2>
      {p.same_date && <p className="note">Both reports have the same date, so these may be corrections rather than progress.</p>}
      <ul className="checks">{p.checks.map((c, i) => <li key={i} className={c.state.startsWith('Verified') ? 'good' : c.state.startsWith('Cannot') ? '' : 'warn'}><b>{c.state}</b><span>{c.title}</span></li>)}</ul>
      <div className="table"><table><thead><tr><th>Account</th><th>Balance</th><th>Usage</th><th>Overdue</th></tr></thead><tbody>{p.changes.map(c => <tr key={c.name}>
        <td>{c.name}<br /><small>{c.note}</small></td><td>{inr(c.balance_before)} → {inr(c.balance_after)}</td><td>{c.use_before == null && c.use_after == null ? '–' : `${c.use_before ?? '–'}% → ${c.use_after ?? '–'}%`}</td><td>{inr(c.overdue_before)} → {inr(c.overdue_after)}</td></tr>)}</tbody></table></div>
    </section> : <section className="block"><h2>Nothing to compare yet</h2><p>You have one report. After your next statement cycle, add a newer one and the changes are checked here.</p></section>}
    <div className="two">
      <section className="block"><h2>Card usage over time</h2><Trend rows={past} /></section>
      <section className="block"><div className="head"><div><h2>Estimate against reality</h2></div><button className="ghost" onClick={() => open({ type: 'score' })}>Add actual score</button></div>
        {d.comparisons.length === 0 ? <p>Add your new score when you get it. This shows how close the estimate was.</p>
          : <ul className="checks">{d.comparisons.map((c, i) => <li key={i} className={c.actual >= c.predicted_before[0] && c.actual <= c.predicted_before[1] ? 'good' : 'warn'}>
              <b>Actual {c.actual}</b><span>Estimated {range(...c.predicted_before)} beforehand</span></li>)}</ul>}
      </section>
    </div>
    <section className="block"><h2>Saved reports</h2><ul className="rows">{past.map(r => <li key={r.id}><span><b>{niceDate(r.date)}</b> <small>usage {r.overall ?? '–'}%, overdue {inr(r.overdue)}</small></span>
      {asking === r.id ? <span><button onClick={() => api('/reports/' + r.id, 'DELETE').then(reload).catch(e => setError(e.message))}>Delete for good</button><button className="ghost" onClick={() => setAsking(null)}>Keep</button></span>
        : <button className="link" onClick={() => setAsking(r.id)}>Delete</button>}</li>)}</ul>
      {error && <p className="note bad">{error}</p>}</section>
  </>
}
