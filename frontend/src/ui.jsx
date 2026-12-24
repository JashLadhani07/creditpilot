import { useEffect, useRef } from 'react'
import { inr } from './api'

/* A side panel (bottom sheet on phones) so details open without leaving the path. */
export function Drawer({ title, onClose, children, wide }) {
  const ref = useRef(null)
  useEffect(() => {
    const d = ref.current
    if (!d.open) d.showModal()
    return () => d.close()
  }, [])
  return <dialog ref={ref} className={'drawer' + (wide ? ' wide' : '')} aria-label={title}
    onCancel={e => { e.preventDefault(); onClose() }} onClick={e => e.target === ref.current && onClose()}>
    <div className="drawer-body">
      <header><h2>{title}</h2><button className="icon" onClick={onClose} aria-label="Close">✕</button></header>
      {children}
    </div>
  </dialog>
}

export function MoneyInput({ label, value, onChange, hint, ...rest }) {
  return <label className="field"><span>{label}</span>
    <div className="money"><i>₹</i><input type="number" min="0" inputMode="numeric" value={value ?? ''}
      onChange={e => onChange(e.target.value === '' ? null : Number(e.target.value))} {...rest} /></div>
    {hint && <small>{hint}</small>}</label>
}

/* Where the cash goes: the safe-budget formula drawn to scale. */
export function CashBar({ cash, essentials, buffer, dues }) {
  const extra = Math.max(0, cash - essentials - buffer - dues), short = Math.max(0, essentials + buffer + dues - cash)
  const parts = [['Essentials', essentials, 'e'], ['Safety buffer', buffer, 'b'], ['Dues', dues, 'd'], ['Free to repay extra', extra, 'x']]
  const total = Math.max(cash, essentials + buffer + dues) || 1
  return <div className="cash">
    <div className="cash-bar" role="img" aria-label={parts.map(p => `${p[0]} ${inr(p[1])}`).join(', ')}>
      {parts.map(([k, v, c]) => v > 0 && <span key={k} className={c} style={{ width: `${v / total * 100}%` }} />)}</div>
    <dl>{parts.map(([k, v, c]) => <div key={k}><dt><i className={c} />{k}</dt><dd>{inr(v)}</dd></div>)}</dl>
    {short > 0 && <p className="note bad">Your cash is {inr(short)} short of essentials, buffer and dues. Speak to your lender before the due date.</p>}
  </div>
}

export function Use({ name, pct, balance, limit }) {
  const tone = pct > 75 ? 'bad' : pct > 30 ? 'warn' : 'good'
  return <div className="use"><div><b>{name}</b><span className="num">{pct}%</span></div>
    <div className="track"><span className={tone} style={{ width: `${Math.min(100, pct)}%` }} /><em style={{ left: '30%' }} /></div>
    {limit != null && <small className="num">{inr(balance)} of {inr(limit)}</small>}</div>
}
