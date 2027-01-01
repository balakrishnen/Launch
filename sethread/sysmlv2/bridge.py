"""Launch model <-> SysML v2 text.

export(model) writes clean SysML v2 that parses with no errors against the standard library:
  * every Launch element keeps its id as the SysML short name (<'P-LOAD'>, <'R-05'>, <'IF-01'>, <'Q-J-LOAD'>), so an
    edited file imports back onto the same records;
  * the part tree becomes nested part usages typed by part defs; interfaces become ports and connect statements;
  * quantities become typed attributes with units (MomentOfInertiaValue = 0.18 [kg*m^2]), so units are checked;
  * requirements with a measurable attr become require constraints on the system, and the value the analyses found
    (system model, simulations, recorded Modelica runs) is written as an attribute of the system with its source,
    so the SysML model itself shows which requirements are met;
  * functions, scenarios, states and transitions, use cases, actors and tests become actions, successions, a state
    machine, use cases and verification cases.

read(model, files) maps SysML text back to patch ops: parts, quantities, requirements, interfaces, functions, states
and transitions, matched by short name. Nothing in Launch is deleted by an import; elements the text no longer has
are listed for a person to decide.
"""
from __future__ import annotations
import re
from . import semantics as S
from .syntax import Node, Ref, Expr

def ident(s: str, lower=False) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", str(s)).strip("_") or "x"
    s = re.sub(r"_+", "_", s)
    if s[0].isdigit():
        s = "_" + s
    return s.lower() if lower else s

def _q(s) -> str:
    return str(s or "").replace("*/", "* /").strip()

def _short(i: str) -> str:
    return f"<'{i}'>"

# attr suffix -> unit for requirement values
SUFFIX = {"_rad_s": "rad/s", "_m_s": "m/s", "_pts": None, "_pct": None, "_usd": None, "_ratio": None, "_hz": "Hz", "_khz": "kHz", "_mm": "mm", "_um": "um", "_m": "m", "_mrad": "mrad", "_rad": "rad", "_deg": "deg", "_c": "K", "_k": "K",
          "_kw": "kW", "_w": "W", "_nm": "N*m", "_knm": "kN*m", "_n": "N", "_kn": "kN", "_s": "s", "_ms": "ms", "_us": "us", "_min": "min", "_h": "h",
          "_kg": "kg", "_g": "g", "_rpm": "rpm", "_v": "V", "_a": "A", "_pa": "Pa", "_mpa": "MPa", "_j": "J", "_kj": "kJ"}

def attr_unit(key: str) -> str | None:
    for suf, u in sorted(SUFFIX.items(), key=lambda kv: -len(kv[0])):
        if key.lower().endswith(suf):
            return u
    return None

_VALUE_TYPES = ["MassValue", "LengthValue", "DurationValue", "SpeedValue", "ForceValue", "TorqueValue", "PowerValue", "EnergyValue", "FrequencyValue",
                "AngularVelocityValue", "MomentOfInertiaValue", "PressureValue", "ThermodynamicTemperatureValue", "ElectricCurrentValue",
                "ElectricPotentialValue", "HeatCapacityValue", "ThermalConductanceValue", "AngularMeasureValue"]

def value_type(unit: str | None, kind: str = "") -> str | None:
    if not unit:
        return None
    try:
        d = S._unit(unit)[1]
    except S.UnitProblem:
        return None
    if all(x == 0 for x in d[:5]):
        return None
    prefer = {"torque": "TorqueValue", "energy": "EnergyValue", "stiffness": None}
    if kind in prefer:
        t = prefer[kind]
        if t and t in S._DIM and S._same_dim(S._unit(S._DIM[t])[1], d):
            return t
    for t in _VALUE_TYPES:
        if t in S._DIM and S._same_dim(S._unit(S._DIM[t])[1], d):
            return t
    return None

def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)

def _unit_text(u: str) -> str:
    u = u.strip().replace("·", "*").replace("²", "^2").replace("³", "^3")
    return {"Nm": "N*m", "kNm": "kN*m", "Nm/rad": "N*m/rad", "°C": "'°C'"}.get(u, u)

class _Names:
    def __init__(self):
        self.used: dict[str, set] = {}
    def get(self, ns: str, base: str) -> str:
        s = self.used.setdefault(ns, set())
        n, i = base, 2
        while n in s:
            n = f"{base}_{i}"; i += 1
        s.add(n)
        return n

# ------------------------------------------------------------------------------------------------------------ export

def analysis_values(m: dict) -> dict[str, tuple[float, str]]:
    """Values the analyses produced, by requirement attr key: {key: (value, source)}."""
    out = {}
    for sid, sim in sorted((m.get("simulations") or {}).items(), key=lambda kv: str(kv[1].get("date") or "")):
        for k, v in (sim.get("outputs") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = (float(v), f"{sid} ({sim.get('tool', '')})".strip())
    def key_of(rid):
        mt = re.match(r"\s*([A-Za-z_]\w*)", ((m.get("requirements") or {}).get(rid) or {}).get("attr") or "")
        return mt.group(1) if mt else None
    try:
        from .. import msa as MSA, tolerance as TOL
        for sid, st in (m.get("msa_studies") or {}).items():
            k = key_of(st.get("req"))
            if k:
                out[k] = (float(MSA.analyse(m, sid)["basis"]), f"{sid} gauge R&R (ANOVA)")
        for tid, st in (m.get("stacks") or {}).items():
            k = key_of(st.get("req"))
            if k:
                out[k] = (float(TOL.analyse(m, tid, n=20000)["rss_max"]), f"{tid} tolerance stack, RSS")
    except Exception:
        pass
    runs = sorted((m.get("test_runs") or {}).items(), key=lambda kv: str(kv[1].get("date") or ""))
    for rid, run in runs:                      # measured values win over predictions; the latest run wins
        for k, v in (run.get("metrics") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = (float(v), f"{rid} measured in {run.get('test', '')} on {run.get('date', '')}")
    measured = set(out)
    try:
        from .. import sysmodel as SM
        for smid in (m.get("system_models") or {}):
            r = SM.evaluate(m, smid)
            for c in r.get("checks", []):
                if c["metric"] not in measured:
                    out[c["metric"]] = (float(c["value"]), f"{smid} system model")
    except Exception:
        pass
    return out

def export(m: dict) -> dict[str, str]:
    meta = m.get("meta") or {}
    pfx = ident((meta.get("name") or "System").split()[0])
    parts = m.get("parts") or {}
    names = _Names()
    files = {}

    # -------- structure
    roots = [k for k, v in parts.items() if not v.get("parent")]
    soi = meta.get("system") if meta.get("system") in parts else (roots[0] if roots else None)
    usage = {}                       # part id -> usage name (unique among siblings)
    for pid, p in parts.items():
        usage[pid] = names.get("usage:" + str(p.get("parent")), ident(p.get("type") or p.get("name"), lower=True))
    def path(pid):
        chain = []
        while pid:
            chain.append(usage[pid]); pid = parts[pid].get("parent")
        return ".".join(reversed(chain))
    defs = {}
    def_name = {}
    for pid, p in parts.items():
        t0 = ident(p.get("type") or p.get("name"))
        if t0 not in def_name:
            def_name[t0] = names.get("type", t0)
        defs.setdefault(def_name[t0], []).append(pid)
    def tname(p):
        return def_name[ident(p.get("type") or p.get("name"))]
    items = sorted({i for iv in (m.get("interfaces") or {}).values() for i in iv.get("items", [])})
    item_name = {i: names.get("type", "Item_" + ident(i).lstrip("_") if ident(i).startswith("_") else ident(i)) for i in items}
    q_by_part: dict[str, list] = {}
    R = {}
    try:
        from .. import correctness as C
        R, _ = C.resolve(m)
    except Exception:
        pass
    for qid, qv in (m.get("quantities") or {}).items():
        if qv.get("of") in parts:
            q_by_part.setdefault(qv["of"], []).append(qid)
    ports_of: dict[str, list] = {}
    for iid, iv in (m.get("interfaces") or {}).items():
        for side in ("a", "b"):
            if iv.get(side) in parts:
                ports_of.setdefault(iv[side], []).append(iid)
    vals = analysis_values(m)
    sys_attrs = {}
    for rid, rq in (m.get("requirements") or {}).items():
        mt = re.match(r"\s*([A-Za-z_]\w*)\s*(<=|>=|<|>|==|=)\s*(-?[\d.]+)\s*$", rq.get("attr") or "")
        if mt and mt.group(1) in vals:
            sys_attrs[mt.group(1)] = vals[mt.group(1)]

    L = [f"package {pfx}_Structure {{", "    private import ScalarValues::*;", "    private import ISQ::*;", "    private import SI::*;", ""]
    L.append("    // Items carried across interfaces")
    for i in items:
        L.append(f"    item def {item_name[i]} {{ doc /* {_q(i)} */ }}")
    L.append("")
    L.append("    // Port definitions, one per interface (both ends carry the same items)")
    for iid, iv in (m.get("interfaces") or {}).items():
        body = " ".join(f"inout item {ident(i, lower=True)} : {item_name[i]};" for i in iv.get("items", []))
        L.append(f"    port def {_short(iid)} {ident(iid)}_Port {{ doc /* {_q(iv.get('name'))} [{_q(iv.get('kind'))}] */ {body} }}")
    L.append("")
    L.append("    // Part definitions")
    for t, pids in defs.items():
        docs = "; ".join(sorted({parts[p].get('discipline', 'system') for p in pids}))
        L.append(f"    part def {t} {{ doc /* {docs} */ }}")
    L.append("")

    def quantity_line(qid, ind):
        qv = m["quantities"][qid]
        unit = qv.get("unit") or ""
        val = qv.get("value")
        if val is None and qid in R and R[qid].get("q") is not None:
            try:
                val = R[qid]["q"].to(unit) if unit else R[qid]["q"].v
            except Exception:
                val = None
        vt = value_type(unit, qv.get("kind", ""))
        name = ident(qv.get("name", qid), lower=True)[:40].rstrip("_")
        name = names.get("attr:" + str(qv.get("of")), name)
        typ = f" : {vt}" if vt else ""
        if val is None:
            return f"{ind}attribute {_short(qid)} {name}{typ} {{ doc /* {_q(qv.get('name'))}; {qv.get('status', 'assumed')}; no value yet */ }}"
        u = f" [{_unit_text(unit)}]" if unit and unit not in ("1", "ratio", "-") else ""
        src = qv.get("source") or ""
        return f"{ind}attribute {_short(qid)} {name}{typ} = {_fmt(val)}{u} {{ doc /* {_q(qv.get('name'))}; {qv.get('status', 'assumed')}{'; ' + _q(src) if src else ''} */ }}"

    def part_block(pid, ind):
        p = parts[pid]
        t = tname(p)
        out = [f"{ind}part {_short(pid)} {usage[pid]} : {t} {{", f"{ind}    doc /* {_q(p.get('name'))} */"]
        if pid == soi:
            for k, (v, src) in sorted(sys_attrs.items()):
                u = attr_unit(k)
                out.append(f"{ind}    attribute {ident(k)} = {_fmt(v)}{f' [{u}]' if u else ''} {{ doc /* from {_q(src)} */ }}")
        for qid in q_by_part.get(pid, []):
            out.append(quantity_line(qid, ind + "    "))
        for iid in ports_of.get(pid, []):
            out.append(f"{ind}    port {ident(iid, lower=True)} : {ident(iid)}_Port;")
        for cid, c in parts.items():
            if c.get("parent") == pid:
                out += part_block(cid, ind + "    ")
        if pid == soi:
            for iid, iv in (m.get("interfaces") or {}).items():
                a, b = iv.get("a"), iv.get("b")
                if a in parts and b in parts:
                    pa, pb = _rel(path(a), path(soi)), _rel(path(b), path(soi))
                    out.append(f"{ind}    interface {_short(iid + '-C')} {ident(iid, lower=True)}_c connect {pa + '.' if pa else ''}{ident(iid, lower=True)} to {pb + '.' if pb else ''}{ident(iid, lower=True)};")
        out.append(f"{ind}}}")
        return out
    loose = [qid for qid, qv in (m.get("quantities") or {}).items() if qv.get("of") not in parts]
    if loose:
        L.append("    // Quantities not owned by a part (material properties, shared constants)")
        for qid in loose:
            L.append(quantity_line(qid, "    "))
        L.append("")
    for r in roots:
        if r != soi:
            L += part_block(r, "    ")
    if soi:
        L += part_block(soi, "    ")
    # logical components as allocation of functions (in behavior file)
    L.append("}")
    files[f"{pfx}_Structure.sysml"] = "\n".join(L) + "\n"

    soi_def = tname(parts[soi]) if soi else "System"
    soi_use = usage.get(soi, "system")

    # -------- requirements
    L = [f"package {pfx}_Requirements {{", "    private import ISQ::*;", "    private import SI::*;", f"    private import {pfx}_Structure::*;", ""]
    for nid, nv in (m.get("needs") or {}).items():
        L.append(f"    requirement {_short(nid)} {ident(nid, lower=True)} {{ doc /* {_q(nv.get('text'))} */ }}")
    L.append("")
    req_names = {}
    for rid, rq in (m.get("requirements") or {}).items():
        rn = ident(rid, lower=True); req_names[rid] = rn
        L.append(f"    requirement {_short(rid)} {rn} {{")
        L.append(f"        doc /* {_q(rq.get('text'))} */")
        mt = re.match(r"\s*([A-Za-z_]\w*)\s*(<=|>=|<|>|==|=)\s*(-?[\d.]+)\s*$", rq.get("attr") or "")
        if mt:
            key, op, lim = mt.groups()
            op = "==" if op == "=" else op
            u = attr_unit(key)
            L.append(f"        subject cell : {soi_def};")
            L.append(f"        require constraint {{ cell.{ident(key)} {op} {lim}{f' [{u}]' if u else ''} }}")
        elif rq.get("attr"):
            L.append(f"        doc /* attribute: {_q(rq.get('attr'))} */")
        if rq.get("from_"):
            L.append(f"        // derived from {', '.join(rq['from_'])}")
        L.append("    }")
        if mt:
            L.append(f"    satisfy {rn} by {soi_use};")
    L.append("}")
    files[f"{pfx}_Requirements.sysml"] = "\n".join(L) + "\n"

    # -------- behavior: functions, scenarios, allocation, states
    fn_name = {}
    L = [f"package {pfx}_Behavior {{", f"    private import {pfx}_Structure::*;", ""]
    for fid, f in (m.get("functions") or {}).items():
        fn_name[fid] = names.get("action", ident(f.get("name")))
        L.append(f"    action def {_short(fid)} {fn_name[fid]} {{ doc /* realizes {', '.join(f.get('reqs', [])) or 'no requirement yet'} */ }}")
    L.append("")
    for sid, sc in (m.get("scenarios") or {}).items():
        L.append(f"    action def {_short(sid)} {names.get('action', ident(sc.get('name', sid))[:60].rstrip('_'))} {{")
        L.append(f"        doc /* {_q(sc.get('name'))} (use case {sc.get('uc')}) */")
        L.append("        first start;")
        for i, st in enumerate(sc.get("steps", [])):
            if st in fn_name:
                L.append(f"        then action step{i + 1} : {fn_name[st]};")
        L.append("        then done;")
        for j, cc in enumerate(sc.get("concurrent", [])):
            if cc in fn_name:
                L.append(f"        action monitor{j + 1} : {fn_name[cc]};")
        L.append("    }")
    L.append("")
    # each scenario as an interaction: the part that performs a step hands over to the part that performs the next one
    fns = m.get("functions") or {}
    item_defs = set()
    seq_lines = []
    for sid, sc in (m.get("scenarios") or {}).items():
        steps = [st for st in sc.get("steps", []) if st in fns and any(p in parts for p in fns[st].get("alloc", []))]
        if len(steps) < 2:
            continue
        who = [next(p for p in fns[st]["alloc"] if p in parts) for st in steps]
        lanes = []
        for p in who:
            if p not in lanes:
                lanes.append(p)
        seq_lines.append(f"    occurrence def {_short(sid + '-SEQ')} {names.get('action', ident(sc.get('name', sid))[:48].rstrip('_') + '_Sequence')} {{")
        seq_lines.append(f"        doc /* {_q(sc.get('name'))}: who does each step, in order */")
        for p in lanes:
            seq_lines.append(f"        ref part {usage[p]} : {tname(parts[p])};")
        for i in range(1, len(steps)):
            a, b = who[i - 1], who[i]
            item = fn_name[steps[i]] + "_Start"
            item_defs.add(item)
            seq_lines.append(f"        message step{i + 1} of {item} from {usage[a]} to {usage[b]};")
        seq_lines.append("    }")
    for it in sorted(item_defs):
        L.append(f"    item def {it};")
    L += seq_lines
    L.append("")
    for fid, f in (m.get("functions") or {}).items():
        for p in f.get("alloc", []):
            if p in parts:
                L.append(f"    allocate {fn_name[fid]} to {path(p)};")
    st = m.get("states") or {}
    if st:
        L.append("")
        trig = sorted({t.get("trigger") for t in (m.get("transitions") or {}).values() if t.get("trigger")})
        tname = {t: names.get("trigger", ident(t)[:48].rstrip("_")) for t in trig}
        for t in trig:
            L.append(f"    item def {tname[t]} {{ doc /* {_q(t)} */ }}")
        sn = {sid: ident(sid, lower=True) for sid in st}
        init = meta.get("initial_state") if meta.get("initial_state") in st else next(iter(st))
        L.append(f"    state def {pfx}_Modes {{")
        L.append(f"        entry; then {sn[init]};")
        for sid, s in st.items():
            L.append(f"        state {_short(sid)} {sn[sid]} {{ doc /* {_q(s.get('name'))} */ }}")
        for tid, t in (m.get("transitions") or {}).items():
            if t.get("frm") in sn and t.get("to") in sn:
                g = f" // guard: {_q(t.get('guard'))}" if t.get("guard") else ""
                acc = f" accept {tname[t['trigger']]}" if t.get("trigger") in tname else ""
                L.append(f"        transition {_short(tid)} {ident(tid, lower=True)} first {sn[t['frm']]}{acc} then {sn[t['to']]};{g}")
        L.append("    }")
    L.append("}")
    files[f"{pfx}_Behavior.sysml"] = "\n".join(L) + "\n"

    # -------- use cases and verification
    L = [f"package {pfx}_UseCases {{", f"    private import {pfx}_Structure::*;", f"    private import {pfx}_Requirements::*;", ""]
    an = {}
    for aid, a in (m.get("actors") or {}).items():
        an[aid] = names.get("actor", ident(a.get("name")))
        L.append(f"    part def {_short(aid)} {an[aid]};")
    ucn = {uid: names.get("uc", ident(u.get("name"))[:60].rstrip("_")) for uid, u in (m.get("use_cases") or {}).items()}
    for uid, u in (m.get("use_cases") or {}).items():
        L.append(f"    use case def {_short(uid)} {ucn[uid]} {{")
        L.append(f"        doc /* {_q(u.get('name'))} */")
        L.append(f"        subject cell : {soi_def};")
        for a in u.get("actors", []):
            if a in an:
                L.append(f"        actor {an[a].lower()} : {an[a]};")
        for inc in u.get("includes", []):
            if inc in ucn:
                L.append(f"        include use case {ucn[inc].lower()} : {ucn[inc]};")
        L.append("    }")
    L.append("")
    for tid, t in (m.get("tests") or {}).items():
        reqs = [r for r, rq in (m.get("requirements") or {}).items() if tid in (rq.get("tests") or [])]
        L.append(f"    verification def {_short(tid)} {names.get('ver', ident(t.get('name')))} {{")
        L.append(f"        doc /* {_q(t.get('method'))} | pass: {_q(t.get('passfail'))} | gate: {_q(t.get('gate'))} */")
        if reqs:
            L.append("        objective { " + " ".join(f"verify {req_names[r]};" for r in reqs if r in req_names) + " }")
        L.append("    }")
    L.append("}")
    files[f"{pfx}_UseCases.sysml"] = "\n".join(L) + "\n"
    return files

def _rel(p: str, root: str) -> str:
    if p == root:
        return ""
    return p[len(root) + 1:] if p.startswith(root + ".") else p

# ------------------------------------------------------------------------------------------------------------ import

_ID = re.compile(r"^[A-Z]{1,4}-[A-Za-z0-9_.-]+$")

def _doc(n: Node) -> str:
    return (n.doc or "").strip()

def read(m: dict, files: dict[str, str], ws: "S.Workspace | None" = None) -> dict:
    """Patch ops that bring the Launch model in line with the SysML text. Matched by short name (the Launch id)."""
    ws = ws or S.analyse(files)
    ops, notes = [], []
    seen = {"parts": set(), "quantities": set(), "requirements": set(), "interfaces": set(), "functions": set(), "states": set(), "transitions": set()}
    def same(k, a, b):
        if a == b:
            return True
        if k in ("type", "name") and isinstance(a, str) and isinstance(b, str):
            return ident(a).lower() == ident(b).lower()
        if k == "unit" and isinstance(a, str) and isinstance(b, str):
            try:
                fa, da = S._unit(a); fb, db = S._unit(b)
                return abs(fa - fb) <= 1e-12 * max(abs(fa), 1) and tuple(da) == tuple(db)
            except S.UnitProblem:
                return False
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1e-30)
        return False
    def upd(kind, id_, value):
        cur = (m.get(kind) or {}).get(id_)
        if cur is None:
            ops.append({"op": "add", "kind": kind, "id": id_, "value": value})
        else:
            diff = {k: v for k, v in value.items() if not same(k, cur.get(k), v)}
            if diff:
                ops.append({"op": "update", "kind": kind, "id": id_, "value": diff})
        seen[kind].add(id_)
    nodes = [n for root in ws.roots.values() for n in root.walk()]
    # parts: part usages nested in part usages
    part_id = {}
    def pid_of(n: Node) -> str:
        if n.short and _ID.match(n.short):
            return n.short
        return "P-" + ident(n.name or "part").upper().replace("_", "-")[:24]
    for n in nodes:
        if n.kind == "part" and not n.is_def and n.role not in ("actor", "subject") and (n.short or n.name) and "ref" not in n.prefixes \
                and (n.parent is None or n.parent.kind in ("package", "file") or (n.parent.kind == "part" and not n.parent.is_def)):
            par = n.parent
            while par is not None and not (par.kind == "part" and not par.is_def):
                if par.kind in ("package", "file"):
                    par = None; break
                par = par.parent
            pid = pid_of(n); part_id[id(n)] = pid
            spatial = any(r.parts[-1] in ("subSpatialParts", "SpatialItem") for r in n.types + n.specs)
            if spatial and pid not in (m.get("parts") or {}):
                continue        # a geometry envelope with no Launch id: it places a shape, it is not a new part
            t = n.types[0].target.name if n.types and n.types[0].target is not None else (n.types[0].parts[-1] if n.types else "Part")
            exists = pid in (m.get("parts") or {})
            val = {}
            if spatial:
                seen["parts"].add(pid); continue       # geometry of an existing part: never rename or re-parent it
            if _doc(n) or not exists:
                val["name"] = _doc(n) or (n.name or pid).replace("_", " ")
            if n.types or not exists:
                val["type"] = t.replace("_", " ")
            if par is not None and (par.short and _ID.match(par.short) or not exists):
                val["parent"] = part_id.get(id(par)) or pid_of(par)
            upd("parts", pid, val)
    # quantities: attributes with a Q- short name
    for n in nodes:
        if n.kind in ("attribute", "feature") and n.short and n.short.startswith("Q-"):
            if ((m.get("quantities") or {}).get(n.short) or {}).get("formula"):
                seen["quantities"].add(n.short)      # derived in Launch from its formula: change the inputs instead
                continue
            v = n.value
            if v is not None and v.op == "unit" and v.args[0].op in ("num", "un"):
                num = v.args[0].value if v.args[0].op == "num" else -v.args[0].args[0].value
                upd("quantities", n.short, {"value": num, "unit": v.unit.replace(" ", "").strip("'")})
            elif v is not None and v.op == "num":
                upd("quantities", n.short, {"value": v.value})
    # requirements: text and attr from the constraint
    for n in nodes:
        if n.kind == "requirement" and n.short and n.short.startswith("R-"):
            val = {}
            if _doc(n):
                val["text"] = _doc(n)
            for c in n.children:
                if c.kind == "constraint" and c.role == "require" and c.exprs:
                    e = c.exprs[0]
                    if e.op == "bin" and e.value in ("<=", ">=", "<", ">", "=="):
                        lhs, rhs = e.args
                        key = lhs.value.parts[-1] if lhs.op == "ref" else None
                        lim = rhs.args[0].value if rhs.op == "unit" and rhs.args[0].op == "num" else (rhs.value if rhs.op == "num" else None)
                        if key and lim is not None:
                            val["attr"] = f"{key} {e.value} {lim}"
            if n.short in (m.get("requirements") or {}):
                upd("requirements", n.short, val)
            elif val.get("text"):
                upd("requirements", n.short, {"type": "PERF", "text": val["text"], "verify": "analysis", "tests": [], **({"attr": val["attr"]} if "attr" in val else {})})
    # interfaces from connects between ports named after them
    for n in nodes:
        if n.kind in ("interface", "connection") and n.role == "connect":
            a, b = n.refs.get("src"), n.refs.get("dst")
            if not (isinstance(a, Ref) and isinstance(b, Ref)):
                continue
            segs_a, segs_b = ws.seg_targets.get(id(a), []), ws.seg_targets.get(id(b), [])
            def owner(segs, scope):
                for x in reversed(segs[:-1] if len(segs) > 1 else []):
                    if x is not None and id(x) in part_id:
                        return part_id[id(x)]
                return part_id.get(id(scope))
            pa, pb = owner(segs_a, n.parent), owner(segs_b, n.parent)
            iid = n.short[:-2] if n.short and n.short.endswith("-C") else (n.short or f"IF-{ident(a.parts[-1]).upper()}")
            if pa and pb:
                cur = (m.get("interfaces") or {}).get(iid)
                if cur is None:
                    upd("interfaces", iid, {"name": n.name or f"{pa} to {pb}", "a": pa, "b": pb, "items": [], "kind": "", "funcs": []})
                else:
                    upd("interfaces", iid, {"a": pa, "b": pb})
    # functions and states
    for n in nodes:
        if n.kind == "action" and n.is_def and n.short and n.short.startswith("F-"):
            cur = (m.get("functions") or {}).get(n.short)
            name = n.name.replace("_", " ")
            if cur is None:
                upd("functions", n.short, {"name": name, "alloc": [], "reqs": []})
            elif ident(cur.get("name")) != n.name:
                upd("functions", n.short, {"name": name})
            else:
                seen["functions"].add(n.short)
        if n.kind == "state" and not n.is_def and n.short and n.short.startswith("S-"):
            upd("states", n.short, {"name": _doc(n) or n.name.replace("_", " ")})
    for kind in ("parts", "requirements", "interfaces", "quantities"):
        gone = sorted(set(m.get(kind) or {}) - seen[kind])
        if gone and seen[kind]:
            notes.append({"kind": kind, "missing_in_sysml": gone})
    # parts must be added parent-first
    order = {"parts": 0, "quantities": 1, "requirements": 2, "interfaces": 3, "functions": 4, "states": 5, "transitions": 6}
    ops.sort(key=lambda o: (order.get(o["kind"], 9), 0 if o["op"] == "add" and not o["value"].get("parent") else 1))
    return {"ops": ops, "notes": notes, "summary": {k: len([o for o in ops if o["kind"] == k]) for k in order}}
