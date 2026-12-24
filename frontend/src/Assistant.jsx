import { useState } from 'react'
import Markdown from 'react-markdown'
import gfm from 'remark-gfm'
import { api } from './api'
import { Drawer } from './ui'

const IDEAS = ['What should I do first?', 'How many points can I gain?', 'Can I afford to pay more than the minimum?', 'What changed since my last report?', 'How do I dispute a wrong entry?']

export default function Assistant({ close }) {
  const [log, setLog] = useState([]), [q, setQ] = useState(''), [busy, setBusy] = useState(false)
  const ask = text => {
    if (text.trim().length < 2 || busy) return
    setBusy(true); setQ(''); setLog(l => [...l, { me: true, text }])
    api('/assistant', 'POST', { question: text }).then(r => setLog(l => [...l, { text: r.answer, mode: r.mode }]))
      .catch(e => setLog(l => [...l, { text: e.message }])).finally(() => setBusy(false))
  }
  return <Drawer title="Ask CredPilot" onClose={close}>
    <p>Answers use your saved figures. Amounts are calculated by the app, not written by the AI.</p>
    <div className="chips">{IDEAS.map(i => <button key={i} className="chip" onClick={() => ask(i)}>{i}</button>)}</div>
    <div className="chat" aria-live="polite">{log.map((m, i) => <div key={i} className={m.me ? 'me' : 'bot'}>
      {m.me ? m.text : <><Markdown remarkPlugins={[gfm]}>{m.text}</Markdown>{m.mode && <small>{m.mode}</small>}</>}</div>)}
      {busy && <div className="bot">Checking your figures…</div>}</div>
    <form className="ask" onSubmit={e => { e.preventDefault(); ask(q) }}><input value={q} maxLength="500" onChange={e => setQ(e.target.value)} placeholder="Type a question" aria-label="Question" /><button disabled={busy}>Ask</button></form>
  </Drawer>
}
