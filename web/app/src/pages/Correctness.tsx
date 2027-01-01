// Engineering correctness: every number with its provenance badge, the findings that hold the gates,
// the system-model modes and the design-space results. Traceability says a requirement reaches a test;
// this page says whether the numbers behind the design agree with each other and with physics.
import { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, ShieldAlert } from 'lucide-react'
import { useProject } from '../state'
import { P } from '../api'
import { IdLink } from '../components/common'

const STATUS: Record<string, [string, string]> = {   // status -> [pill class, label]
  assumed: ['warn', 'assumed'], sourced: ['accent', 'sourced'], measured: ['good', 'measured'], reviewed: ['good', 'reviewed'], derived: ['', 'derived'],
}
const SEV: Record<string, string> = { critical: 'bad', major: 'warn', minor: '' }

export function QuantityBadge({ status, error }: { status: string; error?: boolean }) {
  if (error) return <span className="pill bad">error</span>
  const [cls, label] = STATUS[status] || ['', status]
  return <span className={'pill ' + cls} title={status === 'assumed' ? 'Nobody has given a source for this number yet' : status === 'derived' ? 'Computed from other quantities by its formula' : 'Has a source'}>{label}</span>
}

const num = (v: any) => v === null || v === undefined ? '' : typeof v === 'number' ? (Math.abs(v) >= 1000 ? v.toLocaleString(undefined, { maximumFractionDigits: 0 }) : Number(v.toPrecision(4)).toString()) : String(v)
const lab = (d: Record<string, string>) => Object.entries(d).map(([k, v]) => `${k} ${v}`).join(', ')

export function Correctness() {
  const { pid, project, send } = useProject()
  const [v, setV] = useState<any>(null); const [err, setErr] = useState('')
  const [waive, setWaive] = useState<{ key: string; reason: string } | null>(null)
  const [promote, setPromote] = useState<{ id: string; status: string; source: string } | null>(null)
  const [filter, setFilter] = useState<'all' | 'assumed'>('all')
  const load = () => P(pid).get('/correctness').then(setV).catch(e => setErr(e.message))
  useEffect(() => { load() }, [pid, project?.meta?.rev])
  if (err) return <div className="empty">{err}</div>
  if (!v) return <div className="empty">Checking the model…</div>
  const s = v.summary
  const qs = (v.quantities as any[]).filter(q => filter === 'all' || q.status === 'assumed')
  return <div>
    <div className="row between"><h2>Engineering correctness</h2>
      <div className="row" style={{ gap: 6 }}>
        <span className={'pill ' + (s.critical ? 'bad' : 'good')}>{s.critical ? <ShieldAlert size={12} /> : <CheckCircle2 size={12} />} {s.critical} critical</span>
        <span className={'pill ' + (s.major ? 'warn' : '')}>{s.major} major</span><span className="pill">{s.minor} minor</span>{s.waived > 0 && <span className="pill">{s.waived} waived</span>}
        <button className="chip" onClick={() => send('Run the independent engineering-correctness review (stage: correctness) and write the findings')}>run the correctness agent</button>
      </div></div>
    <div className="small muted" style={{ margin: '4px 0 12px' }}>Unwaived critical findings hold every gate. A waiver needs a reason and stays on record.</div>

    <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Finding</th><th>Severity</th><th>Rule</th><th style={{ minWidth: 320 }}>What is wrong</th><th>Elements</th><th style={{ minWidth: 280 }}>Evidence</th><th style={{ minWidth: 220 }}>Smallest fix</th><th /></tr></thead><tbody>
      {v.findings.map((f: any) => <tr key={f.key} style={f.waived ? { opacity: 0.55 } : undefined}>
        <td className="mono">{f.id}</td><td><span className={'pill ' + SEV[f.severity]}>{f.severity}</span>{f.waived && <div className="small muted" title={f.waived.reason}>waived{f.waived.by ? ' by ' + f.waived.by : ''}</div>}</td>
        <td className="muted">{f.rule}</td><td>{f.title}</td><td>{f.elements.map((e: string) => <span key={e} style={{ marginRight: 4 }}><IdLink id={e} /></span>)}</td>
        <td className="small">{f.evidence}</td><td className="small">{f.fix}</td>
        <td style={{ whiteSpace: 'nowrap' }}>{f.waived
          ? <button className="btn ghost sm" onClick={() => P(pid).post('/correctness/waive', { key: f.key, reason: '' }).then(load)}>unwaive</button>
          : f.severity !== 'minor' && <><button className="btn ghost sm" onClick={() => send(`Fix correctness finding ${f.id} (${f.rule}): ${f.title}. Suggested fix: ${f.fix}`)}>ask to fix</button><button className="btn ghost sm" onClick={() => setWaive({ key: f.key, reason: '' })}>waive</button></>}</td></tr>)}
      {!v.findings.length && <tr><td colSpan={8} className="empty">No findings. Add quantities, system models and design spaces to check more.</td></tr>}
    </tbody></table></div>
    {waive && <div className="card" style={{ margin: '10px 0' }}><div className="row"><input className="field" style={{ flex: 1 }} autoFocus placeholder="Why is this acceptable? (kept on record)" value={waive.reason} onChange={e => setWaive({ ...waive, reason: e.target.value })} />
      <button className="btn primary" disabled={!waive.reason.trim()} onClick={() => P(pid).post('/correctness/waive', waive).then(() => { setWaive(null); load() })}>Waive</button><button className="btn" onClick={() => setWaive(null)}>Cancel</button></div></div>}

    <div className="row between" style={{ marginTop: 22 }}><h3>Quantities</h3>
      <div className="row" style={{ gap: 6 }}><button className={'chip' + (filter === 'all' ? ' on' : '')} onClick={() => setFilter('all')}>all {v.quantities.length}</button><button className={'chip' + (filter === 'assumed' ? ' on' : '')} onClick={() => setFilter('assumed')}>assumed {v.quantities.filter((q: any) => q.status === 'assumed').length}</button></div></div>
    <div className="small muted" style={{ marginBottom: 8 }}>One value per physical quantity, shared by every analysis that uses it. Promote an assumption once it has a source.</div>
    <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Quantity</th><th style={{ minWidth: 220 }}>Name</th><th>Of</th><th style={{ textAlign: 'right' }}>Value</th><th>Unit</th><th>Status</th><th style={{ minWidth: 200 }}>Source or formula</th><th>Used by</th><th /></tr></thead><tbody>
      {qs.map((q: any) => <tr key={q.id}>
        <td className="mono">{q.id}</td><td>{q.name}{q.variant && <span className="pill" style={{ marginLeft: 6 }}>{q.variant}</span>}</td><td>{q.of && <IdLink id={q.of} kind="parts" />}</td>
        <td className="num" style={{ textAlign: 'right' }}>{num(q.value)}{q.stated !== null && q.stated !== undefined && q.formula && q.value !== null && Math.abs(q.value - q.stated) > 0.02 * Math.abs(q.value) && <span title={`stated ${q.stated}`}> <AlertTriangle size={12} color="var(--bad)" /></span>}</td>
        <td className="muted">{q.unit}</td><td><QuantityBadge status={q.status} error={q.error} /></td>
        <td className="small">{q.formula ? <span className="mono">{q.formula}</span> : q.source || <span className="muted">no source</span>}{q.note && <div className="muted">{q.note}</div>}</td>
        <td className="small">{q.used_by.join(', ') || <span className="muted">no analysis yet</span>}</td>
        <td>{!q.formula && q.status === 'assumed' && <button className="btn ghost sm" onClick={() => setPromote({ id: q.id, status: 'sourced', source: '' })}>add source</button>}</td></tr>)}
    </tbody></table></div>
    {promote && <div className="card" style={{ margin: '10px 0' }}><div className="row"><b className="mono">{promote.id}</b>
      <select className="field" style={{ width: 'auto' }} value={promote.status} onChange={e => setPromote({ ...promote, status: e.target.value })}>{['sourced', 'measured', 'reviewed'].map(x => <option key={x}>{x}</option>)}</select>
      <input className="field" style={{ flex: 1 }} autoFocus placeholder="datasheet, calculation, test run, reviewer" value={promote.source} onChange={e => setPromote({ ...promote, source: e.target.value })} />
      <button className="btn primary" disabled={!promote.source.trim()} onClick={() => P(pid).post(`/quantity/${encodeURIComponent(promote.id)}/status`, promote).then(() => { setPromote(null); load() }).catch(e => setErr(e.message))}>Save</button><button className="btn" onClick={() => setPromote(null)}>Cancel</button></div></div>}

    {v.system_models.map((m: any) => <div key={m.id} className="card" style={{ marginTop: 22 }}>
      <div className="row between"><h3>{m.id} {m.name}</h3>{m.checks?.map((c: any) => <span key={c.req} className={'pill ' + (c.met ? 'good' : 'bad')}>{c.req}: {c.metric.replace(/_/g, ' ')} {num(c.value)} {c.op} {c.limit}</span>)}</div>
      {m.error ? <div className="empty">{m.error}</div> : <>
        <div className="small muted" style={{ margin: '4px 0 8px' }}>{m.chain.join(' → ')}</div>
        <table className="dt" style={{ minWidth: 0 }}><thead><tr><th>Mode</th><th style={{ textAlign: 'right' }}>Hz</th><th>What moves</th><th>Dominant part</th><th>Seen at the sensor</th></tr></thead><tbody>
          {m.modes.map((x: any, i: number) => <tr key={i}><td>{i + 1}</td><td className="num" style={{ textAlign: 'right' }}>{x.f_hz.toFixed(0)}</td><td><span className={'pill ' + (x.dut ? 'accent' : '')}>{x.dut ? 'inside the DUT' : 'stand'}</span></td><td><IdLink id={x.dominant} kind="parts" /></td><td>{x.seen ? 'yes' : 'no'}</td></tr>)}
        </tbody></table></>}</div>)}

    {v.design_spaces.map((d: any) => <div key={d.id} className="card" style={{ marginTop: 22 }}>
      <div className="row between"><h3>{d.id} {d.name}</h3>{!d.error && <span className={'pill ' + (d.n_feasible ? 'good' : 'bad')}>{d.n_feasible} of {d.n} designs feasible in all {d.scenarios} scenarios</span>}</div>
      {d.error ? <div className="empty">{d.error}</div> : <>
        {Object.keys(d.blocking || {}).length > 0 && <div className="small" style={{ color: 'var(--bad)' }}>No feasible design: blocked by {Object.entries(d.blocking).map(([k, n]) => `${k} (${n})`).join(', ')}</div>}
        {d.pick && <div className="row" style={{ margin: '6px 0' }}><span className="pill good">weighted pick</span><b>{lab(d.pick.design)}</b><span className="small muted">{Object.entries(d.pick.metrics).map(([k, x]) => `${k.replace(/_/g, ' ')} ${num(x)}`).join(' · ')}</span></div>}
        <h4 style={{ marginTop: 10 }}>Trade-offs (Pareto set)</h4>
        <table className="dt" style={{ minWidth: 0 }}><thead><tr><th>Design</th>{d.pareto[0] && Object.keys(d.pareto[0].metrics).map((k: string) => <th key={k} style={{ textAlign: 'right' }}>{k.replace(/_/g, ' ')}</th>)}</tr></thead><tbody>
          {d.pareto.map((p: any, i: number) => <tr key={i}><td>{lab(p.design)}</td>{Object.values(p.metrics).map((x: any, j: number) => <td key={j} className="num" style={{ textAlign: 'right' }}>{num(x)}</td>)}</tr>)}</tbody></table>
        {d.requirement_cost?.length > 0 && <><h4 style={{ marginTop: 10 }}>What the requirement costs</h4>
          <table className="dt" style={{ minWidth: 0 }}><thead><tr><th>Requirement level</th><th>Cheapest design that meets it</th><th style={{ textAlign: 'right' }}>Cost</th><th style={{ textAlign: 'right' }}>Designs</th></tr></thead><tbody>
            {d.requirement_cost.map((c: any, i: number) => <tr key={i} style={c.is_requirement ? { fontWeight: 600 } : undefined}><td>{c.req} {c.metric.replace(/_/g, ' ')} ≥ {c.level}{c.is_requirement && ' (the requirement)'}</td><td>{c.cheapest ? lab(c.cheapest) : <span className="muted">none in the space</span>}</td><td className="num" style={{ textAlign: 'right' }}>{num(c.cost)}</td><td className="num" style={{ textAlign: 'right' }}>{c.n_designs}</td></tr>)}</tbody></table></>}
      </>}</div>)}
  </div>
}
