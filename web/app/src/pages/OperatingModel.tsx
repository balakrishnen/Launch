// Operating model: how the company (people and agents) is organised and how it decides. Seats and reporting lines, decision
// rights (RACI with spend limits), cadence, decision dynamics measured from the model, and teaming templates the team can adopt.
import { useEffect, useState } from 'react'
import { Network, Scale, CalendarClock, Activity, LayoutTemplate, Bot, Check } from 'lucide-react'
import { useProject } from '../state'
import { P } from '../api'

const TABS: [string, string, any][] = [['org', 'Org and seats', Network], ['rights', 'Decision rights', Scale], ['cadence', 'Cadence', CalendarClock], ['dynamics', 'Decision dynamics', Activity], ['templates', 'Teaming models', LayoutTemplate]]
const FREQ: Record<string, string> = { '1': 'daily', '7': 'weekly', '14': 'every 2 weeks', '30': 'monthly', '90': 'quarterly' }
const usd = (n: number | null) => n == null ? 'above' : `≤ $${n.toLocaleString()}`

export function OperatingModel() {
  const { pid, project } = useProject()
  const [d, setD] = useState<any>(null); const [les, setLes] = useState<any>({ seats: {} }); const [tab, setTab] = useState('org'); const [tick, setTick] = useState(0); const [busy, setBusy] = useState('')
  useEffect(() => { P(pid).get('/opmodel').then(setD).catch(() => setD(null)); P(pid).get('/lessons').then(setLes).catch(() => {}) }, [pid, project?.meta?.rev, tick])
  const lessonAct = (seat: string, lid: string, action: string) => P(pid).post(`/lessons/${encodeURIComponent(seat)}/${lid}`, { action }).then(() => setTick(x => x + 1))
  if (!d) return <div className="empty">Loading…</div>
  const om = d.om; const roles = om.roles
  const title = (ref: string) => ref === 'all_heads' ? 'all function heads' : ref === 'lead' ? 'each team lead' : ref === 'head' ? 'the function head' : roles[ref]?.title || ref || ''
  const adopt = (t: string) => { setBusy(t); P(pid).post('/opmodel/adopt', { template: t }).then(() => { setBusy(''); setTick(x => x + 1) }) }
  const putRole = (rid: string, body: any) => P(pid).post(`/opmodel/role/${encodeURIComponent(rid)}`, body).then(() => setTick(x => x + 1))
  const putDec = (did: string, body: any) => P(pid).post(`/opmodel/decision/${did}`, body).then(() => setTick(x => x + 1))
  const best = d.fit[0]; const current = d.fit.find((f: any) => f.template === om.template)
  const headIds = Object.keys(roles).filter(r => r.startsWith('head:') || r === 'ceo')
  return <div>
    <div className="row between" style={{ marginBottom: 10, alignItems: 'flex-start' }}>
      <div><h2>Operating model</h2><div className="muted small" style={{ maxWidth: 860 }}>How people and agents are organised and how decisions get made: seats and reporting lines, who decides what (with spend limits), the meeting rhythm, and how long decisions take. Agents sit in seats and answer to the person who holds the seat; their decisions route by these rights. Seats are built from your teams: a seat's holder is its team's lead, so changing it here changes the team.</div></div>
      <div className="card" style={{ minWidth: 280 }}><div className="muted small">Current teaming model</div><div style={{ fontWeight: 600 }}>{om.template_name}</div>
        {!d.saved && <div className="small" style={{ color: 'var(--warn, #b26b00)' }}>Default, not yet adopted</div>}
        {best && best.template !== om.template && <div className="small" style={{ marginTop: 6 }}>Best fit for this project: <b>{best.name}</b> ({best.score} vs {current?.score}) <button className="chip" onClick={() => setTab('templates')}>compare</button></div>}</div>
    </div>
    <div className="row" style={{ gap: 6, marginBottom: 12, flexWrap: 'wrap' }}>{TABS.map(([k, l, I]) => <button key={k} className={'chip' + (tab === k ? ' on' : '')} onClick={() => setTab(k)}><I size={13} />{l}{k === 'dynamics' && d.dynamics.findings.length ? <span className="pill" style={{ marginLeft: 4 }}>{d.dynamics.findings.length}</span> : null}</button>)}</div>

    {tab === 'org' && <>
      <div className="card" style={{ overflow: 'auto', marginBottom: 12 }}><img src={`/api/p/${pid}/opmodel.svg?v=${tick}`} style={{ maxWidth: 'none', width: Math.max(900, (headIds.length - 1) * 180) }} alt="Org chart" /></div>
      <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Seat</th><th>Holder</th><th>Reports to</th><th>Seat type</th><th>Agents in the seat</th><th>Rules for its agents · what the seat learned</th></tr></thead><tbody>
        {Object.entries(roles).map(([rid, r]: any) => <tr key={rid}>
          <td><b>{r.title}</b><div className="muted small mono">{rid}</div></td>
          <td><input defaultValue={r.holder || ''} placeholder="vacant" onBlur={e => e.target.value !== (r.holder || '') && putRole(rid, { holder: e.target.value })} style={{ width: 150 }} /></td>
          <td className="small">{r.reports_to ? <select value={r.reports_to} onChange={e => putRole(rid, { reports_to: e.target.value })}>{Object.keys(roles).filter(x => x !== rid).map(x => <option key={x} value={x}>{roles[x].title}</option>)}</select> : <span className="muted">top</span>}</td>
          <td><select value={r.seat} onChange={e => putRole(rid, { seat: e.target.value })}><option value="human">person</option><option value="human+agent">person with agents</option><option value="agent">agent, person approves</option></select></td>
          <td className="small">{(r.agents || []).length ? <><Bot size={12} /> {r.agents.join(', ')}</> : <span className="muted">none</span>}</td>
          <td>{(r.agents || []).length ? <textarea rows={2} style={{ width: 260, fontSize: 12 }} placeholder="One rule per line, e.g. Never propose a supplier outside the AVL" defaultValue={(r.rules || []).join('\n')}
            onBlur={e => e.target.value !== (r.rules || []).join('\n') && putRole(rid, { rules: e.target.value.split('\n') })} /> : null}
            {Object.entries(les.seats?.[rid] || {}).filter(([, l]: any) => l.status === 'new').map(([lid, l]: any) => <div key={lid} className="small" style={{ marginTop: 4, maxWidth: 300 }}>
              <span className="pill" style={{ fontSize: 10 }}>{l.kind === 'human' ? 'from review' : 'from checks'} {l.count}×</span> {l.text}
              <div className="row" style={{ gap: 4, marginTop: 2 }}><button className="chip" onClick={() => lessonAct(rid, lid, 'promote')}>make it a rule</button><button className="chip" onClick={() => lessonAct(rid, lid, 'dismiss')}>dismiss</button></div></div>)}</td></tr>)}
      </tbody></table></div></>}

    {tab === 'rights' && <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Decision</th><th>R (does the work)</th><th>A (decides)</th><th>C (consulted)</th><th>Spend limits</th><th>Forum</th></tr></thead><tbody>
      {Object.entries(om.decisions).map(([did, x]: any) => <tr key={did}>
        <td><b>{d.decision_types[did] || did}</b><div className="muted small mono">{did}</div>{x.note && <div className="muted small">{x.note}</div>}</td>
        <td className="small">{title(x.R)}</td>
        <td><select value={x.A} onChange={e => putDec(did, { A: e.target.value })}>{['lead', 'head', ...headIds].map(r => <option key={r} value={r}>{title(r)}</option>)}</select></td>
        <td className="small">{(x.C || []).map(title).join(', ')}</td>
        <td className="small">{(x.limits || []).map(([l, w]: any, i: number) => <div key={i}>{usd(l)}: {title(w)}</div>)}</td>
        <td className="small">{om.cadence[x.forum]?.name || ''}</td></tr>)}
    </tbody></table></div>}

    {tab === 'cadence' && <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Forum</th><th>Frequency</th><th>Owner</th><th>Inputs agents prepare</th><th>Decisions taken here</th></tr></thead><tbody>
      {Object.entries(om.cadence).map(([k, c]: any) => <tr key={k}><td><b>{c.name}</b></td><td className="small">{c.every_days == null ? 'at each gate' : FREQ[String(c.every_days)] || `every ${c.every_days} days`}</td><td className="small">{title(c.owner)}</td>
        <td className="small">{(c.inputs || []).join(', ')}</td><td className="small">{(c.decides || []).map((x: string) => d.decision_types[x] || x).join('; ')}</td></tr>)}
    </tbody></table></div>}

    {tab === 'dynamics' && <>
      <div className="row" style={{ gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
        {[['Seats', d.dynamics.structure.roles], ['People holding seats', d.dynamics.structure.people], ['Agents in seats', d.dynamics.structure.agents], ['Levels', d.dynamics.structure.depth], ['Widest span', d.dynamics.structure.max_span]].map(([l, v]: any) =>
          <div key={l} className="card" style={{ flex: '1 1 130px' }}><div className="muted small">{l}</div><div style={{ fontSize: 22, fontWeight: 600 }}>{v}</div></div>)}
      </div>
      {d.dynamics.findings.length > 0 && <div className="card" style={{ marginBottom: 12 }}><div style={{ fontWeight: 600, marginBottom: 6 }}>Findings</div>{d.dynamics.findings.map((f: string) => <div key={f} className="small" style={{ marginBottom: 3 }}>• {f}</div>)}</div>}
      <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Decision</th><th>Decided by</th><th>Hops from the work</th><th>Forum</th><th>Cycle time by design</th><th>Measured</th><th>Volume</th></tr></thead><tbody>
        {d.dynamics.rows.map((r: any) => <tr key={r.decision}><td><b>{r.name}</b></td><td className="small">{r.title || <span className="muted">nobody</span>}<div className="muted">{r.holder}</div></td><td>{r.hops}</td><td className="small">{r.forum}</td>
          <td>{r.est_days != null ? `${r.est_days.toFixed(0)} days` : ''}</td><td>{r.measured_days != null ? `${r.measured_days.toFixed(0)} days (${r.measured_n})` : <span className="muted small">no history</span>}</td><td>{r.volume}</td></tr>)}
      </tbody></table></div>
      <div className="muted small" style={{ marginTop: 6 }}>Cycle time by design = half the forum's interval (average wait for the next meeting) + {om.hop_days || 2} days per reporting hop between the person doing the work and the decider. Measured comes from change-order history.</div>
    </>}

    {tab === 'templates' && <>
      <div className="muted small" style={{ marginBottom: 8 }}>Scored against this project: {d.characteristics.people} people in {d.characteristics.teams} teams, {Math.round(d.characteristics.cross_team_share * 100)}% of interfaces crossing teams, {d.characteristics.severe_modes} severity ≥ 9 failure modes, {d.characteristics.months_to_launch?.toFixed(0)} months to launch. Adopting a template rebuilds seats, decision rights and cadence from your teams and keeps the holders you set.</div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: 10, marginBottom: 14 }}>
        {d.fit.map((f: any, i: number) => <div key={f.template} className="card" style={{ border: f.template === om.template ? '1.5px solid var(--accent, #2f4a64)' : undefined }}>
          <div className="row between"><b>{f.name}</b><span className="pill">{f.score}</span></div>
          {i === 0 && <div className="small" style={{ color: 'var(--ok, #2e7d32)' }}>Best fit</div>}
          <div className="small" style={{ margin: '6px 0' }}>{f.when}</div>
          <div className="small muted" style={{ marginBottom: 6 }}>{f.tradeoffs}</div>
          {f.reasons.map((r: string) => <div key={r} className="small">{r}</div>)}
          <div className="small" style={{ marginTop: 6 }}>Mean decision cycle {f.mean_decision_days?.toFixed(1)} days · {f.findings} structural findings</div>
          <div className="muted small" style={{ marginTop: 4 }}>{f.source}</div>
          <div style={{ marginTop: 8 }}>{f.template === om.template && d.saved ? <span className="small"><Check size={12} /> current</span> : <button className="chip" disabled={!!busy} onClick={() => adopt(f.template)}>{busy === f.template ? 'adopting…' : 'adopt'}</button>}</div>
        </div>)}
      </div>
      <h4 style={{ margin: '6px 0' }}>Decision cycle time by design, per template (days)</h4>
      <div className="card" style={{ padding: 0, overflow: 'auto' }}><table className="dt"><thead><tr><th>Decision</th>{d.compare.templates.map((t: string) => <th key={t}>{d.templates[t].name}</th>)}</tr></thead><tbody>
        {d.compare.rows.map((r: any) => <tr key={r.decision}><td className="small">{r.name}</td>{d.compare.templates.map((t: string) => <td key={t} className="small">{r[t].est_days != null ? r[t].est_days.toFixed(0) : '-'}<div className="muted">{r[t].title}</div></td>)}</tr>)}
      </tbody></table></div>
    </>}
  </div>
}
