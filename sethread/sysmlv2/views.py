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
    out = {"interconnection": [], "action": [], "state": [], "sequence": sequence_candidates(ws), "geometry": geometry_candidates(ws)}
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

# ----------------------------------------------------------------------------------------------- sequence view

def _seq_sources(n: Node):
    """Messages and flows owned by n whose ends are features of n's parts (lifelines)."""
    return [c for c in n.children if c.kind == "flow" and isinstance(c.refs.get("src"), Ref) and isinstance(c.refs.get("dst"), Ref)]

def sequence(ws: Workspace, root_id: str) -> dict:
    """Lifelines for the parts that send or receive, messages in the order they are written (successions between events
    reorder them when given)."""
    root = next((n for n in _user_nodes(ws, None) if nid(n) == root_id), None)
    if root is None:
        return {"view": "sequence", "lifelines": [], "messages": [], "error": f"no element {root_id}"}
    msgs = _seq_sources(root)
    lanes, order = {}, []
    def lane(r: Ref) -> str:
        head = r.parts[0]
        if head not in lanes:
            t = ws.seg_targets.get(id(r), [None])[0]
            lanes[head] = {"id": head, "name": head, "type": _type_text(t) if t is not None else "", "ref": nid(t) if t is not None else None,
                           **(_pos(ws, t) if t is not None and t.file else {})}
            order.append(head)
        return head
    # declared lifelines first, in declaration order
    for c in root.children:
        if c.kind in ("part", "item", "occurrence", "feature") and c.name and not c.is_def and c.role not in ("subject", "actor", "event"):
            if any(m.refs["src"].parts[0] == c.name or m.refs["dst"].parts[0] == c.name for m in msgs):
                lanes[c.name] = {"id": c.name, "name": c.name, "type": _type_text(c), "ref": nid(c), **_pos(ws, c)}; order.append(c.name)
    out = []
    for i, m in enumerate(msgs):
        a, b = lane(m.refs["src"]), lane(m.refs["dst"])
        item = m.refs.get("item")
        label = (m.name or "") + ((" : " if m.name else "") + item.text() if isinstance(item, Ref) else "")
        out.append({"id": nid(m), "from": a, "to": b, "label": label or ".".join(m.refs["src"].parts[1:]) or "message", "kind": m.role or "flow",
                    "src_event": ".".join(m.refs["src"].parts[1:]), "dst_event": ".".join(m.refs["dst"].parts[1:]), **_pos(ws, m)})
    return {"view": "sequence", "root": root_id, "lifelines": [lanes[k] for k in order], "messages": out}

# ----------------------------------------------------------------------------------------------- grid view

def grid(ws: Workspace, kind: str, root_id: str | None = None) -> dict:
    """Tabular views: satisfy (requirements x parts), verify (requirements x verification cases), allocation
    (actions x parts), n2 (parts x parts by their connections), attributes (parts x attribute values)."""
    rows, cols, cells = {}, {}, {}
    def add_row(n): rows.setdefault(nid(n), {"id": nid(n), "name": (n.short + " " if n.short else "") + (n.name or ""), **_pos(ws, n)})
    def add_col(n): cols.setdefault(nid(n), {"id": nid(n), "name": (n.short + " " if n.short else "") + (n.name or ""), **_pos(ws, n)})
    if kind in ("satisfy", "verify"):
        rs = req_status(ws)
        for n in _user_nodes(ws, None):
            if n.kind == "requirement" and n.name and (n.is_def or n.parent.kind in ("package", "file")):
                add_row(n)
        for n in _user_nodes(ws, None):
            if kind == "satisfy" and n.kind == "satisfy":
                rq, by = n.refs.get("req"), n.refs.get("by")
                if isinstance(rq, Ref) and rq.target is not None and isinstance(by, Ref) and by.target is not None:
                    add_row(rq.target); add_col(by.target)
                    st = rs.get(id(rq.target), {})
                    cells[f"{nid(rq.target)}|{nid(by.target)}"] = {"text": {"met": "met", "violated": "not met", "unknown": "open"}.get(st.get("status"), "✓"), "status": st.get("status"), "detail": st.get("detail", "")}
            if kind == "verify" and n.kind == "verify":
                rq = n.refs.get("req")
                owner = n.parent
                while owner is not None and owner.kind not in ("verification", "case", "analysis"):
                    owner = owner.parent
                if isinstance(rq, Ref) and rq.target is not None and owner is not None:
                    add_row(rq.target); add_col(owner)
                    cells[f"{nid(rq.target)}|{nid(owner)}"] = {"text": "verifies"}
    elif kind == "allocation":
        for n in _user_nodes(ws, None):
            if n.kind in ("allocate", "allocation") and isinstance(n.refs.get("src"), Ref) and isinstance(n.refs.get("dst"), Ref):
                a, b = n.refs["src"].target, n.refs["dst"].target
                if a is not None and b is not None:
                    add_row(a); add_col(b); cells[f"{nid(a)}|{nid(b)}"] = {"text": "allocated"}
    elif kind in ("n2", "attributes"):
        root = next((n for n in _user_nodes(ws, None) if nid(n) == root_id), None) if root_id else None
        if root is None:
            c = candidates(ws)["interconnection"]
            root = next((n for n in _user_nodes(ws, None) if c and nid(n) == c[0]["id"]), None)
        if root is None:
            return {"view": "grid", "kind": kind, "rows": [], "cols": [], "cells": {}}
        kids = [c for c in root.children if c.kind in ("part", "item") and not c.is_def and c.name]
        if kind == "n2":
            for k in kids:
                add_row(k); add_col(k)
            byname = {k.name: k for k in kids}
            for c in root.children:
                if c.kind in ("connection", "interface", "flow") and isinstance(c.refs.get("src"), Ref) and isinstance(c.refs.get("dst"), Ref):
                    a, b = byname.get(c.refs["src"].parts[0]), byname.get(c.refs["dst"].parts[0])
                    if a is not None and b is not None and a is not b:
                        key = f"{nid(a)}|{nid(b)}"
                        cur = cells.get(key, {"text": "", "n": 0})
                        cur["n"] += 1; cur["text"] = (cur["text"] + ", " if cur["text"] else "") + (c.name or c.refs["src"].parts[-1])
                        cells[key] = cur
        else:
            for k in kids:
                add_row(k)
                for a in k.children:
                    if a.name and (a.kind == "attribute" or (a.kind == "feature" and ws.kind_of(a) == "attribute")):
                        col = {"id": "attr:" + a.name, "name": a.name}
                        cols.setdefault(col["id"], col)
                        v = ws.value_text(a)
                        if v is not None:
                            cells[f"{nid(k)}|{col['id']}"] = {"text": v, "ref": nid(a), **_pos(ws, a)}
    return {"view": "grid", "kind": kind, "rows": list(rows.values()), "cols": list(cols.values()), "cells": cells}

# ----------------------------------------------------------------------------------------------- browser view

def browser(ws: Workspace) -> list[dict]:
    """The membership tree with the columns a browser view shows: kind, type, multiplicity, value, status."""
    rs = req_status(ws)
    def walk(n: Node):
        out = []
        for c in n.children:
            if c.kind in ("doc", "comment", "unknown") or (not c.name and c.kind not in ("import", "connection", "interface", "satisfy", "transition", "allocate", "flow")):
                continue
            d = {"id": nid(c), "name": c.name or _anon(c) if c.kind != "import" else "import " + c.refs["target"].text(), "short": c.short, "kind": label_kind(c),
                 "type": _type_text(c) or ", ".join(("subsets " if not c.is_def else "specializes ") + r.text() for r in c.specs) or ("redefines " + ", ".join(r.text() for r in c.redefs) if c.redefs else ""),
                 "mult": _mult(c), "value": ws.value_text(c) or (ws._expr_text(c.value) if c.value is not None else ""), **_pos(ws, c)}
            if id(c) in rs:
                d["status"] = rs[id(c)]["status"]
            kids = walk(c)
            if kids:
                d["children"] = kids
            out.append(d)
        return out
    return [{"file": f, "children": walk(r)} for f, r in ws.roots.items()]

# ----------------------------------------------------------------------------------------------- geometry view

SHAPES = {"RectangularCuboid": "box", "Cuboid": "box", "Box": "box", "CuboidOrTriangularPrism": "box", "Cylinder": "cylinder", "CircularCylinder": "cylinder",
          "RightCircularCylinder": "cylinder", "Cone": "cone", "CircularCone": "cone", "RightCircularCone": "cone", "Sphere": "sphere", "Ellipsoid": "sphere",
          "Torus": "torus", "CircularDisc": "disc", "Disc": "disc"}

def _shape_kind(ws: Workspace, n: Node, seen=None) -> str | None:
    seen = seen or set()
    if id(n) in seen:
        return None
    seen.add(id(n))
    for r in n.types + n.specs + n.redefs:
        t = r.target
        if t is None:
            if r.parts[-1] in SHAPES:
                return SHAPES[r.parts[-1]]
            continue
        if t.name in SHAPES and t.file.startswith("lib:"):
            return SHAPES[t.name]
        k = _shape_kind(ws, t, seen)
        if k:
            return k
    if n.value is not None and n.value.op == "ref" and n.value.value.target is not None:   # item :>> shape = other.shape
        return _shape_kind(ws, n.value.value.target, seen)
    return None

def _num_m(ws: Workspace, n: Node, inst: Node | None = None):
    from .semantics import QV, _Ctx, _Unknown, UnitProblem
    v = ws.values.get(id(n))
    if v is None and n.value is not None:
        try:
            v = ws.eval(n.value, _Ctx(ws, inst=inst or n.parent, scope=n.parent))
        except Exception:
            return None
    if isinstance(v, QV):
        return v.v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v) / 1000.0          # plain numbers in a coordinate frame are millimetres (its mRefs default)
    return None

def _dims(ws: Workspace, shape: Node) -> dict:
    src = shape
    if shape.value is not None and shape.value.op == "ref" and shape.value.value.target is not None:
        src = shape.value.value.target
    out = {}
    for c in src.children:
        if c.name in ("length", "width", "height", "radius", "majorRadius", "minorRadius", "semiAxis1", "semiAxis2", "semiAxis3", "baseRadius", "topRadius"):
            v = _num_m(ws, c, src)
            if v is not None:
                out[c.name] = v
    return out

def _walk_exprs(e):
    yield e
    for a in getattr(e, "args", []) or []:
        if hasattr(a, "op"):
            yield from _walk_exprs(a)

def _frame(ws: Workspace, n: Node) -> dict:
    """Translation (m) and rotations (axis, degrees) from a usage's coordinateFrame transformation."""
    tr, rots = [0.0, 0.0, 0.0], []
    frames = [c for c in n.children if c.name == "coordinateFrame" or any(r.parts[-1] == "coordinateFrame" for r in c.redefs + c.specs)]
    for f in frames:
        for d in f.walk():
            for e in ([d.value] if d.value is not None else []):
                for x in _walk_exprs(e):
                    if x.op == "call" and x.args and x.args[0].op == "ref" and x.args[0].value.parts[-1] in ("Translation", "Rotation"):
                        kind = x.args[0].value.parts[-1]
                        vec = x.args[1] if len(x.args) > 1 else None
                        if vec is not None and vec.op == "unit":
                            vec = vec.args[0]
                        nums = []
                        if vec is not None and vec.op == "seq":
                            from .semantics import _Ctx, QV
                            for a in vec.args:
                                try:
                                    v = ws.eval(a, _Ctx(ws, inst=n, scope=n))
                                    nums.append(v.v if isinstance(v, QV) else float(v) / 1000.0 if kind == "Translation" else float(v))
                                except Exception:
                                    nums.append(0.0)
                        if kind == "Translation" and len(nums) == 3:
                            tr = [tr[i] + nums[i] for i in range(3)]
                        if kind == "Rotation" and len(nums) == 3 and len(x.args) > 2:
                            ang = x.args[2]
                            deg = ang.args[0].value if ang.op == "unit" and ang.args[0].op == "num" else (ang.value if ang.op == "num" else 0)
                            rots.append({"axis": nums, "deg": float(deg)})
    return {"t": tr, "r": rots}

def geometry(ws: Workspace, root_id: str) -> dict:
    """Shapes of the spatial items under an element, with their placement accumulated down the part tree
    (ShapeItems Box/Cylinder/Cone/Sphere with length/width/height/radius; coordinateFrame Translation and Rotation)."""
    root = next((n for n in _user_nodes(ws, None) if nid(n) == root_id), None)
    if root is None:
        return {"view": "geometry", "solids": [], "error": f"no element {root_id}"}
    solids = []
    def visit(n: Node, path: str, frames: list, depth: int, seen: set):
        if depth > 8 or id(n) in seen:
            return
        seen = seen | {id(n)}
        src = [n] + [r.target for r in n.types + n.specs if r.target is not None and not _islib(r.target)]
        members, names = [], set()
        for s in src:
            for c in s.children:
                if c.name and c.name in names:
                    continue
                if c.name: names.add(c.name)
                members.append(c)
        for c in members:
            if c.kind in ("item", "feature", "part") and not c.is_def:
                sk = _shape_kind(ws, c)
                if sk:
                    solids.append({"id": f"{path}.{c.name}", "name": path.split(".")[-1] if c.name == "shape" else c.name, "path": path, "shape": sk,
                                   "dims": _dims(ws, c), "frames": frames, "ref": nid(c), **_pos(ws, c)})
                    continue
                if c.kind in ("part", "item") and c.role not in ("subject", "actor"):
                    visit(c, f"{path}.{c.name}", frames + [_frame(ws, c)], depth + 1, seen)
    visit(root, root.name or "root", [_frame(ws, root)], 0, set())
    return {"view": "geometry", "root": root_id, "solids": solids}

def geometry_candidates(ws: Workspace) -> list[dict]:
    out = []
    for n in _user_nodes(ws, None):
        if n.kind in ("part", "item") and n.name and (n.is_def or n.parent.kind in ("package", "file")):
            g = geometry(ws, nid(n))
            if g["solids"]:
                out.append({"id": nid(n), "name": n.name, "kind": label_kind(n), "count": len(g["solids"])})
    out.sort(key=lambda x: -x["count"])
    return out

def sequence_candidates(ws: Workspace) -> list[dict]:
    out = [{"id": nid(n), "name": n.name, "kind": label_kind(n), "count": len(_seq_sources(n)), "messages": sum(1 for c in _seq_sources(n) if c.role == "message")}
           for n in _user_nodes(ws, None) if n.name and _seq_sources(n)]
    out.sort(key=lambda x: (-x["messages"], -x["count"]))
    return out
