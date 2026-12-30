// Organization — what the company defines once: its product-development process (phases, gates, deliverables), its team
// catalog, its members and roles, the tools it uses, and harness policy defaults. Every new project inherits it; existing
// projects can re-apply it as a reviewable patch. Outside any project (no ProjectProvider), so it has its own tiny state.
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Building2, GitBranch, Users, UserPlus, Plug, Shield, Save, Map } from 'lucide-react'
import { api } from '../api'

type Col = { key: string; name: string; type?: 'text' | 'number' | 'list' | 'bool' | 'select'; options?: string[]; width?: number }
const TABS = ['Process', 'Structure', 'Teams', 'Members', 'Single sign-on', 'Tools', 'Policy', 'Roadmap', 'Landscape']

export function Org() {
  const nav = useNavigate()
  const [o, setO] = useState<any>(null); const [tab, setTab] = useState('Process'); const [msg, setMsg] = useState(''); const [dirty, setDirty] = useState(false); const [tpls, setTpls] = useState<any>(null); const [ps, setPs] = useState<any[]>([])
  useEffect(() => { api.get('/org').then(setO).catch(e => setMsg(e.message)); api.get('/org/templates').then(setTpls).catch(() => { }); api.get('/projects').then(setPs).catch(() => { }) }, [])
  const toast = (m: string) => { setMsg(m); setTimeout(() => setMsg(''), 2600) }
  const save = async () => { try { const r = await api.post('/org', { name: o.name, processes: o.processes, default_process: o.default_process, structure: o.structure, teams: o.teams, members: o.members, tools: o.tools, policy: o.policy }); setO(r); setDirty(false); toast('Organization saved') } catch (e: any) { toast(e.message) } }
  const set = (k: string, v: any) => { setO((x: any) => ({ ...x, [k]: v })); setDirty(true) }
  const [pv, setPv] = useState<string>('')
  const cur = (o && (o.processes || []).find((x: any) => x.id === (pv || o.default_process))) || o?.process
  const setP = (k: string, v: any) => { setO((x: any) => { const id = pv || x.default_process; const procs = (x.processes || []).map((p: any) => p.id === id ? { ...p, [k]: v } : p); const proc = procs.find((p: any) => p.id === x.default_process) || procs[0]; return { ...x, processes: procs, process: proc } }); setDirty(true) }
  const addVariant = () => { const name = prompt('Name of the new process variant (e.g. Derivative product, Accessory, Platform)'); if (!name) return; const id = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''); setO((x: any) => ({ ...x, processes: [...x.processes, { ...JSON.parse(JSON.stringify(cur)), id, name }] })); setPv(id); setDirty(true) }
  const delVariant = () => { if (!pv || pv === o.default_process) return; setO((x: any) => ({ ...x, processes: x.processes.filter((p: any) => p.id !== pv) })); setPv(''); setDirty(true) }
  if (!o) return <div className="empty">{msg || 'Loading organization…'}</div>
  const canEdit = ['admin', 'program_manager'].includes(o.me?.role)
  const teamIds = o.teams.map((t: any) => t.id); const gateIds = (cur.gates || []).map((g: any) => g.id)
  return <div style={{ maxWidth: 1200, margin: '28px auto', padding: '0 20px' }}>
    <div className="row between" style={{ marginBottom: 6 }}><div><div className="row" style={{ gap: 8 }}><Building2 size={18} /><h1 style={{ margin: 0 }}>{o.name}</h1><span className="pill">{o.me?.role}</span></div><div className="muted small">Defined once, inherited by every project. {o.me?.email} · <a href="#" onClick={e => { e.preventDefault(); nav('/') }}>projects</a></div></div>
      <div className="row">{dirty && <span className="pill warn">unsaved</span>}<button className="btn primary" disabled={!canEdit || !dirty} onClick={save}><Save size={14} />Save</button></div></div>
    {!canEdit && <div className="card small" style={{ margin: '8px 0', borderColor: '#f5d78e' }}>You can view the organization; admins and program managers edit it. The first users before any member is listed are admins — add yourself under Members.</div>}
    <div className="sectabs">{TABS.filter(t => !['Roadmap', 'Landscape', 'Single sign-on'].includes(t) || o.me?.role === 'admin').map(t => <button key={t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>{t}</button>)}</div>

    {tab === 'Process' && <div className="stack" style={{ gap: 14 }}>
      <div className="card"><div className="row" style={{ gap: 6, flexWrap: 'wrap', marginBottom: 10, alignItems: 'center' }}><span className="small" style={{ fontWeight: 600 }}>Process variants</span>{o.processes.map((p: any) => <button key={p.id} className="chip" style={(pv || o.default_process) === p.id ? { borderColor: 'var(--accent)', color: 'var(--accent-ink)', background: 'var(--accent-soft)' } : {}} onClick={() => setPv(p.id)}>{p.name || p.id}{p.id === o.default_process ? ' · default' : ''}</button>)}<button className="btn sm" onClick={addVariant}>+ Variant</button>{pv && pv !== o.default_process && <><button className="btn sm" onClick={() => { set('default_process', pv) }}>Make default</button><button className="btn sm" onClick={delVariant}>Delete</button></>}<span className="muted small">A multi-product company keeps several (platform, derivative, accessory…); a project picks one and tailors it.</span></div>
        <div className="row between" style={{ flexWrap: 'wrap', gap: 8 }}><div><h4><GitBranch size={14} style={{ verticalAlign: -2 }} /> {cur.name || 'Product development process'}</h4><div className="muted small">Phases in order, each closed by a gate; deliverables owed per team at each gate. Start from a template, then tailor.</div></div>
        <div className="row" style={{ gap: 6 }}><select className="field" style={{ width: 'auto' }} value="" onChange={e => { const t = tpls?.detail?.[e.target.value]; if (t) { setP('template', e.target.value); setP('name', t.name); setP('phases', t.phases); setP('gates', t.gates); setP('deliverables', t.deliverables) } }}><option value="">Replace with template…</option>{(tpls?.templates || []).map((t: any) => <option key={t.id} value={t.id}>{t.name}</option>)}</select><span className="small">gate spacing</span><input className="field" style={{ width: 70 }} type="number" value={cur.spacing_days} onChange={e => setP('spacing_days', Number(e.target.value))} /><span className="small">days</span></div></div>
        <div className="phases" style={{ marginTop: 10 }}>{(cur.phases || []).slice().sort((a: any, b: any) => a.order - b.order).map((p: any, i: number) => <div key={p.id} className="phase"><div className="ph">{i + 1}. {p.name}<div className="muted small">{p.stage}</div></div><div className="gate"><b>{p.gate}</b></div></div>)}</div></div>
      <Table title="Phases" rows={cur.phases || []} onChange={rows => setP('phases', rows)} idPrefix="PH-" cols={[{ key: 'id', name: 'id' }, { key: 'name', name: 'name' }, { key: 'order', name: 'order', type: 'number' }, { key: 'stage', name: 'ISO 15288 stage', type: 'select', options: ['Concept', 'Development', 'Production', 'Utilization', 'Support', 'Retirement'] }, { key: 'gate', name: 'closed by gate', type: 'select', options: gateIds }, { key: 'description', name: 'description' }]} />
      <Table title="Gates" rows={cur.gates || []} onChange={rows => setP('gates', rows)} idPrefix="G" cols={[{ key: 'id', name: 'id' }, { key: 'name', name: 'name' }, { key: 'exit', name: 'exit criteria', width: 360 }]} />
      <Table title="Deliverables" rows={(cur.deliverables || []).map((d: any) => ({ ...d, check: typeof d.check === 'string' ? d.check : JSON.stringify(d.check || {}) }))} onChange={rows => setP('deliverables', rows.map((r: any) => ({ ...r, check: parseJson(r.check) })))} idPrefix="D-"
        cols={[{ key: 'id', name: 'id' }, { key: 'name', name: 'name', width: 220 }, { key: 'gate', name: 'gate', type: 'select', options: gateIds }, { key: 'team', name: 'team', type: 'select', options: ['', ...teamIds] }, { key: 'team_kind', name: 'every team of kind', type: 'select', options: ['', 'subsystem', 'functional'] }, { key: 'focus', name: 'every team with focus', type: 'select', options: ['', ...o.focus_options] }, { key: 'required', name: 'required', type: 'bool' }, { key: 'check', name: 'check (JSON)', width: 300 }]}
        help={<>Checks the model evaluates: <code>{'{"type":"coverage","key":"requirements_without_tests","max":0}'}</code> · <code>{'{"type":"scope","key":"fmea_complete"}'}</code> (subsystem teams: boundary_items, req_coverage, fmea_complete, tests_passed) · <code>{'{"type":"attachment","roles":["cad"]}'}</code> · <code>{'{"type":"note","kind":"report","status":"final"}'}</code> · <code>{'{"type":"collection","kind":"process_steps","n":1}'}</code> · <code>{'{"type":"tests_passed_share","min":1}'}</code></>} />
    </div>}

    {tab === 'Structure' && <StructureTab o={o} set={set} />}
    {tab === 'Roadmap' && o.me?.role === 'admin' && <RoadmapTab toast={toast} />}
    {tab === 'Single sign-on' && o.me?.role === 'admin' && <SsoTab toast={toast} />}
    {tab === 'Landscape' && o.me?.role === 'admin' && <LandscapeTab toast={toast} />}
    {tab === 'Teams' && <div className="card" style={{ marginBottom: 10 }}><h4>Departments</h4><div className="muted small" style={{ margin: '4px 0 8px' }}>A team's focus places it in a department. Quality does both halves — design quality and manufacturing quality; regulatory compliance and the design studio sit in Engineering; supply chain is sourcing, procurement, industrialization and logistics.</div>
      <div className="grid3" style={{ gap: 10 }}>{Object.entries((o.departments || {}) as Record<string, string[]>).map(([d, fs]) => <div key={d}><b className="small">{d}</b><div className="row" style={{ flexWrap: 'wrap', gap: 4, marginTop: 4 }}>{fs.map(f => <span key={f} className="pill" style={{ fontWeight: 400 }}>{f.replace(/_/g, ' ')}{o.teams.some((t: any) => t.focus === f) ? '' : ' · none'}</span>)}</div></div>)}</div></div>}
    {tab === 'Teams' && <Table title="Team catalog" icon={<Users size={14} />} rows={o.teams} onChange={rows => set('teams', rows)} idPrefix="TM-" cols={[{ key: 'id', name: 'id' }, { key: 'name', name: 'name', width: 200 }, { key: 'kind', name: 'kind', type: 'select', options: ['functional', 'subsystem'] }, { key: 'unit', name: 'unit (org structure)', type: 'select', options: ['', ...(o.structure || []).map((u: any) => u.id)] }, { key: 'focus', name: 'view override (built-in)', type: 'select', options: ['', ...o.focus_options] }, { key: 'discipline', name: 'discipline' }, { key: 'lead', name: 'lead (email)' }, { key: 'parts', name: 'scope root parts (subsystem; per project)', type: 'list' }]}
      help="Subsystem teams are product-specific (wash system, brew performance, BMS, drive). Define them here with the names the company uses; their scope (root parts, logical components, MoEs) is set per project, or proposed by the agent from the architecture." />}

    {tab === 'Members' && <Table title="Members" icon={<UserPlus size={14} />} rows={o.members} onChange={rows => set('members', rows)} idPrefix="" idKey="email" cols={[{ key: 'email', name: 'email', width: 220 }, { key: 'name', name: 'name' }, { key: 'role', name: 'role', type: 'select', options: o.roles }, { key: 'teams', name: 'teams', type: 'list' }, { key: 'title', name: 'title' }]}
      help="Roles: admin (everything), program_manager (process, gates, deliverables), engineer (edit records, approve patches of own team), reviewer (approve only), viewer. Team membership drives 'My team' and reviewer routing in every project. People provisioned by SSO or SCIM (Single sign-on tab) are added here with the default role; set their teams here." />}

    {tab === 'Tools' && <div className="card"><h4><Plug size={14} style={{ verticalAlign: -2 }} /> Tools</h4><div className="muted small" style={{ marginBottom: 10 }}>Launch apps are built on the kernel; integrations are drivers to tools that already do a deep job. Enabled apps appear in every project's navigation.</div>
      {o.integration_coverage && <div style={{ marginBottom: 14 }}><div className="small" style={{ fontWeight: 600, marginBottom: 6 }}>Integration coverage by category</div>
        <div className="muted small" style={{ marginBottom: 6 }}>How Launch connects: standard (one open format covers every tool that speaks it), MCP (the tool's agent server, or Launch's), native adapter, copilot brief, built in (Launch does the job from the model), or one-way import.</div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 6 }}>{o.integration_coverage.map((c: any) => <div key={c.category} className="card" style={{ padding: '6px 8px' }}>
          <div className="row between"><b className="small">{c.category}</b><span className="pill" style={{ fontSize: 10, background: c.status === 'covered' ? 'var(--ok-bg, #e6f4ea)' : c.status === 'planned' ? 'var(--warn-bg, #fff4e0)' : undefined }}>{c.status}</span></div>
          {c.live.map((t: any) => <div key={t.id} className="small muted">{t.via}: {t.name.split(' (')[0].split(' ←')[0]}</div>)}
          {c.planned.map((t: any) => <div key={t.id} className="small muted" style={{ fontStyle: 'italic' }}>planned, {t.via}: {t.name.split(' (')[0].split(' ←')[0]}</div>)}</div>)}</div></div>}
      {[['app', 'Launch apps'], ['dfx', 'Design for X guideline sets'], ['integration', 'Integrations']].map(([kind, label]) => <div key={kind} style={{ marginBottom: 14 }}><div className="small" style={{ fontWeight: 600, marginBottom: 6 }}>{label}</div><div className="stack" style={{ gap: 6 }}>{o.tool_catalog.filter((t: any) => t.kind === kind).map((t: any) => { const cur = o.tools.find((x: any) => x.id === t.id) || { id: t.id, enabled: t.default, config: t.config || {} }
        return <div key={t.id} className="row" style={{ gap: 10, alignItems: 'flex-start', padding: '6px 8px', border: '1px solid var(--line)', borderRadius: 9 }}><input type="checkbox" checked={!!cur.enabled} disabled={t.status === 'planned'} onChange={e => set('tools', [...o.tools.filter((x: any) => x.id !== t.id), { ...cur, enabled: e.target.checked }])} /><div style={{ flex: 1 }}><div className="row" style={{ gap: 6 }}><b className="small">{t.name}</b>{t.via && <span className="pill" style={{ fontSize: 10 }}>{t.via}</span>}{t.category && <span className="muted small">{t.category}</span>}{t.status === 'planned' && <span className="pill" style={{ fontSize: 10 }}>planned</span>}</div>
          {cur.enabled && t.config && <div className="row" style={{ gap: 6, marginTop: 4, flexWrap: 'wrap' }}>{Object.keys(t.config).map(k => <label key={k} className="row small" style={{ gap: 4 }}>{k}<input className="field" style={{ width: 220 }} type={k === 'token' ? 'password' : 'text'} value={cur.config?.[k] || ''} onChange={e => set('tools', [...o.tools.filter((x: any) => x.id !== t.id), { ...cur, config: { ...cur.config, [k]: e.target.value } }])} /></label>)}</div>}</div></div> })}</div></div>)}</div>}

    {tab === 'Policy' && <div className="card"><h4><Shield size={14} style={{ verticalAlign: -2 }} /> Harness policy defaults</h4><div className="muted small" style={{ marginBottom: 8 }}>Applied to new projects; each project can tighten or loosen it on its Agent harness page.</div>
      <div className="small" style={{ fontWeight: 600 }}>Agents may apply on their own (kinds)</div><input className="field" value={(o.policy.auto_apply_kinds || []).join(', ')} onChange={e => set('policy', { ...o.policy, auto_apply_kinds: e.target.value.split(/[,\s]+/).filter(Boolean) })} />
      <div className="small" style={{ fontWeight: 600, marginTop: 10 }}>Always needs a reviewer (kinds)</div><input className="field" value={(o.policy.require_review_kinds || []).join(', ')} onChange={e => set('policy', { ...o.policy, require_review_kinds: e.target.value.split(/[,\s]+/).filter(Boolean) })} /></div>}

    <div className="card" style={{ marginTop: 16 }}><h4>Apply to a project</h4><div className="muted small" style={{ marginBottom: 8 }}>New projects inherit the organization automatically. Re-apply to an existing project as one reviewable patch (teams gain members; process phases, gates and deliverables are added or updated; existing gate dates are kept).</div>
      <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>{ps.map(p => <button key={p.id} className="chip" onClick={async () => { try { const r = await api.post(`/org/apply/${p.id}`, { apply: true }); toast(r.patch_id ? `Applied to ${p.name} — ${r.patch_id}` : 'Nothing to apply') } catch (e: any) { toast(e.message) } }}>{p.name}</button>)}</div></div>
    {msg && <div className="toast">{msg}</div>}
  </div>
}
function parseJson(s: any) { if (typeof s !== 'string') return s || {}; try { return JSON.parse(s || '{}') } catch { return {} } }

// A small editable table for org config (no patches — the org is a document, saved as a whole).
function Table({ title, icon, rows, onChange, cols, idPrefix, idKey = 'id', help }: { title: string; icon?: any; rows: any[]; onChange: (rows: any[]) => void; cols: Col[]; idPrefix: string; idKey?: string; help?: any }) {
  const upd = (i: number, k: string, v: any) => { const n = rows.map((r, j) => j === i ? { ...r, [k]: v } : r); onChange(n) }
  const add = () => onChange([...rows, Object.fromEntries(cols.map(c => [c.key, c.type === 'list' ? [] : c.type === 'bool' ? true : c.type === 'number' ? rows.length + 1 : c.key === idKey ? `${idPrefix}${String(rows.length + 1).padStart(2, '0')}` : '']))])
  const del = (i: number) => onChange(rows.filter((_, j) => j !== i))
  const sorted = useMemo(() => rows, [rows])
  return <div className="card"><div className="row between"><h4>{icon} {title} <span className="pill">{rows.length}</span></h4><button className="btn sm" onClick={add}>+ Row</button></div>
    <div className="tablewrap" style={{ maxHeight: 420 }}><table className="dt"><thead><tr><th style={{ width: 28 }} />{cols.map(c => <th key={c.key} style={c.width ? { minWidth: c.width } : {}}>{c.name}</th>)}</tr></thead><tbody>
      {sorted.map((r, i) => <tr key={i}><td className="rowtool" style={{ cursor: 'pointer', color: 'var(--ink-3)' }} onClick={() => del(i)} title="remove">✕</td>{cols.map(c => <td key={c.key}>
        {c.type === 'select' ? <select className="field" style={{ padding: '3px 6px' }} value={r[c.key] ?? ''} onChange={e => upd(i, c.key, e.target.value || (c.key === 'team' ? null : ''))}>{(c.options || []).map(x => <option key={x} value={x}>{x || '—'}</option>)}</select>
          : c.type === 'bool' ? <input type="checkbox" checked={r[c.key] !== false} onChange={e => upd(i, c.key, e.target.checked)} />
            : c.type === 'number' ? <input className="field" style={{ padding: '3px 6px', width: 70 }} type="number" value={r[c.key] ?? ''} onChange={e => upd(i, c.key, Number(e.target.value))} />
              : c.type === 'list' ? <input className="field" style={{ padding: '3px 6px' }} value={(r[c.key] || []).join(', ')} onChange={e => upd(i, c.key, e.target.value.split(/[,;]\s*/).filter(Boolean))} />
                : <input className="field" style={{ padding: '3px 6px' }} value={r[c.key] ?? ''} onChange={e => upd(i, c.key, e.target.value)} />}</td>)}</tr>)}
      {!rows.length && <tr><td colSpan={cols.length + 1} className="muted" style={{ padding: 14 }}>Empty — add a row.</td></tr>}</tbody></table></div>
    {help && <div className="muted small" style={{ marginTop: 6 }}>{help}</div>}</div>
}


// The organization's own structure: a tree of units (department → sub-function → …). Each unit may adopt a built-in view
// (the cross-cutting workspace derived from the graph); teams point at a unit and inherit the nearest view above them.
function StructureTab({ o, set }: { o: any; set: (k: string, v: any) => void }) {
  const units: any[] = o.structure || []
  const kids = (id: string | null) => units.filter(u => (u.parent || null) === id)
  const [sel, setSel] = useState<string | null>(null)
  const upd = (id: string, patch: any) => set('structure', units.map(u => u.id === id ? { ...u, ...patch } : u))
  const add = (parent: string | null) => { const base = (parent ? parent + '-' : 'U-') + 'NEW'; let id = base, n = 1; while (units.some(u => u.id === id)) id = base + (++n); set('structure', [...units, { id, name: 'New unit', parent, view: '', description: '' }]); setSel(id) }
  const del = (id: string) => { const drop = new Set<string>(); const walk = (x: string) => { drop.add(x); kids(x).forEach(k => walk(k.id)) }; walk(id); set('structure', units.filter(u => !drop.has(u.id))); setSel(null) }
  const teamsOf = (id: string) => (o.teams || []).filter((t: any) => t.unit === id)
  const Node = ({ u, depth }: { u: any; depth: number }) => <div>
    <div className={'row between' + (sel === u.id ? ' sel' : '')} style={{ padding: '5px 8px', paddingLeft: 8 + depth * 18, borderRadius: 8, background: sel === u.id ? 'var(--surface-3)' : undefined, cursor: 'pointer' }} onClick={() => setSel(u.id)}>
      <span className="row" style={{ gap: 8 }}><b style={{ fontWeight: depth ? 500 : 600 }}>{u.name}</b>{u.view && <span className="pill" style={{ fontWeight: 400 }}>view: {u.view.replace(/_/g, ' ')}</span>}{teamsOf(u.id).length > 0 && <span className="muted small">{teamsOf(u.id).map((t: any) => t.name).join(', ')}</span>}</span>
      <span className="row" style={{ gap: 4 }} onClick={e => e.stopPropagation()}><button className="btn ghost sm" onClick={() => add(u.id)}>+ sub-unit</button>{!u.fixed && <button className="btn ghost sm" onClick={() => del(u.id)} style={{ color: 'var(--bad)' }}>remove</button>}{u.fixed && <span className="muted small">fixed</span>}</span></div>
    {kids(u.id).map(k => <Node key={k.id} u={k} depth={depth + 1} />)}</div>
  const cur = units.find(u => u.id === sel)
  return <div className="grid2" style={{ gap: 14, alignItems: 'start' }}>
    <div className="card"><div className="row between"><h4>Organization structure</h4></div>
      <div className="muted small" style={{ margin: '4px 0 10px' }}>The eight departments are fixed by the platform — each has its own tab with its artifacts. Everything under them is yours: add, rename and nest sub-units (Engineering → Thermal → CAE…) and place teams in them. A unit may adopt a built-in view — the workspace Launch derives from the model for that function; teams inherit the nearest view above them.</div>
      {kids(null).map(u => <Node key={u.id} u={u} depth={0} />)}{!units.length && <div className="empty">No structure yet — add a department.</div>}</div>
    <div className="card">{cur ? <div className="stack" style={{ gap: 8 }}><h4>Unit</h4>
      <label className="small muted">id</label><input className="field" value={cur.id} readOnly />
      <label className="small muted">name</label><input className="field" value={cur.name} readOnly={!!cur.fixed} onChange={e => upd(cur.id, { name: e.target.value })} />
      <label className="small muted">parent</label>{cur.fixed ? <input className="field" value="— fixed department" readOnly /> : <select className="field" value={cur.parent || ''} onChange={e => upd(cur.id, { parent: e.target.value || null })}>{units.filter(u => u.id !== cur.id).map(u => <option key={u.id} value={u.id}>{u.name} ({u.id})</option>)}</select>}
      <label className="small muted">built-in view (what Launch derives for this unit)</label><select className="field" value={cur.view || ''} onChange={e => upd(cur.id, { view: e.target.value })}><option value="">— none / inherit from parent</option>{(o.views || o.focus_options || []).map((v: string) => <option key={v} value={v}>{v.replace(/_/g, ' ')}</option>)}</select>
      <label className="small muted">description</label><textarea className="field" rows={3} value={cur.description || ''} onChange={e => upd(cur.id, { description: e.target.value })} />
      <div className="small muted">Teams in this unit: {teamsOf(cur.id).map((t: any) => t.name).join(', ') || '— assign under Teams'}</div></div> : <div className="muted small">Select a unit to edit it. Built-in views: {(o.views || []).length}.</div>}</div>
  </div>
}


// Platform roadmap — the admin's backlog for Launch itself, seeded with what the build sessions parked. Grouped by horizon,
// edited inline, saved as a whole. Separate from the organization record (its own file, its own save).
function SsoTab({ toast }: { toast: (m: string) => void }) {
  const [d, setD] = useState<any>(null); const [f, setF] = useState<any>({ name: 'Okta', issuer: '', client_id: '', client_secret: '', domains: '', enforce: false, jit: true, default_role: 'engineer' }); const [tok, setTok] = useState(''); const [err, setErr] = useState('')
  const load = () => api.get('/admin/identity').then(setD).catch(e => setErr(e.message)); useEffect(() => { load() }, [])
  if (!d) return <div className="empty">{err || 'Loading…'}</div>
  const edit = (i: any) => setF({ ...i, domains: (i.domains || []).join(', ') })
  const save = () => api.post('/admin/identity/idp', { ...f, domains: String(f.domains).split(/[ ,]+/).filter(Boolean) }).then(() => { toast('Identity provider saved'); load() }).catch(e => setErr(e.message))
  const inp = (k: string, ph = '', type = 'text') => <input className="field" type={type} value={f[k] ?? ''} placeholder={ph} onChange={e => setF({ ...f, [k]: e.target.value })} />
  const copy = (t: string) => { navigator.clipboard?.writeText(t).catch(() => { }); toast('Copied') }
  return <div className="stack" style={{ gap: 14 }}>
    <div className="card"><h4><Shield size={14} style={{ verticalAlign: -2 }} /> Identity providers (OpenID Connect)</h4>
      <div className="muted small" style={{ margin: '4px 0 10px' }}>Okta, Microsoft Entra ID, Google Workspace, Auth0, OneLogin, Ping or Keycloak. Create an OIDC web app there with this sign-in redirect URI, then paste its issuer, client id and secret here. People in the listed domains are sent to it from the sign-in page.</div>
      <div className="row" style={{ gap: 6, marginBottom: 10 }}><code className="small">{d.redirect_uri}</code><button className="btn" onClick={() => copy(d.redirect_uri)}>Copy</button></div>
      {d.idps.map((i: any) => <div key={i.id} className="row between card" style={{ padding: '6px 10px', marginBottom: 6 }}><div><b>{i.name}</b> <span className="muted small">{i.issuer} · {i.domains.join(', ')}</span> {i.enforce && <span className="pill">required</span>} {i.jit && <span className="pill">creates people on first sign-in</span>}</div>
        <div className="row" style={{ gap: 6 }}><button className="btn" onClick={() => edit(i)}>Edit</button><button className="btn" onClick={() => api.del('/admin/identity/idp/' + i.id).then(load)}>Remove</button></div></div>)}
      <div className="grid3" style={{ gap: 8, marginTop: 8 }}>
        <label className="small">Name{inp('name', 'Okta')}</label><label className="small">Issuer URL{inp('issuer', 'https://acme.okta.com')}</label><label className="small">Email domains{inp('domains', 'acme.com, acme.co.uk')}</label>
        <label className="small">Client id{inp('client_id')}</label><label className="small">Client secret{inp('client_secret', '', 'password')}</label>
        <label className="small">Role for new people<select className="field" value={f.default_role} onChange={e => setF({ ...f, default_role: e.target.value })}>{['viewer', 'reviewer', 'engineer', 'program_manager', 'admin'].map(r => <option key={r}>{r}</option>)}</select></label></div>
      <div className="row" style={{ gap: 14, margin: '10px 0' }}><label className="small"><input type="checkbox" checked={!!f.enforce} onChange={e => setF({ ...f, enforce: e.target.checked })} /> Require SSO for these domains (no invite-code sign-in)</label>
        <label className="small"><input type="checkbox" checked={f.jit !== false} onChange={e => setF({ ...f, jit: e.target.checked })} /> Create people on first sign-in (off: only people provisioned by SCIM)</label></div>
      <button className="btn primary" onClick={save}>Save identity provider</button>{err && <span style={{ color: 'var(--bad)', marginLeft: 10 }}>{err}</span>}</div>
    <div className="card"><h4>User provisioning (SCIM 2.0)</h4>
      <div className="muted small" style={{ margin: '4px 0 10px' }}>Your identity provider adds, updates and deactivates people in Launch. Deactivated people are signed out at once. New people join Members with the role above; set teams there.</div>
      <div className="row" style={{ gap: 6, marginBottom: 8 }}><span className="small">Base URL</span><code className="small">{d.scim_base}</code><button className="btn" onClick={() => copy(d.scim_base)}>Copy</button>
        <button className="btn" onClick={() => api.post('/admin/identity/scim_token', { label: 'idp' }).then(r => { setTok(r.token); load() })}>New token</button></div>
      {tok && <div className="card small" style={{ borderColor: '#f5d78e', marginBottom: 8 }}>Shown once: <code>{tok}</code> <button className="btn" onClick={() => copy(tok)}>Copy</button></div>}
      {d.scim_tokens.map((t: any) => <div key={t.id} className="row between small" style={{ padding: '3px 0' }}><span>token {t.id} · created {new Date(t.created * 1000).toLocaleDateString()} · {t.last_used ? 'last used ' + new Date(t.last_used * 1000).toLocaleString() : 'never used'}</span><button className="btn" onClick={() => api.del('/admin/identity/scim_token/' + t.id).then(load)}>Revoke</button></div>)}</div>
    <div className="card"><h4>Directory</h4><div className="muted small" style={{ marginBottom: 6 }}>Everyone who has signed in or been provisioned. Turn access off here if you do not use SCIM.</div>
      <table className="tbl small"><thead><tr><th>email</th><th>name</th><th>source</th><th>last sign-in</th><th>access</th></tr></thead><tbody>{d.users.map((u: any) => <tr key={u.id}><td>{u.email}</td><td>{u.name}</td><td>{u.source}</td><td>{u.last_login ? new Date(u.last_login * 1000).toLocaleString() : ''}</td>
        <td><button className="btn" onClick={() => api.post('/admin/identity/user', { email: u.email, active: !u.active }).then(load).catch(e => toast(e.message))}>{u.active ? 'Active · turn off' : 'Off · turn on'}</button></td></tr>)}</tbody></table></div>
  </div>
}

function RoadmapTab({ toast }: { toast: (m: string) => void }) {
  const [d, setD] = useState<any>(null); const [dirty, setDirty] = useState(false); const [sel, setSel] = useState<string | null>(null); const [showDone, setShowDone] = useState(false)
  useEffect(() => { api.get('/roadmap').then(setD).catch(e => toast(e.message)) }, [])
  if (!d) return <div className="empty">Loading roadmap…</div>
  const items: any[] = d.items || []
  const setItems = (n: any[]) => { setD({ ...d, items: n }); setDirty(true) }
  const upd = (id: string, patch: any) => setItems(items.map(i => i.id === id ? { ...i, ...patch } : i))
  const add = (horizon: string) => { let n = items.length + 1, id = `RM-${String(n).padStart(2, '0')}`; while (items.some(i => i.id === id)) id = `RM-${String(++n).padStart(2, '0')}`; setItems([...items, { id, title: 'New item', area: 'platform', horizon, status: 'idea', priority: 3, notes: '', source: 'manual', created: new Date().toISOString().slice(0, 10) }]); setSel(id) }
  const del = (id: string) => { setItems(items.filter(i => i.id !== id)); if (sel === id) setSel(null) }
  const save = async () => { try { const r = await api.post('/roadmap', { items }); setD(r); setDirty(false); toast('Roadmap saved') } catch (e: any) { toast(e.message) } }
  const order = (h: string) => d.horizons.indexOf(h)
  const vis = items.filter(i => showDone || !['done', 'dropped'].includes(i.status)).sort((a, b) => order(a.horizon) - order(b.horizon) || (a.priority ?? 9) - (b.priority ?? 9) || a.id.localeCompare(b.id))
  const cur = items.find(i => i.id === sel)
  const counts = Object.fromEntries(d.horizons.map((h: string) => [h, items.filter(i => i.horizon === h && !['done', 'dropped'].includes(i.status)).length]))
  const statusPill = (s: string) => s === 'in progress' ? 'pill accent' : s === 'decision needed' ? 'pill warn' : s === 'done' ? 'pill good' : s === 'dropped' ? 'pill' : 'pill'
  return <div className="stack" style={{ gap: 12 }}>
    <div className="row between" style={{ flexWrap: 'wrap', gap: 8 }}><div><h4><Map size={14} style={{ verticalAlign: -2 }} /> Platform roadmap</h4><div className="muted small">What Launch itself should do next — not product work (that lives in the projects). {d.horizons.map((h: string) => `${h}: ${counts[h]}`).join(' · ')}{d.updated ? ` · last saved ${d.updated} by ${d.updated_by}` : d.seeded ? ` · seeded ${d.seeded}` : ''}</div></div>
      <div className="row" style={{ gap: 6 }}><label className="small row" style={{ gap: 4 }}><input type="checkbox" checked={showDone} onChange={e => setShowDone(e.target.checked)} />show done / dropped</label>{dirty && <span className="pill warn">unsaved</span>}<button className="btn primary" disabled={!dirty} onClick={save}><Save size={14} />Save roadmap</button></div></div>
    <div className="row" style={{ gap: 14, alignItems: 'flex-start', flexWrap: 'wrap' }}>
      <div className="card" style={{ padding: 0, overflow: 'auto', flex: '1 1 640px', minWidth: 0 }}><table className="dt"><thead><tr><th style={{ width: 60 }}>id</th><th>Item</th><th>Area</th><th>Status</th><th style={{ width: 40 }}>Pri</th><th /></tr></thead><tbody>
        {d.horizons.flatMap((h: string) => [<tr key={'h:' + h} style={{ background: 'var(--surface-2)' }}><td colSpan={6}><span className="row between"><b className="small" style={{ textTransform: 'uppercase', letterSpacing: 1 }}>{h}</b><button className="btn sm" onClick={() => add(h)}>+ Item</button></span></td></tr>,
          ...vis.filter(i => i.horizon === h).map(i => <tr key={i.id} className="clickable" style={sel === i.id ? { background: 'var(--surface-3)' } : ['done', 'dropped'].includes(i.status) ? { opacity: 0.6 } : {}} onClick={() => setSel(i.id)}><td className="mono small muted" style={{ whiteSpace: 'nowrap' }}>{i.id}</td><td><b>{i.title}</b>{i.notes && sel !== i.id && <div className="muted small" style={{ maxWidth: 520, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{i.notes}</div>}</td><td className="small">{i.area}</td><td><span className={statusPill(i.status)}>{i.status}</span></td><td className="num">{i.priority}</td><td className="rowtool" style={{ cursor: 'pointer', color: 'var(--ink-3)' }} onClick={e => { e.stopPropagation(); del(i.id) }} title="remove">✕</td></tr>)])}</tbody></table></div>
      {cur && <div className="card" style={{ flex: '0 1 360px', minWidth: 280 }}><div className="row between"><h4 style={{ margin: 0 }}>{cur.id}</h4><span className="muted small">{cur.created}</span></div>
        <div className="stack" style={{ gap: 8, marginTop: 10 }}>
          <label className="small">Title<input className="field" value={cur.title} onChange={e => upd(cur.id, { title: e.target.value })} /></label>
          <div className="row" style={{ gap: 8 }}><label className="small" style={{ flex: 1 }}>Horizon<select className="field" value={cur.horizon} onChange={e => upd(cur.id, { horizon: e.target.value })}>{d.horizons.map((h: string) => <option key={h}>{h}</option>)}</select></label>
            <label className="small" style={{ flex: 1 }}>Status<select className="field" value={cur.status} onChange={e => upd(cur.id, { status: e.target.value })}>{d.statuses.map((x: string) => <option key={x}>{x}</option>)}</select></label></div>
          <div className="row" style={{ gap: 8 }}><label className="small" style={{ flex: 1 }}>Area<select className="field" value={cur.area} onChange={e => upd(cur.id, { area: e.target.value })}>{d.areas.map((x: string) => <option key={x}>{x}</option>)}</select></label>
            <label className="small" style={{ width: 80 }}>Priority<input className="field" type="number" min={1} max={5} value={cur.priority ?? ''} onChange={e => upd(cur.id, { priority: Number(e.target.value) })} /></label></div>
          <div className="row" style={{ gap: 8 }}><label className="small" style={{ flex: 1 }}>Owner<input className="field" value={cur.owner || ''} onChange={e => upd(cur.id, { owner: e.target.value })} /></label><label className="small" style={{ flex: 1 }}>Due<input className="field" type="date" value={cur.due || ''} onChange={e => upd(cur.id, { due: e.target.value })} /></label></div>
          <label className="small">Notes<textarea className="field" rows={6} value={cur.notes || ''} onChange={e => upd(cur.id, { notes: e.target.value })} /></label>
          <label className="small">Source<input className="field" value={cur.source || ''} onChange={e => upd(cur.id, { source: e.target.value })} /></label>
        </div></div>}
    </div>
  </div>
}

// Market landscape: every company, paper, person and event reviewed while building Launch, with the stance we take and the
// roadmap items it produced. Edited inline, saved as a whole (own file, like the roadmap).
function LandscapeTab({ toast }: { toast: (m: string) => void }) {
  const [d, setD] = useState<any>(null); const [dirty, setDirty] = useState(false); const [sel, setSel] = useState<string | null>(null); const [q, setQ] = useState(''); const [cat, setCat] = useState('')
  useEffect(() => { api.get('/landscape').then(setD).catch(e => toast(e.message)) }, [])
  if (!d) return <div className="empty">Loading landscape…</div>
  const items: any[] = d.items || []
  const setItems = (n: any[]) => { setD({ ...d, items: n }); setDirty(true) }
  const upd = (id: string, patch: any) => setItems(items.map(i => i.id === id ? { ...i, ...patch } : i))
  const today = new Date().toISOString().slice(0, 10)
  const add = () => { let n = items.length + 1, id = `LS-${String(n).padStart(2, '0')}`; while (items.some(i => i.id === id)) id = `LS-${String(++n).padStart(2, '0')}`; setItems([...items, { id, name: 'New entry', url: '', category: 'adjacent', stance: 'watch', what: '', relevance: '', roadmap: [], first_seen: today, last_seen: today, sources: [] }]); setSel(id) }
  const del = (id: string) => { setItems(items.filter(i => i.id !== id)); if (sel === id) setSel(null) }
  const save = async () => { try { const r = await api.post('/landscape', { items }); setD(r); setDirty(false); toast('Landscape saved') } catch (e: any) { toast(e.message) } }
  const ql = q.toLowerCase()
  const vis = items.filter(i => (!cat || i.category === cat) && (!ql || [i.name, i.what, i.relevance, (i.roadmap || []).join(' ')].join(' ').toLowerCase().includes(ql)))
    .sort((a, b) => String(b.last_seen || '').localeCompare(String(a.last_seen || '')) || a.id.localeCompare(b.id))
  const cur = items.find(i => i.id === sel)
  const pill = (s: string) => s === 'compete' ? 'pill warn' : s === 'partner' || s === 'integrate' ? 'pill good' : s === 'learn' ? 'pill accent' : 'pill'
  const list = (v: any) => Array.isArray(v) ? v.join(', ') : (v || '')
  const split = (v: string) => v.split(',').map(x => x.trim()).filter(Boolean)
  return <div className="stack" style={{ gap: 12 }}>
    <div className="row between" style={{ flexWrap: 'wrap', gap: 8 }}><div><h4>Market landscape</h4><div className="muted small">Companies, research, people and events reviewed while building Launch: what they do, why it matters, our stance and the roadmap items they produced. {items.length} entries{d.updated ? ` · last saved ${d.updated} by ${d.updated_by}` : ''}</div></div>
      <div className="row" style={{ gap: 6, flexWrap: 'wrap', alignItems: 'center' }}><input className="field" placeholder="Search name, notes, RM-…" value={q} onChange={e => setQ(e.target.value)} style={{ width: 220 }} />
        <select className="field" style={{ width: 180 }} value={cat} onChange={e => setCat(e.target.value)}><option value="">All categories</option>{d.categories.map((c: string) => <option key={c}>{c}</option>)}</select>
        <button className="btn sm" onClick={add}>+ Entry</button>{dirty && <span className="pill warn">unsaved</span>}<button className="btn primary" disabled={!dirty} onClick={save}><Save size={14} />Save</button></div></div>
    <div className="row" style={{ gap: 14, alignItems: 'flex-start', flexWrap: 'wrap' }}>
      <div className="card" style={{ padding: 0, overflow: 'auto', flex: '1 1 640px', minWidth: 0 }}><table className="dt"><thead><tr><th style={{ width: 56 }}>id</th><th>Name</th><th>Category</th><th>Stance</th><th>Roadmap</th><th style={{ width: 86 }}>Last seen</th><th /></tr></thead><tbody>
        {vis.map(i => <tr key={i.id} className="clickable" style={sel === i.id ? { background: 'var(--surface-3)' } : {}} onClick={() => setSel(i.id)}><td className="mono small muted" style={{ whiteSpace: 'nowrap' }}>{i.id}</td>
          <td><b>{i.name}</b>{sel !== i.id && i.relevance && <div className="muted small" style={{ maxWidth: 460, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{i.relevance}</div>}</td>
          <td className="small">{i.category}</td><td><span className={pill(i.stance)}>{i.stance}</span></td><td className="mono small" style={{ maxWidth: 130 }}>{(i.roadmap || []).map((r: string) => <span key={r} style={{ whiteSpace: 'nowrap', marginRight: 6, display: 'inline-block' }}>{r}</span>)}</td><td className="small" style={{ whiteSpace: 'nowrap' }}>{i.last_seen}</td>
          <td className="rowtool" style={{ cursor: 'pointer', color: 'var(--ink-3)' }} onClick={e => { e.stopPropagation(); del(i.id) }} title="remove">✕</td></tr>)}</tbody></table></div>
      {cur && <div className="card" style={{ flex: '0 1 380px', minWidth: 280 }}><div className="row between"><h4 style={{ margin: 0 }}>{cur.id}</h4>{cur.url && <a className="small" href={cur.url} target="_blank" rel="noreferrer">open site</a>}</div>
        <div className="stack" style={{ gap: 8, marginTop: 10 }}>
          <label className="small">Name<input className="field" value={cur.name} onChange={e => upd(cur.id, { name: e.target.value })} /></label>
          <label className="small">URL<input className="field" value={cur.url || ''} onChange={e => upd(cur.id, { url: e.target.value })} /></label>
          <div className="row" style={{ gap: 8 }}><label className="small" style={{ flex: 1 }}>Category<select className="field" value={cur.category} onChange={e => upd(cur.id, { category: e.target.value })}>{d.categories.map((x: string) => <option key={x}>{x}</option>)}</select></label>
            <label className="small" style={{ flex: 1 }}>Stance<select className="field" value={cur.stance} onChange={e => upd(cur.id, { stance: e.target.value })}>{d.stances.map((x: string) => <option key={x}>{x}</option>)}</select></label></div>
          <label className="small">What it is<textarea className="field" rows={5} value={cur.what || ''} onChange={e => upd(cur.id, { what: e.target.value })} /></label>
          <label className="small">Why it matters to Launch<textarea className="field" rows={4} value={cur.relevance || ''} onChange={e => upd(cur.id, { relevance: e.target.value })} /></label>
          <label className="small">Roadmap items<input className="field" value={list(cur.roadmap)} onChange={e => upd(cur.id, { roadmap: split(e.target.value) })} /></label>
          <div className="row" style={{ gap: 8 }}><label className="small" style={{ flex: 1 }}>First seen<input className="field" type="date" value={cur.first_seen || ''} onChange={e => upd(cur.id, { first_seen: e.target.value })} /></label><label className="small" style={{ flex: 1 }}>Last seen<input className="field" type="date" value={cur.last_seen || ''} onChange={e => upd(cur.id, { last_seen: e.target.value })} /></label></div>
          <label className="small">Sources<input className="field" value={list(cur.sources)} onChange={e => upd(cur.id, { sources: split(e.target.value) })} /></label>
          <label className="small">Notes<textarea className="field" rows={3} value={cur.notes || ''} onChange={e => upd(cur.id, { notes: e.target.value })} /></label>
        </div></div>}
    </div>
  </div>
}
