"""Engineering-correctness checks.

Traceability says that every requirement reaches a test. It does not say that the numbers behind the
design agree with each other or with physics. These checks run over the model like a compiler and
report findings (CF-xx) with the evidence and the smallest fix. They never change the model.

The model gains one collection, `quantities`: each is one physical value with its unit, the element it
belongs to, a status (assumed, sourced, measured, reviewed) and a source. A quantity may be derived by a
formula of other quantities. Constraints, simulations and tests can then be compared against one source
of truth instead of each carrying its own copy of a number.

    quantities:
      Q-J-ROTOR: {name: RA-L motor rotor inertia, kind: inertia, of: P-DUT, value: 0.00045, unit: kg*m^2,
                  status: assumed, source: "81 J at 600 rad/s", aliases: [J_rotor]}
      Q-J-DUT:   {name: DUT-side inertia at the flange, kind: inertia, of: P-DUT, unit: kg*m^2,
                  formula: "Q-J-ADPT + Q-J-ROTOR * Q-N^2", aliases: [J_dut]}

Rules, each written from a real failure (the DX-500 review):
  quantities     units and arithmetic of derived quantities; assumed values with no source
  conflicts      a constraint input that disagrees with the quantity of the same name
  recompute      constraints with a known evaluator, re-run with the model's quantities, against their requirements
  ratings        a part on the load path rated below the load the requirements ask for
  limits         a safety limit that stops a test (or a stated demand) from reaching its target
  power          torque x speed asked of the cell against the power that can feed or absorb it
  coverage       a test whose stated points cover only part of its requirement's range
  methods        a verification method that cannot show what its requirement asks
  literals       constraint inputs typed as bare numbers, with no quantity behind them
  sysmodel       system-model requirement checks, parts with no data, chain steps with no interface
  experiments    factors that name no quantity, response-surface experiments on two levels, robust designs without noise
  modelica       Modelica models bound to missing quantities, recorded runs whose inputs changed or that fail a requirement
  robustness     tolerance stacks over their limit, life data short of its target, gauges that cannot measure to R&R
"""
from __future__ import annotations
import math, re
from . import units as U
from .units import Q

SEVERITY = ("critical", "major", "minor")
STATUSES = ("assumed", "sourced", "measured", "reviewed")
QREF = re.compile(r"\bQ-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
ATTR = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(>=|<=|>|<|==|=)\s*(-?[\d.]+(?:e-?\d+)?)\s*$")

def _f(rule, sev, elements, title, evidence, fix):
    return {"rule": rule, "severity": sev, "elements": elements, "title": title, "evidence": evidence, "fix": fix}

def _num(x):
    return f"{x:.4g}"

# ---------------------------------------------------------------------------------------------------------------------
# quantities

def resolve(model: dict) -> tuple[dict, list]:
    """Evaluate every quantity to a Q in SI. Returns ({id: {"q","unit","stated","computed","el"}}, errors)."""
    qs = model.get("quantities") or {}
    out, errors, pending = {}, [], dict(qs)
    for qid, el in qs.items():
        if not el.get("formula"):
            try:
                out[qid] = {"q": Q.of(float(el["value"]), el.get("unit", "")), "unit": el.get("unit", ""), "stated": el.get("value"), "computed": None, "el": el}
            except (U.UnitError, KeyError, TypeError, ValueError) as e:
                errors.append((qid, str(e)))
            pending.pop(qid, None)
    for _ in range(len(pending) + 1):
        progressed = False
        for qid, el in list(pending.items()):
            refs = QREF.findall(el["formula"])
            if any(r not in out for r in refs if r in qs):
                continue
            missing = [r for r in refs if r not in qs]
            if missing:
                errors.append((qid, f"formula names unknown quantities {missing}")); pending.pop(qid); continue
            expr, env = el["formula"], dict(U.FUNCS)
            for i, r in enumerate(sorted(set(refs), key=len, reverse=True)):
                expr = re.sub(re.escape(r) + r"(?![A-Za-z0-9-])", f"_q{i}", expr); env[f"_q{i}"] = out[r]["q"]
            try:
                val = eval(expr.replace("^", "**"), {"__builtins__": {}}, env)
                val = val if isinstance(val, Q) else Q(val)
                out[qid] = {"q": val, "unit": el.get("unit", ""), "stated": el.get("value"), "computed": val, "el": el}
            except U.UnitError as e:
                errors.append((qid, f"formula is dimensionally inconsistent: {e}"))
            except Exception as e:  # a bad formula is a finding, not a crash
                errors.append((qid, f"formula does not evaluate: {e}"))
            pending.pop(qid); progressed = True
        if not pending or not progressed:
            break
    for qid in pending:
        errors.append((qid, "formula refers to itself through other quantities"))
    return out, errors

def _value_in(rq, unit):
    try:
        return rq["q"].to(unit)
    except U.UnitError:
        return None

def check_quantities(model, R, errors):
    f = []
    for qid, msg in errors:
        f.append(_f("quantities", "critical", [qid], f"{qid} cannot be evaluated", msg, "Fix the formula or the units of its inputs."))
    for qid, r in R.items():
        el = r["el"]
        if r["computed"] is not None:
            try:
                got = r["q"].to(r["unit"]) if r["unit"] else r["q"].v
            except U.UnitError as e:
                f.append(_f("quantities", "critical", [qid], f"{qid} has the wrong units", f"{el['formula']} gives {U.dim_str(r['q'].d)}, declared {r['unit']}: {e}", "Correct the formula or the declared unit."))
                continue
            if r["stated"] is not None and not _close(got, float(r["stated"]), 0.02):
                f.append(_f("quantities", "critical", [qid], f"{el.get('name', qid)}: stated {r['stated']} {r['unit']}, its own formula gives {_num(got)} {r['unit']}",
                            f"{el['formula']} = {_num(got)} {r['unit']}", f"Use {_num(got)} {r['unit']}, or change the inputs that the stated value assumed."))
        if el.get("status", "assumed") == "assumed" and not el.get("source") and not el.get("formula"):
            f.append(_f("quantities", "minor", [qid], f"{el.get('name', qid)} is an assumption with no source", f"{el.get('value')} {el.get('unit', '')}, status assumed", "Give a source (datasheet, calculation, measurement) or have it reviewed."))
    return f

def _inputs(c):
    v = c.get("inputs")
    return v if isinstance(v, dict) else {}

def _close(a, b, tol):
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-12)

def _aliases(R):
    idx = {}
    for qid, r in R.items():
        for a in r["el"].get("aliases", []) or []:
            idx.setdefault(a, []).append(qid)
    return idx

def check_conflicts(model, R):
    f, idx = [], _aliases(R)
    for cid, c in (model.get("constraints") or {}).items():
        for name, lit in _inputs(c).items():
            if not isinstance(lit, (int, float)) or name not in idx:
                continue
            for qid in idx[name]:
                r = R[qid]; qv = _value_in(r, r["unit"]) if r["unit"] else r["q"].v
                if qv is None or _close(float(lit), qv, 0.05):
                    continue
                f.append(_f("conflicts", "critical", [cid, qid], f"{cid} uses {name} = {lit}, but {qid} ({r['el'].get('name', qid)}) is {_num(qv)} {r['unit']}",
                            f"{c['name']}: input {name} = {lit}; {qid}" + (f" = {r['el']['formula']}" if r['el'].get('formula') else "") + f" = {_num(qv)} {r['unit']}",
                            f"Make {cid} read {qid} instead of a typed number, then re-check {', '.join(c.get('reqs', []))}."))
    return f

# ---------------------------------------------------------------------------------------------------------------------
# constraint evaluators: known physics, so a constraint can be recomputed with consistent inputs

def _torsional_series(x):
    """Two-inertia torsional mode of a shaft line: springs in series between a load inertia and a DUT-side inertia.

    Inputs: J_load, J_dut (kg*m^2); k_cpl (per coupling, n_cpl of them, default 2), k_ttx, k_shaft, k_extra (Nm/rad)."""
    rigid_parts = [x[n] for n in ("k_ttx", "k_shaft", "k_extra") if n in x]
    comp = sum(1.0 / k for k in rigid_parts) + (x.get("n_cpl", 2) / x["k_cpl"] if "k_cpl" in x else 0.0)
    k = 1.0 / comp
    inv_j = 1 / x["J_load"] + 1 / x["J_dut"]
    f = math.sqrt(k * inv_j) / (2 * math.pi)
    notes = {"series stiffness": f"{k / 1e3:.0f} kNm/rad"}
    if rigid_parts and "k_cpl" in x:
        k_r = 1.0 / sum(1.0 / k for k in rigid_parts)
        notes["ceiling with infinitely stiff couplings"] = f"{math.sqrt(k_r * inv_j) / (2 * math.pi):.0f} Hz"
    return {"f_tors_hz": f}, notes

EVALUATORS = {"torsional_series": _torsional_series}

def _req_limits(model, rids):
    out = []
    for rid in rids:
        mt = ATTR.match((model.get("requirements", {}).get(rid) or {}).get("attr", "") or "")
        if mt:
            out.append((rid, mt.group(1), mt.group(2), float(mt.group(3))))
    return out

def _meets(v, op, lim):
    return {">=": v >= lim, ">": v > lim, "<=": v <= lim, "<": v < lim, "==": abs(v - lim) < 1e-9, "=": abs(v - lim) < 1e-9}[op]

def check_recompute(model, R):
    f, idx = [], _aliases(R)
    for cid, c in (model.get("constraints") or {}).items():
        fn = EVALUATORS.get(c.get("evaluator", ""))
        if not fn:
            continue
        lit = {}
        for k, v in _inputs(c).items():
            if isinstance(v, (int, float)):
                lit[k] = float(v)
            elif isinstance(v, str) and v in R:  # an input that names its quantity reads it directly
                r = R[v]; qv = _value_in(r, r["unit"]) if r["unit"] else r["q"].v
                if qv is not None:
                    lit[k] = qv
        cons = dict(lit); used = []
        for k in lit:
            if isinstance(_inputs(c).get(k), str):
                continue
            for qid in idx.get(k, []):
                r = R[qid]; qv = _value_in(r, r["unit"]) if r["unit"] else r["q"].v
                if qv is not None and not _close(qv, lit[k], 1e-6):
                    cons[k] = qv; used.append(f"{k} = {_num(qv)} ({qid})")
        try:
            res_lit, _ = fn(lit); res, notes = fn(cons)
        except (KeyError, ZeroDivisionError, ValueError) as e:
            f.append(_f("recompute", "major", [cid], f"{cid} cannot be recomputed", str(e), "Give the evaluator all of its inputs.")); continue
        for rid, key, op, lim in _req_limits(model, c.get("reqs", [])):
            if key not in res:
                continue
            ok_lit, ok = _meets(res_lit[key], op, lim), _meets(res[key], op, lim)
            extra = "; ".join(f"{k}: {v}" for k, v in notes.items())
            sm_cover = [smid for smid, sm in (model.get("system_models") or {}).items() if any(c.get("req") == rid for c in sm.get("checks", []) or [])]
            if sm_cover and not ok:
                f.append(_f("recompute", "major", [cid, rid] + sm_cover, f"{cid} is a simplified formula that disagrees with {', '.join(sm_cover)}: {key} = {_num(res[key])} with consistent inputs",
                            f"{c['name']}: {_num(res[key])} with {', '.join(used) or 'its inputs'}. {extra}. {', '.join(sm_cover)} checks {rid} with the full chain.",
                            f"Retire {cid} or mark it a screening bound, and verify {rid} with {', '.join(sm_cover)}."))
            elif ok_lit and not ok:
                f.append(_f("recompute", "critical", [cid, rid], f"{rid} is met only with inconsistent inputs: {key} = {_num(res[key])} against {op} {lim:g}",
                            f"{c['name']}: {_num(res_lit[key])} with its typed inputs, {_num(res[key])} with {', '.join(used)}. {extra}",
                            f"Re-open the decision behind {rid}: the design or the requirement has to change, not only the number."))
            elif not ok:
                f.append(_f("recompute", "critical", [cid, rid], f"{rid} is not met: {key} = {_num(res[key])} against {op} {lim:g}", f"{c['name']} recomputed. {extra}", f"Change the design or challenge {rid}."))
            for sid, s in ([] if sm_cover else (model.get("simulations") or {}).items()):   # a system model, not this formula, is the reference then
                out = (s.get("outputs") or {}).get(key)
                if rid in (s.get("requirements") or []) and isinstance(out, (int, float)) and not _close(out, res[key], 0.10):
                    f.append(_f("recompute", "major", [sid, cid], f"{sid} reports {key} = {out:g}, the model's inputs now give {_num(res[key])}",
                                f"{s['name']} ({s.get('date', '')}) was run before {', '.join(used) or 'the current inputs'}",
                                f"Mark {sid} stale and re-run it with the current quantities."))
    return f

# ---------------------------------------------------------------------------------------------------------------------
# load paths, ratings, limits, power

def _load_path(model, kind_word="torque"):
    adj = {}
    for iid, i in (model.get("interfaces") or {}).items():
        if kind_word in (i.get("kind") or ""):
            adj.setdefault(i["a"], set()).add(i["b"]); adj.setdefault(i["b"], set()).add(i["a"])
    return set(adj)

def _demands(model, suffix="_nm"):
    """Torque the requirements ask the cell to apply: attributes like load_peak_nm >= 600."""
    out = []
    for rid, r in (model.get("requirements") or {}).items():
        mt = ATTR.match(r.get("attr", "") or "")
        if mt and mt.group(1).endswith(suffix) and mt.group(2) in (">=", ">") and r.get("type") in ("PERF", "FUNC", "SAFE", "REL"):
            out.append((rid, mt.group(1), float(mt.group(3))))
    return out

def check_ratings(model):
    f, path, demands = [], _load_path(model), _demands(model)
    if not demands:
        return f
    rid, key, top = max(demands, key=lambda d: d[2])
    for pid in sorted(path):
        a = (model.get("parts", {}).get(pid) or {}).get("attrs", {}) or {}
        over = a.get("overload_nm")
        for rk in ("fs_nm", "rated_nm"):
            if isinstance(a.get(rk), (int, float)) and top > a[rk]:
                sev = "critical" if isinstance(over, (int, float)) and top > over else "major"
                f.append(_f("ratings", sev, [pid, rid], f"{pid} is rated {a[rk]:g} Nm but {rid} asks for {top:g} Nm through it ({top / a[rk]:.0%} of rating)",
                            f"{model['parts'][pid]['name']}: {rk} = {a[rk]:g}" + (f", overload_nm = {over:g}" if over else ", no overload rating in the model"),
                            "State the overload and dynamic limits and where accuracy applies, or size the part for the peak."))
    return f

def check_limits(model, R):
    f = []
    limits = {qid: r for qid, r in R.items() if r["el"].get("kind") == "torque_limit"}
    if not limits:
        return f
    reqs = model.get("requirements") or {}
    for lid, lr in limits.items():
        lim = _value_in(lr, "Nm")
        if lim is None:
            continue
        for qid, r in R.items():
            if r["el"].get("kind") == "torque_demand":
                v = _value_in(r, "Nm")
                if v is not None and v > lim:
                    f.append(_f("limits", "critical", [lid, qid], f"{r['el'].get('name', qid)} ({_num(v)} Nm) is above {lr['el'].get('name', lid)} ({_num(lim)} Nm): the test it is for cannot happen",
                                f"{lid}" + (f" = {lr['el']['formula']}" if lr['el'].get('formula') else "") + f" = {_num(lim)} Nm; {qid} = {_num(v)} Nm",
                                "Give that test its own, reviewed limiter setting and safety configuration."))
        for tid, t in (model.get("tests") or {}).items():
            if lid in ((t.get("attrs") or {}).get("bypasses") or []):
                continue
            for rid, r in reqs.items():
                if tid not in (r.get("tests") or []):
                    continue
                mt = ATTR.match(r.get("attr", "") or "")
                if mt and mt.group(1).endswith("_nm") and mt.group(2) in (">=", ">") and float(mt.group(3)) > lim:
                    f.append(_f("limits", "critical", [tid, rid, lid], f"{tid} must reach {float(mt.group(3)):g} Nm for {rid}, but {lr['el'].get('name', lid)} stops the line at {_num(lim)} Nm",
                                f"{t['name']}: {t.get('method', '')}", f"Say how {tid} bypasses or resets the limiter ({lid}) and what then limits the energy, as its own safety configuration."))
    return f

def check_power(model, R):
    f = []
    torques = _demands(model, "_nm")
    speeds = _demands(model, "_rad_s")
    if not torques or not speeds or (model.get("meta") or {}).get("envelopes"):
        return f
    t_rid, _, t = max(torques, key=lambda d: d[2]); w_rid, _, w = max(speeds, key=lambda d: d[2])
    p = t * w
    by_kind = {}
    for qid, r in R.items():
        by_kind.setdefault(r["el"].get("kind"), []).append((qid, r))
    supplies = []
    for qid, r in by_kind.get("power", []):
        v = _value_in(r, "W"); v is not None and supplies.append((qid, v))
    volts = {r["el"].get("of"): (qid, _value_in(r, "V")) for qid, r in by_kind.get("voltage", [])}
    for qid, r in by_kind.get("current", []):
        of = r["el"].get("of")
        if of in volts and volts[of][1] is not None:
            supplies.append((f"{volts[of][0]} x {qid}", volts[of][1] * _value_in(r, "A")))
    for name, pw in supplies:
        if p > pw:
            f.append(_f("power", "major", [t_rid, w_rid], f"{t_rid} and {w_rid} together ask for {p / 1e3:.1f} kW; {name} provides {pw / 1e3:.1f} kW",
                        f"{t:g} Nm x {w:g} rad/s = {p / 1e3:.1f} kW, with no operating envelope in the model", "Add a torque-speed-power envelope per DUT type (meta.envelopes), so that the corners the cell will never see are not read as required."))
    return f

# ---------------------------------------------------------------------------------------------------------------------
# verification adequacy

_U = r"(Nm|N·m|kN|rad/s|rpm|°C|Hz)"
_N = r"[-+]?\d+(?:\.\d+)?"
# a range that the requirement asks to be covered ("from 0.05 to 5 Nm", "across -10 to 45 °C"), not a tolerance band ("92-96 °C")
_RANGE = re.compile(r"\b(?:from|across|over|throughout)\s+(" + _N + r")\s*(?:°C|Nm|N·m|kN|rad/s|rpm|Hz)?\s*(?:to|–|-)\s*(" + _N + r")\s*" + _U + r"\b")
_SPAN = re.compile(r"(?<![\d.])(" + _N + r")\s*(?:to|–|-)\s*(" + _N + r")\s*" + _U + r"\b")
_LIST = re.compile(r"(?<![\d.])(" + _N + r"(?:/" + _N + r")+)\s*" + _U + r"\b")
_NUMU = re.compile(r"(?<![\d./])(" + _N + r")\s*" + _U + r"\b")

def _norm(t):
    return (t or "").replace("−", "-").replace("–", "-")

def _points(text, unit):
    t, pts = _norm(text), []
    for a, b, u in _SPAN.findall(t):
        if u == unit:
            pts += [float(a), float(b)]
    for grp, u in _LIST.findall(t):
        if u == unit:
            pts += [float(x) for x in grp.split("/")]
    pts += [float(a) for a, u in _NUMU.findall(t) if u == unit]
    if re.search(r"\bzero\b", t):
        pts.append(0.0)
    return pts

def check_coverage(model):
    f = []
    tests = model.get("tests") or {}
    for rid, r in (model.get("requirements") or {}).items():
        mt = _RANGE.search(_norm(r.get("text", "")))
        if not mt:
            continue
        lo, hi, unit = float(mt.group(1)), float(mt.group(2)), mt.group(3)
        pts = []
        for tid in r.get("tests", []) or []:
            t = tests.get(tid) or {}
            pts += _points(t.get("method", ""), unit) + [float(x) for x in (t.get("attrs") or {}).get("points", [])]
        if not pts:
            continue
        if max(pts) < lo + 0.5 * (hi - lo) or min(pts) > lo + 0.5 * (hi - lo):
            f.append(_f("coverage", "major", [rid] + list(r.get("tests", [])), f"{rid} covers {lo:g} to {hi:g} {unit}; its tests only reach {min(pts):g} to {max(pts):g} {unit}",
                        f"{rid}: {r['text']}", f"Add test points across the range (low end, middle, {hi:g} {unit}) to {', '.join(r.get('tests', []))}."))
    return f

# requirement words -> words that a suitable verification must contain
_METHODS = [
    (r"critical speed", r"critical[- ]speed|rotordynamic|run-?up|campbell", "a lateral critical speed needs a rotordynamic analysis or a run-up test, not a torsional modal test"),
    (r"fatigue|survive .* years", r"fatigue|goodman|endurance|life|cycles", "fatigue needs a fatigue analysis or endurance test"),
    (r"contain", r"contain|witness|burst|impact|fragment|propagation|runaway|thermal|crush|nail", "containment needs an impact or burst test, or an analysis against test data"),
    (r"gauge r&r", r"r&r|operators|repeats", "gauge R&R needs repeats across operators and parts"),
]

def check_methods(model):
    f = []
    tests = model.get("tests") or {}
    for rid, r in (model.get("requirements") or {}).items():
        text = (r.get("text") or "").lower()
        for need, ok, why in _METHODS:
            if not re.search(need, text):
                continue
            meths = " ".join(((tests.get(t) or {}).get("name", "") + " " + (tests.get(t) or {}).get("method", "")).lower() for t in r.get("tests", []) or [])
            sims = " ".join((s.get("name", "") + " " + s.get("tool", "")).lower() for s in (model.get("simulations") or {}).values() if rid in (s.get("requirements") or []))
            if meths and not re.search(ok, meths + " " + sims):
                f.append(_f("methods", "major", [rid] + list(r.get("tests", [])), f"{rid}: the linked verification cannot show it ({why})",
                            f"{', '.join(r.get('tests', []))}: {meths.strip()}", "Add a verification that can, or change the verification method."))
    return f

def check_literals(model, R):
    idx = _aliases(R); bare = []
    for cid, c in (model.get("constraints") or {}).items():
        for name, v in _inputs(c).items():
            if isinstance(v, (int, float)) and name not in idx:
                bare.append(f"{cid}.{name}")
    if not bare:
        return []
    return [_f("literals", "minor", sorted({b.split('.')[0] for b in bare}), f"{len(bare)} constraint inputs are typed numbers with no quantity behind them",
               ", ".join(bare[:12]) + (" …" if len(bare) > 12 else ""), "Turn each into a quantity with a unit and a source, so that every analysis shares it.")]

def check_system_models(model):
    """Run each system model; a failed requirement check is critical. A chain step with no interface behind it is a gap."""
    f = []
    sms = model.get("system_models") or {}
    if not sms:
        return f
    from . import sysmodel as SM
    ifs = model.get("interfaces") or {}
    pairs = {frozenset((i["a"], i["b"])) for i in ifs.values()}
    for smid, sm in sms.items():
        try:
            res = SM.evaluate(model, smid)
        except (ValueError, KeyError) as e:
            f.append(_f("sysmodel", "critical", [smid], f"{smid} cannot be built", str(e), "Give every part in the chain the quantities the model needs (inertia, stiffness).")); continue
        for c in res["checks"]:
            if not c["met"]:
                f.append(_f("sysmodel", "critical", [smid, c["req"]], f"{c['req']} is not met by {smid}: {c['metric']} = {c['value']:.0f} against {c['op']} {c['limit']:g}",
                            f"Modes: " + ", ".join(f"{m['f_hz']:.0f} Hz ({'DUT' if m['dut_internal_share'] >= 0.5 else 'stand'})" for m in res["modes"][:4]),
                            "Explore the design space for a design that meets it, or challenge the requirement."))
        if res["net"]["no_data"]:
            f.append(_f("sysmodel", "minor", [smid] + res["net"]["no_data"], f"{smid}: {', '.join(res['net']['no_data'])} carry no inertia or stiffness and are treated as massless and rigid",
                        "no quantities with role inertia or stiffness", "Add their inertia and stiffness quantities, or confirm they are negligible."))
        ch = sm.get("chain") or []
        missing = [f"{a}-{b}" for a, b in zip(ch, ch[1:]) if a != b and frozenset((a, b)) not in pairs]
        if missing:
            f.append(_f("sysmodel", "major", [smid], f"{smid} connects parts that have no interface between them: {', '.join(missing)}",
                        "the load path in the system model is not backed by the physical interfaces", "Add the interfaces (with their fits and fasteners) so the ICD, the N-squared and the model agree."))
    return f

def check_experiments(model):
    """Experiments whose factors name unknown quantities, or whose design cannot estimate what its purpose needs."""
    f = []
    qs = model.get("quantities") or {}
    for exid, ex in (model.get("experiments") or {}).items():
        for group in ("factors", "noise"):
            for n, spec in (ex.get(group) or {}).items():
                if spec.get("quantity") not in qs:
                    f.append(_f("experiments", "critical", [exid], f"{exid} {group[:-1] if group == 'factors' else 'noise'} factor {n} changes {spec.get('quantity')}, which is not a quantity",
                                "a factor must name the quantity it changes so that every analysis sees the same setting", "Create the quantity or correct the reference."))
        if ex.get("purpose") == "rsm" and ex.get("design", "fractional") not in ("ccd", "lhs", "full"):
            f.append(_f("experiments", "major", [exid], f"{exid} is for a response surface but its {ex.get('design', 'fractional')} design has only two levels",
                        "curvature cannot be estimated from two levels", "Use a central composite (ccd) or Latin hypercube (lhs) design."))
        if ex.get("purpose") == "robust" and not ex.get("noise"):
            f.append(_f("experiments", "major", [exid], f"{exid} is a robust design with no noise factors", "robustness is judged against noise", "Add the quantities the design cannot control as noise factors."))
    return f

def check_modelica(model):
    from . import modelica as MO
    return [_f("modelica", sev, els, title, ev, fix) for sev, els, title, ev, fix in MO.check(model)]

def check_robustness(model):
    """Tolerance stacks, life data and gauge studies judged against their requirements."""
    from . import tolerance as TOL, reliability as REL, msa as MSA
    f = []
    for tsid in (model.get("stacks") or {}):
        try:
            a = TOL.analyse(model, tsid, n=40000)
        except (ValueError, KeyError) as e:
            f.append(_f("robustness", "critical", [tsid], f"{tsid} cannot be analysed: {e}", "a stack with a broken contributor gives no answer", "Fix the contributor (a quantity id or a nominal and tolerance).")); continue
        els = [tsid] + ([a["req"]] if a["req"] else [])
        top = a["contributors"][0]
        if not a["meets_rss"]:
            f.append(_f("robustness", "critical", els, f"{tsid} exceeds its limit even statistically: RSS {a['rss_max']:.4g} {a['unit']} against {a['upper']:g}",
                        f"Monte Carlo yield {a['yield']:.1%}, Cpk {a['cpk']:.2f}; {top['name']} is {top['share']:.0%} of the variance", f"Tighten {top['name']} or change the datum scheme (dowels, a single locating pilot)."))
        elif not a["meets_worst_case"]:
            f.append(_f("robustness", "major", els, f"{tsid} meets its limit by RSS ({a['rss_max']:.4g} {a['unit']}) but not worst case ({a['worst_max']:.4g} against {a['upper']:g})",
                        f"Cpk {a['cpk']:.2f}; {top['name']} is {top['share']:.0%} of the variance", f"Accept statistically with a capability check at build, or tighten {top['name']}."))
        elif not a["meets_capability"]:
            f.append(_f("robustness", "major", els, f"{tsid} Cpk {a['cpk']:.2f} is below the {a['capability_asked']:g} asked", "", f"Tighten {top['name']}."))
    for ldid in (model.get("life_data") or {}):
        try:
            a = REL.analyse(model, ldid)
        except (ValueError, KeyError) as e:
            f.append(_f("robustness", "minor", [ldid], f"{ldid} cannot be fitted: {e}", "", "Add failures or give demo.beta for a Weibayes plan.")); continue
        if a.get("meets") is False:
            tg = a["target"]; els = [ldid] + [x for x in (a["item"], a["req"]) if x]
            sev = "critical" if a["reliability_at_mission"] < tg.get("reliability", 0.9) else "major"
            demo = a.get("demo")
            f.append(_f("robustness", sev, els, f"{ldid}: reliability at {tg['mission']:g} {a['unit']} is {a['reliability_at_mission']:.3f} (lower {tg.get('confidence', 0.9):.0%} bound {a['lower_reliability']:.3f}) against {tg.get('reliability', 0.9):g}",
                        f"Weibull beta {a['beta']:.2f}, eta {a['eta']:.4g} {a['unit']} from {a['n_failures']} failures and {a['n_suspensions']} suspensions",
                        ("The design falls short: change it." if sev == "critical" else "The estimate meets the target but the data cannot show it with the confidence asked: ")
                        + (f"run the demonstration ({demo['units']} units, {demo['test_length']:g} x the mission, {demo.get('failures_allowed', 0)} failures allowed)." if demo and sev == "major" else "")))
    for sid in (model.get("msa_studies") or {}):
        try:
            a = MSA.analyse(model, sid)
        except (ValueError, KeyError) as e:
            f.append(_f("robustness", "major", [sid], f"{sid} cannot be analysed: {e}", "", "Complete the study data.")); continue
        els = [sid] + [x for x in (a["test"], a["req"]) if x]
        if not a["meets"]:
            f.append(_f("robustness", "critical", els, f"{sid}: gauge R&R is {a['basis']:.1f} % against {a['limit']:g} %", "results measured with this gauge cannot tell good from bad parts",
                        "Fix the larger of repeatability and reproducibility first (" + ("repeatability" if a["sd_repeatability"] >= a["sd_reproducibility"] else "reproducibility") + " here)."))
        elif not a["ndc_ok"]:
            f.append(_f("robustness", "major", els, f"{sid}: only {a['ndc']} distinct categories", "the gauge cannot resolve the part variation", "Use more varied parts or a finer gauge."))
    # requirements that ask for gauge R&R or reliability with nothing to show it
    studied = {x.get("req") for k in ("msa_studies", "life_data") for x in (model.get(k) or {}).values()}
    for rid, r in (model.get("requirements") or {}).items():
        attr = (r.get("attr") or "").lower()
        if "grr" in attr and rid not in studied:
            f.append(_f("robustness", "minor", [rid], f"{rid} asks for gauge R&R but no study is attached", "", "Add an msa_studies entry with the TST readings."))
    return f

# ---------------------------------------------------------------------------------------------------------------------

def check(model: dict) -> list[dict]:
    R, errors = resolve(model)
    out = (check_quantities(model, R, errors) + check_conflicts(model, R) + check_recompute(model, R) + check_ratings(model)
           + check_limits(model, R) + check_power(model, R) + check_coverage(model) + check_methods(model) + check_literals(model, R) + check_system_models(model) + check_experiments(model) + check_modelica(model) + check_robustness(model))
    out.sort(key=lambda x: (SEVERITY.index(x["severity"]), x["rule"]))
    waivers = ((model.get("meta") or {}).get("correctness_waivers") or {})
    for i, x in enumerate(out, 1):
        x["id"] = f"CF-{i:02d}"
        x["key"] = key(x)
        w = waivers.get(x["key"])
        if w:   # a person accepted this finding with a reason; it stays visible but no longer blocks
            x["waived"] = w if isinstance(w, dict) else {"reason": str(w)}
    return out

def key(finding: dict) -> str:
    """Stable identity of a finding across runs (CF numbers move as findings come and go)."""
    return finding["rule"] + ":" + "+".join(sorted(finding["elements"]))

def blocking(findings: list[dict]) -> list[dict]:
    """Critical findings that no one has waived: these hold the gates."""
    return [x for x in findings if x["severity"] == "critical" and not x.get("waived")]

def quantity_table(model: dict) -> list[dict]:
    """Every quantity with its resolved value, its status badge and where it is used: the provenance view behind each number."""
    R, errors = resolve(model)
    bad = {q for q, _ in errors}
    use: dict[str, list[str]] = {}
    idx = _aliases(R)
    for cid, c in (model.get("constraints") or {}).items():
        for name, v in _inputs(c).items():
            for qid in ([v] if isinstance(v, str) and v in R else idx.get(name, [])):
                use.setdefault(qid, []).append(cid)
    for qid, el in (model.get("quantities") or {}).items():
        for r in QREF.findall(el.get("formula") or ""):
            use.setdefault(r, []).append(qid)
    try:
        from . import sysmodel as SM
        for smid, sm in (model.get("system_models") or {}).items():
            for qid in SM.build(model, sm, R)["used"]:
                use.setdefault(qid, []).append(smid)
    except Exception:
        pass
    for dsid, ds in (model.get("design_spaces") or {}).items():
        for v in (ds.get("variables") or {}).values():
            for o in (v.get("options") or {}).values():
                for qid in (o.get("set") or {}):
                    use.setdefault(qid, []).append(dsid)
            if v.get("quantity"):
                use.setdefault(v["quantity"], []).append(dsid)
        for qid in (ds.get("uncertain") or {}):
            use.setdefault(qid, []).append(dsid + " (uncertain)")
    out = []
    for qid, el in (model.get("quantities") or {}).items():
        r = R.get(qid)
        val = None
        if r is not None:
            try:
                val = r["q"].to(r["unit"]) if r["unit"] else r["q"].v
            except U.UnitError:
                val = None
        status = "derived" if el.get("formula") else el.get("status", "assumed")
        out.append({"id": qid, "name": el.get("name", ""), "kind": el.get("kind", ""), "role": el.get("role", ""), "of": el.get("of"), "variant": el.get("variant", ""),
                    "value": val, "stated": el.get("value"), "unit": el.get("unit", ""), "formula": el.get("formula", ""), "status": status,
                    "source": el.get("source", ""), "note": el.get("note", ""), "used_by": sorted(set(use.get(qid, []))), "error": qid in bad})
    return out

def summary(findings: list[dict]) -> dict:
    out = {s: sum(1 for x in findings if x["severity"] == s and not x.get("waived")) for s in SEVERITY}
    out["waived"] = sum(1 for x in findings if x.get("waived"))
    return out

def form(model):
    rows = [[x["id"], x["severity"] + (" (waived)" if x.get("waived") else ""), x["rule"], x["title"], ", ".join(x["elements"]), x["evidence"], x["fix"]] for x in check(model)]
    headers = ["Finding", "Severity", "Rule", "What is wrong", "Elements", "Evidence", "Smallest fix"]
    return [("ENGINEERING CORRECTNESS", len(headers))], headers, [7, 8, 9, 40, 14, 40, 32], rows
