// Modelica models in OpenModelica: the source (generated from a system model, or authored), the parameters that come
// from quantities, a run over every case with the worst case checked against requirements, plots of the outputs,
// and a cross-check of each system model against OpenModelica's linearization. A run can be recorded as evidence.
import { useEffect, useMemo, useRef, useState } from 'react'
import { CheckCircle2, Play, Save, ShieldAlert } from 'lucide-react'
import { useProject } from '../state'
import { P } from '../api'
import { IdLink } from '../components/common'
import { ModelicaDiagram, type MoDiagram, type MoComp } from '../components/ModelicaDiagram'

const SERIES = ['var(--s3)', 'var(--s2)', 'var(--s1)', 'var(--s4)', 'var(--s5)', 'var(--s6)']
const num = (v: any) => typeof v === 'number' ? (Math.abs(v) >= 1000 ? v.toLocaleString(undefined, { maximumFractionDigits: 0 }) : Number(v.toPrecision(4)).toString()) : String(v ?? '')

type Line = { name: string; x: number[]; y: number[] }
function Chart({ lines, xLabel, yLabel, logX, logY, height = 220 }: { lines: Line[]; xLabel: string; yLabel: string; logX?: boolean; logY?: boolean; height?: number }) {
  const [hover, setHover] = useState<number | null>(null)
  const W = 640, H = height, L = 52, R = 12, T = 10, B = 34
  const tx = (v: number) => logX ? Math.log10(Math.max(v, 1e-12)) : v, ty = (v: number) => logY ? Math.log10(Math.max(v, 1e-12)) : v
  const xs = lines.flatMap(l => l.x.map(tx)), ys = lines.flatMap(l => l.y.map(ty))
  if (!xs.length) return null
  const x0 = Math.min(...xs), x1 = Math.max(...xs), yMin = Math.min(...ys), yMax = Math.max(...ys), pad = (yMax - yMin) * 0.06 || 1
  const y0 = yMin - pad, y1 = yMax + pad
  const px = (v: number) => L + (tx(v) - x0) / (x1 - x0 || 1) * (W - L - R), py = (v: number) => T + (1 - (ty(v) - y0) / (y1 - y0)) * (H - T - B)
  const ticks = (a: number, b: number, log?: boolean) => {
    if (log) return Array.from({ length: Math.floor(b) - Math.ceil(a) + 1 }, (_, i) => Math.ceil(a) + i)
    const raw = (b - a) / 4, mag = 10 ** Math.floor(Math.log10(raw || 1)), step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(k => k >= raw) || raw
    const out: number[] = []; for (let v = Math.ceil(a / step) * step; v <= b + 1e-9; v += step) out.push(Number(v.toPrecision(12))); return out
  }
  const fmt = (v: number, log?: boolean) => num(log ? 10 ** v : v)
  const ref = lines[0]
  return <div style={{ position: 'relative' }}>
    <div className="row" style={{ gap: 12, fontSize: 12, marginBottom: 4, flexWrap: 'wrap' }}>{lines.map((l, i) => <span key={l.name} className="row" style={{ gap: 4 }}><span style={{ width: 14, height: 2, background: SERIES[i % SERIES.length], display: 'inline-block' }} />{l.name}</span>)}</div>
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', maxWidth: W, display: 'block' }}
      onMouseMove={e => { const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect(); const xv = (e.clientX - r.left) / r.width * W; let best = 0, d = 1e9; ref.x.forEach((x, i) => { const dd = Math.abs(px(x) - xv); if (dd < d) { d = dd; best = i } }); setHover(best) }}
      onMouseLeave={() => setHover(null)}>
      {ticks(y0, y1, logY).map(v => <g key={'y' + v}><line x1={L} x2={W - R} y1={py(logY ? 10 ** v : v)} y2={py(logY ? 10 ** v : v)} stroke="var(--line)" /><text x={L - 6} y={py(logY ? 10 ** v : v) + 4} textAnchor="end" fontSize="10" fill="var(--ink-3)">{fmt(v, logY)}</text></g>)}
      {ticks(x0, x1, logX).map(v => <text key={'x' + v} x={px(logX ? 10 ** v : v)} y={H - B + 14} textAnchor={px(logX ? 10 ** v : v) > W - R - 20 ? 'end' : 'middle'} fontSize="10" fill="var(--ink-3)">{fmt(v, logX)}</text>)}
      <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle" fontSize="11" fill="var(--ink-2)">{xLabel}</text>
      <text x={12} y={(T + H - B) / 2} textAnchor="middle" fontSize="11" fill="var(--ink-2)" transform={`rotate(-90 12 ${(T + H - B) / 2})`}>{yLabel}</text>
      {lines.map((l, i) => <polyline key={l.name} fill="none" stroke={SERIES[i % SERIES.length]} strokeWidth={2} strokeLinejoin="round" points={l.x.map((x, j) => `${px(x).toFixed(1)},${py(l.y[j]).toFixed(1)}`).join(' ')} />)}
      {hover !== null && <line x1={px(ref.x[hover])} x2={px(ref.x[hover])} y1={T} y2={H - B} stroke="var(--ink-4)" strokeDasharray="3 3" />}
    </svg>
    {hover !== null && <div className="card small" style={{ position: 'absolute', top: 24, right: 8, padding: '6px 8px', pointerEvents: 'none' }}>
      <div className="muted">{xLabel} {num(ref.x[hover])}</div>
      {lines.map((l, i) => <div key={l.name} className="row" style={{ gap: 6 }}><span style={{ width: 8, height: 2, background: SERIES[i % SERIES.length], display: 'inline-block' }} />{l.name}: <b>{num(l.y[Math.min(hover, l.y.length - 1)])}</b></div>)}
    </div>}
  </div>
}

export function Modelica() {
  const st_ok = useRef(false)
  const { pid, project } = useProject()
  const [v, setV] = useState<any>(null); const [err, setErr] = useState('')
  const [sel, setSel] = useState<string>('')
  const [src, setSrc] = useState<any>(null); const [text, setText] = useState('')
  const [run, setRun] = useState<any>(null); const [busy, setBusy] = useState('')
  const [xc, setXc] = useState<any>(null)
  const [tab, setTab] = useState<'diagram' | 'text'>('diagram')
  const [dia, setDia] = useState<MoDiagram | null>(null)
  const [diaErr, setDiaErr] = useState('')
  const [pick, setPick] = useState<MoComp | null>(null)
  const loadDia = (id: string) => { setDia(null); setDiaErr(''); setPick(null); P(pid).get(`/modelica/${id}/diagram`).then((d: any) => d.ok ? setDia(d) : setDiaErr((d.errors || []).join('; '))).catch(e => setDiaErr(e.message)) }
  const load = () => P(pid).get('/modelica').then((r: any) => { setV(r); if (!sel && r.models.length) setSel(r.models[0].id) }).catch(e => setErr(e.message))
  useEffect(() => { load() }, [pid, project?.meta?.rev])
  useEffect(() => { if (sel) { setRun(null); P(pid).get(`/modelica/${sel}/source`).then((s: any) => { setSrc(s); setText(s.text) }).catch(e => setErr(e.message)); if (st_ok.current) loadDia(sel) } }, [sel, pid]) // eslint-disable-line
  const mm = v?.models.find((m: any) => m.id === sel)
  useEffect(() => { st_ok.current = !!v?.status?.available; if (v?.status?.available && sel && !dia && !diaErr) loadDia(sel) }, [v]) // eslint-disable-line
  const doRun = (record: boolean) => { setBusy(record ? 'record' : 'run'); setErr(''); P(pid).post(`/modelica/${sel}/run`, { record }).then((r: any) => { setRun(r); load() }).catch(e => setErr(e.message)).finally(() => setBusy('')) }
  const doXc = (smid: string) => { setBusy('xc'); setErr(''); P(pid).post(`/modelica/crosscheck/${smid}`, {}).then(setXc).catch(e => setErr(e.message)).finally(() => setBusy('')) }
  const result = run || mm?.last
  const vars = useMemo(() => result ? Array.from(new Set(Object.values(result.cases || {}).flatMap((c: any) => Object.keys(c.series || {})))) : [], [result])
  if (err && !v) return <div className="empty">{err}</div>
  if (!v) return <div className="empty">Loading…</div>
  const st = v.status
  return <div>
    <div className="row between"><h2>Modelica (OpenModelica)</h2>
      <span className={'pill ' + (st.available ? 'good' : 'warn')} title={st.library_path || ''}>{st.available ? `OpenModelica ${st.version.replace(/^v/, '').replace(/-cmake$/, '')} · MSL ${st.msl}` : st.reason}</span></div>
    <div className="small muted" style={{ margin: '4px 0 12px' }}>1D physical models that run in OpenModelica. Parameters come from the project's quantities, so a changed number changes the next run; a recorded run becomes a simulation the gates read, and goes stale when its inputs change.</div>
    {err && <div className="card" style={{ borderColor: 'var(--bad)', marginBottom: 10 }}>{err}</div>}

    <div className="row" style={{ gap: 6, flexWrap: 'wrap', marginBottom: 12 }}>
      {v.models.map((m: any) => <button key={m.id} className={'chip' + (m.id === sel ? ' on' : '')} onClick={() => setSel(m.id)}>{m.id} {m.name}</button>)}
      {!v.models.length && <div className="empty">No Modelica models yet. Add a modelica_models entry: system_model: SM-01 to generate one, or file: modelica/X.mo for your own.</div>}
    </div>

    {mm && <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)', gap: 14 }}>
      <div className="card" style={{ minWidth: 0, gridColumn: tab === 'diagram' ? '1 / -1' : undefined }}>
        <div className="row between"><div className="row" style={{ gap: 6 }}><h3 style={{ margin: 0 }}>{src?.model || mm.id}</h3>
            <button className={'chip' + (tab === 'diagram' ? ' on' : '')} onClick={() => setTab('diagram')}>diagram</button><button className={'chip' + (tab === 'text' ? ' on' : '')} onClick={() => setTab('text')}>text</button></div>
          <span className="small muted">{mm.system_model ? <>generated from <IdLink id={mm.system_model} /></> : mm.file || 'inline source'}</span></div>
        {tab === 'diagram' && <div style={{ height: 520, marginTop: 8, border: '1px solid var(--line)', borderRadius: 6, overflow: 'hidden' }}>
          {dia ? <ModelicaDiagram data={dia} picked={pick?.name} onPick={setPick} onSaveLayout={src?.editable ? (lay => P(pid).post(`/modelica/${sel}/layout`, lay).then((r: any) => { setText(r.text); setSrc({ ...src, text: r.text }); loadDia(sel) }).catch(e => setErr(e.message))) : undefined} />
            : <div className="empty">{diaErr || 'Reading the model from OpenModelica…'}</div>}</div>}
        {tab === 'diagram' && pick && <div className="card small" style={{ marginTop: 8, padding: 10 }}>
          <div><b>{pick.name}</b> <span className="mono muted">{pick.cls}</span></div>{pick.comment && <div className="muted">{pick.comment}</div>}
          <table className="dt" style={{ marginTop: 6 }}><tbody>{Object.entries(pick.modifiers || {}).filter(([, val]) => val !== null).map(([k, val]: any) => <tr key={k}><td className="mono">{k}</td><td className="mono">{String(val)}</td>
            <td>{(src?.bindings || {})[String(val)] ? <><IdLink id={src.bindings[String(val)].quantity} /> = {num(src.bindings[String(val)].value)}</> : dia?.parameters?.[String(val)] !== undefined ? <span className="muted">= {String(dia.parameters[String(val)])}</span> : ''}</td></tr>)}</tbody></table></div>}
        {tab === 'text' && <textarea className="field mono" spellCheck={false} readOnly={!src?.editable} value={text} onChange={e => setText(e.target.value)}
          style={{ width: '100%', minHeight: 360, fontSize: 12, lineHeight: 1.45, marginTop: 8, whiteSpace: 'pre', overflow: 'auto' }} />}
        <div className="row between" style={{ marginTop: 6 }}>
          <span className="small muted">{src?.editable ? 'Edits save to the model file, versioned with the project.' : 'Generated: change the system model or its quantities.'}</span>
          {src?.editable && <button className="btn sm" disabled={text === src.text} onClick={() => P(pid).put(`/modelica/${sel}/source`, { text }).then(() => { setSrc({ ...src, text }); loadDia(sel) })}><Save size={12} /> Save</button>}
        </div>
        {src && Object.keys(src.bindings).length > 0 && <><h4 style={{ marginTop: 14 }}>Parameters from quantities</h4>
          <table className="dt"><thead><tr><th>Parameter</th><th>Quantity</th><th>Value (SI)</th></tr></thead><tbody>
            {Object.entries(src.bindings).map(([p, b]: any) => <tr key={p}><td className="mono">{p}</td><td><IdLink id={b.quantity} /></td><td>{num(b.value)}</td></tr>)}
          </tbody></table></>}
      </div>

      <div style={{ minWidth: 0, display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div className="card">
          <div className="row between"><h3 style={{ margin: 0 }}>Run</h3>
            <div className="row" style={{ gap: 6 }}>
              <button className="btn sm" disabled={!st.available || !!busy} onClick={() => doRun(false)}><Play size={12} /> {busy === 'run' ? 'Running…' : 'Run all cases'}</button>
              <button className="btn primary sm" disabled={!st.available || !!busy} onClick={() => doRun(true)}>{busy === 'record' ? 'Running…' : 'Run and record'}</button></div></div>
          {!result && <div className="small muted" style={{ marginTop: 8 }}>Not run yet.</div>}
          {result && !result.ok && result.stage === 'build' && <div className="small" style={{ color: 'var(--bad)', marginTop: 8 }}>{result.errors.map((e: string, i: number) => <div key={i} className="mono">{e}</div>)}</div>}
          {result?.cases && <>
            <div className="small muted" style={{ margin: '6px 0' }}>{result.tool} · {result.date}{result.recorded ? ' · recorded' : ''}</div>
            {result.checks.map((c: any) => <div key={c.req + c.metric} className="row" style={{ gap: 6, margin: '4px 0' }}>
              <span className={'pill ' + (c.met ? 'good' : 'bad')}>{c.met ? <CheckCircle2 size={12} /> : <ShieldAlert size={12} />} {c.met ? 'met' : 'not met'}</span>
              <IdLink id={c.req} /> <span>{c.metric} {num(c.value)} {c.op} {c.limit} in the worst case, <i>{c.worst_case}</i></span></div>)}
            <div style={{ overflow: 'auto' }}><table className="dt" style={{ marginTop: 8 }}><thead><tr><th>Case</th><th>Overrides</th>{Object.keys(mm.outputs || {}).map(k => <th key={k}>{k}</th>)}</tr></thead><tbody>
              {Object.entries(result.cases).map(([cn, c]: any) => <tr key={cn}><td>{cn}</td><td className="small muted">{Object.entries(c.overrides || {}).map(([k, x]) => `${k}=${x}`).join(', ') || '(quantities)'}</td>
                {Object.keys(mm.outputs || {}).map(k => <td key={k}>{c.ok ? num(c.metrics[k]) : 'failed'}</td>)}</tr>)}
            </tbody></table></div>
          </>}
        </div>
        {run && vars.map(vn => <div key={vn} className="card"><h4 style={{ margin: '0 0 6px' }}>{vn}</h4>
          <Chart xLabel="time (s)" yLabel={vn} lines={Object.entries(run.cases).filter(([, c]: any) => c.ok).map(([cn, c]: any) => ({ name: cn, x: c.t, y: c.series[vn] }))} /></div>)}
        {!run && mm.last && <div className="small muted">Run again to see the time plots.</div>}
      </div>
    </div>}

    <div className="row between" style={{ marginTop: 22 }}><h3>Cross-check: Launch system model against OpenModelica</h3>
      <div className="row" style={{ gap: 6 }}>{v.system_models.map((s: string) => <button key={s} className="btn sm" disabled={!st.available || !!busy} onClick={() => doXc(s)}>{busy === 'xc' ? 'Linearizing…' : `Cross-check ${s}`}</button>)}</div></div>
    <div className="small muted" style={{ marginBottom: 8 }}>OpenModelica linearizes the generated model; every natural frequency must match Launch's own eigen-analysis before either is trusted.</div>
    {xc?.ok && <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)', gap: 14 }}>
      <div className="card"><div className="row" style={{ gap: 6, marginBottom: 6 }}><span className={'pill ' + (xc.agree ? 'good' : 'bad')}>{xc.agree ? 'agrees' : 'disagrees'}</span><span className="small muted">{xc.n_states} states, tolerance {xc.tolerance * 100}%</span></div>
        <table className="dt"><thead><tr><th>Mode</th><th>Launch (Hz)</th><th>OpenModelica (Hz)</th><th>Difference</th><th>Dominant</th></tr></thead><tbody>
          {xc.modes.map((r: any, i: number) => <tr key={i}><td>{i + 1}{r.dut_internal ? ' (DUT)' : ''}</td><td>{num(r.launch_hz)}</td><td>{num(r.omc_hz)}</td><td>{r.diff == null ? '' : (r.diff * 100).toExponential(1) + ' %'}</td><td><IdLink id={r.dominant} /></td></tr>)}
        </tbody></table></div>
      {xc.frf && <div className="card"><h4 style={{ margin: '0 0 6px' }}>Torque at the sensor per unit DUT torque</h4>
        <Chart logX logY xLabel="frequency (Hz)" yLabel="|H|" lines={[{ name: 'OpenModelica', x: xc.frf.f_hz, y: xc.frf.omc }, { name: 'Launch', x: xc.frf.f_hz, y: xc.frf.launch }]} /></div>}
    </div>}
  </div>
}
