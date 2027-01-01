// Port placement and wire routing for the Modelica tile diagram.
//
// 1. assignPorts: every connector goes on the tile side that faces what it connects to (signal inputs stay on the
//    left and outputs on the right, the block-diagram convention, unless the partner sits squarely above). Ports
//    sharing a side are ordered by where their partners are, so wires leave a tile without crossing each other.
// 2. route: an A* router on a 2-unit grid. Tiles and their name labels are obstacles; a path pays for length, for
//    every bend, for crossing another net, and heavily for running on top of one. A net with three or more
//    connectors (a Modelica connection set) grows as a tree from its first connector, so it reads as one trunk
//    with junction dots instead of wires drawn over each other. Two rip-up-and-reroute passes let early nets move
//    aside for later ones.

export type Side = 'L' | 'R' | 'T' | 'B'
export type Tile = { name: string; x: number; y: number; w: number; h: number; below: number }
export type PortSpec = { key: string; comp: string; causal: 'in' | 'out' | null; icon: [number, number] }
export type PortPos = { key: string; x: number; y: number; side: Side }
export type Net = { id: number; keys: string[]; paths: number[][][]; junctions: number[][]; failed: boolean }

const G = 2            // grid step, diagram units
const MARGIN = 2       // clearance kept around tiles and labels
const STUB = 4         // straight run out of a port before the wire may turn
const BEND = 5, CROSS = 6, NEAR = 0.8, OVERLAP = 60
const DIRS = [[1, 0], [0, 1], [-1, 0], [0, -1]]      // R, up, L, down (y up)
const SIDE_DIR: Record<Side, number> = { R: 0, T: 1, L: 2, B: 3 }
const snap = (v: number) => Math.round(v / G) * G

export function assignPorts(tiles: Tile[], ports: PortSpec[], conns: { a: string; b: string }[]): Record<string, PortPos> {
  const T = Object.fromEntries(tiles.map(t => [t.name, t]))
  const byKey = Object.fromEntries(ports.map(p => [p.key, p]))
  const peers: Record<string, number[][]> = {}
  for (const c of conns) {
    const pa = byKey[c.a], pb = byKey[c.b]; if (!pa || !pb) continue
    const ta = T[pa.comp], tb = T[pb.comp]; if (!ta || !tb) continue
    ;(peers[c.a] ||= []).push([tb.x, tb.y]); (peers[c.b] ||= []).push([ta.x, ta.y])
  }
  const side: Record<string, Side> = {}
  const load: Record<string, Record<Side, number>> = {}
  const undecided: PortSpec[] = []
  for (const p of ports) {
    const t = T[p.comp]; if (!t) continue
    const L = (load[p.comp] ||= { L: 0, R: 0, T: 0, B: 0 })
    const pts = peers[p.key] || []
    let s: Side | null = null
    if (!pts.length) {
      const [ix, iy] = p.icon
      s = p.causal === 'in' ? 'L' : p.causal === 'out' ? 'R' : Math.abs(ix) >= Math.abs(iy) ? (ix < 0 ? 'L' : 'R') : iy > 0 ? 'T' : (ix < 0 ? 'L' : 'R')
    } else {
      const dx = pts.reduce((a, q) => a + q[0], 0) / pts.length - t.x, dy = pts.reduce((a, q) => a + q[1], 0) / pts.length - t.y
      if (p.causal) s = dy > 0 && Math.abs(dy) > 1.5 * Math.abs(dx) ? 'T' : p.causal === 'in' ? 'L' : 'R'
      else if (Math.abs(dx) >= 0.7 * Math.abs(dy)) s = dx < 0 ? 'L' : 'R'
      else if (dy > 0) s = 'T'
      else if (Math.abs(dx) > t.w / 4) s = dx < 0 ? 'L' : 'R'
    }
    if (s) { side[p.key] = s; L[s]++ } else undecided.push(p)
  }
  // partner straight below (the label lives there): use the emptier of left and right
  for (const p of undecided) { const L = load[p.comp]; const s: Side = L.L < L.R ? 'L' : 'R'; side[p.key] = s; L[s]++ }
  const out: Record<string, PortPos> = {}
  const groups: Record<string, PortSpec[]> = {}
  for (const p of ports) if (side[p.key]) (groups[p.comp + '|' + side[p.key]] ||= []).push(p)
  for (const [k, list] of Object.entries(groups)) {
    const [comp, s] = k.split('|') as [string, Side]; const t = T[comp]
    const peerMean = (p: PortSpec) => { const q = peers[p.key]; if (!q?.length) return s === 'T' ? t.x + p.icon[0] : t.y + p.icon[1]; return s === 'T' ? q.reduce((a, v) => a + v[0], 0) / q.length : q.reduce((a, v) => a + v[1], 0) / q.length }
    const horizontal = s === 'T' || s === 'B'
    list.sort((a, b) => horizontal ? peerMean(a) - peerMean(b) : peerMean(b) - peerMean(a))
    const span = (horizontal ? t.w : t.h) - 8, n = list.length
    const used = new Set<number>()
    list.forEach((p, i) => {
      let along = n === 1 ? 0 : (horizontal ? -span / 2 + (i + 1) * span / (n + 1) : span / 2 - (i + 1) * span / (n + 1))
      let v = snap((horizontal ? t.x : t.y) + along)
      while (used.has(v)) v += horizontal ? G : -G
      used.add(v)
      out[p.key] = horizontal ? { key: p.key, x: v, y: s === 'T' ? t.y + t.h / 2 : t.y - t.h / 2 - t.below, side: s }
        : { key: p.key, x: s === 'L' ? t.x - t.w / 2 : t.x + t.w / 2, y: v, side: s }
    })
  }
  return out
}

// ---------------------------------------------------------------- A* router

class Heap {
  f: number[] = []; s: number[] = []
  push(f: number, s: number) { const F = this.f, S = this.s; let i = F.length; F.push(f); S.push(s)
    while (i > 0) { const p = (i - 1) >> 1; if (F[p] <= f) break; F[i] = F[p]; S[i] = S[p]; i = p } F[i] = f; S[i] = s }
  pop(): number { const F = this.f, S = this.s; const top = S[0]; const lf = F.pop()!, ls = S.pop()!; const n = F.length
    if (n) { let i = 0; for (;;) { let c = 2 * i + 1; if (c >= n) break; if (c + 1 < n && F[c + 1] < F[c]) c++; if (F[c] >= lf) break; F[i] = F[c]; S[i] = S[c]; i = c } F[i] = lf; S[i] = ls }
    return top }
  get size() { return this.f.length }
}

export function route(tiles: Tile[], portPos: Record<string, PortPos>, conns: { a: string; b: string }[]): { nets: Net[]; conn: Record<number, number[][]> } {
  // nets: connectors joined by connect statements (union-find)
  const parent: Record<string, string> = {}
  const find = (k: string): string => (parent[k] ??= k) === k ? k : (parent[k] = find(parent[k]))
  conns.forEach(c => { if (portPos[c.a] && portPos[c.b]) parent[find(c.a)] = find(c.b) })
  const groups: Record<string, string[]> = {}
  Object.keys(parent).forEach(k => (groups[find(k)] ||= []).push(k))
  const keysList = Object.values(groups).filter(g => g.length > 1)
  if (!keysList.length) return { nets: [], conn: {} }

  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const t of tiles) { x0 = Math.min(x0, t.x - t.w / 2); x1 = Math.max(x1, t.x + t.w / 2); y0 = Math.min(y0, t.y - t.h / 2 - t.below); y1 = Math.max(y1, t.y + t.h / 2) }
  x0 = snap(x0 - 24); y0 = snap(y0 - 24); x1 = snap(x1 + 24); y1 = snap(y1 + 24)
  const nx = Math.round((x1 - x0) / G) + 1, ny = Math.round((y1 - y0) / G) + 1, N = nx * ny
  const cell = (x: number, y: number) => { const i = Math.round((x - x0) / G), j = Math.round((y - y0) / G); return i < 0 || j < 0 || i >= nx || j >= ny ? -1 : j * nx + i }
  const XY = (c: number) => [x0 + (c % nx) * G, y0 + Math.floor(c / nx) * G]
  const blocked = new Uint8Array(N)
  for (const t of tiles) {
    for (let x = snap(t.x - t.w / 2 - MARGIN); x <= t.x + t.w / 2 + MARGIN; x += G)
      for (let y = snap(t.y - t.h / 2 - t.below - MARGIN); y <= t.y + t.h / 2 + MARGIN; y += G) { const c = cell(x, y); if (c >= 0) blocked[c] = 1 }
  }
  const nets: Net[] = keysList.map((keys, id) => ({ id, keys, paths: [], junctions: [], failed: false }))
  const netOf: Record<string, number> = {}; nets.forEach(n => n.keys.forEach(k => { netOf[k] = n.id }))
  const stub = (k: string) => { const p = portPos[k]; const d = DIRS[SIDE_DIR[p.side]]; return { c: cell(p.x + d[0] * STUB, p.y + d[1] * STUB), dir: SIDE_DIR[p.side], p } }
  const reserved = new Int32Array(N).fill(-1)
  for (const n of nets) for (const k of n.keys) { const s = stub(k); if (s.c >= 0) { reserved[s.c] = n.id; blocked[s.c] = 0 } }
  const hUse = new Int32Array(N).fill(-1), vUse = new Int32Array(N).fill(-1)
  const cellsOf: number[][] = nets.map(() => [])
  const g = new Float64Array(N * 4), prev = new Int32Array(N * 4)

  const astar = (net: number, sources: { c: number; dirs: number[] }[], target: number): number[] | null => {
    g.fill(Infinity); prev.fill(-1)
    const [tx, ty] = XY(target)
    const h = (c: number) => { const [x, y] = XY(c); return (Math.abs(x - tx) + Math.abs(y - ty)) / G }
    const heap = new Heap()
    for (const s of sources) for (const d of s.dirs) { g[s.c * 4 + d] = 0; heap.push(h(s.c), s.c * 4 + d) }
    let guard = 0
    while (heap.size && guard++ < 400000) {
      const st = heap.pop(); const c = st >> 2, d = st & 3
      if (c === target) { const out = [c]; let s = st; while (prev[s] >= 0) { s = prev[s]; out.push(s >> 2) } return out.reverse() }
      const gc = g[st]
      const foreign = (hUse[c] >= 0 && hUse[c] !== net) || (vUse[c] >= 0 && vUse[c] !== net)
      for (let nd = 0; nd < 4; nd++) {
        if (nd === ((d + 2) & 3)) continue
        if (foreign && nd !== d) continue                       // never turn on top of another net
        const i = (c % nx) + DIRS[nd][0], j = Math.floor(c / nx) + DIRS[nd][1]
        if (i < 0 || j < 0 || i >= nx || j >= ny) continue
        const n = j * nx + i
        if (n !== target && (blocked[n] || (reserved[n] >= 0 && reserved[n] !== net))) continue
        const horiz = nd === 0 || nd === 2
        const same = horiz ? hUse[n] : vUse[n], other = horiz ? vUse[n] : hUse[n]
        let cost = 1 + (nd !== d ? BEND : 0)
        if (same >= 0 && same !== net) cost += OVERLAP
        if (other >= 0 && other !== net) { if (same >= 0 && same !== net) continue; cost += CROSS }
        // keep a grid step away from parallel wires of other nets
        for (const k of horiz ? [n + nx, n - nx] : [n + 1, n - 1]) if (k >= 0 && k < N) { const u = horiz ? hUse[k] : vUse[k]; if (u >= 0 && u !== net) cost += NEAR }
        const ng = gc + cost, ns = n * 4 + nd
        if (ng < g[ns]) { g[ns] = ng; prev[ns] = st; heap.push(ng + h(n), ns) }
      }
    }
    return null
  }
  const mark = (net: number, path: number[]) => {
    for (let k = 1; k < path.length; k++) {
      const a = path[k - 1], b = path[k]; const horiz = Math.abs(b - a) === 1
      for (const c of [a, b]) { if (horiz) { if (hUse[c] < 0) hUse[c] = net } else if (vUse[c] < 0) vUse[c] = net; cellsOf[net].push(c) }
    }
  }
  const unmark = (net: number) => { for (const c of cellsOf[net]) { if (hUse[c] === net) hUse[c] = -1; if (vUse[c] === net) vUse[c] = -1 } cellsOf[net] = [] }

  const routeNet = (n: Net) => {
    n.paths = []; n.failed = false
    const [first, ...rest] = n.keys
    const s0 = stub(first)
    const tree = new Set<number>([s0.c])
    const p0 = portPos[first]
    n.paths.push([[p0.x, p0.y], XY(s0.c)])
    mark(n.id, [s0.c])
    const left = [...rest]
    while (left.length) {
      // nearest remaining connector to the tree
      left.sort((a, b) => { const pa = portPos[a], pb = portPos[b]; return Math.abs(pa.x - p0.x) + Math.abs(pa.y - p0.y) - Math.abs(pb.x - p0.x) - Math.abs(pb.y - p0.y) })
      const k = left.shift()!; const s = stub(k); const p = portPos[k]
      const sources = tree.size === 1 ? [{ c: s0.c, dirs: [s0.dir] }] : [...tree].map(c => ({ c, dirs: [0, 1, 2, 3] }))
      const path = s.c >= 0 ? astar(n.id, sources, s.c) : null
      if (!path) { n.failed = true; const a = n.paths[0][0]; const mx = snap((a[0] + p.x) / 2); n.paths.push([a, [mx, a[1]], [mx, p.y], [p.x, p.y]]); continue }
      mark(n.id, path)
      path.forEach(c => tree.add(c))
      n.paths.push([...simplify(path.map(XY)), [p.x, p.y]])
    }
  }
  const order = [...nets].sort((a, b) => span(a) - span(b))
  function span(n: Net) { const xs = n.keys.map(k => portPos[k].x), ys = n.keys.map(k => portPos[k].y); return Math.max(...xs) - Math.min(...xs) + Math.max(...ys) - Math.min(...ys) }
  for (const n of order) routeNet(n)
  for (let pass = 0; pass < 2; pass++) for (const n of order) { unmark(n.id); routeNet(n) }

  // junctions: points where three or more wire ends meet
  for (const n of nets) {
    const deg = new Map<string, number>()
    const add = (p: number[]) => { const k = p.join(','); deg.set(k, (deg.get(k) || 0) + 1) }
    for (const path of n.paths) { add(path[0]); add(path[path.length - 1]) }
    // a path that starts in the middle of another wire makes a T
    for (const path of n.paths.slice(1)) { const st = path[0]; if (n.paths.some(q => q !== path && onPolyline(st, q) && !isEnd(st, q))) n.junctions.push(st) }
  }
  // per-connection routes, for saving as Line annotations: walk the net's wires from one end to the other
  const conn: Record<number, number[][]> = {}
  conns.forEach((c, i) => {
    const n = nets[netOf[c.a]]; if (!n || netOf[c.b] !== n.id) return
    const pts = walk(n, [portPos[c.a].x, portPos[c.a].y], [portPos[c.b].x, portPos[c.b].y])
    if (pts) conn[i] = pts
  })
  return { nets, conn }
}

function simplify(pts: number[][]): number[][] {
  const out: number[][] = []
  for (const p of pts) {
    if (out.length && out[out.length - 1][0] === p[0] && out[out.length - 1][1] === p[1]) continue
    if (out.length >= 2) { const a = out[out.length - 2], b = out[out.length - 1]; if ((a[0] === b[0] && b[0] === p[0]) || (a[1] === b[1] && b[1] === p[1])) { out[out.length - 1] = p; continue } }
    out.push(p)
  }
  return out
}
function isEnd(p: number[], q: number[][]) { const a = q[0], b = q[q.length - 1]; return (a[0] === p[0] && a[1] === p[1]) || (b[0] === p[0] && b[1] === p[1]) }
function onPolyline(p: number[], q: number[][]) {
  for (let i = 1; i < q.length; i++) { const a = q[i - 1], b = q[i]
    if (a[0] === b[0] && p[0] === a[0] && p[1] >= Math.min(a[1], b[1]) && p[1] <= Math.max(a[1], b[1])) return true
    if (a[1] === b[1] && p[1] === a[1] && p[0] >= Math.min(a[0], b[0]) && p[0] <= Math.max(a[0], b[0])) return true }
  return false
}
// shortest walk along a net's wires between two points (grid points as graph nodes)
function walk(n: Net, a: number[], b: number[]): number[][] | null {
  const adj = new Map<string, Set<string>>()
  const link = (p: number[], q: number[]) => { const kp = p.join(','), kq = q.join(','); (adj.get(kp) || adj.set(kp, new Set()).get(kp)!).add(kq); (adj.get(kq) || adj.set(kq, new Set()).get(kq)!).add(kp) }
  for (const path of n.paths) for (let i = 1; i < path.length; i++) {
    const p = path[i - 1], q = path[i]; const dx = Math.sign(q[0] - p[0]) * G, dy = Math.sign(q[1] - p[1]) * G
    const steps = Math.max(Math.abs(q[0] - p[0]), Math.abs(q[1] - p[1])) / G
    if (!Number.isInteger(steps) || (dx && dy)) { link(p, q); continue }
    let c = p; for (let s = 0; s < steps; s++) { const nxt = [c[0] + dx, c[1] + dy]; link(c, nxt); c = nxt }
  }
  const start = a.join(','), goal = b.join(','); if (!adj.has(start) || !adj.has(goal)) return null
  const prev = new Map<string, string>([[start, '']]); const q = [start]
  while (q.length) { const k = q.shift()!; if (k === goal) break; for (const m of adj.get(k) || []) if (!prev.has(m)) { prev.set(m, k); q.push(m) } }
  if (!prev.has(goal)) return null
  const out: number[][] = []; let k = goal; while (k) { out.push(k.split(',').map(Number)); k = prev.get(k)! }
  return simplify(out.reverse())
}
