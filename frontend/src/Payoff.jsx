import { useEffect, useState } from 'react'
import { api, inr } from './api'

export function Payoff({ d }) {
  const debts = d.latest.accounts.filter(a => a.status !== 'closed' && a.balance)
  const needed = debts.reduce((t, a) => t + Math.min(a.min_due || 0, a.balance), 0)
  const [monthly, setMonthly] = useState(null), [out, setOut] = useState(null), [error, setError] = useState('')
  const total = debts.reduce((t, a) => t + a.balance, 0)
  const lo = Math.max(1000, Math.ceil(needed / 500) * 500), hi = Math.max(lo * 3, Math.ceil(total / 6 / 500) * 500)
  const value = monthly ?? Math.min(hi, Math.ceil(Math.max(lo * 1.5, total / 18) / 500) * 500)
  useEffect(() => {
    if (!debts.length) return
    const t = setTimeout(() => api('/payoff?monthly=' + value).then(r => { setOut(r); setError('') }).catch(e => setError(e.message)), 200)
    return () => clearTimeout(t)
  }, [value, d])
  if (!debts.length) return null
  const long = m => m == null ? 'Never' : m < 12 ? `${m} months` : `${Math.floor(m / 12)} yr ${m % 12} mo`
  const end = m => { const t = new Date(); t.setMonth(t.getMonth() + m); return t.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' }) }
  const series = out && [out.avalanche.series, out.minimum_only.series]
  const len = out ? Math.min(121, Math.max(out.avalanche.series.length * 2, 25)) : 0
  const top = out ? Math.max(out.total_debt, ...series[1].slice(0, len)) : 1
  const line = s => s.slice(0, len).map((v, i) => `${i * 600 / (len - 1)},${140 - v / top * 130}`).join(' ')
  return <div>
    <p>Move the slider to see what a fixed monthly amount does to {inr(total)} of debt.</p>
    <label className="slider"><span>Each month I can pay <b className="num">{inr(value)}</b></span>
      <input type="range" min={lo} max={hi} step="500" value={value} onChange={e => setMonthly(Number(e.target.value))} /></label>
    {error && <p className="note bad">{error}</p>}
    {out && <>
      <div className="compare">
        <div className="main"><small>Highest interest first</small><b>{long(out.avalanche.months)}</b>
          <p>{out.avalanche.months ? <>Debt-free by {end(out.avalanche.months)}{!out.rates_missing.length && <>, paying {inr(out.avalanche.interest)} interest</>}</> : 'This amount does not keep up with the interest.'}</p></div>
        <div><small>Smallest balance first</small><b>{long(out.snowball.months)}</b><p>{out.snowball.months && !out.rates_missing.length ? `${inr(out.snowball.interest)} interest` : ' '}</p></div>
        <div><small>Only the minimum dues</small><b className="bad">{long(out.minimum_only.months)}</b>
          <p>{out.minimum_only.months ? (!out.rates_missing.length ? `${inr(out.minimum_only.interest)} interest` : ' ') : 'The balance never clears at today’s minimums.'}</p></div>
      </div>
      <svg viewBox="0 0 600 150" preserveAspectRatio="none" className="burn" role="img" aria-label="Debt remaining by month: your plan against minimum dues only">
        <polyline points={line(series[1])} className="min" /><polyline points={line(series[0])} className="plan" /></svg>
      <div className="legend"><span className="plan">Your plan</span><span className="min">Minimum dues only</span><span>{len - 1} months shown</span></div>
      {out.rates_missing.length > 0 && <p className="note">Interest rates are missing for {out.rates_missing.join(', ')}, so these timelines leave out their interest and will look better than reality. Add rates under My report.</p>}
      {out.dues_missing.length > 0 && <p className="note">No minimum due is entered for {out.dues_missing.join(', ')}, so the minimum-only line pays nothing on it.</p>}
    </>}
  </div>
}

