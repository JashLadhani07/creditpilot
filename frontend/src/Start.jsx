import { useState } from 'react'
import { api, today } from './api'
import { CashBar, MoneyInput } from './ui'
import Editor from './Editor'

const daysAgo = n => new Date(Date.now() - n * 864e5).toLocaleDateString('en-CA')
/* A synthetic borrower, loaded through the same API and PDF parser as any user. */
export async function loadDemo() {
  await api('/scores', 'POST', { score: 642 })
  const draft = await api('/sample/demo_month1')
  await api('/reports', 'POST', { ...draft, source: 'pdf', report_date: daysAgo(30), cash: 60000, essentials: 22000, buffer: 5000 })
}

export default function Start({ d, done }) {
  const [step, setStep] = useState(d.score ? 1 : 0)
  const [score, setScore] = useState(d.score || ''), [money, setMoney] = useState({ cash: null, essentials: null, buffer: null }), [error, setError] = useState('')
  const ready = Object.values(money).every(v => v != null)
  const saveScore = e => { e.preventDefault(); api('/scores', 'POST', { score: Number(score) }).then(() => { setError(''); setStep(1) }).catch(x => setError(x.message)) }
  return <div className="start">
    <ol className="stepline">{['Your score', 'Your money', 'Your report'].map((l, i) => <li key={l} className={i < step ? 'done' : i === step ? 'on' : ''}>{l}</li>)}</ol>
    {step === 0 && <section className="block narrow">
      <h1>Where are you starting from?</h1><p>Enter your latest credit score. Your path is drawn upward from it.</p>
      <form onSubmit={saveScore}>
        <input className="huge" type="number" min="300" max="900" required placeholder="650" aria-label="Current credit score" value={score} onChange={e => setScore(e.target.value)} />
        <button>Continue</button>
        <button type="button" className="link" onClick={() => setStep(1)}>I don’t know my score</button>
      </form>
      <p className="fine">Just exploring? <button className="link" onClick={() => loadDemo().then(done).catch(x => setError(x.message))}>Fill everything with a synthetic borrower</button></p>
    </section>}
    {step === 1 && <section className="block narrow">
      <h1>What can you afford this month?</h1><p>This stops CredPilot from suggesting money you need to live on.</p>
      <form onSubmit={e => { e.preventDefault(); setStep(2) }}>
        <MoneyInput label="Cash available for this month" required value={money.cash} onChange={v => setMoney({ ...money, cash: v })} />
        <MoneyInput label="Essential costs" hint="Rent, food, bills, transport. Leave out loan and card payments." required value={money.essentials} onChange={v => setMoney({ ...money, essentials: v })} />
        <MoneyInput label="Safety buffer" hint="Money to keep untouched for surprises." required value={money.buffer} onChange={v => setMoney({ ...money, buffer: v })} />
        {ready && <CashBar {...money} dues={0} />}
        <button disabled={!ready}>Continue</button><button type="button" className="ghost" onClick={() => setStep(0)}>Back</button>
      </form></section>}
    {step === 2 && <><section className="intro"><h1>Add your credit report</h1><p>Upload a PDF or type it in. You check everything before it is saved.</p></section>
      <Editor money={money} done={done} /><button className="ghost" onClick={() => setStep(1)}>Back</button></>}
    {error && <p className="note bad">{error}</p>}
  </div>
}
