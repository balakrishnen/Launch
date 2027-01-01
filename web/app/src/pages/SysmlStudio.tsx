// SysML v2 studio: text and diagrams on one model, checked as you type against the standard library, with
// requirement constraints evaluated on real values, and a two-way sync with the Launch digital thread.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, FilePlus, Info, RefreshCw, Save, ShieldAlert, Trash2, Wand2 } from 'lucide-react'
import { useProject } from '../state'
import { P } from '../api'
import { makeEditor, type Editor, type Sym } from '../sysml/editor'
import { Diagram, type ViewData } from '../sysml/Diagram'
import { SequenceView, GridView, BrowserView, GeometryView } from '../sysml/MoreViews'

type Diag = { severity: string; message: string; file: string; line: number; col: number; endLine: number; endCol: number; code: string }
type Analysis = { summary: any; diagnostics: Diag[]; outline: any[]; candidates: Record<string, { id: string; name: string; kind: string }[]>; requirements: any[]; symbols: Sym[]; launch: Record<string, any> }
const SEV_ICON: Record<string, any> = { error: <ShieldAlert size={12} color="var(--bad)" />, warning: <AlertTriangle size={12} color="var(--warn)" />, info: <Info size={12} color="var(--ink-3)" /> }
const ST: Record<string, string> = { met: 'good', violated: 'bad', unknown: 'warn' }
const PALETTE = [['part def', 'Part definition'], ['part', 'Part'], ['port def', 'Port definition'], ['port', 'Port'], ['attribute', 'Attribute with value'], ['item def', 'Item definition'],
  ['requirement', 'Requirement with constraint'], ['satisfy', 'Satisfy'], ['connection', 'Connect ports'], ['action def', 'Action definition'], ['action', 'Action'],
  ['state def', 'State machine'], ['state', 'State'], ['use case def', 'Use case'], ['constraint def', 'Constraint'], ['verification def', 'Verification case'], ['package', 'Package']]

export function SysmlStudio() {
  const { pid, send } = useProject()
  const [files, setFiles] = useState<string[] | null>(null)
  const [active, setActive] = useState<string>('')
  const buffers = useRef<Record<string, string>>({})
  const saved = useRef<Record<string, string>>({})
  const [dirty, setDirty] = useState<Set<string>>(new Set())
  const [an, setAn] = useState<Analysis | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  type V = 'general' | 'interconnection' | 'action' | 'state' | 'sequence' | 'grid' | 'browser' | 'geometry' | 'requirements'
  const [view, setView] = useState<V>('general')
  const [gridKind, setGridKind] = useState('satisfy')
  const [root, setRoot] = useState<Record<string, string>>({})
  const [vd, setVd] = useState<ViewData | null>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [tab, setTab] = useState<'problems' | 'requirements' | 'sync'>('problems')
  const [cursor, setCursor] = useState('Ln 1, Col 1')
  const [modal, setModal] = useState<any>(null)
  const [sync, setSync] = useState<any>(null)
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const [mode, setMode] = useState<'split' | 'text' | 'diagram'>('split')
  const [whole, setWhole] = useState(false)
  const [values, setValues] = useState(false)
  const [focus, setFocus] = useState(true)
  const [showAll, setShowAll] = useState(false)
  const edRef = useRef<Editor | null>(null)
  const host = useRef<HTMLDivElement>(null)
  const timer = useRef<any>(null)
  const anRef = useRef<Analysis | null>(null); anRef.current = an

  const overrides = () => { const o: Record<string, string> = {}; for (const f of dirty) o[f] = buffers.current[f]; if (active && buffers.current[active] !== saved.current[active]) o[active] = buffers.current[active]; return o }
  const loadFiles = useCallback(async () => {
    const r: any = await P(pid).get('/sysml')
    const names = r.files.map((f: any) => f.name)
    for (const n of names) if (!(n in saved.current)) { const t: any = await P(pid).get(`/sysml/file?name=${encodeURIComponent(n)}`); saved.current[n] = t.text; buffers.current[n] = t.text }
    setFiles(names)
    setActive(a => a && names.includes(a) ? a : names[0] || '')
  }, [pid])
  useEffect(() => { loadFiles().catch(e => setErr(e.message)) }, [loadFiles])

  const analyse = useCallback(async () => {
    setBusy(true)
    try { const r: Analysis = await P(pid).post('/sysml/analyze', { files: overrides() }); setAn(r); setErr('') } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }, [pid, dirty, active]) // eslint-disable-line
  useEffect(() => { if (files) analyse() }, [files]) // eslint-disable-line

  // editor
  useEffect(() => {
    if (!host.current || !active) return
    edRef.current?.destroy()
    edRef.current = makeEditor(host.current, buffers.current[active] ?? '', {
      onChange: s => { buffers.current[active] = s; setDirty(d => { const n = new Set(d); if (s !== saved.current[active]) n.add(active); else n.delete(active); return n }); clearTimeout(timer.current); timer.current = setTimeout(() => analyse(), 450) },
      onSave: () => save(active), symbols: () => anRef.current?.symbols || [], onCursor: (l, c) => setCursor(`Ln ${l}, Col ${c}`),
    })
    return () => { edRef.current?.destroy(); edRef.current = null }
  }, [active, files === null]) // eslint-disable-line
  useEffect(() => { if (an && edRef.current) edRef.current.setDiagnostics(an.diagnostics.filter(d => d.file === active)) }, [an, active])

  // views
  const cands = an?.candidates || {}
  const rootFor = (v: string) => root[v] || (cands[v] || [])[0]?.id
  useEffect(() => {
    if (!an) return
    const body: any = { view, files: overrides() }
    if (view === 'general') {
      if (focus && sel && !sel.includes('@')) body.focus = sel
      else if (!whole) { const pk = (an.outline.find(o => o.file === active)?.children || []).find((c: any) => c.kind === 'package'); if (pk) body.scope = pk.id }
      if (showAll) body.hide = []
    }
    if (['interconnection', 'action', 'state', 'sequence', 'geometry'].includes(view)) { const r = rootFor(view); if (!r) { setVd({ view, edges: [], nodes: [], error: `No ${({ interconnection: 'part with nested parts or ports', action: 'action with steps', state: 'state machine', sequence: 'messages or flows between parts', geometry: 'parts with ShapeItems shapes' } as any)[view]} in the model yet.` } as any); return } body.root = r }
    if (view === 'grid') { body.kind = gridKind; if (['n2', 'attributes'].includes(gridKind)) body.root = rootFor('interconnection') }
    P(pid).post('/sysml/view', body).then(setVd).catch(e => setErr(e.message))
  }, [an, view, root, whole, active, focus, view === 'general' && focus ? sel : null, showAll, gridKind]) // eslint-disable-line

  const save = async (f?: string) => {
    const list = f ? [f] : Array.from(dirty)
    for (const n of list) { await P(pid).put('/sysml/file', { name: n, text: buffers.current[n] }); saved.current[n] = buffers.current[n] }
    setDirty(d => { const x = new Set(d); list.forEach(n => x.delete(n)); return x })
  }
  const applyFiles = (out: Record<string, string>) => {
    for (const [f, t] of Object.entries(out)) { buffers.current[f] = t; if (f === active) edRef.current?.setText(t) }
    setDirty(d => { const x = new Set(d); for (const f of Object.keys(out)) if (out[f] !== saved.current[f]) x.add(f); return x })
    setTimeout(analyse, 0)
  }
  const edit = async (op: string, args: any) => {
    try { const r: any = await P(pid).post('/sysml/edit', { op, args, files: overrides() }); applyFiles(r.files) } catch (e: any) { setErr(e.message) }
  }
  const reveal = (id: string | null, line?: number, file?: string) => {
    if (id) setSel(id)
    if (!line) return
    const f = file || findFile(id)
    if (f && f !== active) { setActive(f); setTimeout(() => edRef.current?.reveal(line), 60) } else edRef.current?.reveal(line)
  }
  const findFile = (id: string | null) => { if (!id || !an) return undefined; let hit: string | undefined; const walk = (xs: any[], f: string) => xs.forEach(x => { if (x.id === id) hit = f; if (x.children) walk(x.children, f) }); an.outline.forEach(o => walk(o.children, o.file)); return hit }
  const generate = async (overwrite: boolean) => { setBusy(true); try { await P(pid).post('/sysml/generate', { overwrite }); saved.current = {}; buffers.current = {}; setDirty(new Set()); await loadFiles() } finally { setBusy(false) } }
  const newFile = async () => { const name = prompt('File name', 'Model.sysml'); if (!name) return; const n = name.endsWith('.sysml') ? name : name + '.sysml'; const pkg = n.replace(/\.sysml$/, '').replace(/\W/g, '_'); await P(pid).put('/sysml/file', { name: n, text: `package ${pkg} {\n    private import ScalarValues::*;\n    private import ISQ::*;\n    private import SI::*;\n\n}\n` }); saved.current[n] = buffers.current[n] = `package ${pkg} {\n    private import ScalarValues::*;\n    private import ISQ::*;\n    private import SI::*;\n\n}\n`; await loadFiles(); setActive(n) }
  const delFile = async (n: string) => { if (!window.confirm?.(`Delete ${n}?`)) return; await P(pid).del(`/sysml/file?name=${encodeURIComponent(n)}`); delete saved.current[n]; delete buffers.current[n]; setDirty(d => { const x = new Set(d); x.delete(n); return x }); await loadFiles() }
  const doSync = async (apply: boolean) => { try { const r = await P(pid).post('/sysml/sync', { files: overrides(), apply }); setSync(r); setTab('sync') } catch (e: any) { setErr(e.message) } }

  const diags = an?.diagnostics || []
  const counts = an?.summary?.diagnostics || { error: 0, warning: 0, info: 0 }
  const rq = an?.summary?.requirements || { met: 0, violated: 0, unknown: 0 }
  const symDefs = useMemo(() => (an?.symbols || []).filter(s => s.kind.includes('def')).map(s => s.label), [an])

  if (files === null) return <div className="empty">{err || 'Loading…'}</div>
  if (!files.length) return <div className="card" style={{ maxWidth: 640, margin: '40px auto', padding: 24 }}>
    <h2 style={{ marginTop: 0 }}>SysML v2 studio</h2>
    <p>Write SysML v2 text and see it as diagrams, checked as you type against the OMG standard library: names, types, ports, units, and every requirement constraint evaluated on the model's values.</p>
    <div className="row" style={{ gap: 8 }}><button className="btn primary" disabled={busy} onClick={() => generate(false)}><Wand2 size={14} /> Generate from the Launch model</button><button className="btn" onClick={newFile}><FilePlus size={14} /> New empty file</button></div>
    <p className="small muted" style={{ marginTop: 12 }}>Generated files keep every Launch id as the SysML short name, so edits sync back onto the same records.</p>
  </div>

  return <div style={{ display: 'grid', gridTemplateRows: 'auto minmax(0, 1fr) 210px', height: 'calc(100vh - 120px)', gap: 8 }}>
    <div className="row between">
      <div className="row" style={{ gap: 8 }}><h2 style={{ margin: 0 }}>SysML v2</h2>
        <span className={'pill ' + (counts.error ? 'bad' : 'good')}>{counts.error ? <ShieldAlert size={12} /> : <CheckCircle2 size={12} />} {counts.error} errors</span>
        <span className={'pill ' + (counts.warning ? 'warn' : '')}>{counts.warning} warnings</span>
        <span className="pill" title="requirement constraints evaluated on the model's values">requirements: <b style={{ color: 'var(--good)', margin: '0 3px' }}>{rq.met} met</b> <b style={{ color: 'var(--bad)', margin: '0 3px' }}>{rq.violated} not met</b> {rq.unknown} open</span>
        {busy && <RefreshCw size={13} className="spin" />}
      </div>
      <div className="row" style={{ gap: 6 }}>
        {dirty.size > 0 && <button className="btn sm" onClick={() => save()}><Save size={12} /> Save {dirty.size}</button>}
        <span className="row" style={{ gap: 2 }}>{(['text', 'split', 'diagram'] as const).map(mo => <button key={mo} className={'chip' + (mode === mo ? ' on' : '')} onClick={() => setMode(mo)}>{mo}</button>)}</span>
        <button className="btn ghost sm" onClick={() => doSync(false)} title="Preview what the text would change in the Launch model">Sync to Launch…</button>
        <button className="btn ghost sm" onClick={() => generate(true)} title="Overwrite the files from the Launch model">Regenerate</button>
        <button className="chip" onClick={() => send(`Review the SysML v2 model in sysml/ with the sysml tool: fix the errors, then check whether each requirement constraint is met and say what is missing.`)}>ask the agent</button>
      </div>
    </div>
    {err && <div className="small" style={{ color: 'var(--bad)' }}>{err}</div>}

    <div style={{ display: 'grid', gridTemplateColumns: mode === 'split' ? '220px minmax(0, 0.9fr) minmax(0, 1.35fr)' : '220px minmax(0, 1fr)', gap: 8, minHeight: 0 }}>
      {/* files, outline, palette */}
      <div className="card" style={{ padding: 0, overflow: 'auto', minHeight: 0 }}>
        <div className="row between" style={{ padding: '8px 10px' }}><b className="small">FILES</b><button className="btn ghost sm" onClick={newFile} title="New file"><FilePlus size={12} /></button></div>
        {files.map(f => <div key={f} className={'row between small' + (f === active ? ' on' : '')} style={{ padding: '4px 10px', cursor: 'pointer', background: f === active ? 'var(--accent-soft)' : undefined }} onClick={() => setActive(f)}>
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{dirty.has(f) ? '● ' : ''}{f}</span>
          <span className="row" style={{ gap: 4 }}>{diags.filter(d => d.file === f && d.severity === 'error').length > 0 && <span className="pill bad" style={{ padding: '0 5px' }}>{diags.filter(d => d.file === f && d.severity === 'error').length}</span>}
            <Trash2 size={11} className="muted" onClick={e => { e.stopPropagation(); delFile(f) }} /></span></div>)}
        <div style={{ padding: '10px 10px 4px' }}><b className="small">OUTLINE</b></div>
        {(an?.outline || []).filter(o => o.file === active).map(o => <Tree key={o.file} items={o.children} depth={0} open={open} setOpen={setOpen} sel={sel} onPick={(x: any) => reveal(x.id, x.line, o.file)} />)}
        <div style={{ padding: '10px 10px 4px' }}><b className="small">ADD</b> <span className="small muted">{sel ? `into ${sel.split('::').pop()}` : 'into the first package'}</span></div>
        <div style={{ padding: '0 6px 10px', display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          {PALETTE.map(([k, lab]) => <button key={k} className="chip" style={{ fontSize: 11 }} onClick={() => setModal({ type: 'add', kind: k, label: lab, parent: sel, name: '', typ: '', value: '', constraint: '', src: '', dst: '', req: '', by: '' })}>{lab}</button>)}
        </div>
      </div>

      {/* editor */}
      <div className="card" style={{ padding: 0, display: mode === 'diagram' ? 'none' : 'flex', flexDirection: 'column', minHeight: 0, minWidth: 0 }}>
        <div className="row between small" style={{ padding: '6px 10px', borderBottom: '1px solid var(--line)' }}><span className="mono">{active}{dirty.has(active) ? ' ●' : ''}</span><span className="muted">{cursor} · {diags.filter(d => d.file === active && d.severity === 'error').length} errors · {diags.filter(d => d.file === active && d.severity === 'warning').length} warnings</span></div>
        <div ref={host} style={{ flex: 1, minHeight: 0, overflow: 'hidden' }} />
      </div>

      {/* diagram */}
      <div className="card" style={{ padding: 0, display: mode === 'text' ? 'none' : 'flex', flexDirection: 'column', minHeight: 0, minWidth: 0 }}>
        <div className="row small" style={{ padding: '6px 8px', gap: 4, borderBottom: '1px solid var(--line)', flexWrap: 'wrap' }}>
          {(['general', 'interconnection', 'action', 'state', 'sequence', 'grid', 'browser', 'geometry', 'requirements'] as const).map(v => <button key={v} className={'chip' + (view === v ? ' on' : '')} onClick={() => { setVd(null); setView(v) }}>{v === 'action' ? 'action flow' : v === 'state' ? 'state transition' : v}</button>)}
          {view === 'grid' && <select className="field" style={{ fontSize: 12, padding: '2px 6px', marginLeft: 'auto' }} value={gridKind} onChange={e => setGridKind(e.target.value)}>
            <option value="satisfy">requirements × satisfied by</option><option value="verify">requirements × verification cases</option><option value="allocation">actions × parts (allocation)</option>
            <option value="n2">parts × parts (N², connections)</option><option value="attributes">parts × attribute values</option></select>}
          {view === 'general' && <span className="row" style={{ marginLeft: 'auto', gap: 4 }}>
            <button className={'chip' + (focus ? ' on' : '')} onClick={() => setFocus(!focus)} title="Show the selected element and everything directly related to it">focus on selection</button>
            <button className={'chip' + (whole ? ' on' : '')} onClick={() => setWhole(!whole)} title="Show every file, not just the package of the open file">whole model</button>
            <button className={'chip' + (showAll ? ' on' : '')} onClick={() => setShowAll(!showAll)} title="Include item and port definitions">items & ports</button></span>}
          {view === 'interconnection' && <button className={'chip' + (values ? ' on' : '')} style={{ marginLeft: 'auto' }} onClick={() => setValues(!values)}>values</button>}
          {(['interconnection', 'action', 'state', 'sequence', 'geometry'].includes(view) || (view === 'grid' && ['n2', 'attributes'].includes(gridKind))) && (cands[view === 'grid' ? 'interconnection' : view] || []).length > 0 && view !== 'grid' && <select className="field" style={{ fontSize: 12, padding: '2px 6px', marginLeft: 'auto' }} value={rootFor(view)} onChange={e => setRoot({ ...root, [view]: e.target.value })}>
            {(cands[view] || []).map(c => <option key={c.id} value={c.id}>{c.name} ({c.kind})</option>)}</select>}
        </div>
        <div style={{ flex: 1, minHeight: 0 }}>
          {view === 'sequence' ? <SequenceView data={vd} selected={sel} onSelect={(id, line) => reveal(id, line)} />
          : view === 'grid' ? <GridView data={vd} onSelect={(id, line) => reveal(id, line)} />
          : view === 'browser' ? <BrowserView data={vd} selected={sel} onSelect={(id, line, file) => reveal(id, line, file)} />
          : view === 'geometry' ? <GeometryView data={vd} selected={sel} onSelect={(id, line) => reveal(id, line)} />
          : <Diagram data={vd} selected={sel} launch={an?.launch} values={values}
            onSelect={(id, line) => reveal(id, line)}
            onRename={(id, cur) => setModal({ type: 'rename', id, name: cur })}
            onEditValue={(id, text) => setModal({ type: 'value', id, text, value: (text.split(' = ')[1] || '').replace(/^(-?[\d.eE+-]+) (.+)$/, '$1 [$2]') })}
            onDelete={id => setModal({ type: 'delete', id })}
            onConnect={view === 'interconnection' ? (a, b) => { const r = rootFor('interconnection'); const rootName = vd?.root?.id || ''; const rel = (p: string) => p.startsWith(rootName + '.') ? p.slice(rootName.length + 1) : p; edit('connect', { owner: r, a: rel(a), b: rel(b) }) } : undefined} />}
        </div>
        <div className="small muted" style={{ padding: '4px 8px', borderTop: '1px solid var(--line)' }}>Click to find it in the text · double-click a name to rename · double-click an attribute to set its value · Delete removes the selection{view === 'interconnection' ? ' · drag from one port to another to connect them' : ''}</div>
      </div>
    </div>

    {/* bottom panel */}
    <div className="card" style={{ padding: 0, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
      <div className="row small" style={{ gap: 4, padding: '4px 8px', borderBottom: '1px solid var(--line)' }}>
        <button className={'chip' + (tab === 'problems' ? ' on' : '')} onClick={() => setTab('problems')}>Problems {counts.error + counts.warning}</button>
        <button className={'chip' + (tab === 'requirements' ? ' on' : '')} onClick={() => setTab('requirements')}>Requirement checks {an?.requirements.length || 0}</button>
        <button className={'chip' + (tab === 'sync' ? ' on' : '')} onClick={() => tab === 'sync' ? null : doSync(false)}>Sync with Launch</button>
      </div>
      <div style={{ overflow: 'auto', flex: 1 }}>
        {tab === 'problems' && <table className="dt"><tbody>
          {diags.filter(d => d.severity !== 'info' || d.code === 'requirement').sort((a, b) => ['error', 'warning', 'info'].indexOf(a.severity) - ['error', 'warning', 'info'].indexOf(b.severity)).map((d, i) =>
            <tr key={i} style={{ cursor: 'pointer' }} onClick={() => { if (d.file !== active) setActive(d.file); setTimeout(() => edRef.current?.reveal(d.line), d.file !== active ? 60 : 0) }}>
              <td style={{ width: 20 }}>{SEV_ICON[d.severity]}</td><td>{d.message}</td><td className="muted mono small" style={{ whiteSpace: 'nowrap' }}>{d.file}:{d.line}</td><td className="muted small">{d.code}</td></tr>)}
          {!diags.filter(d => d.severity !== 'info').length && <tr><td className="empty">No problems in the model.</td></tr>}
        </tbody></table>}
        {tab === 'requirements' && <table className="dt"><thead><tr><th>Requirement</th><th>Status</th><th>Satisfied by</th><th style={{ minWidth: 380 }}>Evaluation</th><th>In Launch</th></tr></thead><tbody>
          {(an?.requirements || []).map((r, i) => <tr key={i} style={{ cursor: 'pointer' }} onClick={() => reveal(r.id, r.line, r.file)}>
            <td><span className="mono" style={{ color: '#c2185b' }}>{r.short}</span> {r.name}</td><td><span className={'pill ' + ST[r.status]}>{r.status === 'violated' ? 'not met' : r.status === 'unknown' ? 'no value yet' : 'met'}</span></td>
            <td>{r.by || ''}</td><td className="small mono">{r.detail}</td>
            <td className="small">{r.short && an?.launch[r.short] ? an.launch[r.short].findings.map((f: any) => <div key={f.id}><span className={'pill ' + (f.severity === 'critical' ? 'bad' : 'warn')}>{f.id}</span> {f.title}</div>) : ''}</td></tr>)}
          {!(an?.requirements || []).length && <tr><td colSpan={5} className="empty">No requirement has a require constraint yet. Add one: require constraint {'{'} subject.mass &lt;= 5 [kg] {'}'}</td></tr>}
        </tbody></table>}
        {tab === 'sync' && sync && <div style={{ padding: 10 }}>
          <div className="row between"><span className="small">{sync.applied ? 'Applied to the Launch model.' : sync.ops.length ? `${sync.ops.length} change(s) the text would make in the Launch model:` : 'The Launch model already matches the SysML text.'}{sync.errors ? ` Fix ${sync.errors} error(s) before applying.` : ''}</span>
            {!sync.applied && sync.ops.length > 0 && <button className="btn primary sm" disabled={!!sync.errors} onClick={() => doSync(true)}>Apply to Launch</button>}</div>
          <table className="dt" style={{ marginTop: 6 }}><tbody>{sync.ops.map((o: any, i: number) => <tr key={i}><td className="muted">{o.op}</td><td>{o.kind}</td><td className="mono">{o.id}</td><td className="small mono">{JSON.stringify(o.value)}</td></tr>)}</tbody></table>
          {sync.notes?.map((n: any, i: number) => <div key={i} className="small muted">In Launch but not in the SysML ({n.kind}): {n.missing_in_sysml.join(', ')}. Nothing is deleted by a sync.</div>)}
        </div>}
      </div>
    </div>

    {modal && <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.25)', display: 'grid', placeItems: 'center', zIndex: 50 }} onClick={() => setModal(null)}>
      <div className="card" style={{ width: 460, padding: 18 }} onClick={e => e.stopPropagation()}>
        {modal.type === 'rename' && <><h3 style={{ marginTop: 0 }}>Rename {modal.name}</h3><p className="small muted">Every reference is renamed too, in every file.</p>
          <input className="field" autoFocus style={{ width: '100%' }} defaultValue={modal.name} onKeyDown={e => { if (e.key === 'Enter') { edit('rename', { id: modal.id, name: (e.target as HTMLInputElement).value }); setModal(null) } }} id="mrn" />
          <div className="row" style={{ gap: 6, marginTop: 10 }}><button className="btn primary" onClick={() => { edit('rename', { id: modal.id, name: (document.getElementById('mrn') as HTMLInputElement).value }); setModal(null) }}>Rename</button><button className="btn" onClick={() => setModal(null)}>Cancel</button></div></>}
        {modal.type === 'value' && <><h3 style={{ marginTop: 0 }}>Set value</h3><p className="small mono">{modal.text}</p>
          <input className="field mono" autoFocus style={{ width: '100%' }} defaultValue={modal.value} placeholder="e.g. 1200 [kg]" id="mval" onKeyDown={e => { if (e.key === 'Enter') { edit('set_value', { id: modal.id, value: (e.target as HTMLInputElement).value }); setModal(null) } }} />
          <p className="small muted">Units in brackets; the unit is checked against the attribute's type.</p>
          <div className="row" style={{ gap: 6 }}><button className="btn primary" onClick={() => { edit('set_value', { id: modal.id, value: (document.getElementById('mval') as HTMLInputElement).value }); setModal(null) }}>Set</button><button className="btn" onClick={() => setModal(null)}>Cancel</button></div></>}
        {modal.type === 'delete' && <><h3 style={{ marginTop: 0 }}>Delete {modal.id.split('::').pop()}?</h3><p className="small muted">Its text is removed. References to it will show as errors until you fix them.</p>
          <div className="row" style={{ gap: 6 }}><button className="btn primary" onClick={() => { edit('delete', { id: modal.id }); setSel(null); setModal(null) }}>Delete</button><button className="btn" onClick={() => setModal(null)}>Cancel</button></div></>}
        {modal.type === 'add' && <><h3 style={{ marginTop: 0 }}>Add {modal.label.toLowerCase()}</h3>
          <p className="small muted">Into {modal.parent ? modal.parent : 'the first package'}.</p>
          <datalist id="defs">{symDefs.map(s => <option key={s} value={s} />)}</datalist>
          <datalist id="syms">{(an?.symbols || []).map(s => <option key={s.label + s.kind} value={s.label} />)}</datalist>
          {!['connection', 'satisfy'].includes(modal.kind) && <label className="small">Name<input className="field" autoFocus style={{ width: '100%' }} value={modal.name} onChange={e => setModal({ ...modal, name: e.target.value })} /></label>}
          {['part', 'port', 'attribute', 'action', 'requirement', 'use case def'].includes(modal.kind) && <label className="small">{modal.kind === 'requirement' || modal.kind === 'use case def' ? 'Subject type' : 'Type'}<input className="field" list="defs" style={{ width: '100%' }} value={modal.typ} onChange={e => setModal({ ...modal, typ: e.target.value })} placeholder={modal.kind === 'attribute' ? 'MassValue' : ''} /></label>}
          {modal.kind === 'attribute' && <label className="small">Value<input className="field mono" style={{ width: '100%' }} value={modal.value} onChange={e => setModal({ ...modal, value: e.target.value })} placeholder="1200 [kg]" /></label>}
          {['requirement', 'constraint def'].includes(modal.kind) && <label className="small">Constraint<input className="field mono" style={{ width: '100%' }} value={modal.constraint} onChange={e => setModal({ ...modal, constraint: e.target.value })} placeholder="s.mass <= 1500 [kg]" /></label>}
          {modal.kind === 'connection' && <><label className="small">From<input className="field mono" list="syms" style={{ width: '100%' }} value={modal.src} onChange={e => setModal({ ...modal, src: e.target.value })} placeholder="engine.fuelIn" /></label><label className="small">To<input className="field mono" list="syms" style={{ width: '100%' }} value={modal.dst} onChange={e => setModal({ ...modal, dst: e.target.value })} placeholder="tank.fuelOut" /></label></>}
          {(modal.kind === 'satisfy' || modal.kind === 'verification def') && <label className="small">Requirement<input className="field mono" list="syms" style={{ width: '100%' }} value={modal.req} onChange={e => setModal({ ...modal, req: e.target.value })} /></label>}
          {modal.kind === 'satisfy' && <label className="small">By<input className="field mono" list="syms" style={{ width: '100%' }} value={modal.by} onChange={e => setModal({ ...modal, by: e.target.value })} /></label>}
          <div className="row" style={{ gap: 6, marginTop: 10 }}><button className="btn primary" onClick={() => { edit('add', { parent: modal.parent, kind: modal.kind, name: modal.name, type: modal.typ, value: modal.value, constraint: modal.constraint, src: modal.src, dst: modal.dst, req: modal.req, by: modal.by }); setModal(null) }}>Add</button><button className="btn" onClick={() => setModal(null)}>Cancel</button></div></>}
      </div>
    </div>}
  </div>
}

const KABBR: Record<string, string> = { 'package': 'pkg', 'part def': 'PART', 'part': 'part', 'port def': 'PORT', 'port': 'port', 'attribute': 'attr', 'attribute def': 'ATTR',
  'item def': 'ITEM', 'item': 'item', 'requirement': 'req', 'requirement def': 'REQ', 'action def': 'ACT', 'action': 'act', 'state def': 'STATE', 'state': 'state',
  'use case def': 'UC', 'use case': 'uc', 'verification def': 'VER', 'connection': 'conn', 'interface': 'intf', 'satisfy': 'sat', 'transition': 'tran', 'succession': 'then' }

function Tree({ items, depth, open, setOpen, sel, onPick }: any) {
  return <div>{items.map((x: any) => { const has = (x.children || []).length > 0; const o = open[x.id] ?? depth < 1
    return <div key={x.id + x.start}>
      <div className="row small" style={{ gap: 3, padding: `2px 6px 2px ${6 + depth * 12}px`, cursor: 'pointer', background: sel === x.id ? 'var(--accent-soft)' : undefined, whiteSpace: 'nowrap' }} onClick={() => onPick(x)}>
        <span onClick={e => { e.stopPropagation(); setOpen({ ...open, [x.id]: !o }) }} style={{ width: 12, display: 'inline-flex' }}>{has ? (o ? <ChevronDown size={11} /> : <ChevronRight size={11} />) : null}</span>
        <span className="muted" style={{ fontSize: 9.5, minWidth: 26 }} title={x.kind}>{KABBR[x.kind] || x.kind.slice(0, 4)}</span>
        {x.short && <span style={{ color: '#c2185b', fontSize: 10.5 }}>{x.short}</span>}
        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{x.name}</span>
        {x.status && <span className={'pill ' + ST[x.status]} style={{ padding: '0 4px', fontSize: 9 }}>{x.status === 'violated' ? 'not met' : x.status}</span>}
      </div>
      {has && o && <Tree items={x.children} depth={depth + 1} open={open} setOpen={setOpen} sel={sel} onPick={onPick} />}
    </div> })}</div>
}
