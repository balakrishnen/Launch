"""Semantic edits on SysML v2 text. The text is the source of truth: a rename, a new part, a connection drawn on a
diagram or a value typed in a compartment becomes a minimal text change at the right place, keeping the author's
formatting and comments. Each function returns {file: new_text}."""
from __future__ import annotations
import re
from .syntax import Node, Ref, lex
from .semantics import Workspace
from .views import nid

class EditError(ValueError):
    pass

def find(ws: Workspace, element_id: str) -> Node:
    for root in ws.roots.values():
        for n in root.walk():
            if n.kind != "file" and nid(n) == element_id:
                return n
    raise EditError(f"no element {element_id}")

def _file_of(n: Node) -> str:
    while n.parent is not None:
        n = n.parent
    return n.file

def _apply(text: str, edits: list[tuple[int, int, str]]) -> str:
    for s, e, rep in sorted(edits, key=lambda x: -x[0]):
        text = text[:s] + rep + text[e:]
    return text

def _indent_at(text: str, off: int) -> str:
    ls = text.rfind("\n", 0, off) + 1
    m = re.match(r"[ \t]*", text[ls:])
    return m.group(0)

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

def _name_text(name: str) -> str:
    return name if _IDENT.match(name) else "'" + name.replace("'", "\\'") + "'"

def rename(ws: Workspace, element_id: str, new: str) -> dict[str, str]:
    n = find(ws, element_id)
    if not new or not new.strip():
        raise EditError("a name cannot be empty")
    new_t = _name_text(new.strip())
    per_file: dict[str, list] = {}
    if n.name_span and not n.refs.get("implicit_name"):
        per_file.setdefault(_file_of(n), []).append((n.name_span[0], n.name_span[1], new_t))
    for scope, r, role in ws.refs:
        segs = ws.seg_targets.get(id(r), [])
        hits = [i for i, t in enumerate(segs) if t is n]
        if not hits:
            continue
        f = _file_of(scope) if scope is not None else None
        text = ws.texts.get(f, "")
        toks, _ = lex(text[r.start:r.end])
        names = [t for t in toks if t.kind in ("name", "kw") and t.text not in ("*", "**")]
        for i in hits:
            if i < len(names):
                t = names[i]
                per_file.setdefault(f, []).append((r.start + t.start, r.start + t.end, new_t))
    # implicit-name redefinitions (':>> x') that point at the node are references too: handled above via seg_targets
    out = {}
    for f, eds in per_file.items():
        seen, uniq = set(), []
        for e in eds:
            if (e[0], e[1]) not in seen:
                seen.add((e[0], e[1])); uniq.append(e)
        out[f] = _apply(ws.texts[f], uniq)
    return out

def delete(ws: Workspace, element_id: str) -> dict[str, str]:
    n = find(ws, element_id)
    f = _file_of(n)
    text = ws.texts[f]
    s, e = n.start, n.end
    # take the whole lines when the element owns them, plus a doc comment directly above
    ls = text.rfind("\n", 0, s) + 1
    le = text.find("\n", e)
    le = len(text) if le < 0 else le + 1
    if text[ls:s].strip() == "" and text[e:le].strip() in ("", ) or text[e:le].strip().startswith("//"):
        s, e = ls, le
    return {f: text[:s] + text[e:]}

def add(ws: Workspace, parent_id: str | None, snippet: str) -> dict[str, str]:
    """Insert a member at the end of a namespace body (creating the body if the element ended with ';')."""
    if parent_id:
        n = find(ws, parent_id)
        f = _file_of(n)
        text = ws.texts[f]
        ind = _indent_at(text, n.start)
        inner = ind + "    "
        lines = "\n".join(inner + l if l.strip() else l for l in snippet.strip("\n").split("\n"))
        if n.body:
            close = n.body[1]
            before = text[:close].rstrip(" \t")
            sep = "" if before.endswith("\n") else "\n"
            if text[n.body[0]:close].strip() == "":
                return {f: text[:n.body[0] + 1] + "\n" + lines + "\n" + ind + text[close:]}
            return {f: before + sep + lines + "\n" + ind + text[close:]}
        semi = text.rfind(";", n.start, n.end)
        if semi < 0:
            raise EditError(f"cannot add to {n.name}: no ';' or body")
        return {f: text[:semi] + " {\n" + lines + "\n" + ind + "}" + text[semi + 1:]}
    f = next(iter(ws.texts))
    text = ws.texts[f]
    # into the first package of the first file, else at the end
    root = ws.roots[f]
    pkg = next((c for c in root.children if c.kind == "package" and c.body), None)
    if pkg is not None:
        return add(ws, nid(pkg), snippet)
    return {f: text.rstrip("\n") + "\n\n" + snippet.strip() + "\n"}

def set_value(ws: Workspace, element_id: str, expr_text: str) -> dict[str, str]:
    n = find(ws, element_id)
    f = _file_of(n)
    text = ws.texts[f]
    expr_text = expr_text.strip()
    if n.value is not None and n.value_span:
        s, e = n.value_span
        if not expr_text:   # remove the value and its '='
            eq = text.rfind("=", n.start, s)
            return {f: text[:eq].rstrip() + text[e:]}
        return {f: text[:s] + expr_text + text[e:]}
    if not expr_text:
        return {f: text}
    at = n.body[0] if n.body else text.rfind(";", n.start, n.end)
    left = text[:at].rstrip()
    return {f: left + " = " + expr_text + (" " if n.body else "") + text[at:]}

KIND_SNIPPETS = {
    "part def": "part def {name};", "part": "part {name} : {type};", "port def": "port def {name} {{ inout item x; }}",
    "port": "port {name} : {type};", "attribute": "attribute {name} : {type} = {value};", "item def": "item def {name};",
    "requirement": "requirement {name} {{\n    doc /* The system shall ... */\n    subject s : {type};\n    require constraint {{ {constraint} }}\n}}",
    "requirement def": "requirement def {name} {{ doc /* ... */ }}", "action def": "action def {name};", "action": "action {name} : {type};",
    "state def": "state def {name} {{\n    entry; then idle;\n    state idle;\n}}", "state": "state {name};", "use case def": "use case def {name} {{ subject s : {type}; }}",
    "constraint def": "constraint def {name} {{ {constraint} }}", "package": "package {name} {{\n}}", "connection": "connect {src} to {dst};",
    "satisfy": "satisfy {req} by {by};", "interface": "interface {name} connect {src} to {dst};", "verification def": "verification def {name} {{ objective {{ verify {req}; }} }}",
}

def snippet(kind: str, **kw) -> str:
    t = KIND_SNIPPETS.get(kind)
    if t is None:
        raise EditError(f"unknown kind {kind}")
    vals = {"name": kw.get("name") or "newElement", "type": kw.get("type") or "Anything", "value": kw.get("value") or "0",
            "constraint": kw.get("constraint") or "true", "src": kw.get("src") or "a", "dst": kw.get("dst") or "b",
            "req": kw.get("req") or "r", "by": kw.get("by") or "p"}
    out = t.format(**vals)
    if kind == "part" and not kw.get("type"):
        out = f"part {vals['name']};"
    if kind == "attribute" and not kw.get("type"):
        out = f"attribute {vals['name']}" + (f" = {kw['value']}" if kw.get("value") else "") + ";"
    if kind == "port" and not kw.get("type"):
        out = f"port {vals['name']};"
    if kind == "action" and not kw.get("type"):
        out = f"action {vals['name']};"
    return out

def connect(ws: Workspace, owner_id: str, a_path: str, b_path: str, interface: str | None = None) -> dict[str, str]:
    """Draw a connection between two ports (paths relative to the owner) on an interconnection diagram."""
    if interface:
        return add(ws, owner_id, f"interface {interface} connect {a_path} to {b_path};")
    return add(ws, owner_id, f"connect {a_path} to {b_path};")
