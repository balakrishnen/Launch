// Modelica diagram: every component drawn with its library icon (the Icon annotation graphics, inherited through
// extends), its connectors where the library places them, and the connections as wires coloured like their
// connectors. Models without placement annotations are laid out with ELK; components can be dragged and the layout
// saved into the .mo file as standard Placement and Line annotations, so Dymola and OMEdit show the same diagram.
import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { assignPorts, route, type PortSpec, type Tile } from './moRouter'
import { THUMB_DEFS, Thumb, thumbKind } from './moThumbs'
import ELK from 'elkjs/lib/elk.bundled.js'

const elk = new ELK()
const U = 4            // px per diagram unit
const SIZE = 20        // default component extent in diagram units (Modelica's usual 20 x 20)
const TW = 32, TH = 24 // toy tiles: 128 x 96 px
export type Look = 'toy' | 'classic'
const LABEL = 34     // px under a toy tile for its name and key value
const even = (v: number) => Math.round(v / 2) * 2
const labelBelow = (c: MoComp, params: Record<string, any>) => keyParam(c, params) ? 14 : 9   // diagram units under a tile
// toy tiles are bigger than 20 x 20 icons: spread a saved layout just enough that tiles and labels keep a wiring
// channel between them (undone when saving, so the .mo keeps its own coordinates)
function spreadFor(p: Pos) {
  const a = Object.values(p); let s = 1
  for (let i = 0; i < a.length; i++) for (let j = i + 1; j < a.length; j++) {
    const dx = Math.abs(a[i].x - a[j].x), dy = Math.abs(a[i].y - a[j].y)
    const nx = dx > 0.1 ? (TW + 18) / dx : Infinity, ny = dy > 0.1 ? (TH + 14 + 18) / dy : Infinity
    s = Math.max(s, Math.min(nx, ny))
  }
  return Math.min(s, 4)
}
const dims = (look: Look) => look === 'toy' ? { w: TW, h: TH } : { w: SIZE, h: SIZE }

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
  let [px, py] = portCenter(p)
  px = Math.max(-100, Math.min(100, px)); py = Math.max(-100, Math.min(100, py))
  let x = px / 200 * pos.w * (pos.flipX ? -1 : 1), y = py / 200 * pos.h * (pos.flipY ? -1 : 1)
  const r = (pos.rot || 0) * Math.PI / 180
  return [pos.x + x * Math.cos(r) - y * Math.sin(r), pos.y + x * Math.sin(r) + y * Math.cos(r)]
}

async function autoLayout(d: MoDiagram, aspect = 1.6, look: Look = 'toy'): Promise<{ pos: Pos; routes: Record<number, number[][]> }> {
  const px = (v: number) => v * U
  const { w: NW, h: NH } = dims(look)
  const g: any = {
    id: 'root', layoutOptions: { 'elk.algorithm': 'layered', 'elk.direction': 'RIGHT', 'elk.edgeRouting': 'ORTHOGONAL', 'elk.spacing.nodeNode': look === 'toy' ? '64' : '28', 'elk.layered.spacing.nodeNodeBetweenLayers': look === 'toy' ? '88' : '40', 'elk.spacing.edgeNode': '14', 'elk.json.edgeCoords': 'ROOT', 'elk.portConstraints': look === 'toy' ? 'FREE' : 'FIXED_POS',
      'elk.aspectRatio': String(aspect), 'elk.layered.wrapping.strategy': 'MULTI_EDGE', 'elk.layered.wrapping.additionalEdgeSpacing': '20' },
    children: d.components.map(c => ({
      id: c.name, width: px(NW), height: px(NH) + (look === 'toy' ? LABEL : 0),
      ports: c.ports.map(p => { const [x, y] = portCenter(p); return { id: `${c.name}.${p.name}`, width: 6, height: 6, x: Math.max(0, Math.min(1, (x + 100) / 200)) * px(NW) - 3, y: Math.max(0, Math.min(1, (100 - y) / 200)) * px(NH) - 3 } }),
    })),
    edges: d.connections.map((cn, i) => ({ id: 'e' + i, sources: [cn.a.length > 1 ? cn.a.join('.') : cn.a[0]], targets: [cn.b.length > 1 ? cn.b.join('.') : cn.b[0]] }))
      .filter(e => { const ok = (s: string) => d.components.some(c => c.name === s || c.ports.some(p => `${c.name}.${p.name}` === s)); return ok(e.sources[0]) && ok(e.targets[0]) }),
  }
  const out: any = await elk.layout(g)
  const pos: Pos = {}
  for (const n of out.children) pos[n.id] = { x: even((n.x + n.width / 2) / U), y: even(-(n.y + px(NH) / 2) / U), rot: 0, w: NW, h: NH }
  const routes: Record<number, number[][]> = {}
  for (const e of out.edges || []) { const s = e.sections?.[0]; if (!s) continue; routes[+e.id.slice(1)] = [s.startPoint, ...(s.bendPoints || []), s.endPoint].map((p: any) => [p.x / U, -p.y / U]) }
  return { pos, routes }
}

export function ModelicaDiagram({ data, onSaveLayout, onPick, picked }: { data: MoDiagram; onSaveLayout?: (layout: any) => void; onPick?: (c: MoComp | null) => void; picked?: string | null }) {
  const [look, setLook] = useState<Look>(() => { try { return (localStorage.getItem('launch.moLook') as Look) || 'toy' } catch { return 'toy' } })
  useEffect(() => { try { localStorage.setItem('launch.moLook', look) } catch { /* */ } }, [look])
  const [pos, setPos] = useState<Pos>({})
  const [routes, setRoutes] = useState<Record<number, number[][]>>({})
  const [moved, setMoved] = useState(false)
  const [spread, setSpread] = useState(1)
  const [tf, setTf] = useState({ x: 0, y: 0, k: 1 })
  const svg = useRef<SVGSVGElement>(null)
  const drag = useRef<any>(null)
  useEffect(() => {
    setMoved(false)
    if (data.has_layout) { const p: Pos = {}; data.components.forEach(c => { p[c.name] = fromPlacement(c) })
      const k = look === 'toy' ? spreadFor(p) : 1; setSpread(k)
      if (look === 'toy') for (const n of Object.keys(p)) p[n] = { ...p[n], x: even(p[n].x * k), y: even(p[n].y * k), w: TW, h: TH, rot: 0, flipX: false, flipY: false }
      setPos(p); const r: any = {}; data.connections.forEach((c, i) => { if (c.points) r[i] = c.points }); setRoutes(look === 'toy' ? {} : r) }
    else { setSpread(1); const r = svg.current?.getBoundingClientRect(); autoLayout(data, r && r.height ? r.width / r.height : 1.6, look).then(({ pos, routes }) => { setPos(pos); setRoutes(routes) }) }
  }, [data, look])
  const bounds = useMemo(() => {
    const xs: number[] = [], ys: number[] = []
    Object.values(pos).forEach(p => { xs.push(p.x - p.w, p.x + p.w); ys.push(p.y - p.h, p.y + p.h) })
    if (!xs.length) return { x0: -100, y0: -100, x1: 100, y1: 100 }
    return { x0: Math.min(...xs) - 10, y0: Math.min(...ys) - (look === 'toy' ? 20 : 14), x1: Math.max(...xs) + 10, y1: Math.max(...ys) + 14 }
  }, [pos, look])
  const fit = () => { const el = svg.current; if (!el) return; const r = el.getBoundingClientRect(); const w = (bounds.x1 - bounds.x0) * U, h = (bounds.y1 - bounds.y0) * U; const k = Math.min(2.6, Math.max(0.2, Math.min((r.width - 30) / w, (r.height - 30) / h))); setTf({ k, x: (r.width - w * k) / 2 - bounds.x0 * U * k, y: (r.height - h * k) / 2 + bounds.y1 * U * k }) }
  useEffect(() => { fit() }, [bounds.x0, bounds.y0, bounds.x1, bounds.y1]) // eslint-disable-line
  const compByName = useMemo(() => Object.fromEntries(data.components.map(c => [c.name, c])), [data])
  // toy look: ports on the sides that face their partners, wires routed around tiles (see moRouter.ts)
  const routedPos = useDeferredValue(pos)
  const toy = useMemo(() => {
    if (look !== 'toy' || !Object.keys(routedPos).length) return null
    const tiles: Tile[] = data.components.filter(c => routedPos[c.name]).map(c => ({ name: c.name, x: routedPos[c.name].x, y: routedPos[c.name].y, w: TW, h: TH, below: labelBelow(c, data.parameters) }))
    const ports: PortSpec[] = []
    data.components.forEach(c => c.ports.forEach(p => ports.push({ key: `${c.name}.${p.name}`, comp: c.name, causal: /Input$/.test(p.cls) ? 'in' : /Output$/.test(p.cls) ? 'out' : null, icon: portCenter(p) as [number, number] })))
    const key = (r: string[]) => r.join('.')
    for (const cn of data.connections) for (const r of [cn.a, cn.b]) if (r.length === 1 && compByName[r[0]] && !ports.some(p => p.key === r[0])) ports.push({ key: r[0], comp: r[0], causal: null, icon: [0, 0] })
    const conns = data.connections.map(cn => ({ a: key(cn.a), b: key(cn.b) }))
    const t0 = performance.now()
    const pp = assignPorts(tiles, ports, conns)
    const r = route(tiles, pp, conns)
    return { pp, ...r, ms: performance.now() - t0, at: routedPos }
  }, [look, routedPos, data, compByName])
  useEffect(() => { if (toy) (window as any).__moRouteMs = toy.ms }, [toy])
  const end = (ref: string[]) => { const c = compByName[ref[0]]; const p = pos[ref[0]]; if (!c || !p) return null; if (ref.length === 1) return [p.x, p.y]; const port = c.ports.find(q => q.name === ref[1]); return port ? portXY(port, p) : [p.x, p.y] }
  const wire = (cn: any, i: number) => {
    const a = end(cn.a), b = end(cn.b); if (!a || !b) return null
    let pts = routes[i] && !moved ? routes[i] : null
    if (!pts) { const mx = (a[0] + b[0]) / 2; pts = [a, [mx, a[1]], [mx, b[1]], b] }
    const portA = compByName[cn.a[0]]?.ports.find(q => q.name === cn.a[1])
    if (look === 'toy') {
      const dom = domainOfPort(portA, compByName[cn.a[0]])
      const d = roundedPath(pts.map(p => [p[0] * U, -p[1] * U]), 10)
      const sig = dom === 'signal'
      return <g key={i}><path d={d} fill="none" stroke={DOM[dom].dark} strokeWidth={sig ? 4 : 7} strokeLinecap="round" strokeLinejoin="round" />
        <path d={d} fill="none" stroke={DOM[dom].base} strokeWidth={sig ? 2 : 4} strokeLinecap="round" strokeLinejoin="round" />
        {!sig && <path d={d} fill="none" stroke="rgba(255,255,255,.55)" strokeWidth={1.2} strokeLinecap="round" strokeLinejoin="round" transform="translate(-0.8,-1)" />}</g>
    }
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
    placements: Object.fromEntries(Object.entries(pos).map(([n, p]) => { const w = look === 'toy' ? SIZE : p.w, h = look === 'toy' ? SIZE : p.h; const k = look === 'toy' ? 1 / spread : 1; return [n, { origin: [Math.round(p.x * k), Math.round(p.y * k)], extent: [[-w / 2, -h / 2], [w / 2, h / 2]], rotation: p.rot }] })),
    lines: data.connections.map((cn, i) => { const a = end(cn.a), b = end(cn.b); if (!a || !b) return null; const mx = Math.round((a[0] + b[0]) / 2)
      const k = look === 'toy' ? 1 / spread : 1
      const pts = look === 'toy' ? (toy?.conn[i] || [a, [mx, a[1]], [mx, b[1]], b]) : routes[i] && !moved ? routes[i] : [a, [mx, a[1]], [mx, b[1]], b]
      let out = pts.map(p => p.map(v => Math.round(v * k)))
      if (look === 'toy') {
        // end on the library icon's own connectors (20 x 20 placement), as Dymola and OMEdit will draw them
        const icon = (ref: string[]) => { const c = compByName[ref[0]], q = pos[ref[0]]; if (!c || !q) return null; const o = { x: Math.round(q.x * k), y: Math.round(q.y * k), rot: 0, w: SIZE, h: SIZE }
          const port = c.ports.find(z => z.name === ref[1]); return (port ? portXY(port, o) : [o.x, o.y]).map(Math.round) }
        const ia = icon(cn.a), ib = icon(cn.b)
        if (ia && ib && out.length >= 2) {
          const inner = out.slice(1, -1)
          if (!inner.length) out = [ia, [ib[0], ia[1]], ib]
          else { const f = inner[0], l = inner[inner.length - 1]
            out = [ia, [f[0], ia[1]], ...inner, [l[0], ib[1]], ib] }
          out = out.filter((p, i) => !i || p[0] !== out[i - 1][0] || p[1] !== out[i - 1][1])
        }
      }
      return { a: cn.a, b: cn.b, points: out, color: cn.color || portRGB(compByName[cn.a[0]]?.ports.find(q => q.name === cn.a[1])) } }),
  })
  return <div style={{ position: 'relative', width: '100%', height: '100%', background: look === 'toy' ? 'radial-gradient(120% 90% at 50% 0%, color-mix(in srgb, #7cc8ff 22%, var(--surface)) 0%, var(--surface) 60%, color-mix(in srgb, #8fe3a3 18%, var(--surface)) 100%)' : 'var(--surface)' }}>
    <div style={{ position: 'absolute', right: 8, top: 8, zIndex: 2, display: 'flex', gap: 4 }}>
      <button className="btn ghost sm" onClick={() => setTf(t => ({ ...t, k: t.k * 1.2 }))}>+</button>
      <button className="btn ghost sm" onClick={() => setTf(t => ({ ...t, k: t.k / 1.2 }))}>−</button>
      <button className={'chip' + (look === 'toy' ? ' on' : '')} onClick={() => setLook('toy')} title="Chunky 3D tiles">3D tiles</button>
      <button className={'chip' + (look === 'classic' ? ' on' : '')} onClick={() => setLook('classic')} title="The library's own Modelica icons">classic icons</button>
      <button className="btn ghost sm" onClick={fit}>fit</button>
      {onSaveLayout && <button className="btn sm" onClick={save} title="Write Placement and Line annotations into the .mo, so Dymola and OMEdit show this layout">{data.has_layout && !moved ? 'Layout saved' : 'Save layout to .mo'}</button>}
    </div>
    <svg ref={svg} width="100%" height="100%" onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={() => { drag.current = null }}
      onMouseDown={e => { drag.current = { pan: true, sx: e.clientX, sy: e.clientY, tx: tf.x, ty: tf.y }; onPick?.(null) }}
      onWheel={e => { const r = svg.current!.getBoundingClientRect(); const mx = e.clientX - r.left, my = e.clientY - r.top; const f = e.deltaY < 0 ? 1.1 : 1 / 1.1; setTf(t => ({ k: t.k * f, x: mx - (mx - t.x) * f, y: my - (my - t.y) * f })) }}>
      <defs><pattern id="mogrid" width={10 * U} height={10 * U} patternUnits="userSpaceOnUse">{look === 'toy' ? <circle cx={1.5} cy={1.5} r={1.5} fill="color-mix(in srgb, var(--ink) 12%, transparent)" /> : <path d={`M ${10 * U} 0 L 0 0 0 ${10 * U}`} fill="none" stroke="var(--line)" strokeWidth={0.5} />}</pattern>
        <filter id="toyShadow" x="-30%" y="-30%" width="160%" height="170%"><feGaussianBlur stdDeviation="4" /></filter>
        <linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#fff" stopOpacity=".55" /><stop offset=".45" stopColor="#fff" stopOpacity=".08" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></linearGradient>
        {Object.entries(DOM).map(([k, d]) => <linearGradient key={k} id={`face-${k}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={d.light} /><stop offset="1" stopColor={d.base} /></linearGradient>)}
        {THUMB_DEFS}
        {Object.entries(DOM).map(([k, d]) => <radialGradient key={k} id={`stud-${k}`} cx=".35" cy=".3" r=".8"><stop offset="0" stopColor="#fff" /><stop offset=".25" stopColor={d.light} /><stop offset="1" stopColor={d.dark} /></radialGradient>)}
      </defs>
      <g transform={`translate(${tf.x},${tf.y}) scale(${tf.k})`}>
        <rect x={bounds.x0 * U} y={-bounds.y1 * U} width={(bounds.x1 - bounds.x0) * U} height={(bounds.y1 - bounds.y0) * U} fill="url(#mogrid)" />
        {look === 'classic' && data.connections.map(wire)}
        {look === 'toy' && toy && toy.nets.map(n => {
          const [cn, ...pn] = n.keys[0].split('.'); const comp = compByName[cn]; const dom = domainOfPort(comp?.ports.find(q => q.name === pn.join('.')), comp); const D = DOM[dom]; const sig = dom === 'signal'
          const ds = n.paths.map(pts => roundedPath(pts.map(p => [p[0] * U, -p[1] * U]), 9))
          const lc = { fill: 'none', strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const }
          return <g key={n.id}>
            {ds.map((d, i) => <path key={'h' + i} d={d} stroke="var(--surface)" strokeWidth={sig ? 9 : 12} {...lc} />)}
            {ds.map((d, i) => <path key={'d' + i} d={d} stroke={D.dark} strokeWidth={sig ? 4 : 7} strokeDasharray={n.failed ? '6 5' : undefined} {...lc} />)}
            {ds.map((d, i) => <path key={'b' + i} d={d} stroke={D.base} strokeWidth={sig ? 2 : 4} strokeDasharray={n.failed ? '6 5' : undefined} {...lc} />)}
            {!sig && ds.map((d, i) => <path key={'l' + i} d={d} stroke="rgba(255,255,255,.55)" strokeWidth={1.2} transform="translate(-0.7,-0.9)" {...lc} />)}
            {n.junctions.map((j, i) => <circle key={'j' + i} cx={j[0] * U} cy={-j[1] * U} r={sig ? 4 : 6} fill={D.base} stroke={D.dark} strokeWidth={2} />)}
          </g> })}
        {look === 'toy' && data.components.map(c => { const p = pos[c.name]; if (!p) return null
          const rp = toy?.at[c.name]; const ox = rp ? p.x - rp.x : 0, oy = rp ? p.y - rp.y : 0
          const ports = c.ports.map(pt => { const q = toy?.pp[`${c.name}.${pt.name}`]; return q ? { name: pt.name, cls: pt.cls, x: q.x + ox, y: q.y + oy, side: q.side, dom: domainOfPort(pt, c) } : null }).filter(Boolean) as TilePort[]
          const self = toy?.pp[c.name]; if (self) ports.push({ name: '', cls: c.cls, x: self.x + ox, y: self.y + oy, side: self.side, dom: domainOfClass(c.cls) })
          return <ToyTile key={c.name} c={c} p={p} ports={ports} params={data.parameters} picked={picked === c.name} onDown={e => onDown(e, c.name)} /> })}
        {look === 'classic' && data.components.map(c => { const p = pos[c.name]; if (!p) return null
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

// ---------------------------------------------------------------- 3D toy tiles

const DOM: Record<string, { base: string; light: string; dark: string; label: string }> = {
  thermal: { base: '#ff6b3d', light: '#ffa27f', dark: '#c4401a', label: 'thermal' },
  rotational: { base: '#3f7cff', light: '#86adff', dark: '#2452c2', label: 'rotational' },
  translational: { base: '#18b4ec', light: '#74d7fb', dark: '#0d84ad', label: 'translational' },
  electrical: { base: '#ffbe1a', light: '#ffdb7a', dark: '#c98c00', label: 'electrical' },
  signal: { base: '#9b5cff', light: '#c6a2ff', dark: '#6b33cc', label: 'signal' },
  fluid: { base: '#13c6c0', light: '#7fe8e4', dark: '#0b928d', label: 'fluid' },
  sensor: { base: '#2ecc71', light: '#8ef0b5', dark: '#1d9a52', label: 'sensor' },
  ground: { base: '#8d99ae', light: '#c3cad6', dark: '#5f6b80', label: 'fixed' },
  other: { base: '#a0a7b4', light: '#d2d6de', dark: '#6f7684', label: '' },
}

function domainOfClass(cls: string): string {
  const c = cls || ''
  if (/Sensors?\./.test(c) && !/Blocks/.test(c)) return 'sensor'
  if (/Fixed$|Ground$/.test(c)) return 'ground'
  if (/Thermal|HeatTransfer|Heat/.test(c)) return 'thermal'
  if (/Rotational/.test(c)) return 'rotational'
  if (/Translational/.test(c)) return 'translational'
  if (/Electrical|Analog/.test(c)) return 'electrical'
  if (/Fluid|Media/.test(c)) return 'fluid'
  if (/Blocks/.test(c)) return 'signal'
  return 'other'
}
function domainOfPort(p: any, comp?: MoComp): string {
  const c = p?.cls || ''
  if (/HeatPort/.test(c)) return 'thermal'
  if (/Rotational.*Flange|Flange_[ab]$/.test(c) && /Rotational/.test(c)) return 'rotational'
  if (/Translational/.test(c)) return 'translational'
  if (/Electrical|Pin/.test(c)) return 'electrical'
  if (/Fluid/.test(c)) return 'fluid'
  if (/Real(Input|Output)|Boolean|Integer/.test(c)) return 'signal'
  return comp ? domainOfClass(comp.cls) : 'other'
}

// chunky white pictograms in a 24 x 24 box
function glyph(cls: string): string {
  const n = (cls || '').split('.').pop() || ''
  if (/Capacitor$|Inertia$|Mass$/.test(n)) return 'M5 9 L12 5 L19 9 L19 16 L12 20 L5 16 Z M5 9 L12 13 L19 9 M12 13 L12 20'
  if (/SpringDamper$/.test(n)) return 'M2 8 L6 8 L8 4 L11 12 L14 4 L16 8 L22 8 M2 17 L9 17 M9 14 L9 20 L15 20 M9 14 L15 14 M13 17 L22 17'
  if (/Spring$|Conductor$|Resistor$|Convection$/.test(n)) return 'M2 12 L5 12 L7 6 L10 18 L13 6 L16 18 L18 12 L22 12'
  if (/Damper$/.test(n)) return 'M2 12 L9 12 M9 7 L9 17 L17 17 M9 7 L17 7 M13 12 L22 12'
  if (/Temperature$/.test(n) && /Sensor/.test(cls)) return 'M10 4 A2 2 0 0 1 14 4 L14 14 A4 4 0 1 1 10 14 Z M12 10 L12 17'
  if (/Sensor$/.test(n)) return 'M4 16 A8 8 0 0 1 20 16 M12 16 L16 9 M8 16 L8 16'
  if (/Temperature$/.test(n)) return 'M12 3 L12 14 M8 18 A4 4 0 1 0 16 18 A4 4 0 1 0 8 18 M17 5 L21 5 M17 9 L21 9'
  if (/HeatFlow$|Torque$|Force$|Power$/.test(n)) return 'M13 2 L6 13 L11 13 L9 22 L18 9 L13 9 Z'
  if (/Sine$|Cosine$/.test(n)) return 'M2 12 C5 2 8 2 12 12 C16 22 19 22 22 12'
  if (/Pulse$|Square$|BooleanPulse$/.test(n)) return 'M2 17 L6 17 L6 7 L12 7 L12 17 L18 17 L18 7 L22 7'
  if (/Step$/.test(n)) return 'M2 17 L10 17 L10 7 L22 7'
  if (/Ramp$/.test(n)) return 'M2 17 L8 17 L16 7 L22 7'
  if (/Constant$/.test(n)) return 'M3 12 L21 12 M12 12 m-2.5 0 a2.5 2.5 0 1 0 5 0 a2.5 2.5 0 1 0 -5 0'
  if (/FirstOrder$|SecondOrder$|Filter$/.test(n)) return 'M3 19 C6 8 10 6 21 6 M3 19 L21 19'
  if (/PID$|PI$|LimPID$|PID_/.test(n)) return 'M3 19 L6 19 C8 4 11 4 13 12 C15 16 17 10 21 11'
  if (/Gain$/.test(n)) return 'M5 4 L20 12 L5 20 Z'
  if (/Add|Feedback|Sum/.test(n)) return 'M12 4 A8 8 0 1 0 12.01 4 M12 8 L12 16 M8 12 L16 12'
  if (/Fixed$|Ground$/.test(n)) return 'M4 14 L20 14 M6 14 L3 19 M10 14 L7 19 M14 14 L11 19 M18 14 L15 19 M12 5 L12 14'
  if (/Motor|Machine/.test(n)) return 'M12 4 A8 8 0 1 0 12.01 4 M8 15 L8 9 L12 13 L16 9 L16 15'
  if (/Pump$/.test(n)) return 'M12 4 A8 8 0 1 0 12.01 4 M10 8 L16 12 L10 16 Z'
  if (/Valve/.test(n)) return 'M3 7 L3 17 L21 7 L21 17 Z'
  return 'M7 7 L17 7 L17 17 L7 17 Z'
}

function roundedPath(pts: number[][], r: number): string {
  if (pts.length < 2) return ''
  let d = `M${pts[0][0]},${pts[0][1]}`
  for (let i = 1; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], [x2, y2] = pts[i + 1]
    const l1 = Math.hypot(x1 - x0, y1 - y0), l2 = Math.hypot(x2 - x1, y2 - y1)
    const rr = Math.min(r, l1 / 2, l2 / 2)
    if (rr < 0.5) { d += ` L${x1},${y1}`; continue }
    const ax = x1 - (x1 - x0) / l1 * rr, ay = y1 - (y1 - y0) / l1 * rr, bx = x1 + (x2 - x1) / l2 * rr, by = y1 + (y2 - y1) / l2 * rr
    d += ` L${ax},${ay} Q${x1},${y1} ${bx},${by}`
  }
  const e = pts[pts.length - 1]
  return d + ` L${e[0]},${e[1]}`
}

function keyParam(c: MoComp, params: Record<string, any>): string {
  const skip = new Set(['initType', 'y_start', 'controllerType', 'yMin', 'yMax', 'startTime', 'offset', 'phase', 'width'])
  for (const [k, v] of Object.entries(c.modifiers || {})) {
    if (v === null || v === undefined || typeof v === 'object' || skip.has(k)) continue
    const pv = params[String(v)]
    const val = pv !== undefined ? pv : v
    const sv = typeof val === 'number' ? (Math.abs(val) >= 1e4 || (Math.abs(val) < 1e-2 && val !== 0) ? val.toExponential(1) : String(+val.toPrecision(4))) : String(val)
    return `${k} = ${sv.length > 14 ? sv.slice(0, 13) + '…' : sv}`
  }
  return ''
}

type TilePort = { name: string; cls: string; x: number; y: number; side: string; dom: string }

function ToyTile({ c, p, ports, params, picked, onDown }: { c: MoComp; p: any; ports: TilePort[]; params: Record<string, any>; picked: boolean; onDown: (e: React.MouseEvent) => void }) {
  const [hover, setHover] = useState(false)
  const dom = domainOfClass(c.cls), D = DOM[dom]
  const W = p.w * U, H = p.h * U, X = p.x * U - W / 2, Y = -p.y * U - H / 2
  const DEPTH = 9, R = 16, IN = 7
  const lift = hover ? -3 : 0
  const kp = keyParam(c, params)
  const kind = thumbKind(c.name, c.cls, c.comment)
  const k = Math.min((W - 2 * IN - 6) / 64, (H - 2 * IN - 4) / 48)
  return <g style={{ cursor: 'move' }} onMouseDown={onDown} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
    <ellipse cx={X + W / 2} cy={Y + H + DEPTH + 6} rx={W * 0.46} ry={7} fill="rgba(20,30,60,.28)" filter="url(#toyShadow)" />
    <g transform={`translate(0,${lift})`} style={{ transition: 'transform .12s ease-out' }}>
      {picked && <rect x={X - 6} y={Y - 6} width={W + 12} height={H + DEPTH + 12} rx={R + 6} fill="none" stroke="#ffd43b" strokeWidth={4} opacity={0.95} />}
      <rect x={X} y={Y + DEPTH} width={W} height={H} rx={R} fill={D.dark} />
      <rect x={X} y={Y} width={W} height={H} rx={R} fill={`url(#face-${dom})`} stroke={D.dark} strokeWidth={1.5} />
      <rect x={X + IN} y={Y + IN} width={W - 2 * IN} height={H - 2 * IN} rx={R - 6} fill="#fbfcff" stroke={D.dark} strokeOpacity={0.35} strokeWidth={1} />
      <rect x={X + IN + 2} y={Y + IN + 2} width={W - 2 * IN - 4} height={(H - 2 * IN) * 0.42} rx={R - 8} fill="url(#gloss)" opacity={0.6} />
      <g transform={`translate(${X + W / 2 - 32 * k},${Y + H / 2 - 24 * k + 1}) scale(${k})`}><Thumb kind={kind} /></g>
      <g transform={`translate(${X + 2},${Y + 2})`}>
        <circle cx={10} cy={10} r={11} fill={D.base} stroke="#fff" strokeWidth={2} />
        <g transform="translate(3,3) scale(0.58)"><path d={glyph(c.cls)} fill="none" stroke="#fff" strokeWidth={3.4} strokeLinecap="round" strokeLinejoin="round" /></g>
      </g>
      {ports.map(pt => { const cx = pt.x * U, cy = -pt.y * U; const out = /Output|_b$|port_b|flange_b/.test(pt.cls + pt.name)
        return <g key={pt.name || '_'}><title>{`${c.name}${pt.name ? '.' + pt.name : ''} : ${pt.cls}`}</title>
          <circle cx={cx} cy={cy + 2} r={7.5} fill={DOM[pt.dom].dark} />
          <circle cx={cx} cy={cy} r={7.5} fill={`url(#stud-${pt.dom})`} stroke="#fff" strokeWidth={2} />
          {out && <circle cx={cx} cy={cy} r={2.4} fill="#fff" />}</g> })}
    </g>
    <g transform={`translate(${X + W / 2},${Y + H + DEPTH + 16})`}>
      <rect x={-Math.max(c.name.length * 3.6 + 10, 28)} y={-9} width={Math.max(c.name.length * 7.2 + 20, 56)} height={18} rx={9} fill="var(--surface)" stroke={D.base} strokeWidth={1.5} />
      <text textAnchor="middle" dominantBaseline="central" fontSize={11} fontWeight={800} fill="var(--ink)" fontFamily="ui-rounded, 'SF Pro Rounded', Nunito, 'Segoe UI', system-ui, sans-serif">{c.name}</text>
      {kp && <text y={20} textAnchor="middle" dominantBaseline="central" fontSize={10} fontWeight={600} fill={D.dark} fontFamily="ui-rounded, 'SF Pro Rounded', Nunito, system-ui, sans-serif">{kp}</text>}
    </g>
    <title>{`${c.name} : ${c.cls}${c.comment ? '\n' + c.comment : ''}`}</title>
  </g>
}
