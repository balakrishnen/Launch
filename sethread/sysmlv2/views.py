"""SysML v2 views as graphs the studio lays out and draws: general, interconnection, action flow, state transition,
requirements. Every node carries its source position and, where it has one, its engineering status (requirement
met / violated / unknown with the numbers; attribute values evaluated with units)."""
from __future__ import annotations
from .syntax import Node, Ref
from .semantics import Workspace, _islib

def nid(n: Node) -> str:
    q = n.qname()
    return q if q else f"{n.file}@{n.start}"

def _pos(ws: Workspace, n: Node) -> dict:
    text = ws.texts.get(n.file, "")
    s = n.name_span[0] if n.name_span else n.start
    return {"file": n.file, "line": text.count("\n", 0, s) + 1, "start": n.start, "end": n.end}

def label_kind(n: Node) -> str:
    k = n.kind if n.kind != "feature" else "attribute"
    return f"{k} def" if n.is_def else k

def _type_text(n: Node) -> str:
    out = []
    for r in n.types:
        out.append(("~" if r.conj else "") + r.parts[-1])
    return ", ".join(out)

def _mult(n: Node) -> str:
    if not n.mult:
        return ""
    lo, hi = n.mult
    return f"[{lo if lo == hi else f'{lo}..{hi if hi is not None else chr(42)}'}]" if lo != hi or lo != 1 else ""

def req_status(ws: Workspace) -> dict[int, dict]:
    out = {}
    for r in ws.results:
        cur = out.get(id(r.req))
        rank = {"violated": 2, "unknown": 1, "met": 0}
        if cur is None or rank[r.status] > rank[cur["status"]]:
            out[id(r.req)] = {"status": r.status, "detail": r.detail, "by": r.by.name if r.by is not None else None}
    return out

def _compartments(ws: Workspace, n: Node, rs: dict) -> list[dict]:
    comps = []
    attrs, ports, parts, other = [], [], [], []
    for c in n.children:
        if c.kind in ("doc", "comment", "import", "unknown"):
            continue
        if c.kind in ("attribute",) or (c.kind == "feature" and ws.kind_of(c) == "attribute"):
            v = ws.value_text(c)
            attrs.append({"text": f"{c.name}{' : ' + _type_text(c) if c.types else ''}{' = ' + v if v is not None else ''}", "id": nid(c), "short": c.short, **_pos(ws, c)})
        elif c.kind == "port":
            ports.append({"text": f"{c.name} : {_type_text(c)}", "id": nid(c), **_pos(ws, c)})
        elif c.kind in ("part", "item") and c.role not in ("subject", "actor"):
            parts.append({"text": f"{c.name} : {_type_text(c)}{_mult(c)}", "id": nid(c), **_pos(ws, c)})
        elif c.kind == "constraint" and c.exprs:
            other.append({"text": "require { " + "; ".join(ws._expr_text(e) for e in c.exprs) + " }", "id": nid(c), **_pos(ws, c)})
        elif c.role in ("subject", "actor"):
            other.append({"text": f"{c.role} {c.name} : {_type_text(c)}", "id": nid(c), **_pos(ws, c)})
    if attrs: comps.append({"title": "attributes", "lines": attrs})
    if ports: comps.append({"title": "ports", "lines": ports})
    if parts: comps.append({"title": "parts", "lines": parts})
    if other: comps.append({"title": "constraints" if n.kind == "requirement" else "features", "lines": other})
    if id(n) in rs:
        st = rs[id(n)]
        comps.append({"title": "status", "lines": [{"text": f"{st['status']}: {st['detail']}"}]})
    return comps

def _node(ws, n, rs, extra=None) -> dict:
    d = {"id": nid(n), "name": n.name or "", "short": n.short, "kind": label_kind(n), "doc": (n.doc or "").split("\n")[0][:140],
         "compartments": _compartments(ws, n, rs), **_pos(ws, n)}
    if id(n) in rs:
        d["status"] = rs[id(n)]["status"]
    if extra:
        d.update(extra)
    return d

def _user_nodes(ws: Workspace, scope: str | None):
    for root in ws.roots.values():
        for n in root.walk():
            if n.kind in ("file", "doc", "comment", "import", "unknown") or _islib(n):
                continue
            if scope and not (n.qname() or "").startswith(scope):
                continue
            yield n

def general(ws: Workspace, scope: str | None = None, kinds: set | None = None, focus: str | None = None, hide: set | None = None) -> dict:
    """Definitions and top-level usages as boxes; specialization, composition, typing, satisfy, verify, allocate as edges.
    focus: show one element and everything one relationship away from it (across files). hide: kinds left out
    (item and port definitions by default, which crowd an overview)."""
    hide = {"item", "port"} if hide is None else hide
    if focus:
        full = general(ws, None, None, None, set())
        keep = {focus} | {e["target"] for e in full["edges"] if e["source"] == focus} | {e["source"] for e in full["edges"] if e["target"] == focus}
        return {"view": "general", "focus": focus, "nodes": [n for n in full["nodes"] if n["id"] in keep],
                "edges": [e for e in full["edges"] if e["source"] in keep and e["target"] in keep]}
    rs = req_status(ws)
    shown, nodes, edges = {}, [], []
    def want(n):
        if n.parent is None:
            return False
        top = n.parent.kind in ("package", "file")
        if kinds and label_kind(n).split()[0] not in kinds:
            return False
        if label_kind(n).split()[0] in hide and n.is_def:
            return False
        return (n.is_def and n.kind not in ("enum",) and n.role != "literal") or (top and n.kind in ("part", "requirement", "action", "state", "use case", "item", "port", "verification", "analysis", "occurrence", "constraint"))
    for n in _user_nodes(ws, scope):
        if want(n) and n.name:
            shown[id(n)] = n
            nodes.append(_node(ws, n, rs))
    ids = {id(n): nid(n) for n in shown.values()}
    def add(a, b, kind, label=""):
        if a in ids and b in ids and ids[a] != ids[b]:
            edges.append({"id": f"{kind}:{ids[a]}->{ids[b]}:{label}", "source": ids[a], "target": ids[b], "kind": kind, "label": label})
    for n in shown.values():
        for r in n.specs:
            if r.target is not None:
                add(id(n), id(r.target), "specializes" if n.is_def else "subsets")
        if not n.is_def:
            for r in n.types:
                if r.target is not None:
                    add(id(n), id(r.target), "defined by")
        for c in n.children:
            if c.kind in ("part", "item", "port", "action", "state", "requirement") and not c.is_def and c.types and c.types[0].target is not None and c.role not in ("subject", "actor"):
                add(id(n), id(c.types[0].target), "composition", f"{c.name}{_mult(c)}")
            if c.role in ("subject",) and c.types and c.types[0].target is not None:
                add(id(n), id(c.types[0].target), "subject", c.name or "")
            if c.role in ("include",) and c.types and c.types[0].target is not None:
                add(id(n), id(c.types[0].target), "include")
            if c.kind == "verify":
                r = c.refs.get("req")
                if isinstance(r, Ref) and r.target is not None:
                    add(id(n), id(r.target), "verify")
            if c.role == "objective":
                for cc in c.children:
                    if cc.kind == "verify" and isinstance(cc.refs.get("req"), Ref) and cc.refs["req"].target is not None:
                        add(id(n), id(cc.refs["req"].target), "verify")
    for n in _user_nodes(ws, scope):
        if n.kind == "satisfy":
            rq, by = n.refs.get("req"), n.refs.get("by")
            if isinstance(rq, Ref) and isinstance(by, Ref) and rq.target is not None and by.target is not None:
                b = by.target
                while b is not None and id(b) not in ids:
                    b = b.parent
                if b is not None:
                    add(id(b), id(rq.target), "satisfy")
        if n.kind == "allocate":
            a, b = n.refs.get("src"), n.refs.get("dst")
            if isinstance(a, Ref) and isinstance(b, Ref) and a.target is not None and b.target is not None:
                bt = b.target
                while bt is not None and id(bt) not in ids:
                    bt = bt.parent
                if bt is not None:
                    add(id(a.target), id(bt), "allocate")
    return {"view": "general", "nodes": nodes, "edges": edges}

def _usage_tree(ws: Workspace, n: Node, path: str, depth: int, rs, seen: set) -> dict:
    """A part usage (or def) with its nested parts and ports, following types so a usage shows its definition's parts."""
    d = _node(ws, n, rs, {"id": path, "ref": nid(n)})
    d["ports"], d["children"] = [], []
    if depth > 4 or id(n) in seen:
        return d
    seen = seen | {id(n)}
    members = []
    src = [n] + [r.target for r in n.types if r.target is not None and not _islib(r.target)]
    names = set()
    for s in src:
        for c in s.children:
            if c.name and c.name not in names:
                names.add(c.name); members.append(c)
    for c in members:
        if c.kind == "port":
            conj = any(r.conj for r in c.types)
            dirs = sorted({x.direction for t in c.types if t.target is not None for x in t.target.children if x.direction})
            d["ports"].append({"id": f"{path}.{c.name}", "name": c.name, "type": _type_text(c), "conj": conj, "dir": "/".join(dirs), "ref": nid(c), **_pos(ws, c)})
        elif c.kind in ("part", "item") and not c.is_def and c.role not in ("subject", "actor"):
            d["children"].append(_usage_tree(ws, c, f"{path}.{c.name}", depth + 1, rs, seen))
    return d

def interconnection(ws: Workspace, root_id: str) -> dict:
    """Nested parts with ports on their borders and connections between ports."""
    rs = req_status(ws)
    root = next((n for n in _user_nodes(ws, None) if nid(n) == root_id), None)
    if root is None:
        return {"view": "interconnection", "nodes": [], "edges": [], "error": f"no element {root_id}"}
    tree = _usage_tree(ws, root, root.name or "root", 0, rs, set())
    edges = []
    def collect(n: Node, prefix: str, seen: set):
        if id(n) in seen:
            return
        seen = seen | {id(n)}
        src = [n] + [r.target for r in n.types if r.target is not None and not _islib(r.target)]
        for s in src:
            for c in s.children:
                if c.kind in ("connection", "interface", "flow", "bind") and isinstance(c.refs.get("src"), Ref) and isinstance(c.refs.get("dst"), Ref):
                    a = f"{prefix}.{c.refs['src'].text()}"; b = f"{prefix}.{c.refs['dst'].text()}"
                    edges.append({"id": f"{a}->{b}", "source": a, "target": b, "kind": c.kind, "label": c.name or "", "ref": nid(c), **_pos(ws, c)})
        for s in src:
            for c in s.children:
                if c.kind in ("part", "item") and not c.is_def and c.name:
                    collect(c, f"{prefix}.{c.name}", seen)
    collect(root, tree["id"], set())
    return {"view": "interconnection", "root": tree, "edges": edges}

def action_flow(ws: Workspace, root_id: str) -> dict:
    rs = req_status(ws)
    root = next((n for n in _user_nodes(ws, None) if nid(n) == root_id), None)
    if root is None:
        return {"view": "action", "nodes": [], "edges": []}
    nodes, edges = [], []
    start = {"id": f"{root_id}::start", "name": "start", "kind": "start", "compartments": []}
    done = {"id": f"{root_id}::done", "name": "done", "kind": "done", "compartments": []}
    used = set()
    prev = None
    def nid_local(c):
        return nid(c)
    acts = []
    for c in root.children:
        if c.kind in ("action", "control", "state", "feature") and c.kind != "feature" or (c.kind == "action"):
            if c.name or c.role in ("fork", "join", "merge", "decide", "send", "accept"):
                d = _node(ws, c, rs, {"kind": c.role if c.kind == "control" else ("accept" if c.role == "accept" else "send" if c.role == "send" else "action"),
                                      "type": _type_text(c)})
                nodes.append(d); acts.append(c)
    byname = {c.name: nid(c) for c in acts if c.name}
    def ep(r: Ref):
        t = r.parts[-1]
        if t == "start": used.add("start"); return start["id"]
        if t == "done": used.add("done"); return done["id"]
        return byname.get(r.parts[0]) if len(r.parts) == 1 else byname.get(r.parts[0])
    last = None
    for c in root.children:
        if c.kind == "succession":
            src = ep(c.refs["src"]) if isinstance(c.refs.get("src"), Ref) else last
            dst = ep(c.refs["dst"]) if isinstance(c.refs.get("dst"), Ref) else None
            if c.refs.get("implicit_src"):
                src = last
            if src and dst:
                edges.append({"id": f"{src}->{dst}", "source": src, "target": dst, "kind": "succession", "label": ""})
            if dst:
                last = dst
            elif src:
                last = src
        elif c in acts:
            if c.refs.get("after") and last:
                edges.append({"id": f"{last}->{nid(c)}", "source": last, "target": nid(c), "kind": "succession", "label": ""})
            last = nid(c)
        elif c.kind == "flow" and isinstance(c.refs.get("src"), Ref) and isinstance(c.refs.get("dst"), Ref):
            a, b = byname.get(c.refs["src"].parts[0]), byname.get(c.refs["dst"].parts[0])
            if a and b:
                edges.append({"id": f"flow:{a}->{b}", "source": a, "target": b, "kind": "flow", "label": c.refs["dst"].parts[-1]})
    if "start" in used: nodes.insert(0, start)
    if "done" in used: nodes.append(done)
    return {"view": "action", "nodes": nodes, "edges": edges}

def state_machine(ws: Workspace, root_id: str) -> dict:
    rs = req_status(ws)
    root = next((n for n in _user_nodes(ws, None) if nid(n) == root_id), None)
    if root is None:
        return {"view": "state", "nodes": [], "edges": []}
    nodes, edges = [], []
    states = {c.name: c for c in root.children if c.kind == "state" and c.name}
    for c in states.values():
        nodes.append(_node(ws, c, rs, {"kind": "state"}))
    init = {"id": f"{root_id}::initial", "name": "", "kind": "initial", "compartments": []}
    last = None
    for c in root.children:
        if c.kind == "entry":
            last = "entry"
            if isinstance(c.refs.get("dst"), Ref) and c.refs["dst"].parts[0] in states:
                nodes.insert(0, init); edges.append({"id": "init", "source": init["id"], "target": nid(states[c.refs["dst"].parts[0]]), "kind": "transition", "label": ""})
        elif c.kind == "succession" and last == "entry" and isinstance(c.refs.get("dst"), Ref) and c.refs["dst"].parts[0] in states:
            nodes.insert(0, init); edges.append({"id": "init", "source": init["id"], "target": nid(states[c.refs["dst"].parts[0]]), "kind": "transition", "label": ""})
            last = None
        elif c.kind == "transition":
            s, t = c.refs.get("src"), c.refs.get("dst")
            sn = states.get(s.parts[0]) if isinstance(s, Ref) else None
            tn = states.get(t.parts[0]) if isinstance(t, Ref) else None
            if sn is not None and tn is not None:
                lab = c.refs["trigger"].text() if isinstance(c.refs.get("trigger"), Ref) else ""
                if c.refs.get("guard") is not None:
                    lab += f" [{ws._expr_text(c.refs['guard'])}]"
                if isinstance(c.refs.get("effect"), Ref):
                    lab += f" / {c.refs['effect'].text()}"
                edges.append({"id": nid(c), "source": nid(sn), "target": nid(tn), "kind": "transition", "label": lab.strip(), **_pos(ws, c)})
    return {"view": "state", "nodes": nodes, "edges": edges}

def requirements(ws: Workspace) -> dict:
    """Requirements with their constraint and live status; the parts that satisfy them and the cases that verify them."""
    rs = req_status(ws)
    nodes, edges, ids = [], [], {}
    for n in _user_nodes(ws, None):
        if n.kind == "requirement" and n.name and (n.parent.kind in ("package", "file") or n.is_def):
            ids[id(n)] = nid(n); nodes.append(_node(ws, n, rs))
    for n in _user_nodes(ws, None):
        if n.kind == "satisfy":
            rq, by = n.refs.get("req"), n.refs.get("by")
            if isinstance(rq, Ref) and rq.target is not None and id(rq.target) in ids and isinstance(by, Ref) and by.target is not None:
                b = by.target
                if id(b) not in ids:
                    ids[id(b)] = nid(b); nodes.append(_node(ws, b, {}, {"compartments": []}))
                edges.append({"id": f"sat:{nid(b)}->{ids[id(rq.target)]}", "source": nid(b), "target": ids[id(rq.target)], "kind": "satisfy", "label": "«satisfy»"})
        if n.kind == "verify":
            rq = n.refs.get("req")
            owner = n.parent
            while owner is not None and owner.kind not in ("verification", "case", "analysis"):
                owner = owner.parent
            if isinstance(rq, Ref) and rq.target is not None and id(rq.target) in ids and owner is not None:
                if id(owner) not in ids:
                    ids[id(owner)] = nid(owner); nodes.append(_node(ws, owner, {}, {"compartments": []}))
                edges.append({"id": f"ver:{nid(owner)}->{ids[id(rq.target)]}", "source": nid(owner), "target": ids[id(rq.target)], "kind": "verify", "label": "«verify»"})
    return {"view": "requirements", "nodes": nodes, "edges": edges}

def outline(ws: Workspace) -> list[dict]:
    def walk(n: Node):
        out = []
        for c in n.children:
            if c.kind in ("doc", "comment", "import", "unknown") or not (c.name or c.kind in ("connection", "interface", "satisfy", "transition", "succession")):
                continue
            d = {"id": nid(c), "name": c.name or _anon(c), "short": c.short, "kind": label_kind(c), **_pos(ws, c)}
            if c.kind == "requirement":
                st = req_status(ws).get(id(c))
                if st: d["status"] = st["status"]
            kids = walk(c)
            if kids:
                d["children"] = kids
            out.append(d)
        return out
    return [{"file": f, "children": walk(r)} for f, r in ws.roots.items()]

def _anon(c: Node) -> str:
    if c.kind in ("connection", "interface") and isinstance(c.refs.get("src"), Ref):
        return f"{c.refs['src'].text()} → {c.refs['dst'].text()}"
    if c.kind == "satisfy" and isinstance(c.refs.get("req"), Ref):
        return f"satisfy {c.refs['req'].text()}" + (f" by {c.refs['by'].text()}" if isinstance(c.refs.get("by"), Ref) else "")
    if c.kind == "transition" and isinstance(c.refs.get("dst"), Ref):
        return f"→ {c.refs['dst'].text()}"
    return c.kind

def candidates(ws: Workspace) -> dict:
    """Elements each view can open: part usages/defs (interconnection), actions (flow), state defs (state machine)."""
    out = {"interconnection": [], "action": [], "state": []}
    for n in _user_nodes(ws, None):
        if not n.name:
            continue
        if n.kind == "part" and (n.is_def or n.parent.kind in ("package", "file")) and any(c.kind in ("part", "port") for c in n.children):
            out["interconnection"].append({"id": nid(n), "name": n.name, "kind": label_kind(n)})
        if n.kind == "action" and any(c.kind in ("succession", "action") for c in n.children):
            out["action"].append({"id": nid(n), "name": n.name, "kind": label_kind(n)})
        if n.kind == "state" and any(c.kind in ("state", "transition") for c in n.children):
            out["state"].append({"id": nid(n), "name": n.name, "kind": label_kind(n)})
    return out
