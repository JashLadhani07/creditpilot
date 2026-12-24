export async function api(path, method = 'GET', body) {
  const file = body instanceof FormData
  const res = await fetch('/api' + path, {
    method, body: file ? body : body && JSON.stringify(body),
    headers: body && !file ? { 'Content-Type': 'application/json' } : {},
  }).catch(() => { throw new Error('Cannot reach the server. Check that the backend is running on port 8000.') })
  const json = await res.json().catch(() => ({}))
  if (!res.ok) {
    const text = typeof json.detail === 'string' ? json.detail
      : Array.isArray(json.detail) ? json.detail.map(e => `${e.loc.slice(1).join(' ')}: ${e.msg}`).join('; ')
      : 'The server could not complete this. Nothing was saved.'
    throw Object.assign(new Error(text), { status: res.status })
  }
  return json
}
export const inr = v => v == null ? 'Not known' : '₹' + Math.round(v).toLocaleString('en-IN')
export const today = () => new Date().toLocaleDateString('en-CA')
export const niceDate = v => new Date(v + 'T00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
export const range = (a, b) => a === b ? `${a}` : `${a}–${b}`
export const gain = m => m.gain_high === 0 ? 'Holds your score' : m.gain_high < 0 ? `${m.gain_high} points` : `+${range(m.gain_low, m.gain_high)} points`
