"""Design-space exploration: map the options, score each one with physics, keep the feasible ones, and
show the trade-offs before anyone picks.

A trade matrix can only weigh the options someone typed in, scored by judgement. Here the options come
from design variables, every design is evaluated by the system model on the shared quantities, the
requirements filter out what cannot work, and uncertain quantities are swept as scenarios so the pick is
robust to them.

    design_spaces:
      DS-01:
        name: Shaft-line stiffness
        system_model: SM-01
        variables:
          coupling:                     # catalog choice: each option sets quantities and carries attributes
            options:
              disc-pack:     {set: {Q-K-CPL: 140000}, cost_usd: 3800, misalign_mm: 0.30}
              bellows:       {set: {Q-K-CPL: 320000}, cost_usd: 5200, misalign_mm: 0.15}
          shaft_d: {quantity: Q-D-SHAFT, values: [60, 70, 80, 90]}      # in the quantity's unit
        uncertain:
          Q-K-GEAR: [30000, 80000, 200000]       # swept for every design; the worst case counts
        objectives:
          - {metric: cost_usd, sense: min}
          - {metric: lowest_stand_mode_hz, sense: max}
          - {metric: misalign_mm, sense: max, agg: min}
        constraints: [R-05]                      # uses the system model's checks for these requirements
        weights: {cost_usd: 0.3, lowest_stand_mode_hz: 0.4, misalign_mm: 0.3}

Results: every design with its metrics (worst case over the scenarios), feasible or the requirement that
rules it out, the Pareto set, a weighted pick among the feasible designs, and for each constraint the
cheapest design that meets it at a range of levels (what the requirement costs).
"""
from __future__ import annotations
import copy, itertools, math
from . import correctness as C, sysmodel as SM

MAX_DESIGNS = 20000

def _designs(ds):
    names, choices = [], []
    for vname, v in (ds.get("variables") or {}).items():
        names.append(vname)
        if "options" in v:
            choices.append([(k, o) for k, o in v["options"].items()])
        else:
            choices.append([(f"{x:g}", {"set": {v["quantity"]: x}}) for x in v["values"]])
    total = math.prod(len(c) for c in choices) if choices else 0
    if total > MAX_DESIGNS:
        raise ValueError(f"{total} designs is more than {MAX_DESIGNS}; narrow the variables")
    for combo in itertools.product(*choices):
        yield {n: label for n, (label, _) in zip(names, combo)}, [o for _, o in combo]

def _apply(model, sets):
    m = copy.copy(model)
    qs = copy.deepcopy(model.get("quantities") or {})
    for qid, val in sets.items():
        if qid not in qs:
            raise KeyError(f"design variable sets unknown quantity {qid}")
        qs[qid] = dict(qs[qid]); qs[qid]["value"] = val; qs[qid].pop("formula", None)
    m["quantities"] = qs
    return m

def _metric_dirs(ds):
    return {o["metric"]: o for o in ds.get("objectives", [])}

def explore(model: dict, dsid: str) -> dict:
    ds = model["design_spaces"][dsid]
    smid = ds["system_model"]
    objs = _metric_dirs(ds)
    unc = ds.get("uncertain") or {}
    scen = [dict(zip(unc, vals)) for vals in itertools.product(*unc.values())] if unc else [{}]
    cons = ds.get("constraints") or []
    out = []
    for labels, opts in _designs(ds):
        sets, attrs = {}, {}
        for o in opts:
            sets.update(o.get("set") or {})
            for k, v in o.items():
                if k != "set" and isinstance(v, (int, float)):
                    attrs.setdefault(k, []).append(v)
        # attributes of the chosen options: summed for costs, otherwise per the objective's agg (default sum)
        met = {}
        for k, vs in attrs.items():
            agg = (objs.get(k) or {}).get("agg", "sum")
            met[k] = {"sum": sum, "min": min, "max": max}[agg](vs)
        worst, checks_fail, err = {}, {}, None
        for sc in scen:
            try:
                m = _apply(model, {**sets, **sc})
                R, errors = C.resolve(m)
                res = SM.evaluate(m, smid, R)
            except (ValueError, KeyError) as e:
                err = str(e); break
            for key in SM.METRICS:
                v = res[key]
                sense = (objs.get(key) or {}).get("sense", "max")
                worst[key] = v if key not in worst else (min(worst[key], v) if sense == "max" else max(worst[key], v))
            for c in res["checks"]:
                if c["req"] in cons and not c["met"]:
                    checks_fail.setdefault(c["req"], []).append(sc)
        met.update(worst)
        out.append({"design": labels, "sets": sets, "metrics": met, "feasible": err is None and not checks_fail,
                    "fails": sorted(checks_fail), "error": err, "worst_scenario": {r: v[0] for r, v in checks_fail.items()}})
    feas = [d for d in out if d["feasible"]]
    pareto = _pareto(feas or out, objs)
    for d in out:
        d["pareto"] = d in pareto
    pick = _weighted(feas, objs, ds.get("weights") or {}) if feas else None
    blocking = {}
    if not feas:
        for d in out:
            for r in d["fails"]:
                blocking[r] = blocking.get(r, 0) + 1
    return {"id": dsid, "name": ds.get("name", dsid), "designs": out, "n": len(out), "n_feasible": len(feas), "pareto": pareto,
            "pick": pick, "blocking": blocking, "scenarios": len(scen), "requirement_cost": _req_cost(model, ds, out, objs)}

def _dominates(a, b, objs):
    better = False
    for k, o in objs.items():
        va, vb = a["metrics"].get(k), b["metrics"].get(k)
        if va is None or vb is None:
            continue
        if o.get("sense", "min") == "min":
            if va > vb: return False
            if va < vb: better = True
        else:
            if va < vb: return False
            if va > vb: better = True
    return better

def _pareto(ds, objs):
    return [d for d in ds if not any(_dominates(o, d, objs) for o in ds if o is not d)]

def _weighted(feas, objs, weights):
    if not weights:
        return None
    rng = {}
    for k in weights:
        vs = [d["metrics"][k] for d in feas if isinstance(d["metrics"].get(k), (int, float)) and math.isfinite(d["metrics"][k])]
        rng[k] = (min(vs), max(vs)) if vs else (0, 1)
    def score(d):
        s = 0.0
        for k, w in weights.items():
            lo, hi = rng[k]; v = d["metrics"].get(k, lo)
            v = min(max(v, lo), hi) if math.isfinite(v) else hi
            x = 1.0 if hi == lo else (v - lo) / (hi - lo)
            s += w * (x if (objs.get(k) or {}).get("sense", "min") == "max" else 1 - x)
        return s
    best = max(feas, key=score)
    return {"design": best["design"], "score": round(score(best), 3), "metrics": best["metrics"]}

def _req_cost(model, ds, designs, objs):
    """For each constraint with a numeric limit: the cheapest design that would meet it at a range of levels."""
    cost_key = next((k for k, o in objs.items() if "cost" in k and o.get("sense") == "min"), None)
    sm = model["system_models"][ds["system_model"]]
    out = []
    if not cost_key:
        return out
    for chk in sm.get("checks", []) or []:
        if chk["req"] not in (ds.get("constraints") or []):
            continue
        lims = C._req_limits(model, [chk["req"]])
        if not lims:
            continue
        _, _, op, lim = lims[0]
        vals = [d["metrics"].get(chk["metric"]) for d in designs if d["error"] is None]
        vals = [v for v in vals if v is not None and math.isfinite(v)]
        if not vals:
            continue
        for level in sorted({round(lim * f) for f in (0.5, 0.625, 0.75, 0.875, 1.0, 1.25, 1.5)}):
            ok = [d for d in designs if d["error"] is None and C._meets(d["metrics"].get(chk["metric"], -1), op, level)]
            best = min(ok, key=lambda d: d["metrics"].get(cost_key, 0)) if ok else None
            out.append({"req": chk["req"], "metric": chk["metric"], "level": level, "is_requirement": abs(level - lim) < 1e-9,
                        "cheapest": best["design"] if best else None, "cost": best["metrics"].get(cost_key) if best else None, "n_designs": len(ok)})
    return out

def _lab(d):
    return ", ".join(f"{k} {v}" for k, v in d.items())

def form(model):
    rows = []
    for dsid in (model.get("design_spaces") or {}):
        try:
            r = explore(model, dsid)
        except (ValueError, KeyError) as e:
            rows.append([dsid, "error", str(e), "", "", ""]); continue
        objs = list(_metric_dirs(model["design_spaces"][dsid]))
        rows.append([dsid, "summary", f"{r['n']} designs x {r['scenarios']} scenarios; {r['n_feasible']} feasible",
                     "blocked by " + ", ".join(f"{k} ({v})" for k, v in r["blocking"].items()) if r["blocking"] else "", "", ""])
        if r["pick"]:
            rows.append([dsid, "weighted pick", _lab(r["pick"]["design"]), "; ".join(f"{k} {_fmt(r['pick']['metrics'].get(k))}" for k in objs), f"score {r['pick']['score']}", ""])
        for d in sorted(r["pareto"], key=lambda d: d["metrics"].get(objs[0], 0))[:25]:
            rows.append([dsid, "Pareto", _lab(d["design"]), "; ".join(f"{k} {_fmt(d['metrics'].get(k))}" for k in objs), "feasible" if d["feasible"] else "fails " + ", ".join(d["fails"]), ""])
        for c in r["requirement_cost"]:
            rows.append([dsid, "requirement cost", f"{c['req']} {c['metric']} at {c['level']:g}" + (" (the requirement)" if c["is_requirement"] else ""),
                         _lab(c["cheapest"]) if c["cheapest"] else "no design in the space", _fmt(c["cost"]) if c["cost"] is not None else "", f"{c['n_designs']} designs"])
    headers = ["Space", "Row", "Design", "Metrics (worst case)", "Status / cost", "Count"]
    return [("DESIGN-SPACE EXPLORATION", len(headers))], headers, [7, 14, 40, 44, 16, 10], rows

def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float) and not math.isfinite(v):
        return "none"
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:.3g}"
