import { api, gain, inr, niceDate, range } from './api'
import { CashBar, Drawer, Use } from './ui'
import Mountain from './Mountain'
import { Payoff } from './Payoff'

const SHORT = { overdue: 'Clear overdue', due: 'Pay the due', util: 'Pay down' }
const WHEN = { now: 'Affordable now', later: 'When money allows' }

/* Every stop on the mountain, bottom to top: the start, payments already made, then the moves ahead. */
function stopsFor(d) {
  const score = d.score, now = d.prediction
  const gained = now ? { low: now.low - score, high: now.high - score } : { low: 0, high: 0 }
  const alt = (low, high) => score == null ? `+${high}` : range(Math.min(900, score + low), Math.min(900, score + high))
  const stops = [{ key: 'start', kind: 'start', value: 0, alt: score == null ? '+0' : `${score}`, label: 'Where you started' }]
  let climbed = 0
  d.done.forEach(x => {
    climbed = Math.min(gained.high, climbed + Math.max(0, x.gain_high))
    stops.push({ key: 'done' + x.id, kind: 'done', value: climbed, alt: x.gain_high > 0 ? `+${range(x.gain_low, x.gain_high)}` : 'Paid',
      label: `Paid ${x.account}`, action: { type: 'undo', entry: x } })
  })
  const moved = d.done.length > 0 || gained.high !== 0
  if (moved) stops.push({ key: 'here', kind: 'here', value: gained.high, alt: alt(gained.low, gained.high), label: 'Today' })
  else stops[0].alt = score == null ? '+0' : `${score}`
  const here = stops.length - 1
  d.moves.forEach((m, i) => stops.push({ key: m.id, kind: m.when, value: gained.high + d.path[i].high,
    alt: alt(gained.low + d.path[i].low, gained.high + d.path[i].high), label: `${m.when === 'later' ? 'Later: ' : ''}${SHORT[m.kind]}, ${m.account}`, action: { type: 'move', move: m } }))
  const top = d.path.at(-1)
  stops.push({ key: 'summit', kind: 'habit', value: gained.high + top.high, alt: alt(gained.low + top.low, gained.high + top.high), label: '6 months on time', action: { type: 'remind' } })
  return { stops, here: moved ? here : 0 }
}

function nextStep(d) {
  const n = d.next
  if (n.kind === 'score') return { title: 'Add your current credit score', why: 'It sets your starting altitude.', button: 'Add score', action: { type: 'score' } }
  if (n.kind === 'fix') return { title: `Add the minimum due for ${n.names.join(', ')}`, why: 'Your safe budget cannot be worked out without it. Enter 0 if there is none.', button: 'Complete my report', action: { type: 'report' } }
  if (n.kind === 'shortfall') { const move = d.moves.find(m => m.when === 'now')
    return { title: 'Talk to your lender before the due date', why: `After essentials and your buffer you are ${inr(n.short)} short of this month's dues. Ask about a revised date or plan.`, button: move && 'See what you can cover', action: { type: 'move', move } } }
  if (n.kind === 'move') return { title: n.move.title, why: n.move.why, facts: [['Costs', inr(n.move.cost)], ['You climb', gain(n.move)]], button: 'Start this step', action: { type: 'move', move: n.move } }
  if (n.kind === 'dispute') return { title: `Dispute the wrong entry on ${n.account}`, why: 'Raise it now so a later report can show the correction.', button: 'Start the dispute', action: { type: 'dispute', account: n.account } }
  return { title: 'Get your next report and check the proof', why: 'You have done what your money allows for now.', button: 'Add a newer report', action: { type: 'report' } }
}

const Icon = ({ d }) => <svg viewBox="0 0 24 24" aria-hidden="true"><path d={d} /></svg>
const PACK = [['route', 'All steps', 'M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01'], ['supplies', 'My money', 'M3 7h16v12H3zM3 7l13-3v3M15 13h.01'],
  ['long', 'Debt-free date', 'M5 4h14v16H5zM5 9h14M9 2v4M15 2v4'], ['hazards', 'Problems', 'M12 3l10 17H2zM12 10v4M12 17h.01']]

export default function Climb({ d, open, stage }) {
  const { stops, here } = stopsFor(d)
  const next = nextStep(d), p = d.prediction, top = d.path.at(-1)
  return <div className="climb">
    <Mountain stops={stops} here={here} onSelect={s => open(s.action)} />
    <div className="altitude">
      {d.score == null ? <><p>Points within reach</p><b>+{range(top.low, top.high)}</b></> : <>
        <p>Your altitude, the estimated score</p><b>{range(p.low, p.high)}</b>
        <p>Summit in reach <strong>{range(Math.min(900, p.low + top.low), Math.min(900, p.high + top.high))}</strong></p></>}
      <button className="link" onClick={() => open({ type: 'how' })}>How is this calculated?</button>
    </div>
    <div className="dock">
      <section className="sign">
        <p className="stage"><span className="dots">{[0, 1, 2, 3, 4].map(i => <i key={i} className={i < stage ? 'done' : i === stage ? 'on' : ''} />)}</span>Your next step</p>
        <h1>{next.title}</h1>
        <p>{next.why}</p>
        {next.facts && <dl>{next.facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
        {next.button && <button className="sun" onClick={() => open(next.action)}>{next.button}</button>}
        {d.moves.length > 0 && <button className="link" onClick={() => open({ type: 'try' })}>Try any amount</button>}
      </section>
      <nav className="pack" aria-label="Backpack">{PACK.map(([type, label, icon]) => <button key={type} onClick={() => open({ type })}><Icon d={icon} />{label}</button>)}</nav>
    </div>
  </div>
}

export function Pack({ type, d, open, close }) {
  if (type === 'route') return <Drawer title="All steps to the summit" onClose={close}>
    <ol className="moves">
      {d.done.map(x => <li key={x.id} className="done"><span className="mark">✓</span>
        <div><b>Paid {inr(x.amount)} to {x.account}</b><small>Recorded {niceDate(x.paid_on)}. A newer report has to prove it.</small></div>
        <button className="ghost" onClick={() => open({ type: 'undo', entry: x })}>Undo</button></li>)}
      {d.moves.map((m, i) => <li key={m.id} className={m.when}><span className="mark">{i + 1}</span>
        <div><b>{m.title}</b><small>{WHEN[m.when]}. {m.why}</small><span className="pts">{m.gain_high > 0 ? `+${range(m.gain_low, m.gain_high)} points` : 'Holds your score'}</span></div>
        <button className="ghost" onClick={() => open({ type: 'move', move: m })}>Open</button></li>)}
      <li className="habit"><span className="mark">⚑</span><div><b>Pay every bill on time for 6 months</b><small>Set reminders so none slips.</small></div>
        <button className="ghost" onClick={() => open({ type: 'remind' })}>Remind me</button></li>
    </ol>
    <p className="fine">Avoid new loan or card applications on the way up: each new enquiry can cost up to {d.enquiry_cost} points in this model.</p>
  </Drawer>
  if (type === 'supplies') return <Drawer title="My money" onClose={close}>
    <h3>Where your {inr(d.money.cash)} goes</h3><CashBar {...d.money} />
    <h3>Card usage</h3><p>Keep each card under the 30% mark.</p>
    {d.latest.accounts.filter(a => d.utilisation.cards[a.name] != null).map(a => <Use key={a.name} name={a.name} pct={d.utilisation.cards[a.name]} balance={a.balance} limit={a.limit} />)}
    {d.utilisation.overall != null ? <p className="num"><b>{d.utilisation.overall}%</b> across all cards</p> : <p>No card with a known limit and balance.</p>}
  </Drawer>
  if (type === 'long') return <Drawer title="When could you be debt-free?" onClose={close} wide>
    {d.latest.accounts.some(a => a.status !== 'closed' && a.balance) ? <Payoff d={d} /> : <p>You have no outstanding balance.</p>}
  </Drawer>
  return <Drawer title="Problems on your report" onClose={close}>
    {d.issues.length === 0 && <p>No issues found in the data entered.</p>}
    <ul className="issues">{d.issues.map(i => <li key={i.key} className={'s' + i.severity}><b>{i.title}</b><span>{i.why}</span></li>)}</ul>
    <h3>Wrong entries</h3>
    {d.to_dispute.length + d.disputes.length === 0 && <p>If an entry is wrong, tick it under My report. You can then dispute it here.</p>}
    {d.to_dispute.map(n => <button key={n} className="ghost" onClick={() => open({ type: 'dispute', account: n })}>Dispute {n}</button>)}
    {d.disputes.map(x => <button key={x.account} className="ghost" onClick={() => open({ type: 'dispute', account: x.account })}>
      {x.account}: {x.verified ? 'correction verified' : x.status.replace('_', ' ')}{!x.verified && x.if_confirmed?.[1] > 0 && ` (+${range(...x.if_confirmed)} if confirmed)`}</button>)}
  </Drawer>
}
