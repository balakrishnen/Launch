// The remaining standard SysML v2 views: sequence (lifelines and messages), grid (tabular relationships and values),
// browser (the membership tree with types, multiplicities, values and status) and geometry (ShapeItems placed by
// their coordinate frames, drawn in 3D).
import { useEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'

const ST: Record<string, string> = { met: 'var(--good)', violated: 'var(--bad)', unknown: 'var(--warn)' }

// ---------------------------------------------------------------- sequence
export function SequenceView({ data, selected, onSelect }: { data: any; selected?: string | null; onSelect: (id: string, line?: number) => void }) {
  if (!data) return <div className="empty">Loading…</div>
  if (data.error) return <div className="empty">{data.error}</div>
  const lanes: any[] = data.lifelines || [], msgs: any[] = data.messages || []
  if (!lanes.length) return <div className="empty">No messages or flows between parts here.</div>
  const colW = Math.max(150, Math.min(220, ...lanes.map(l => l.name.length * 8 + 40)))
  const X = (i: number) => 40 + i * colW + colW / 2
  const idx = Object.fromEntries(lanes.map((l, i) => [l.id, i]))
  const top = 20, head = 46, step = 44
  const H = top + head + 30 + msgs.length * step + 30
  const W = 80 + lanes.length * colW
  return <div style={{ width: '100%', height: '100%', overflow: 'auto', background: 'var(--surface-2)' }}>
    <svg width={W} height={H} style={{ fontFamily: 'var(--font)', display: 'block' }}>
      <defs><marker id="seqa" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="9" markerHeight="9" orient="auto"><path d="M1,1 L11,6 L1,11 Z" fill="var(--ink-2)" /></marker></defs>
      {lanes.map((l, i) => <g key={l.id} style={{ cursor: 'pointer' }} onClick={() => l.ref && onSelect(l.ref, l.line)}>
        <rect x={X(i) - colW / 2 + 10} y={top} width={colW - 20} height={head} rx={4} fill="var(--surface)" stroke={selected === l.ref ? 'var(--link)' : 'var(--ink-2)'} strokeWidth={selected === l.ref ? 2 : 1.2} />
        <text x={X(i)} y={top + 18} textAnchor="middle" fontSize="12" fontWeight={700} fill="var(--ink)">{l.name}</text>
        <text x={X(i)} y={top + 34} textAnchor="middle" fontSize="10" fill="var(--ink-3)">{l.type ? ': ' + l.type : ''}</text>
        <line x1={X(i)} x2={X(i)} y1={top + head} y2={H - 10} stroke="var(--ink-3)" strokeDasharray="5 4" />
      </g>)}
      {msgs.map((m, k) => { const a = idx[m.from], b = idx[m.to]; const y = top + head + 30 + k * step
        if (a === undefined || b === undefined) return null
        const self = a === b
        return <g key={m.id + k} style={{ cursor: 'pointer' }} onClick={() => onSelect(m.id, m.line)}>
          {self ? <path d={`M${X(a)},${y} h40 v18 h-38`} fill="none" stroke="var(--ink-2)" strokeWidth={1.4} markerEnd="url(#seqa)" />
            : <line x1={X(a)} x2={X(b) + (b > a ? -2 : 2)} y1={y} y2={y} stroke={selected === m.id ? 'var(--link)' : 'var(--ink-2)'} strokeWidth={selected === m.id ? 2.2 : 1.4} strokeDasharray={m.kind === 'message' ? '' : '6 3'} markerEnd="url(#seqa)" />}
          <rect x={X(a) - 4} y={y - 6} width={8} height={12} fill="var(--surface)" stroke="var(--ink-3)" />
          <text x={(X(a) + X(b)) / 2 + (self ? 50 : 0)} y={y - 6} textAnchor="middle" fontSize="10.5" fill="var(--ink-2)">{k + 1}. {m.label}</text>
        </g> })}
    </svg>
  </div>
}

// ---------------------------------------------------------------- grid
export function GridView({ data, onSelect }: { data: any; onSelect: (id: string, line?: number) => void }) {
  if (!data) return <div className="empty">Loading…</div>
  const cols: any[] = data.cols || []
  const filled = (r: any) => cols.some(c => data.cells[`${r.id}|${c.id}`])
  const rows: any[] = [...(data.rows || []).filter(filled), ...(data.rows || []).filter((r: any) => !filled(r))]
  if (!rows.length) return <div className="empty">Nothing to tabulate for this grid.</div>
  return <div style={{ width: '100%', height: '100%', overflow: 'auto' }}>
    <table className="dt" style={{ fontSize: 11.5 }}><thead><tr><th style={{ position: 'sticky', left: 0, background: 'var(--surface-2)', zIndex: 1 }} />
      {cols.map(c => <th key={c.id} style={{ writingMode: cols.length > 8 ? 'vertical-rl' : undefined, transform: cols.length > 8 ? 'rotate(180deg)' : undefined, whiteSpace: 'nowrap', cursor: 'pointer', maxHeight: 180 }} onClick={() => c.line && onSelect(c.id, c.line)}>{c.name}</th>)}</tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}>
        <td style={{ position: 'sticky', left: 0, background: 'var(--surface)', whiteSpace: 'nowrap', cursor: 'pointer', fontWeight: 600, color: filled(r) ? undefined : 'var(--ink-3)' }} onClick={() => onSelect(r.id, r.line)}>{r.name}{!filled(r) && data.kind !== 'attributes' && <span className="small muted" style={{ fontWeight: 400 }}> · none</span>}</td>
        {cols.map(c => { const v = data.cells[`${r.id}|${c.id}`]
          return <td key={c.id} title={v?.detail || ''} style={{ textAlign: 'center', background: v?.status ? `color-mix(in srgb, ${ST[v.status]} 18%, transparent)` : v ? 'var(--accent-soft)' : undefined, cursor: v?.ref ? 'pointer' : undefined, whiteSpace: 'nowrap' }}
            onClick={() => v?.ref && onSelect(v.ref, v.line)}>{v ? (v.n > 1 ? `${v.n}` : v.text) : ''}</td> })}
      </tr>)}</tbody></table>
  </div>
}

// ---------------------------------------------------------------- browser
export function BrowserView({ data, selected, onSelect }: { data: any; selected?: string | null; onSelect: (id: string, line?: number, file?: string) => void }) {
  const [open, setOpen] = useState<Record<string, boolean>>({})
  if (!data) return <div className="empty">Loading…</div>
  const rows: any[] = []
  const isOpen = (x: any, depth: number) => open[x.id] ?? depth < 2
  const walk = (xs: any[], depth: number, file: string) => xs.forEach(x => { rows.push({ ...x, depth, file }); if (x.children && isOpen(x, depth)) walk(x.children, depth + 1, file) })
  ;(data.tree || []).forEach((f: any) => { rows.push({ id: 'file:' + f.file, name: f.file, kind: 'file', depth: 0, file: f.file, children: f.children }); if (open['file:' + f.file] ?? true) walk(f.children, 1, f.file) })
  return <div style={{ width: '100%', height: '100%', overflow: 'auto' }}>
    <table className="dt" style={{ fontSize: 11.5 }}><thead><tr><th>Element</th><th>Kind</th><th>Type / relation</th><th>Mult.</th><th>Value</th><th>Status</th></tr></thead><tbody>
      {rows.map((x, i) => { const has = (x.children || []).length > 0; const o = x.kind === 'file' ? (open[x.id] ?? true) : isOpen(x, x.depth)
        return <tr key={x.id + i} style={{ cursor: 'pointer', background: selected === x.id ? 'var(--accent-soft)' : undefined }} onClick={() => x.line && onSelect(x.id, x.line, x.file)}>
          <td style={{ paddingLeft: 6 + x.depth * 14, whiteSpace: 'nowrap' }}><span style={{ display: 'inline-flex', width: 14 }} onClick={e => { e.stopPropagation(); setOpen({ ...open, [x.id]: !o }) }}>{has ? (o ? <ChevronDown size={11} /> : <ChevronRight size={11} />) : null}</span>
            {x.short && <span style={{ color: '#c2185b', marginRight: 4 }}>{x.short}</span>}<b style={{ fontWeight: x.kind?.includes('def') || x.kind === 'package' || x.kind === 'file' ? 700 : 500 }}>{x.name}</b></td>
          <td className="muted">{x.kind}</td><td className="mono">{x.type || ''}</td><td className="mono">{x.mult || ''}</td><td className="mono">{x.value || ''}</td>
          <td>{x.status && <span className={'pill ' + ({ met: 'good', violated: 'bad', unknown: 'warn' } as any)[x.status]}>{x.status === 'violated' ? 'not met' : x.status}</span>}</td></tr> })}
    </tbody></table>
  </div>
}

// ---------------------------------------------------------------- geometry
const COLORS = ['#8fa3b8', '#c98b5a', '#6f9e8a', '#b58fc9', '#d1b35c', '#7f96c9', '#c97f7f', '#8fc0c9']

export function GeometryView({ data, selected, onSelect }: { data: any; selected?: string | null; onSelect: (id: string, line?: number) => void }) {
  const host = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<string>('')
  const [err, setErr] = useState('')
  useEffect(() => {
    if (!host.current || !data?.solids) return
    let disposed = false, raf = 0
    let cleanup = () => {}
    ;(async () => {
      try {
        const THREE: any = await import('three')
        const { OrbitControls }: any = await import('three/examples/jsm/controls/OrbitControls.js')
        if (disposed || !host.current) return
        const el = host.current
        const w = el.clientWidth || 600, h = el.clientHeight || 400
        const scene = new THREE.Scene()
        scene.background = new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue('--surface-2').trim() || '#faf9f6')
        const camera = new THREE.PerspectiveCamera(40, w / h, 0.005, 200)
        camera.up.set(0, 0, 1)
        const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
        renderer.setPixelRatio(window.devicePixelRatio); renderer.setSize(w, h)
        el.appendChild(renderer.domElement)
        scene.add(new THREE.HemisphereLight(0xffffff, 0x777788, 1.1))
        const sun = new THREE.DirectionalLight(0xffffff, 1.3); sun.position.set(3, -4, 6); scene.add(sun)
        const group = new THREE.Group(); scene.add(group)
        const meshes: any[] = []
        data.solids.forEach((s: any, i: number) => {
          const d = s.dims || {}
          let geo: any, lift = 0
          if (s.shape === 'box') { const L = d.length || 0.1, W = d.width || 0.1, H = d.height || 0.1; geo = new THREE.BoxGeometry(L, W, H); lift = H / 2 }
          else if (s.shape === 'cylinder' || s.shape === 'disc') { const r = d.radius || 0.05, H = d.height || 0.005; geo = new THREE.CylinderGeometry(r, r, H, 48); geo.rotateX(Math.PI / 2); lift = H / 2 }
          else if (s.shape === 'cone') { const r = d.radius || d.baseRadius || 0.05, H = d.height || 0.1; geo = new THREE.ConeGeometry(r, H, 48); geo.rotateX(Math.PI / 2); lift = H / 2 }
          else if (s.shape === 'sphere') { geo = new THREE.SphereGeometry(d.radius || d.semiAxis1 || 0.05, 32, 16) }
          else if (s.shape === 'torus') { geo = new THREE.TorusGeometry(d.majorRadius || 0.1, d.minorRadius || 0.02, 16, 48) }
          else return
          geo.translate(0, 0, lift)       // boxes stand on their frame origin; cylinders and cones start at it
          const mat = new THREE.MeshStandardMaterial({ color: COLORS[i % COLORS.length], roughness: 0.55, metalness: 0.2 })
          const mesh = new THREE.Mesh(geo, mat)
          const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geo, 25), new THREE.LineBasicMaterial({ color: 0x333333, transparent: true, opacity: 0.35 }))
          // frames from the root down: each translates, then rotates
          let obj: any = new THREE.Group(); const top = obj
          for (const f of s.frames || []) {
            const g = new THREE.Group(); g.position.set(f.t[0], f.t[1], f.t[2])
            for (const r of f.r || []) { const ax = new THREE.Vector3(r.axis[0], r.axis[1], r.axis[2]).normalize(); g.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(ax, r.deg * Math.PI / 180)) }
            obj.add(g); obj = g
          }
          obj.add(mesh); obj.add(edges)
          mesh.userData = { id: s.ref, line: s.line, name: s.name, shape: s.shape, dims: d, mat }
          meshes.push(mesh); group.add(top)
        })
        const box = new THREE.Box3().setFromObject(group)
        const c = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3()).length() || 1
        camera.position.set(c.x + size * 0.8, c.y - size * 1.0, c.z + size * 0.6); camera.lookAt(c)
        const controls = new OrbitControls(camera, renderer.domElement); controls.target.copy(c); controls.update()
        const grid = new THREE.GridHelper(Math.ceil(size * 1.5), Math.ceil(size * 1.5) * 4, 0xbbbbbb, 0xdddddd); grid.rotateX(Math.PI / 2); grid.position.set(c.x, c.y, box.min.z - 0.001); scene.add(grid)
        const ray = new THREE.Raycaster(), mouse = new THREE.Vector2()
        const pick = (ev: MouseEvent) => { const r = renderer.domElement.getBoundingClientRect(); mouse.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(mouse, camera); return ray.intersectObjects(meshes)[0]?.object }
        const onMove = (ev: MouseEvent) => { const o = pick(ev); meshes.forEach(m => m.userData.mat.emissive?.setHex(m === o || m.userData.id === selected ? 0x333355 : 0)); const u = o?.userData; setHover(u ? `${u.name} · ${u.shape} ${Object.entries(u.dims).map(([k, v]: any) => `${k} ${Math.round(v * 1000)} mm`).join(', ')}` : '') }
        let down = [0, 0]
        const onDown = (ev: MouseEvent) => { down = [ev.clientX, ev.clientY] }
        const onUp = (ev: MouseEvent) => { if (Math.abs(ev.clientX - down[0]) + Math.abs(ev.clientY - down[1]) > 4) return; const o = pick(ev); if (o) onSelect(o.userData.id, o.userData.line) }
        renderer.domElement.addEventListener('mousemove', onMove); renderer.domElement.addEventListener('mousedown', onDown); renderer.domElement.addEventListener('mouseup', onUp)
        const ro = new ResizeObserver(() => { const W2 = el.clientWidth, H2 = el.clientHeight; if (W2 && H2) { renderer.setSize(W2, H2); camera.aspect = W2 / H2; camera.updateProjectionMatrix() } }); ro.observe(el)
        const loop = () => { raf = requestAnimationFrame(loop); controls.update(); renderer.render(scene, camera) }; loop()
        cleanup = () => { cancelAnimationFrame(raf); ro.disconnect(); controls.dispose(); renderer.dispose(); renderer.domElement.remove() }
      } catch (e: any) { setErr(String(e?.message || e)) }
    })()
    return () => { disposed = true; cleanup() }
  }, [data]) // eslint-disable-line
  if (!data) return <div className="empty">Loading…</div>
  if (data.error) return <div className="empty">{data.error}</div>
  if (!data.solids?.length) return <div className="empty">No shapes here. Give parts a ShapeItems shape (Box, Cylinder, Cone, Sphere) and a coordinateFrame.</div>
  return <div style={{ position: 'relative', width: '100%', height: '100%' }}>
    <div ref={host} style={{ position: 'absolute', inset: 0 }} />
    <div className="small" style={{ position: 'absolute', left: 8, bottom: 6, background: 'var(--surface)', padding: '2px 6px', borderRadius: 4, opacity: 0.9 }}>{err || hover || `${data.solids.length} shapes · drag to orbit, scroll to zoom, click a shape to find it in the text`}</div>
  </div>
}
