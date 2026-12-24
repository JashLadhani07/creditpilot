import { useLayoutEffect, useRef, useState } from 'react'

function useSize() {
  const ref = useRef(null), [size, set] = useState({ w: 0, h: 0 })
  useLayoutEffect(() => {
    const read = () => ref.current && set({ w: ref.current.clientWidth, h: ref.current.clientHeight })
    read()
    const watch = new ResizeObserver(read)
    watch.observe(ref.current)
    return () => watch.disconnect()
  }, [])
  return [ref, size]
}

const ridge = (w, h, base, points) => `M0,${h} L` + points.map(([x, y]) => `${x * w},${(base + y) * h}`).join(' L') + ` L${w},${h} Z`
const STARS = [[.04, .09], [.11, .2], [.19, .05], [.27, .14], [.36, .07], [.44, .18], [.55, .04], [.72, .09], [.81, .19], [.88, .06], [.95, .15], [.67, .22], [.31, .26]]
const TREES = [.015, .045, .07, .11, .14, .19, .8, .86, .89, .925, .955, .985]

/* Sky, ranges and the main peak. `peak` is where the summit sits, in pixels. */
function Land({ w, h, peak }) {
  const { x: cx, y: top, half } = peak
  const at = f => top + (h - top) * f
  const main = `M${cx - half},${h} L${cx - half * .72},${at(.7)} L${cx - half * .58},${at(.66)} L${cx - half * .34},${at(.36)} L${cx - half * .22},${at(.31)} L${cx},${top} L${cx + half * .2},${at(.24)} L${cx + half * .3},${at(.27)} L${cx + half * .57},${at(.62)} L${cx + half * .68},${at(.64)} L${cx + half},${h} Z`
  const shade = `M${cx},${top} L${cx + half * .2},${at(.24)} L${cx + half * .3},${at(.27)} L${cx + half * .57},${at(.62)} L${cx + half * .68},${at(.64)} L${cx + half},${h} L${cx + half * .12},${h} L${cx + half * .2},${at(.62)} L${cx + half * .04},${at(.4)} Z`
  const snow = `M${cx},${top} L${cx + half * .2},${at(.24)} L${cx + half * .13},${at(.22)} L${cx + half * .09},${at(.29)} L${cx + half * .02},${at(.2)} L${cx - half * .07},${at(.27)} L${cx - half * .11},${at(.22)} L${cx - half * .2},${at(.29)} Z`
  return <svg width={w} height={h} className="land" aria-hidden="true">
    {STARS.map(([x, y], i) => <circle key={i} cx={x * w} cy={y * h} r={i % 3 ? 1.1 : 1.8} className="star" />)}
    <circle cx={w * .9} cy={h * .34} r={Math.min(46, w * .06)} className="moon" />
    <path className="far" d={ridge(w, h, .58, [[0, .06], [.09, -.07], [.17, .02], [.27, -.12], [.38, .05], [.5, -.02], [.62, .08], [.76, -.1], [.86, .03], [.93, -.06], [1, .04]])} />
    <path className="mid" d={ridge(w, h, .74, [[0, -.02], [.12, -.12], [.22, .03], [.34, -.04], [.48, .1], [.66, .02], [.83, -.09], [.91, .01], [1, -.07]])} />
    <path className="peak" d={main} /><path className="shade" d={shade} /><path className="snow" d={snow} />
    <path className="near" d={ridge(w, h, .93, [[0, -.05], [.14, -.01], [.3, .03], [.55, .045], [.74, .02], [.88, -.02], [1, -.04]])} />
    {TREES.map((t, i) => { const s = 18 + (i * 7) % 17, x = t * w, y = h * (.91 + (t > .2 && t < .8 ? .05 : 0))
      return <path key={t} className="tree" d={`M${x},${y - s * 1.9} L${x + s * .55},${y - s * .7} L${x + s * .25},${y - s * .7} L${x + s * .7},${y + s * .3} L${x - s * .7},${y + s * .3} L${x - s * .25},${y - s * .7} L${x - s * .55},${y - s * .7} Z`} /> })}
  </svg>
}

export function Backdrop({ children, className = '' }) {
  const [ref, { w, h }] = useSize()
  return <div ref={ref} className={'sky ' + className}>
    {w > 0 && <Land w={w} h={h} peak={{ x: w * .55, y: h * .24, half: Math.max(w * .42, 300) }} />}
    {children}
  </div>
}

const Climber = () => <svg viewBox="0 0 48 60" width="46" height="58" aria-hidden="true">
  <ellipse cx="24" cy="57" rx="15" ry="3" fill="#0006" />
  <path d="M20 36 L14 55 M27 36 L33 54" stroke="#13213f" strokeWidth="6" strokeLinecap="round" />
  <rect x="9" y="18" width="12" height="18" rx="5" fill="#ffd166" stroke="#13213f" strokeWidth="2" />
  <rect x="16" y="17" width="17" height="23" rx="8" fill="#ff5a36" stroke="#13213f" strokeWidth="2" />
  <circle cx="26" cy="11" r="8" fill="#ffd9b8" stroke="#13213f" strokeWidth="2" />
  <path d="M18 9 Q26 -3 34 9 Z" fill="#ff5a36" stroke="#13213f" strokeWidth="2" />
  <path d="M29 24 L39 30 M40 24 L43 56" stroke="#13213f" strokeWidth="3" strokeLinecap="round" />
</svg>

function Marker({ kind }) {
  if (kind === 'done') return <svg viewBox="0 0 34 34"><path d="M9 32V3" stroke="#fff" strokeWidth="3" strokeLinecap="round" /><path d="M10 4h19l-6 6 6 6H10z" fill="#2fd39a" /></svg>
  if (kind === 'habit') return <svg viewBox="0 0 34 34"><path d="M9 32V2" stroke="#13213f" strokeWidth="3.5" strokeLinecap="round" /><path d="M10 3h22l-8 7 8 7H10z" fill="#ffd166" stroke="#13213f" strokeWidth="2" /></svg>
  if (kind === 'start') return <svg viewBox="0 0 34 34"><ellipse cx="17" cy="28" rx="12" ry="5" fill="#fff" /><ellipse cx="17" cy="20" rx="8" ry="4" fill="#dbe4ff" /><ellipse cx="17" cy="14" rx="5" ry="3" fill="#fff" /></svg>
  return <svg viewBox="0 0 34 34"><path d="M2 30 L17 5 L32 30 Z" fill={kind === 'now' ? '#ffd166' : '#c3cdea'} stroke="#13213f" strokeWidth="2.5" strokeLinejoin="round" /><path d="M11 30 L17 18 L23 30 Z" fill="#13213f" /></svg>
}

/* The climb itself. stops go from bottom to summit; `here` is the index the climber stands on. */
export default function Mountain({ stops, here, onSelect }) {
  const [ref, { w, h }] = useSize()
  const wide = w >= 900
  const peak = wide ? { x: w * .66, y: h * .2, half: Math.min(w * .4, 620) } : { x: w * .53, y: h * .33, half: Math.max(w * .74, 270) }
  const base = h * (wide ? .84 : .9)
  const values = stops.map(s => s.value), lo = Math.min(...values), hi = Math.max(...values, lo + 1)
  const pts = stops.map((s, i) => {
    const n = stops.length - 1 || 1
    const f = .7 * i / n + .3 * (s.value - lo) / (hi - lo)
    const y = base - (base - peak.y) * Math.min(1, f)
    const spread = Math.min(peak.half * (y - peak.y) / (h - peak.y) * .62, wide ? 250 : w * .23)
    return { x: i === n ? peak.x : peak.x + (i % 2 ? 1 : -1) * Math.max(spread, i === n - 1 ? 46 : 34), y }
  })
  const leg = (a, b) => `M${a.x},${a.y} C${a.x + (b.x - a.x) * .65},${a.y + 4} ${b.x - (b.x - a.x) * .05},${a.y - (a.y - b.y) * .25} ${b.x},${b.y}`
  return <div ref={ref} className="sky mountain">
    {w > 0 && <>
      <Land w={w} h={h} peak={peak} />
      <svg width={w} height={h} className="trailsvg" aria-hidden="true">
        {pts.slice(1).map((p, i) => <path key={i} d={leg(pts[i], p)} className={i < here ? 'walked' : 'ahead'} />)}
      </svg>
      <ol className="camps">
        {stops.map((s, i) => <li key={s.key} style={{ left: pts[i].x, top: pts[i].y }} className={`${s.kind} ${pts[i].x < peak.x - 1 ? 'left' : 'right'} ${i === here ? 'current' : ''}`}>
          <button onClick={() => onSelect(s)} disabled={!s.action} aria-label={`${s.label}. Estimated ${s.alt}`}>
            <Marker kind={s.kind} />
            {i !== here && <span className="flag"><b>{s.alt}</b><em>{s.label}</em></span>}
          </button>
        </li>)}
      </ol>
      <div className="climber" style={{ left: pts[here].x, top: pts[here].y }}>
        <Climber /><span className={pts[here].x < peak.x - 1 && pts[here].x > 130 ? 'you left' : 'you'}><b>{stops[here].alt}</b>You are here</span>
      </div>
    </>}
  </div>
}
