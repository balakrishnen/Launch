// Modelica diagram: every component drawn with its library icon (the Icon annotation graphics, inherited through
// extends), its connectors where the library places them, and the connections as wires coloured like their
// connectors. Models without placement annotations are laid out with ELK; components can be dragged and the layout
// saved into the .mo file as standard Placement and Line annotations, so Dymola and OMEdit show the same diagram.
import { useEffect, useMemo, useRef, useState } from 'react'
import ELK from 'elkjs/lib/elk.bundled.js'

const elk = new ELK()
const U = 4            // px per diagram unit
const SIZE = 20        // default component extent in diagram units (Modelica's usual 20 x 20)

type Prim = any
export type MoComp = { name: string; cls: string; comment?: string; icon: Prim[]; ports: { name: string; cls: string; origin: number[]; extent: number[][]; rotation: number; icon: Prim[] }[]; placement?: any; modifiers: Record<string, any> }
export type MoDiagram = { ok: boolean; model: string; components: MoComp[]; connections: { a: string[]; b: string[]; points?: number[][] | null; color?: number[] | null }[]; parameters: Record<string, any>; has_layout: boolean; errors?: string[] }

const rgb = (c: any, fb = 'none') => Array.isArray(c) && c.length === 3 ? `rgb(${c[0]},${c[1]},${c[2]})` : fb
const portCenter = (p: any) => { const e = p.extent || [[-10, -10], [10, 10]]; const o = p.origin || [0, 0]; return [o[0] + (e[0][0] + e[1][0]) / 2, o[1] + (e[0][1] + e[1][1]) / 2] }
const portRGB = (p: any): number[] | null => { for (const g of p?.icon || []) { if (g.kind === 'line' && Array.isArray(g.color)) return g.color; if (Array.isArray(g.lineColor)) return g.lineColor } return null }
const portColor = (p: any) => { for (const g of p?.icon || []) { if (g.kind === 'line' && g.color) return rgb(g.color); if (g.lineColor && (g.fillPattern === 'Solid' || g.kind === 'rect' || g.kind === 'polygon')) return rgb(g.lineColor) } return 'var(--ink-2)' }

function subst(s: string, c: MoComp, params: Record<string, any>) {
  return String(s || '').replace(/%name/g, c.name).replace(/%class/g, c.cls.split('.').pop() || '').replace(/%(\w+)/g, (_, k) => {
    const v = c.modifiers?.[k]; if (v === undefined || v === null) return ''
    const pv = params[String(v)]; return pv !== undefined ? String(pv) : String(v)
  })
}

// one graphic primitive in icon (y-up) coordinates
function Prim({ g, comp, params }: { g: Prim; comp: MoComp; params: Record<string, any> }) {
  const o = g.origin || [0, 0], rot = g.rotation || 0
  const tf = `translate(${o[0]},${o[1]}) rotate(${rot})`
  const fill = g.fillPattern && g.fillPattern !== 'None' ? rgb(g.fillColor, 'none') : 'none'
  const stroke = g.pattern === 'None' ? 'none' : rgb(g.lineColor || g.color, 'var(--ink)')
  const sw = Math.max(0.6, (g.thickness || 0.25) * 3)
  const dash = g.pattern === 'Dash' ? '6 4' : g.pattern === 'Dot' ? '1.5 3' : undefined
  const common = { stroke, strokeWidth: sw, strokeDasharray: dash, vectorEffect: 'non-scaling-stroke' as any }
  if (g.kind === 'rect') { const [[x1, y1], [x2, y2]] = g.extent; return <rect transform={tf} x={Math.min(x1, x2)} y={Math.min(y1, y2)} width={Math.abs(x2 - x1)} height={Math.abs(y2 - y1)} rx={g.radius || 0} fill={fill} {...common} /> }
  if (g.kind === 'ellipse') { const [[x1, y1], [x2, y2]] = g.extent; return <ellipse transform={tf} cx={(x1 + x2) / 2} cy={(y1 + y2) / 2} rx={Math.abs(x2 - x1) / 2} ry={Math.abs(y2 - y1) / 2} fill={fill} {...common} /> }
  if (g.kind === 'polygon') return <polygon transform={tf} points={(g.points || []).map((p: number[]) => p.join(',')).join(' ')} fill={fill} {...common} />
  if (g.kind === 'line') return <polyline transform={tf} points={(g.points || []).map((p: number[]) => p.join(',')).join(' ')} fill="none" stroke={rgb(g.color, 'var(--ink)')} strokeWidth={Math.max(0.8, (g.thickness || 0.25) * 3)} strokeDasharray={dash} vectorEffect="non-scaling-stroke" />
  if (g.kind === 'text') {
    const [[x1, y1], [x2, y2]] = g.extent; const h = Math.abs(y2 - y1) || 20, w = Math.abs(x2 - x1) || 100
    const txt = subst(g.text, comp, params); if (!txt) return null
    const fs = Math.min(h * 0.85, (w / Math.max(txt.length, 1)) * 1.8, g.fontSize ? g.fontSize * 4 : 999)
    const x = g.align === 'Left' ? Math.min(x1, x2) : g.align === 'Right' ? Math.max(x1, x2) : (x1 + x2) / 2
    return <g transform={tf}><text transform={`translate(${x},${(y1 + y2) / 2}) scale(1,-1)`} textAnchor={g.align === 'Left' ? 'start' : g.align === 'Right' ? 'end' : 'middle'} dominantBaseline="central"
      fontSize={Math.max(fs, 8)} fill={rgb(g.textColor || g.lineColor, 'var(--ink)')} fontFamily="Arial, sans-serif">{txt}</text></g>
  }
  return null
}

type Pos = Record<string, { x: number; y: number; rot: number; w: number; h: number; flipX?: boolean; flipY?: boolean }>   // diagram units, centre, y-up

function fromPlacement(c: MoComp) {
  const t = c.placement || {}; const e = t.extent || [[-10, -10], [10, 10]]; const o = t.origin || [0, 0]
  return { x: o[0] + (e[0][0] + e[1][0]) / 2, y: o[1] + (e[0][1] + e[1][1]) / 2, rot: t.rotation || 0, w: Math.abs(e[1][0] - e[0][0]) || SIZE, h: Math.abs(e[1][1] - e[0][1]) || SIZE, flipX: e[1][0] < e[0][0], flipY: e[1][1] < e[0][1] }
}

// a connector's centre in diagram units (y-up), through the component's placement
function portXY(p: any, pos: any) {
  const [px, py] = portCenter(p)
  let x = px / 200 * pos.w * (pos.flipX ? -1 : 1), y = py / 200 * pos.h * (pos.flipY ? -1 : 1)
  const r = (pos.rot || 0) * Math.PI / 180
  return [pos.x + x * Math.cos(r) - y * Math.sin(r), pos.y + x * Math.sin(r) + y * Math.cos(r)]
}

async function autoLayout(d: MoDiagram, aspect = 1.6): Promise<{ pos: Pos; routes: Record<number, number[][]> }> {
  const px = (v: number) => v * U
  const g: any = {
    id: 'root', layoutOptions: { 'elk.algorithm': 'layered', 'elk.direction': 'RIGHT', 'elk.edgeRouting': 'ORTHOGONAL', 'elk.spacing.nodeNode': '28', 'elk.layered.spacing.nodeNodeBetweenLayers': '40', 'elk.spacing.edgeNode': '14', 'elk.json.edgeCoords': 'ROOT', 'elk.portConstraints': 'FIXED_POS',
      'elk.aspectRatio': String(aspect), 'elk.layered.wrapping.strategy': 'MULTI_EDGE', 'elk.layered.wrapping.additionalEdgeSpacing': '20' },
    children: d.components.map(c => ({
      id: c.name, width: px(SIZE), height: px(SIZE),
      ports: c.ports.map(p => { const [x, y] = portCenter(p); return { id: `${c.name}.${p.name}`, width: 6, height: 6, x: (x + 100) / 200 * px(SIZE) - 3, y: (100 - y) / 200 * px(SIZE) - 3 } }),
    })),
    edges: d.connections.map((cn, i) => ({ id: 'e' + i, sources: [cn.a.length > 1 ? cn.a.join('.') : cn.a[0]], targets: [cn.b.length > 1 ? cn.b.join('.') : cn.b[0]] }))
      .filter(e => { const ok = (s: string) => d.components.some(c => c.name === s || c.ports.some(p => `${c.name}.${p.name}` === s)); return ok(e.sources[0]) && ok(e.targets[0]) }),
  }
  const out: any = await elk.layout(g)
  const pos: Pos = {}
  for (const n of out.children) pos[n.id] = { x: (n.x + n.width / 2) / U, y: -(n.y + n.height / 2) / U, rot: 0, w: SIZE, h: SIZE }
  const routes: Record<number, number[][]> = {}
  for (const e of out.edges || []) { const s = e.sections?.[0]; if (!s) continue; routes[+e.id.slice(1)] = [s.startPoint, ...(s.bendPoints || []), s.endPoint].map((p: any) => [p.x / U, -p.y / U]) }
  return { pos, routes }
}

export function ModelicaDiagram({ data, onSaveLayout, onPick, picked }: { data: MoDiagram; onSaveLayout?: (layout: any) => void; onPick?: (c: MoComp | null) => void; picked?: string | null }) {
  const [pos, setPos] = useState<Pos>({})
  const [routes, setRoutes] = useState<Record<number, number[][]>>({})
  const [moved, setMoved] = useState(false)
  const [tf, setTf] = useState({ x: 0, y: 0, k: 1 })
  const svg = useRef<SVGSVGElement>(null)
  const drag = useRef<any>(null)
  useEffect(() => {
    setMoved(false)
    if (data.has_layout) { const p: Pos = {}; data.components.forEach(c => { p[c.name] = fromPlacement(c) }); setPos(p); const r: any = {}; data.connections.forEach((c, i) => { if (c.points) r[i] = c.points }); setRoutes(r) }
    else { const r = svg.current?.getBoundingClientRect(); autoLayout(data, r && r.height ? r.width / r.height : 1.6).then(({ pos, routes }) => { setPos(pos); setRoutes(routes) }) }
  }, [data])
  const bounds = useMemo(() => {
    const xs: number[] = [], ys: number[] = []
    Object.values(pos).forEach(p => { xs.push(p.x - p.w, p.x + p.w); ys.push(p.y - p.h, p.y + p.h) })
    if (!xs.length) return { x0: -100, y0: -100, x1: 100, y1: 100 }
    return { x0: Math.min(...xs) - 10, y0: Math.min(...ys) - 14, x1: Math.max(...xs) + 10, y1: Math.max(...ys) + 14 }
  }, [pos])
  const fit = () => { const el = svg.current; if (!el) return; const r = el.getBoundingClientRect(); const w = (bounds.x1 - bounds.x0) * U, h = (bounds.y1 - bounds.y0) * U; const k = Math.min(2.6, Math.max(0.2, Math.min((r.width - 30) / w, (r.height - 30) / h))); setTf({ k, x: (r.width - w * k) / 2 - bounds.x0 * U * k, y: (r.height - h * k) / 2 + bounds.y1 * U * k }) }
  useEffect(() => { fit() }, [bounds.x0, bounds.y0, bounds.x1, bounds.y1]) // eslint-disable-line
  const compByName = useMemo(() => Object.fromEntries(data.components.map(c => [c.name, c])), [data])
  const end = (ref: string[]) => { const c = compByName[ref[0]]; const p = pos[ref[0]]; if (!c || !p) return null; if (ref.length === 1) return [p.x, p.y]; const port = c.ports.find(q => q.name === ref[1]); return port ? portXY(port, p) : [p.x, p.y] }
  const wire = (cn: any, i: number) => {
    const a = end(cn.a), b = end(cn.b); if (!a || !b) return null
    let pts = routes[i] && !moved ? routes[i] : null
    if (!pts) { const mx = (a[0] + b[0]) / 2; pts = [a, [mx, a[1]], [mx, b[1]], b] }
    const portA = compByName[cn.a[0]]?.ports.find(q => q.name === cn.a[1])
    const color = cn.color ? rgb(cn.color) : portColor(portA)
    return <polyline key={i} points={pts.map(p => `${p[0] * U},${-p[1] * U}`).join(' ')} fill="none" stroke={color} strokeWidth={1.6} />
  }
  const onDown = (e: React.MouseEvent, name: string) => { e.stopPropagation(); const p = pos[name]; drag.current = { name, sx: e.clientX, sy: e.clientY, x: p.x, y: p.y, moved: false } }
  const onMove = (e: React.MouseEvent) => {
    const d = drag.current; if (!d) return
    if (d.pan) { setTf(t => ({ ...t, x: d.tx + e.clientX - d.sx, y: d.ty + e.clientY - d.sy })); return }
    const dx = (e.clientX - d.sx) / tf.k / U, dy = -(e.clientY - d.sy) / tf.k / U
    if (Math.abs(dx) + Math.abs(dy) > 0.5) { d.moved = true; setMoved(true) }
    setPos(p => ({ ...p, [d.name]: { ...p[d.name], x: Math.round((d.x + dx) / 2) * 2, y: Math.round((d.y + dy) / 2) * 2 } }))
  }
  const onUp = () => { const d = drag.current; drag.current = null; if (d && !d.pan && !d.moved) onPick?.(compByName[d.name] || null) }
  const save = () => onSaveLayout?.({
    placements: Object.fromEntries(Object.entries(pos).map(([n, p]) => [n, { origin: [Math.round(p.x), Math.round(p.y)], extent: [[-p.w / 2, -p.h / 2], [p.w / 2, p.h / 2]], rotation: p.rot }])),
    lines: data.connections.map((cn, i) => { const a = end(cn.a), b = end(cn.b); if (!a || !b) return null; const mx = Math.round((a[0] + b[0]) / 2)
      const pts = routes[i] && !moved ? routes[i] : [a, [mx, a[1]], [mx, b[1]], b]
      return { a: cn.a, b: cn.b, points: pts.map(p => p.map(Math.round)), color: cn.color || portRGB(compByName[cn.a[0]]?.ports.find(q => q.name === cn.a[1])) } }),
  })
  return <div style={{ position: 'relative', width: '100%', height: '100%', background: 'var(--surface)' }}>
    <div style={{ position: 'absolute', right: 8, top: 8, zIndex: 2, display: 'flex', gap: 4 }}>
      <button className="btn ghost sm" onClick={() => setTf(t => ({ ...t, k: t.k * 1.2 }))}>+</button>
      <button className="btn ghost sm" onClick={() => setTf(t => ({ ...t, k: t.k / 1.2 }))}>−</button>
      <button className="btn ghost sm" onClick={fit}>fit</button>
      {onSaveLayout && <button className="btn sm" onClick={save} title="Write Placement and Line annotations into the .mo, so Dymola and OMEdit show this layout">{data.has_layout && !moved ? 'Layout saved' : 'Save layout to .mo'}</button>}
    </div>
    <svg ref={svg} width="100%" height="100%" onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={() => { drag.current = null }}
      onMouseDown={e => { drag.current = { pan: true, sx: e.clientX, sy: e.clientY, tx: tf.x, ty: tf.y }; onPick?.(null) }}
      onWheel={e => { const r = svg.current!.getBoundingClientRect(); const mx = e.clientX - r.left, my = e.clientY - r.top; const f = e.deltaY < 0 ? 1.1 : 1 / 1.1; setTf(t => ({ k: t.k * f, x: mx - (mx - t.x) * f, y: my - (my - t.y) * f })) }}>
      <defs><pattern id="mogrid" width={10 * U} height={10 * U} patternUnits="userSpaceOnUse"><path d={`M ${10 * U} 0 L 0 0 0 ${10 * U}`} fill="none" stroke="var(--line)" strokeWidth={0.5} /></pattern></defs>
      <g transform={`translate(${tf.x},${tf.y}) scale(${tf.k})`}>
        <rect x={bounds.x0 * U} y={-bounds.y1 * U} width={(bounds.x1 - bounds.x0) * U} height={(bounds.y1 - bounds.y0) * U} fill="url(#mogrid)" />
        {data.connections.map(wire)}
        {data.components.map(c => { const p = pos[c.name]; if (!p) return null
          const sx = p.w / 200 * U * (p.flipX ? -1 : 1), sy = p.h / 200 * U * (p.flipY ? -1 : 1)
          return <g key={c.name} transform={`translate(${p.x * U},${-p.y * U}) rotate(${-p.rot}) scale(${sx},${-sy})`} style={{ cursor: 'move' }} onMouseDown={e => onDown(e, c.name)}>
            <rect x={-100} y={-100} width={200} height={200} fill="transparent" stroke={picked === c.name ? 'var(--link)' : 'none'} strokeWidth={2} vectorEffect="non-scaling-stroke" strokeDasharray="4 3" />
            {c.icon.map((g, i) => <Prim key={i} g={g} comp={c} params={data.parameters} />)}
            {c.ports.map(pt => { const e = pt.extent || [[-10, -10], [10, 10]]; const o = pt.origin || [0, 0]
              const cx = o[0] + (e[0][0] + e[1][0]) / 2, cy = o[1] + (e[0][1] + e[1][1]) / 2, w = Math.abs(e[1][0] - e[0][0]), h = Math.abs(e[1][1] - e[0][1])
              return <g key={pt.name} transform={`translate(${cx},${cy}) rotate(${pt.rotation || 0}) scale(${w / 200},${h / 200})`}><title>{`${c.name}.${pt.name} : ${pt.cls}`}</title>
                {pt.icon.filter((g: any) => g.kind !== 'text').map((g, i) => <Prim key={i} g={g} comp={c} params={data.parameters} />)}</g> })}
            <title>{`${c.name} : ${c.cls}${c.comment ? '\n' + c.comment : ''}`}</title>
          </g> })}
      </g>
    </svg>
  </div>
}
