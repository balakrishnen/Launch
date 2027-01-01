// SysML v2 diagrams laid out with ELK and drawn as SVG. General, requirements, action and state views are flat
// graphs; the interconnection view nests parts with ports on their borders. Diagram gestures become text edits
// through the callbacks (select, rename, set value, delete, connect two ports).
import { useEffect, useMemo, useRef, useState } from 'react'
import ELK from 'elkjs/lib/elk.bundled.js'

const elk = new ELK()
const CH = 6.6, LH = 15, HEAD = 38, PAD = 10, MAXL = 9

export type VNode = { id: string; name: string; short?: string | null; kind: string; doc?: string; status?: string; compartments?: { title: string; lines: { text: string; id?: string; line?: number; short?: string | null }[] }[];
  line?: number; ports?: VPort[]; children?: VNode[]; ref?: string; type?: string }
export type VPort = { id: string; name: string; type: string; conj: boolean; dir: string; ref?: string; line?: number }
export type VEdge = { id: string; source: string; target: string; kind: string; label?: string; line?: number }
export type ViewData = { view: string; nodes?: VNode[]; edges: VEdge[]; root?: VNode; error?: string }

const STATUS_COLOR: Record<string, string> = { met: 'var(--good)', violated: 'var(--bad)', unknown: 'var(--warn)' }

function size(n: VNode, nested = false) {
  const lines = (n.compartments || []).flatMap(c => [c.title, ...c.lines.slice(0, MAXL).map(l => l.text)])
  const w = Math.max(150, (n.name.length + (n.short ? n.short.length + 3 : 0)) * 7.6 + 30, ...lines.map(l => Math.min(l.length, 64) * CH + 2 * PAD))
  const comps = (n.compartments || []).reduce((a, c) => a + 18 + Math.min(c.lines.length, MAXL + 1) * LH, 0)
  return { width: Math.round(Math.min(w, 460)), height: nested ? HEAD + comps : Math.max(54, HEAD + comps + 6) }
}

type Laid = { nodes: any[]; edges: any[]; width: number; height: number; ports: any[] }

async function layout(v: ViewData, opts: { values?: boolean; aspect?: number }): Promise<Laid> {
  const dir = v.view === 'state' || v.view === 'action' ? 'DOWN' : v.view === 'requirements' ? 'RIGHT' : 'DOWN'
  if (v.view === 'interconnection' && v.root) {
    const known = new Set<string>()
    const mk = (n: VNode, depth: number): any => {
      known.add(n.id)
      const s = size({ ...n, compartments: depth === 0 || !opts.values ? [] : (n.compartments || []).filter(c => c.title === 'attributes').map(c => ({ ...c, lines: c.lines.slice(0, 4) })) }, true)
      const kids = (n.children || []).map(c => mk(c, depth + 1))
      ;(n.ports || []).forEach(p => known.add(p.id))
      return {
        id: n.id, width: s.width, height: s.height, labels: [{ text: n.name }],
        layoutOptions: kids.length ? { 'elk.padding': `[top=${HEAD + 8},left=24,bottom=24,right=24]`, 'elk.algorithm': 'layered', 'elk.direction': 'RIGHT', 'elk.spacing.nodeNode': '28', 'elk.layered.spacing.nodeNodeBetweenLayers': '46' } : {},
        ports: (n.ports || []).map(p => ({ id: p.id, width: 12, height: 12, layoutOptions: { 'elk.port.side': p.dir === 'in' ? 'WEST' : p.dir === 'out' ? 'EAST' : 'EAST' } })),
        children: kids, _n: n,
      }
    }
    const root = mk(v.root, 0)
    const edges = v.edges.filter(e => known.has(e.source) && known.has(e.target)).map(e => ({ id: e.id, sources: [e.source], targets: [e.target], _e: e }))
    const g: any = { id: '__root', layoutOptions: { 'elk.algorithm': 'layered', 'elk.direction': 'RIGHT', 'elk.hierarchyHandling': 'INCLUDE_CHILDREN', 'elk.json.edgeCoords': 'ROOT', 'elk.json.shapeCoords': 'ROOT', 'elk.edgeRouting': 'ORTHOGONAL', 'elk.portConstraints': 'FIXED_SIDE' }, children: [root], edges }
    const out: any = await elk.layout(g)
    const nodes: any[] = [], ports: any[] = []
    const walk = (x: any, depth: number) => {
      nodes.push({ ...x, depth, n: x._n })
      for (const p of x.ports || []) ports.push({ ...p, owner: x.id, p: (x._n.ports || []).find((q: VPort) => q.id === p.id) })
      for (const c of x.children || []) walk(c, depth + 1)
    }
    walk(out.children[0], 0)
    return { nodes, edges: (out.edges || []).map((e: any) => ({ ...e, e: e._e })), width: out.width, height: out.height, ports }
  }
  const ns = (v.nodes || [])
  const known = new Set(ns.map(n => n.id))
  const g: any = {
    id: '__root',
    layoutOptions: { 'elk.algorithm': 'layered', 'elk.direction': dir, 'elk.edgeRouting': 'ORTHOGONAL', 'elk.spacing.nodeNode': '34', 'elk.layered.spacing.nodeNodeBetweenLayers': '54', 'elk.layered.nodePlacement.strategy': 'BRANDES_KOEPF', 'elk.json.edgeCoords': 'ROOT',
      'elk.aspectRatio': String(opts.aspect || 1.4), 'elk.separateConnectedComponents': 'true', 'elk.spacing.componentComponent': '40' },
    children: ns.map(n => {
      const s = ['start', 'done', 'initial'].includes(n.kind) ? { width: 22, height: 22 } : ['fork', 'join'].includes(n.kind) ? { width: 90, height: 8 } : ['merge', 'decide'].includes(n.kind) ? { width: 30, height: 30 } : size(n)
      return { id: n.id, ...s, _n: n }
    }),
    edges: v.edges.filter(e => known.has(e.source) && known.has(e.target) && e.source !== e.target).map(e => ({ id: e.id, sources: [e.source], targets: [e.target], labels: e.label ? [{ text: e.label, width: Math.min(e.label.length, 40) * 6 + 6, height: 14 }] : [], _e: e })),
  }
  const out: any = await elk.layout(g)
  return { nodes: (out.children || []).map((x: any) => ({ ...x, depth: 0, n: x._n })), edges: (out.edges || []).map((e: any) => ({ ...e, e: e._e })), width: out.width, height: out.height, ports: [] }
}

function Marker({ id, d, fill, w = 10 }: { id: string; d: string; fill: string; w?: number }) {
  return <marker id={id} viewBox="0 0 12 12" refX="11" refY="6" markerWidth={w} markerHeight={w} orient="auto-start-reverse"><path d={d} fill={fill} stroke="var(--ink-2)" strokeWidth="1" /></marker>
}

export function Diagram({ data, selected, onSelect, onOpen, onRename, onEditValue, onDelete, onConnect, launch, values }: {
  data: ViewData | null; selected?: string | null; values?: boolean
  onSelect: (id: string, line?: number) => void; onOpen?: (id: string) => void
  onRename?: (id: string, current: string) => void; onEditValue?: (id: string, text: string) => void
  onDelete?: (id: string) => void; onConnect?: (a: string, b: string) => void
  launch?: Record<string, any>
}) {
  const [laid, setLaid] = useState<Laid | null>(null)
  const [err, setErr] = useState('')
  const [tf, setTf] = useState({ x: 20, y: 20, k: 1 })
  const [drag, setDrag] = useState<{ from: string; x: number; y: number } | null>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const pan = useRef<{ x: number; y: number; tx: number; ty: number } | null>(null)
  useEffect(() => {
    if (!data) { setLaid(null); return }
    let live = true
    const r = svgRef.current?.getBoundingClientRect()
    layout(data, { values, aspect: r && r.height > 0 ? r.width / r.height : 1.4 }).then(l => { if (live) { setLaid(l); setErr('') } }).catch(e => live && setErr(String(e?.message || e)))
    return () => { live = false }
  }, [data, values])
  const fit = () => {
    const el = svgRef.current; if (!el || !laid) return
    const r = el.getBoundingClientRect()
    const k = Math.min(1.4, Math.max(0.15, Math.min((r.width - 40) / Math.max(laid.width, 1), (r.height - 40) / Math.max(laid.height, 1))))
    setTf({ k, x: (r.width - laid.width * k) / 2, y: 20 })
  }
  useEffect(() => { fit() }, [laid]) // eslint-disable-line
  useEffect(() => { const el = svgRef.current; if (!el) return; const ro = new ResizeObserver(() => fit()); ro.observe(el); return () => ro.disconnect() }, [laid]) // eslint-disable-line
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.key === 'Delete' || e.key === 'Backspace') && selected && onDelete && document.activeElement?.tagName !== 'INPUT' && !(document.activeElement as HTMLElement)?.closest?.('.cm-editor')) { e.preventDefault(); onDelete(selected) }
    }
    window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h)
  }, [selected, onDelete])
  const toLocal = (e: React.MouseEvent) => { const r = svgRef.current!.getBoundingClientRect(); return { x: (e.clientX - r.left - tf.x) / tf.k, y: (e.clientY - r.top - tf.y) / tf.k } }
  const portAt = useMemo(() => new Map((laid?.ports || []).map(p => [p.id, p])), [laid])

  if (err) return <div className="empty">Layout failed: {err}</div>
  if (!data) return <div className="empty">Pick a view.</div>
  if (data.error) return <div className="empty">{data.error}</div>
  if (!laid) return <div className="empty">Laying out…</div>
  if (!laid.nodes.length) return <div className="empty">Nothing to draw in this view yet.</div>

  const edgePath = (e: any) => {
    const s = (e.sections || [])[0]; if (!s) return ''
    const pts = [s.startPoint, ...(s.bendPoints || []), s.endPoint]
    return 'M' + pts.map((p: any) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' L')
  }
  const style = (k: string) => {
    switch (k) {
      case 'specializes': case 'subsets': return { dash: '', end: 'url(#tri)', start: '' }
      case 'composition': return { dash: '', end: 'url(#open)', start: 'url(#diamond)' }
      case 'defined by': return { dash: '5 4', end: 'url(#open)', start: '' }
      case 'satisfy': case 'verify': case 'allocate': case 'include': case 'subject': return { dash: '5 4', end: 'url(#open)', start: '' }
      case 'flow': return { dash: '2 3', end: 'url(#solid)', start: '' }
      default: return { dash: '', end: data.view === 'interconnection' ? '' : 'url(#solid)', start: '' }
    }
  }
  return <div style={{ position: 'relative', width: '100%', height: '100%', overflow: 'hidden', background: 'var(--surface-2)' }}>
    <div style={{ position: 'absolute', right: 8, top: 8, zIndex: 2, display: 'flex', gap: 4 }}>
      <button className="btn ghost sm" onClick={() => setTf(t => ({ ...t, k: t.k * 1.2 }))}>+</button>
      <button className="btn ghost sm" onClick={() => setTf(t => ({ ...t, k: t.k / 1.2 }))}>−</button>
      <button className="btn ghost sm" onClick={fit}>fit</button>
      <button className="btn ghost sm" onClick={() => { const el = svgRef.current; if (!el) return; const c = el.cloneNode(true) as SVGSVGElement; c.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); const b = new Blob([c.outerHTML], { type: 'image/svg+xml' }); const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `${data.view}.svg`; a.click() }}>SVG</button>
    </div>
    <svg ref={svgRef} width="100%" height="100%" style={{ cursor: pan.current ? 'grabbing' : 'default', fontFamily: 'var(--font)' }}
      onWheel={e => { const r = svgRef.current!.getBoundingClientRect(); const mx = e.clientX - r.left, my = e.clientY - r.top; const f = e.deltaY < 0 ? 1.1 : 1 / 1.1; setTf(t => ({ k: t.k * f, x: mx - (mx - t.x) * f, y: my - (my - t.y) * f })) }}
      onMouseDown={e => { if ((e.target as Element).closest('[data-hit]')) return; pan.current = { x: e.clientX, y: e.clientY, tx: tf.x, ty: tf.y } }}
      onMouseMove={e => { if (pan.current) setTf(t => ({ ...t, x: pan.current!.tx + e.clientX - pan.current!.x, y: pan.current!.ty + e.clientY - pan.current!.y })); if (drag) { const p = toLocal(e); setDrag({ ...drag, x: p.x, y: p.y }) } }}
      onMouseUp={e => { pan.current = null; if (drag) { const hit = (e.target as Element).closest('[data-port]'); const to = hit?.getAttribute('data-port'); if (to && to !== drag.from && onConnect) onConnect(drag.from, to); setDrag(null) } }}
      onMouseLeave={() => { pan.current = null; setDrag(null) }}>
      <defs>
        <Marker id="tri" d="M1,1 L11,6 L1,11 Z" fill="var(--surface)" />
        <Marker id="solid" d="M1,1 L11,6 L1,11 Z" fill="var(--ink-2)" w={8} />
        <marker id="open" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M1,1 L11,6 L1,11" fill="none" stroke="var(--ink-2)" strokeWidth="1.4" /></marker>
        <marker id="diamond" viewBox="0 0 14 10" refX="1" refY="5" markerWidth="12" markerHeight="9" orient="auto-start-reverse"><path d="M1,5 L7,1 L13,5 L7,9 Z" fill="var(--ink-2)" /></marker>
      </defs>
      <g transform={`translate(${tf.x},${tf.y}) scale(${tf.k})`}>
        {laid.nodes.map(x => <NodeBox key={x.id} x={{ ...x, showValues: values }} view={data.view} selected={selected} onSelect={onSelect} onOpen={onOpen} onRename={onRename} onEditValue={onEditValue} launch={launch} />)}
        {laid.edges.map(e => { const st = style(e.e?.kind || ''); const lab = (e.labels || [])[0]
          return <g key={e.id} data-hit onClick={() => e.e?.line && onSelect(e.e.id, e.e.line)} style={{ cursor: 'pointer' }}>
            <path d={edgePath(e)} fill="none" stroke="transparent" strokeWidth={10} />
            <path d={edgePath(e)} fill="none" stroke={selected === e.e?.id ? 'var(--link)' : 'var(--ink-2)'} strokeWidth={selected === e.e?.id ? 2.2 : 1.3} strokeDasharray={st.dash} markerEnd={st.end} markerStart={st.start} />
            {lab && <text x={lab.x + 3} y={lab.y + 11} fontSize="10.5" fill="var(--ink-2)">{lab.text}</text>}
            {!lab && e.e?.label && e.sections?.[0] && <text x={(e.sections[0].startPoint.x + e.sections[0].endPoint.x) / 2 + 4} y={(e.sections[0].startPoint.y + e.sections[0].endPoint.y) / 2 - 4} fontSize="10" fill="var(--ink-3)">{e.e.label}</text>}
          </g> })}
        {laid.ports.map(p => <g key={p.id} data-hit data-port={p.id} style={{ cursor: onConnect ? 'crosshair' : 'pointer' }}
          onMouseDown={e => { e.stopPropagation(); setDrag({ from: p.id, x: p.x + 6, y: p.y + 6 }) }}
          onClick={e => { e.stopPropagation(); p.p?.ref && onSelect(p.p.ref, p.p.line) }}>
          <rect x={p.x} y={p.y} width={12} height={12} fill={p.p?.conj ? 'var(--ink-2)' : 'var(--surface)'} stroke="var(--ink-2)" strokeWidth={1.2} data-port={p.id} />
          <text x={p.x + 14} y={p.y - 3} fontSize="9.5" fill="var(--ink-3)" data-port={p.id}>{p.p?.name}</text>
        </g>)}
        {drag && (() => { const a = portAt.get(drag.from); return a ? <line x1={a.x + 6} y1={a.y + 6} x2={drag.x} y2={drag.y} stroke="var(--link)" strokeWidth={1.6} strokeDasharray="4 3" /> : null })()}
      </g>
    </svg>
  </div>
}

function NodeBox({ x, view, selected, onSelect, onOpen, onRename, onEditValue, launch }: any) {
  const n: VNode = x.n
  const k = n.kind
  const sel = selected === n.id || selected === n.ref
  if (k === 'start' || k === 'initial') return <circle cx={x.x + 11} cy={x.y + 11} r={10} fill="var(--ink)" />
  if (k === 'done') return <g><circle cx={x.x + 11} cy={x.y + 11} r={10} fill="none" stroke="var(--ink)" strokeWidth={2} /><circle cx={x.x + 11} cy={x.y + 11} r={6} fill="var(--ink)" /></g>
  if (k === 'fork' || k === 'join') return <rect x={x.x} y={x.y} width={x.width} height={x.height} fill="var(--ink)" data-hit onClick={() => onSelect(n.id, n.line)} />
  if (k === 'merge' || k === 'decide') return <path d={`M${x.x + 15},${x.y} L${x.x + 30},${x.y + 15} L${x.x + 15},${x.y + 30} L${x.x},${x.y + 15} Z`} fill="var(--surface)" stroke="var(--ink-2)" data-hit onClick={() => onSelect(n.id, n.line)} />
  const rounded = k.startsWith('action') || k.startsWith('state') || k === 'accept' || k === 'send' || k.startsWith('use case')
  const st = n.status ? STATUS_COLOR[n.status] : null
  const lx = n.short && launch?.[n.short]
  const nested = view === 'interconnection' && x.depth >= 0 && (x.children || []).length
  let yy = x.y + HEAD
  const comps = (view === 'interconnection' ? (x.showValues && x.depth > 0 ? (n.compartments || []).filter(c => c.title === 'attributes').map(c => ({ ...c, lines: c.lines.slice(0, 4) })) : []) : (n.compartments || []))
  return <g data-hit onClick={e => { e.stopPropagation(); onSelect(n.ref || n.id, n.line) }} onDoubleClick={e => { e.stopPropagation(); onOpen?.(n.ref || n.id) }} style={{ cursor: 'pointer' }}>
    <rect x={x.x} y={x.y} width={x.width} height={x.height} rx={rounded ? 12 : 3} fill={nested ? 'color-mix(in srgb, var(--surface) 70%, transparent)' : 'var(--surface)'}
      stroke={sel ? 'var(--link)' : st || 'var(--ink-2)'} strokeWidth={sel ? 2.4 : st ? 2 : 1.2} strokeDasharray={k.includes('def') ? '' : view === 'general' ? '' : ''} />
    {k.includes('def') === false && view === 'general' && <rect x={x.x + 3} y={x.y + 3} width={x.width - 6} height={x.height - 6} rx={rounded ? 10 : 2} fill="none" stroke="var(--line-2)" strokeWidth={0.6} />}
    <text x={x.x + x.width / 2} y={x.y + 14} textAnchor="middle" fontSize="9.5" fill="var(--ink-3)">«{k}»</text>
    <text x={x.x + x.width / 2} y={x.y + 29} textAnchor="middle" fontSize="12.5" fontWeight={700} fill="var(--ink)"
      onDoubleClick={e => { e.stopPropagation(); onRename?.(n.ref || n.id, n.name) }}>{n.short ? <tspan fill="#c2185b" fontWeight={500}>{n.short} </tspan> : null}{n.name}{n.type ? <tspan fontWeight={400}> : {n.type}</tspan> : null}</text>
    {st && <g><circle cx={x.x + x.width - 12} cy={x.y + 12} r={5} fill={st} /><title>{n.status}</title></g>}
    {lx?.findings?.length > 0 && <g><rect x={x.x + 4} y={x.y + 4} width={22} height={13} rx={6} fill={lx.findings.some((f: any) => f.severity === 'critical') ? 'var(--bad)' : 'var(--warn)'} /><text x={x.x + 15} y={x.y + 14} fontSize="9" textAnchor="middle" fill="#fff">{lx.findings.length}</text><title>{lx.findings.map((f: any) => `${f.id} ${f.severity}: ${f.title}`).join('\n')}</title></g>}
    {comps.map((c: any, ci: number) => { const y0 = yy; yy += 18 + Math.min(c.lines.length, MAXL + 1) * LH
      return <g key={ci}>
        <line x1={x.x} x2={x.x + x.width} y1={y0} y2={y0} stroke="var(--line-2)" />
        <text x={x.x + x.width / 2} y={y0 + 12} textAnchor="middle" fontSize="9" fill="var(--ink-4)" fontStyle="italic">{c.title}</text>
        {c.lines.slice(0, MAXL).map((l: any, li: number) => <text key={li} x={x.x + PAD} y={y0 + 27 + li * LH} fontSize="10.5" fill={c.title === 'status' ? (n.status ? STATUS_COLOR[n.status] : 'var(--ink-2)') : 'var(--ink-2)'}
          onClick={e => { if (l.id) { e.stopPropagation(); onSelect(l.id, l.line) } }} onDoubleClick={e => { if (l.id && c.title === 'attributes') { e.stopPropagation(); onEditValue?.(l.id, l.text) } }}>
          {l.text.length > 64 ? l.text.slice(0, 62) + '…' : l.text}<title>{l.text}</title></text>)}
        {c.lines.length > MAXL && <text x={x.x + PAD} y={y0 + 27 + MAXL * LH} fontSize="10" fill="var(--ink-4)">+{c.lines.length - MAXL} more</text>}
      </g> })}
    {n.doc && view !== 'interconnection' && <title>{n.doc}</title>}
  </g>
}
