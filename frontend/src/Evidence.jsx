import { useEffect, useState } from 'react'

export default function Evidence({ account, api }) {
  const [files, setFiles] = useState([]), [msg, setMsg] = useState('')
  const load = () => api('/evidence?account=' + encodeURIComponent(account)).then(setFiles).catch(e => setMsg(e.message))
  useEffect(() => { load() }, [account])
  const add = async e => {
    const input = e.target, errors = []
    for (const file of input.files) {
      const data = new FormData(); data.append('file', file); data.append('account', account)
      await api('/evidence', 'POST', data).catch(x => errors.push(`${file.name}: ${x.message}`))
    }
    input.value = ''; setMsg(errors.join(' ') || 'Uploaded'); load()
  }
  return <div><h3>Supporting documents</h3><input type="file" multiple accept=".pdf,.png,.jpg,.jpeg" aria-label="Attach documents" onChange={add} />
    {files.map(f => <p key={f.id}><a href={'/api/evidence/' + f.id} download>{f.filename}</a>
      <button onClick={() => api('/evidence/' + f.id, 'DELETE').then(load).catch(x => setMsg(x.message))}>Remove</button></p>)}<small>{msg}</small></div>
}
