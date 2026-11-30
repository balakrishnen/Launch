// The agent factory: one lead agent per business function with specialist subagents under it. The model raises the work
// (tickets from derivations, gaps, business case, S&OP, claims, field events, org design, gates), routes each ticket to the
// owning agent, and closes it when the event is gone. Every agent patch passes the check ladder before it applies; decisions
// reserved for people wait here.
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Play, ChevronDown, ChevronRight, ShieldCheck, Undo2, UserCheck } from 'lucide-react'
import { useProject } from '../state'
import { P } from '../api'
import { IdLink } from '../components/common'

const SEV: Record<number, string> = { 1: 'now', 2: 'soon', 3: 'first deliverable' }

export function Factory() {
  const { pid, patches, project } = useProject(); const nav = useNavigate()
  const [d, setD] = useState<any>(null); const [open, setOpen] = useState<string | null>(null); const [busy, setBusy] = useState(''); const [tick, setTick] = useState(0)
  useEffect(() => { P(pid).get('/factory').then(setD).catch(() => setD(null)) }, [pid, patches.length, project?.meta?.rev, tick])
  if (!d) return <div className="empty">Loading…</div>
  const run = (body: any, label: string) => { setBusy(label); P(pid).post('/factory/run', body).then((r: any) => { setBusy(''); setTick(t => t + 1); if (r.agents?.length === 1) nav(`/p/${pid}/chat/${r.agents[0].thread}`) }).catch(() => setBusy('')) }
  const byFn: Record<string, any[]> = {}; for (const t of d.queue) (byFn[t.function] ||= []).push(t)
  const decisions = d.staged.filter((s: any) => s.verdict === 'decision'); const returned = d.staged.filter((s: any) => s.verdict === 'return')
  return <div>
    <div className="row between" style={{ marginBottom: 12 }}>
      <div><h2>Agent factory</h2><div className="muted small" style={{ maxWidth: 820 }}>Each business function has a lead agent and specialist subagents. The model raises the work and routes each ticket to the agent that owns it; a ticket closes when the model no longer raises it. Every patch an agent proposes runs the checks (scope, schema, coverage, derivations, evidence) before it applies. Decisions that belong to people wait below.</div></div>
      <button className="btn" disabled={!!busy} onClick={() => run({ parallel: 4 }, 'all')}><Play size={14} />{busy === 'all' ? 'Starting…' : `Run all (${d.queue.length} tickets)`}</button>
    </div>

    <div className="row" style={{ gap: 10, flexWrap: 'wrap', marginBottom: 14 }}>
      <div className="card" style={{ flex: '1 1 160px' }}><div className="muted small">Open tickets</div><div style={{ fontSize: 24, fontWeight: 600 }}>{d.queue.length}</div><div className="muted small">{d.queue.filter((t: any) => t.sev === 1).length} need action now</div></div>
      <div className="card" style={{ flex: '1 1 160px' }}><div className="muted small">Closed by the model</div><div style={{ fontSize: 24, fontWeight: 600 }}>{d.closed.length}</div><div className="muted small">event gone from the model</div></div>
      <div className="card" style={{ flex: '1 1 160px' }}><div className="muted small"><UserCheck size={12} /> Decisions for people</div><div style={{ fontSize: 24, fontWeight: 600 }}>{decisions.length}</div><div className="muted small">price, POs, tools, gates, claims</div></div>
      <div className="card" style={{ flex: '1 1 160px' }}><div className="muted small"><Undo2 size={12} /> Failing checks</div><div style={{ fontSize: 24, fontWeight: 600 }}>{returned.length}</div><div className="muted small">staged patches the checks would return</div></div>
    </div>

    {decisions.length > 0 && <><h4 style={{ margin: '10px 0 6px' }}>Decisions waiting for you</h4>
      <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Agent</th><th>Decision</th><th>Why</th><th /></tr></thead><tbody>
        {decisions.map((s: any) => <tr key={s.id}><td className="small">{s.author.replace('agent:', '')}</td><td className="small">{(s.decisions || []).join('; ')}</td><td className="small muted">{s.rationale}</td><td><button className="chip" onClick={() => nav(`/p/${pid}/inbox`)}>review</button></td></tr>)}
      </tbody></table></div></>}

    <h4 style={{ margin: '16px 0 6px' }}>Functions</h4>
    <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th style={{ width: 22 }} /><th>Function</th><th>Lead agent</th><th>Subagents</th><th>Open tickets</th><th>Decisions kept for people</th><th /></tr></thead><tbody>
      {d.org.map((f: any) => <FnRows key={f.id} f={f} open={open === f.id} toggle={() => setOpen(open === f.id ? null : f.id)} tickets={byFn[f.id] || []} threads={d.threads} pid={pid}
        run={(body: any) => run(body, f.id)} busy={busy === f.id} />)}
    </tbody></table></div>

    {d.closed.length > 0 && <><h4 style={{ margin: '16px 0 6px' }}>Recently closed</h4>
      <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Ticket</th><th>What</th><th>Agent</th><th>Closed</th></tr></thead><tbody>
        {d.closed.slice().reverse().slice(0, 20).map((c: any) => <tr key={c.id + c.at}><td className="mono small">{c.id}</td><td className="small">{c.title}</td><td className="small muted">{c.agent}</td><td className="small muted">{c.at}</td></tr>)}
      </tbody></table></div></>}
  </div>
}

function FnRows({ f, open, toggle, tickets, threads, pid, run, busy }: any) {
  const nav = useNavigate()
  const bySub: Record<string, any[]> = {}; for (const t of tickets) (bySub[t.agent] ||= []).push(t)
  return <>
    <tr style={{ cursor: 'pointer' }} onClick={toggle}><td>{open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</td><td><b>{f.name}</b></td><td className="small">{f.lead.title}</td><td className="small">{f.subs.length}</td>
      <td>{f.tickets ? <span className="pill">{f.tickets}</span> : <span className="muted small">none</span>}</td><td className="small muted">{f.lead.decides.join('; ')}</td>
      <td onClick={e => e.stopPropagation()}>{f.tickets > 0 && <button className="chip" disabled={busy} onClick={() => run({ function: f.id })}><Play size={12} />{busy ? 'starting' : 'run'}</button>}</td></tr>
    {open && f.subs.map((s: any) => <tr key={s.id} style={{ background: 'var(--bg2, transparent)' }}>
      <td /><td className="small" style={{ paddingLeft: 18 }}><span className="mono">{s.id}</span>{s.existing && <span className="muted"> · existing role</span>}</td>
      <td className="small" colSpan={2}><b>{s.title}</b>{s.reports_to && <div className="muted">answers to {s.reports_to.holder || 'vacant'}, {s.reports_to.title}</div>}<div className="muted">writes {s.kinds.join(', ') || 'nothing (review only)'}{s.triggers.length ? ` · wakes on ${s.triggers.join(', ')}` : ''}</div>{s.done && <div className="muted"><ShieldCheck size={11} /> done when {s.done}</div>}</td>
      <td className="small" colSpan={2}>{(bySub[s.id] || []).map((t: any) => <div key={t.id} style={{ marginBottom: 4 }}><span className="pill" title={t.type}>{SEV[t.sev]}</span> {t.title} <span className="ids">{t.elements.slice(0, 4).map((x: string) => <IdLink key={x} id={x} />)}</span></div>)}
        {!bySub[s.id] && <span className="muted">no open tickets</span>}</td>
      <td>{bySub[s.id] && <button className="chip" onClick={() => run({ agents: [s.id] })}><Play size={12} />run</button>}{threads[s.id] && <button className="chip" onClick={() => nav(`/p/${pid}/chat/${threads[s.id]}`)}>log</button>}</td>
    </tr>)}
    {open && bySub[f.lead.id] && <tr><td /><td className="small" style={{ paddingLeft: 18 }}><span className="mono">{f.lead.id}</span></td><td colSpan={2} className="small"><b>{f.lead.title}</b></td>
      <td colSpan={2} className="small">{bySub[f.lead.id].map((t: any) => <div key={t.id}>{t.title}</div>)}</td><td><button className="chip" onClick={() => run({ agents: [f.lead.id] })}><Play size={12} />run</button></td></tr>}
  </>
}
