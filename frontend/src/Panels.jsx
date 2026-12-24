import { useEffect, useState } from 'react'
import { api, inr, range, today } from './api'
import { Drawer, MoneyInput } from './ui'
import Evidence from './Evidence'

/* Live what-if for one or more cards. Nothing is saved until the user says it happened. */
function Sliders({ d, names, initial, onRecorded }) {
  const [pay, setPay] = useState(initial), [out, setOut] = useState(null), [error, setError] = useState(''), [sure, setSure] = useState(false), [busy, setBusy] = useState(false)
  useEffect(() => {
    setSure(false)
    const t = setTimeout(() => api('/simulate', 'POST', pay).then(r => { setOut(r); setError('') }).catch(e => { setOut(null); setError(e.message) }), 150)
    return () => clearTimeout(t)
  }, [pay])
  const total = Object.values(pay).reduce((a, b) => a + b, 0)
  const record = async () => {
    setBusy(true)
    try {
      for (const [account, amount] of Object.entries(pay).filter(([, v]) => v > 0))
        await api('/activities', 'POST', { account, amount, paid_on: today() })
      onRecorded('Payment recorded. Your climber has moved.')
    } catch (e) { setError(e.message); setBusy(false) }
  }
  const p = out?.prediction
  return <>
    <p>Safe to pay extra this month: <b className="num">{inr(d.money.extra)}</b></p>
    {names.map(n => { const a = d.latest.accounts.find(x => x.name === n)
      const max = Math.max(0, a.balance - Math.max(a.min_due || 0, a.overdue || 0))
      return <div key={n} className="slider"><span>Pay to {n} <input type="number" min="0" max={max} aria-label={`Amount for ${n}`} value={pay[n] ?? 0}
          onChange={e => setPay({ ...pay, [n]: Math.max(0, Math.round(Number(e.target.value))) })} /></span>
        <input type="range" min="0" max={max} step="100" value={pay[n] || 0} aria-label={`Slide amount for ${n}`} onChange={e => setPay({ ...pay, [n]: Number(e.target.value) })} />
        <small className="num">Balance {inr(a.balance)} → {inr(a.balance - (pay[n] || 0))}{out && `, usage ${out.before.utilisation.cards[n]}% → ${out.utilisation.cards[n]}%`}</small></div> })}
    {error && <p className="note bad">{error}</p>}
    {out && <div className="result">
      {p ? <div><small>Estimated score if you do this</small><b>{range(p.low, p.high)}</b><span>{p.gain_high > 0 ? `+${range(p.gain_low, p.gain_high)} points` : 'No modelled change'}</span></div>
        : <div><small>Add your score to see the estimate</small></div>}
      <div><small>Usage, all cards</small><b>{out.utilisation.overall}%</b><span>now {out.before.utilisation.overall}%</span></div>
      <div><small>Interest saved a month</small><b>{out.rate_missing.length ? '–' : inr(out.monthly_interest_saved)}</b><span>{out.rate_missing.length ? 'rate not entered' : 'approximate'}</span></div>
    </div>}
    <p className="fine">This is a preview. Your saved figures do not change.</p>
    {total > 0 && !error && (sure
      ? <div className="confirm"><p>Record {inr(total)} as money you have <b>already paid</b> today?</p>
          <button disabled={busy} onClick={record}>Yes, I paid it</button><button className="ghost" onClick={() => setSure(false)}>Not yet</button></div>
      : <button onClick={() => setSure(true)}>I have made this payment</button>)}
  </>
}

function Decide({ d, account }) {
  const a = d.latest.accounts.find(x => x.name === account)
  const [out, setOut] = useState(null), [error, setError] = useState('')
  const run = () => api('/decide', 'POST', { account, cash: d.money.cash, essentials: d.money.essentials, buffer: d.money.buffer,
    min_due: Math.min(a.min_due || 0, a.balance), outstanding: a.balance, apr: a.apr }).then(setOut).catch(e => setError(e.message))
  if (a?.type !== 'card' || a.balance == null) return null
  if (!out) return <><button className="link" onClick={run}>Minimum, full, or in between?</button>{error && <p className="note bad">{error}</p>}</>
  return <div className="decide"><h3>{out.advice}</h3>
    <div className="table"><table><thead><tr><th>Option</th><th>Pay</th><th>Affordable</th><th>Left owing</th><th>Interest next month</th></tr></thead>
      <tbody>{out.options.map(o => <tr key={o.label}><td>{o.label}</td><td>{inr(o.payment)}</td><td>{o.affordable ? 'Yes' : 'No'}</td><td>{inr(o.balance_after)}</td><td>{inr(o.interest)}</td></tr>)}</tbody></table></div>
    <p className="fine">{out.notes.join(' ')}</p></div>
}

export function Move({ d, move, close, done, open }) {
  const card = d.latest.accounts.find(a => a.name === move.account)
  const extra = move.kind === 'util'
  const [sure, setSure] = useState(false), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const record = () => { setBusy(true)
    api('/activities', 'POST', { account: move.account, amount: move.cost, paid_on: today() })
      .then(() => done('Payment recorded. Your climber has moved.')).catch(e => { setError(e.message); setBusy(false) }) }
  return <Drawer title={move.title} onClose={close}>
    <p>{move.why}</p>
    {extra && d.money.extra > 0
      ? <>{d.money.dues > 0 && <p className="fine">The preview below starts from today’s balance. Your path assumes this month’s dues are paid first, so its percentages are lower.</p>}
        <Sliders d={d} names={[move.account]} initial={{ [move.account]: Math.min(move.cost, d.money.extra) }} onRecorded={done} /></>
      : extra ? <p className="note">You have no spare money for this right now. It stays on your path for later.</p>
      : <>
        <div className="result"><div><small>Amount</small><b>{inr(move.cost)}</b></div>
          <div><small>Estimated effect</small><b>{move.gain_high > 0 ? `+${range(move.gain_low, move.gain_high)}` : 'Holds'}</b><span>points</span></div></div>
        <ol className="how"><li>Pay {inr(move.cost)} through your bank or the lender’s app. CredPilot does not move money.</li><li>Keep the receipt.</li><li>Come back and record it here.</li></ol>
        {sure ? <div className="confirm"><p>Have you <b>already paid</b> {inr(move.cost)} to {move.account}?</p>
            <button disabled={busy} onClick={record}>Yes, I paid it</button><button className="ghost" onClick={() => setSure(false)}>Not yet</button></div>
          : <button onClick={() => setSure(true)}>I have made this payment</button>}
        <button className="ghost" onClick={() => open({ type: 'remind', account: move.account })}>Remind me instead</button>
        {error && <p className="note bad">{error}</p>}
      </>}
    {card && <Decide d={d} account={card.name} />}
  </Drawer>
}

export function TryAny({ d, close, done }) {
  const names = Object.keys(d.utilisation.cards)
  return <Drawer title="Try any amount" onClose={close}>
    {names.length ? <Sliders d={d} names={names} initial={Object.fromEntries(names.map(n => [n, 0]))} onRecorded={done} />
      : <p>Add a card with a known limit and balance to try amounts.</p>}
  </Drawer>
}

export function AddScore({ close, done }) {
  const [score, setScore] = useState(''), [error, setError] = useState('')
  return <Drawer title="Add an actual score" onClose={close}>
    <p>Use the number from a bureau such as CIBIL. It resets the estimate to what is real, and records how close the earlier estimate was.</p>
    <form onSubmit={e => { e.preventDefault(); api('/scores', 'POST', { score: Number(score) }).then(() => done('Score saved.')).catch(x => setError(x.message)) }}>
      <label className="field"><span>Credit score (300 to 900)</span><input type="number" min="300" max="900" required value={score} onChange={e => setScore(e.target.value)} /></label>
      <button>Save score</button></form>
    {error && <p className="note bad">{error}</p>}
  </Drawer>
}

export function Undo({ entry, close, done }) {
  return <Drawer title="Undo this record" onClose={close}>
    <p>Remove the {inr(entry.amount)} payment to {entry.account}? Use this only if it was recorded by mistake.</p>
    <button onClick={() => api('/activities/' + entry.id, 'DELETE').then(() => done('Record removed.'))}>Remove it</button>
    <button className="ghost" onClick={close}>Keep it</button>
  </Drawer>
}

export function Remind({ d, account, close, done }) {
  const accounts = d.latest.accounts.filter(a => a.status !== 'closed')
  const [name, setName] = useState(account || accounts[0]?.name || ''), [date, setDate] = useState(''), [error, setError] = useState('')
  const a = accounts.find(x => x.name === name) || {}
  const [due, setDue] = useState(a.min_due ?? null), [owed, setOwed] = useState(a.balance ?? null)
  const pick = n => { setName(n); const x = accounts.find(y => y.name === n); setDue(x.min_due); setOwed(x.balance) }
  return <Drawer title="Set a payment reminder" onClose={close}>
    <form onSubmit={e => { e.preventDefault()
      api('/reminders', 'POST', { account: name, due_date: date, min_due: due, outstanding: owed, recurring: true })
        .then(() => done('Reminder saved. It appears on your path when the date is near.')).catch(x => setError(x.message)) }}>
      <label className="field"><span>Account</span><select value={name} onChange={e => pick(e.target.value)}>{accounts.map(x => <option key={x.name}>{x.name}</option>)}</select></label>
      <label className="field"><span>Next due date</span><input type="date" required value={date} onChange={e => setDate(e.target.value)} /></label>
      <MoneyInput label="Minimum due" value={due} onChange={setDue} required />
      <MoneyInput label="Total outstanding" value={owed} onChange={setOwed} required />
      <button>Save reminder</button></form>
    <p className="fine">Reminders show inside CredPilot only. No email or message is sent.</p>
    {error && <p className="note bad">{error}</p>}
  </Drawer>
}

const STEPS = [['draft', 'Prepare'], ['filed', 'File'], ['lender_resolved', 'Lender replies'], ['verified', 'Report proves it']]
export function DisputePanel({ d, account, close, reload }) {
  const [x, setX] = useState(null), [error, setError] = useState(''), [letter, setLetter] = useState(''), [saved, setSaved] = useState('')
  const load = () => api('/disputes').then(list => setX(list.find(i => i.account === account) || {})).catch(e => setError(e.message))
  useEffect(() => { load() }, [])
  if (!x) return <Drawer title={`Dispute: ${account}`} onClose={close}><p>Loading…</p></Drawer>
  const verified = x.verification?.startsWith('Correction verified')
  const at = verified ? 3 : ['resolved', 'lender_resolved'].includes(x.status) ? 2 : x.status === 'filed' || x.status === 'rejected' ? 1 : 0
  const save = e => { e.preventDefault(); const v = Object.fromEntries(new FormData(e.target))
    api('/disputes', 'PUT', { ...v, account, filed_on: v.filed_on || null }).then(() => { setError(''); setSaved('Saved.'); load(); reload() }).catch(q => { setSaved(''); setError(q.message) }) }
  return <Drawer title={`Dispute: ${account}`} onClose={close}>
    <ol className="stepline">{STEPS.map(([k, l], i) => <li key={k} className={i < at || verified ? 'done' : i === at ? 'on' : ''}>{l}</li>)}</ol>
    {x.verification && <p className="note">Report check: <b>{x.verification}</b></p>}
    {x.days_open != null && <p className="note">{x.days_open} days since filing.{x.days_open > 30 && ' Compensation may apply under RBI rules; check them.'}</p>}
    <form key={x.events?.length || 0} onSubmit={save}>
      <label className="field"><span>What is wrong?</span><textarea name="problem" defaultValue={x.problem} placeholder="The balance shows ₹60,000, but my statement shows ₹0." /></label>
      <div className="pair"><label className="field"><span>Wrong item</span><select name="field" defaultValue={x.field || 'balance'}>{['balance', 'overdue', 'limit', 'status'].map(s => <option key={s}>{s}</option>)}</select></label>
        <label className="field"><span>Correct value</span><input name="expected" defaultValue={x.expected} placeholder="Number, or active / closed" /></label></div>
      <label className="field"><span>Evidence you have</span><textarea name="evidence" defaultValue={x.evidence} placeholder="Statement, closure letter…" /></label>
      <div className="pair"><label className="field"><span>Status</span><select name="status" defaultValue={x.status || 'draft'}>
          <option value="draft">Draft, not filed</option><option value="filed">Filed</option><option value="lender_resolved">Lender confirmed correction</option><option value="resolved">I believe it is resolved</option><option value="rejected">Rejected</option></select></label>
        <label className="field"><span>Filing date</span><input type="date" name="filed_on" defaultValue={x.filed_on || ''} /></label></div>
      <label className="field"><span>Reference number</span><input name="reference" defaultValue={x.reference} /></label>
      <button>Save dispute</button>
      <button type="button" className="ghost" onClick={() => api('/disputes/letter?account=' + encodeURIComponent(account)).then(r => setLetter(r.text)).catch(e => setError(e.message))}>Write my letter</button>
    </form>
    {saved && <p className="note good">{saved}</p>}{error && <p className="note bad">{error}</p>}
    {letter && <><textarea className="letter" rows="13" value={letter} onChange={e => setLetter(e.target.value)} aria-label="Dispute letter" />
      <a className="button ghost" download="dispute-letter.txt" href={'data:text/plain;charset=utf-8,' + encodeURIComponent(letter)}>Download letter</a></>}
    {x.status && <Evidence account={account} api={api} />}
    <p className="fine">A lender saying “resolved” earns no points. Only a newer report that shows the correct value does.</p>
  </Drawer>
}

export function How({ close }) {
  const [m, setM] = useState(null)
  useEffect(() => { api('/model').then(setM) }, [])
  return <Drawer title="How the estimate is calculated" onClose={close} wide>
    {!m ? <p>Loading…</p> : <>
      <p>CredPilot starts from <b>your own actual score</b> and adds only what changed in your profile. It is not the CIBIL formula, which is not published.</p>
      <h3>Factor budgets, out of the 600 points between 300 and 900</h3>
      <div className="table"><table><tbody>
        <tr><td>Payment history (35%)</td><td>{m.budget.history} points</td></tr>
        <tr><td>Card usage (part of amounts owed, 30%)</td><td>{m.budget.utilisation} points</td></tr>
        <tr><td>Loan balances (rest of amounts owed)</td><td>{m.budget.loans} points</td></tr>
        <tr><td>New credit (10%)</td><td>{m.budget.new_credit} points</td></tr>
        <tr><td>Age and mix of credit (25%)</td><td>Not modelled</td></tr></tbody></table></div>
      <p>The percentages follow <a href="https://www.myfico.com/crediteducation/whatsinyourscore.aspx" target="_blank" rel="noreferrer">FICO’s published weights</a>. Everything below is our own assumption.</p>
      <h3>Card usage curve</h3>
      <div className="table"><table><thead><tr><th>Usage</th>{m.curve.map(c => <th key={c[0]}>{c[0]}%</th>)}</tr></thead>
        <tbody><tr><td>Quality</td>{m.curve.map(c => <td key={c[0]}>{c[1]}</td>)}</tr></tbody></table></div>
      <p className="formula">usage quality = {m.overall_weight} × curve(overall) + {(1 - m.overall_weight).toFixed(2)} × average curve(each card)<br />
        usage points = {m.budget.utilisation} × (quality after − quality before)</p>
      <h3>Other rules</h3>
      <ul><li>Clearing an overdue wins back {m.recovery * 100}% of its penalty, because the late mark stays on file.</li>
        <li>Each month paid on time adds {m.on_time} points, up to {m.on_time_max}.</li>
        <li>Each new enquiry takes {m.enquiry} points; each late payment takes {m.late}.</li>
        <li>Within {m.headroom} points of 900, gains shrink in proportion.</li>
        <li>The low end of every range is {m.low_share * 100}% of the calculated change.</li></ul>
      <p className="fine">Model {m.version}. It has not been tested against real outcomes. Each actual score you add is stored next to the earlier estimate, so it can be calibrated.</p></>}
  </Drawer>
}
