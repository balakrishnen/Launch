"""Monte Carlo on the model: how likely each requirement is to be met when the design's parameters vary, and how likely the
business case is to pay back.

Inputs
  requirements.<id>.predict = {"expr": ..., "basis": ...}   the achieved value of the requirement's quantity, computed from
      design parameters with the same reference syntax as derivations (UC-01.volume_ml, P-TB.power_W, R-02, ...)
  meta.uncertainty = {"P-TB.power_W": {"dist": "triangular", "lo_pct": -10, "mode_pct": 0, "hi_pct": 5, "basis": ...}, ...}
      distributions: normal (sd or sd_pct), uniform (lo, hi or lo_pct, hi_pct), triangular (lo, mode, hi or *_pct),
      lognormal (sd_pct), tol_pct (normal with the tolerance at 3 sigma). Percentages are relative to the model's nominal value,
      so the nominal stays in one place (the part, use case or constraint).
  meta.business.case.uncertainty = {"price": {...}, "volume": {...}, "bom": ..., "margin_shift": ..., "warranty": ..., "conversion": ...}
      multipliers on the business case inputs (margin_shift in points).

Outputs per requirement: P(met), mean, sd, P5/P50/P95, one-sided capability (Cpk-style), each input's share of the variance
(squared rank correlation, normalised), and the measured values from test runs with the same metric, so the prediction is
validated against data. Derived (flow-down) requirements get the same treatment: how often the stated limit still covers the
derived one when the sources vary. Business: NPV distribution, P(NPV > 0) for the program and for the remaining decision.
Sampling is seeded, so a run is reproducible."""
from __future__ import annotations
import ast, operator
import numpy as np
from . import derivation as DV

OPS = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide, ast.Pow: np.power, ast.USub: np.negative, ast.UAdd: np.positive}
FUN = {"min": np.minimum, "max": np.maximum, "abs": np.abs, "round": np.round}
CMP = {"<=": np.less_equal, "<": np.less, ">=": np.greater_equal, ">": np.greater, "==": lambda a, b: np.isclose(a, b)}

def sample(spec: dict, nominal: float, n: int, rng) -> np.ndarray:
    d = (spec.get("dist") or ("normal" if "tol_pct" in spec else "fixed")).lower()
    rel = lambda k, default=0.0: nominal * (1 + float(spec.get(k, default)) / 100)
    if d == "fixed": return np.full(n, nominal)
    if d == "normal":
        sd = spec.get("sd", abs(nominal) * float(spec.get("sd_pct", spec.get("tol_pct", 0) / 3)) / 100)
        return rng.normal(spec.get("mean", nominal), sd, n)
    if d == "uniform": return rng.uniform(spec.get("lo", rel("lo_pct")), spec.get("hi", rel("hi_pct")), n)
    if d == "triangular": return rng.triangular(spec.get("lo", rel("lo_pct")), spec.get("mode", rel("mode_pct")), spec.get("hi", rel("hi_pct")), n)
    if d == "lognormal":
        s = float(spec.get("sd_pct", 10)) / 100; mu = np.log(nominal) - s * s / 2
        return rng.lognormal(mu, s, n)
    raise ValueError(f"unknown distribution {d}")

def _vec(model, expr, draws, n):
    """Evaluate an expression with the uncertain references replaced by their sample arrays."""
    refs = {}
    def sub(mo):
        r = mo.group(1)
        if r not in refs: refs[r] = draws[r] if r in draws else np.full(n, DV._value(model, r))
        return f"__v{list(refs).index(r)}"
    py = DV.REF.sub(sub, expr); vals = {f"__v{i}": v for i, v in enumerate(refs.values())}
    def ev(node):
        if isinstance(node, ast.Expression): return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return node.value
        if isinstance(node, ast.Name) and node.id in vals: return vals[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in OPS: return OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPS: return OPS[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUN: return FUN[node.func.id](*[ev(a) for a in node.args])
        raise ValueError("not allowed in a prediction")
    return np.broadcast_to(np.asarray(ev(ast.parse(py, mode="eval")), dtype=float), (n,)).copy(), list(refs)

def _ranks(x): return np.argsort(np.argsort(x)).astype(float)

def _shares(y, draws, used):
    out = {}
    ry = _ranks(y)
    for r in used:
        if r in draws and np.std(draws[r]) > 0:
            c = np.corrcoef(_ranks(draws[r]), ry)[0, 1]; out[r] = 0.0 if np.isnan(c) else c * c
    t = sum(out.values()) or 1.0
    return dict(sorted(((k, v / t) for k, v in out.items()), key=lambda kv: -kv[1]))

def _draws(model, n, seed):
    rng = np.random.default_rng(seed); unc = (model.get("meta") or {}).get("uncertainty") or {}; draws, errors = {}, []
    for ref, spec in unc.items():
        try: draws[ref] = sample(spec, DV._value(model, ref), n, rng)
        except Exception as e: errors.append(f"{ref}: {e}")
    return draws, errors

def requirements(model, n: int = 5000, seed: int = 7) -> dict:
    draws, errors = _draws(model, n, seed); rows = []
    measured = {}
    for r in model.get("test_runs", {}).values():
        for k, v in (r.get("metrics") or {}).items():
            if isinstance(v, (int, float)): measured.setdefault(k, []).append(float(v))
    for rid, req in model.get("requirements", {}).items():
        for mode in ("predict", "derive"):
            spec = req.get(mode) or {}
            if not spec.get("expr"): continue
            lim = DV.limit(req)
            if not lim: continue
            var, op, stated = lim
            try: y, used = _vec(model, spec["expr"], draws, n)
            except Exception as e: errors.append(f"{rid} {mode}: {e}"); continue
            if not any(u in draws for u in used): continue
            if mode == "predict": ok = CMP[op](y, stated)
            else: ok = {"<=": stated <= y, "<": stated <= y, ">=": stated >= y, ">": stated >= y, "==": np.isclose(stated, y)}[op]   # stated covers derived
            mu, sd = float(np.mean(y)), float(np.std(y))
            cap = (((stated - mu) if op in ("<=", "<") else (mu - stated)) / (3 * sd)) if mode == "predict" and sd > 0 and op != "==" else None
            meas = measured.get(var) if mode == "predict" else None
            p5, p50, p95 = (float(v) for v in np.percentile(y, [5, 50, 95]))
            row = {"req": rid, "mode": mode, "var": var, "op": op, "limit": stated, "expr": spec["expr"], "basis": spec.get("basis", ""), "p_met": float(np.mean(ok)),
                   "mean": mu, "sd": sd, "p5": p5, "p50": p50, "p95": p95, "capability": cap, "shares": _shares(y, draws, used), "n": n, "samples": y}
            if meas:
                mm = float(np.mean(meas)); row["measured"] = {"n": len(meas), "mean": mm, "min": min(meas), "max": max(meas), "within_p5_p95": p5 <= mm <= p95,
                                                             "z": (mm - mu) / sd if sd else None}
            rows.append(row)
    rows.sort(key=lambda r: (r["p_met"], r["req"]))
    return {"rows": rows, "inputs": {k: {"spec": (model.get("meta") or {}).get("uncertainty", {}).get(k), "mean": float(np.mean(v)), "p5": float(np.percentile(v, 5)), "p95": float(np.percentile(v, 95))} for k, v in draws.items()},
            "errors": errors, "n": n, "seed": seed}

BUSINESS_DEFAULT = {"price": {"dist": "triangular", "lo": 0.90, "mode": 1.0, "hi": 1.03}, "volume": {"dist": "lognormal", "sd_pct": 25}, "bom": {"dist": "triangular", "lo": 0.97, "mode": 1.0, "hi": 1.12},
                    "margin_shift": {"dist": "uniform", "lo": -0.03, "hi": 0.05}, "warranty": {"dist": "lognormal", "sd_pct": 50}, "conversion": {"dist": "triangular", "lo": 0.85, "mode": 1.0, "hi": 1.30}}

def business(model, n: int = 1000, seed: int = 11) -> dict:
    from . import bizcase as BC
    c = ((model.get("meta") or {}).get("business") or {}).get("case") or {}; unc = c.get("uncertainty") or BUSINESS_DEFAULT
    rng = np.random.default_rng(seed); dr = {}
    for k, spec in unc.items():
        nominal = 0.0 if k == "margin_shift" else 1.0
        dr[k] = sample(spec, nominal, n, rng) if not (k == "margin_shift" and spec.get("dist") in ("normal",) and "sd" not in spec) else rng.normal(0, 0.02, n)
    npv, fwd = np.zeros(n), np.zeros(n)
    for i in range(n):
        r = BC.compute(model, {k: float(v[i]) for k, v in dr.items()}); npv[i] = r["npv"]; fwd[i] = r["npv_forward"]
    pct = lambda a: {f"p{q}": float(np.percentile(a, q)) for q in (10, 50, 90)}
    return {"n": n, "seed": seed, "uncertainty": unc, "default_used": not c.get("uncertainty"), "npv": {"mean": float(npv.mean()), "p_positive": float(np.mean(npv > 0)), **pct(npv)},
            "npv_forward": {"mean": float(fwd.mean()), "p_positive": float(np.mean(fwd > 0)), **pct(fwd)}, "shares": _shares(fwd, dr, list(dr)), "samples": npv, "samples_forward": fwd}

def histogram_svg(y, limit=None, op=None, measured=None, title="", unit="", w=520, h=200, bins=40) -> str:
    from html import escape as E
    y = np.asarray(y); lo, hi = float(np.percentile(y, 0.5)), float(np.percentile(y, 99.5))
    if limit is not None: lo, hi = min(lo, limit), max(hi, limit)
    if measured: lo, hi = min(lo, min(measured)), max(hi, max(measured))
    pad = (hi - lo) * 0.05 or 1; lo, hi = lo - pad, hi + pad
    cnt, edges = np.histogram(np.clip(y, lo, hi), bins=bins, range=(lo, hi)); top = cnt.max() or 1
    L, R, T, B = 40, 12, 26, 34; pw, ph = w - L - R, h - T - B; X = lambda v: L + (v - lo) / (hi - lo) * pw
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="Inter, system-ui, sans-serif" font-size="10">',
           f'<text x="{L}" y="14" font-size="11" font-weight="600" fill="#1d2a36">{E(title)}</text>',
           f'<line x1="{L}" y1="{T + ph}" x2="{L + pw}" y2="{T + ph}" stroke="#9aa8b5"/>']
    for i, c_ in enumerate(cnt):
        x0, x1 = X(edges[i]), X(edges[i + 1]); bh = c_ / top * ph
        mid = (edges[i] + edges[i + 1]) / 2
        bad = limit is not None and op and not bool(CMP[op](np.array([mid]), limit)[0])
        out.append(f'<rect x="{x0 + 1:.1f}" y="{T + ph - bh:.1f}" width="{max(0.5, x1 - x0 - 2):.1f}" height="{bh:.1f}" rx="1.5" fill="{"#c25b2a" if bad else "#4a78a8"}"/>')
    if limit is not None:
        out.append(f'<line x1="{X(limit):.1f}" y1="{T - 4}" x2="{X(limit):.1f}" y2="{T + ph}" stroke="#1d2a36" stroke-dasharray="4 3"/><text x="{X(limit) + 3:.1f}" y="{T + 6}" fill="#1d2a36">limit {limit:g}{E(unit)}</text>')
    for v in measured or []:
        out.append(f'<circle cx="{X(v):.1f}" cy="{T + ph + 8}" r="3" fill="#2e7d32" fill-opacity="0.7"/>')
    for t in np.linspace(lo, hi, 5):
        out.append(f'<text x="{X(t):.1f}" y="{h - 6}" text-anchor="middle" fill="#5b6b7a">{t:,.4g}</text>')
    out.append(f'<text x="{w - R}" y="14" text-anchor="end" fill="#5b6b7a">{"green dots: measured · " if measured else ""}orange: fails the limit</text></svg>')
    return "".join(out)


# --- scenarios: named sets of nominal changes, each run through the same Monte Carlo --------------------------------------

def apply_set(model, changes: dict):
    """Copy of the model with nominal values replaced: 'UC-01.volume_ml': 1250, 'P-TB.power_W': 1600, 'R-02': 390, 'business.price': 189."""
    from copy import deepcopy
    m = deepcopy(model)
    for ref, v in (changes or {}).items():
        if ref.startswith("business."):
            m.setdefault("meta", {}).setdefault("business", {})[ref.split(".", 1)[1]] = v; continue
        if ref in m.get("requirements", {}):
            l = DV.limit(m["requirements"][ref]); m["requirements"][ref]["attr"] = f"{l[0]} {l[1]} {v}"; continue
        head, _, key = ref.partition(".")
        for kind, bag in (("use_cases", "params"), ("constraints", "inputs"), ("parts", "attrs")):
            if head in m.get(kind, {}):
                m[kind][head].setdefault(bag, {})[key] = v; break
        else: raise ValueError(f"{ref}: unknown")
    return m

def scenarios(model, n: int = 3000, business_n: int = 300) -> dict:
    sc = {"Baseline": {"set": {}, "note": "the model as it is"}}; sc.update((model.get("meta") or {}).get("scenarios") or {})
    out = []
    for name, s in sc.items():
        mm = apply_set(model, s.get("set") or {}); r = requirements(mm, n); b = business(mm, business_n) if (mm.get("meta") or {}).get("business", {}).get("price") else None
        out.append({"name": name, "note": s.get("note", ""), "set": s.get("set") or {}, "reqs": {f"{x['req']}·{x['mode']}": {"p_met": x["p_met"], "mean": x["mean"], "p95": x["p95"], "var": x["var"], "op": x["op"], "limit": x["limit"]} for x in r["rows"]},
                    "npv_p_positive": b and b["npv_forward"]["p_positive"], "npv_p50": b and b["npv_forward"]["p50"]})
    return {"scenarios": out}
