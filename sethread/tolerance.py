"""Tolerance stack analysis: worst case, root-sum-square and Monte Carlo on one stack definition.

    stacks:
      TS-01:
        name: Parallel offset at the DUT flange after a changeover
        req: R-07                      # its attr gives the limit (misalign_mm <= 0.05); or give limit/lower
        unit: mm
        contributors:
          - {name: Adapter pilot H7/h6 clearance, nominal: 0.0125, tol: 0.0125, dist: uniform, part: P-ADPT}
          - {name: Kinematic mount repeatability, nominal: 0, tol: 0.005, dist: normal, part: P-KIN}
          - {name: Angle-plate squareness at the flange radius, nominal: 0, tol: 0.010, sens: 1, part: P-KIN}
        capability: 1.33               # Cpk asked of the stack (default 1.33)

A contributor is nominal +/- tol with a sensitivity (the partial derivative of the stack with respect to it,
default 1; -1 for a dimension that subtracts). Normal contributors take tol as 3 sigma; uniform ones spread
evenly over nominal +/- tol. A contributor may name a quantity instead of a nominal. absolute: true treats the stack as |sum| (a radial offset).
Results: nominal, worst-case min and max, RSS spread, Monte Carlo mean, sigma and yield against the limits,
Cpk, each contributor's share of the variance, and whether the stack meets its requirement by each method.
"""
from __future__ import annotations
import math
import numpy as np
from . import correctness as C

def _limits(model, st):
    lo, hi = st.get("lower"), st.get("limit")
    if st.get("req"):
        for _, key, op, lim in C._req_limits(model, [st["req"]]):
            if op in ("<=", "<"): hi = lim
            elif op in (">=", ">"): lo = lim
    return lo, hi

def analyse(model: dict, tsid: str, n: int = 200000, seed: int = 7) -> dict:
    st = model["stacks"][tsid]
    R = None
    rows = []
    for c in st.get("contributors", []):
        nom = c.get("nominal")
        if nom is None and c.get("quantity"):
            if R is None:
                R, _ = C.resolve(model)
            r = R[c["quantity"]]; nom = r["q"].to(st.get("unit", r["unit"]))
        rows.append({"name": c["name"], "nominal": float(nom or 0.0), "tol": abs(float(c["tol"])), "sens": float(c.get("sens", 1.0)),
                     "dist": c.get("dist", "normal"), "part": c.get("part")})
    if not rows:
        raise ValueError("stack has no contributors")
    nominal = sum(r["sens"] * r["nominal"] for r in rows)
    wc = sum(abs(r["sens"]) * r["tol"] for r in rows)
    # RSS with each contributor's own sigma (normal: tol/3; uniform: tol/sqrt(3)), reported as +/- 3 sigma
    sig = [abs(r["sens"]) * (r["tol"] / 3 if r["dist"] == "normal" else r["tol"] / math.sqrt(3)) for r in rows]
    rss_sigma = math.sqrt(sum(s * s for s in sig))
    rng = np.random.default_rng(seed)
    total = np.zeros(n)
    for r in rows:
        x = rng.normal(r["nominal"], r["tol"] / 3, n) if r["dist"] == "normal" else rng.uniform(r["nominal"] - r["tol"], r["nominal"] + r["tol"], n)
        total += r["sens"] * x
    if st.get("absolute"):
        total = np.abs(total)
    mu, sd = float(total.mean()), float(total.std())
    lo, hi = _limits(model, st)
    inside = np.ones(n, bool)
    if hi is not None: inside &= total <= hi
    if lo is not None: inside &= total >= lo
    cpk = None
    if sd > 0 and (hi is not None or lo is not None):
        cpk = min(([(hi - mu) / (3 * sd)] if hi is not None else []) + ([(mu - lo) / (3 * sd)] if lo is not None else []))
    var = sum(s * s for s in sig)
    for r, s in zip(rows, sig):
        r["share"] = s * s / var if var > 0 else 0.0
    rows.sort(key=lambda r: -r["share"])
    need = float(st.get("capability", 1.33))
    wmin, rmin = nominal - wc, nominal - 3 * rss_sigma
    if st.get("absolute"):   # a radial offset or a gap magnitude: the stack is |sum|
        wmin, rmin = max(0.0, wmin), max(0.0, rmin)
    def ok(a, b):
        return (hi is None or b <= hi) and (lo is None or a >= lo)
    return {"id": tsid, "name": st.get("name", tsid), "unit": st.get("unit", ""), "req": st.get("req"), "lower": lo, "upper": hi,
            "nominal": nominal, "worst_min": wmin, "worst_max": nominal + wc, "rss_3sigma": 3 * rss_sigma,
            "rss_min": rmin, "rss_max": nominal + 3 * rss_sigma, "mc_mean": mu, "mc_sigma": sd,
            "mc_p99865": float(np.quantile(total, 0.99865)), "yield": float(inside.mean()), "cpk": cpk, "capability_asked": need,
            "meets_worst_case": ok(wmin, nominal + wc), "meets_rss": ok(rmin, nominal + 3 * rss_sigma),
            "meets_capability": cpk is not None and cpk >= need, "contributors": rows}

def form(model):
    rows = []
    for tsid in (model.get("stacks") or {}):
        try:
            a = analyse(model, tsid)
        except (ValueError, KeyError) as e:
            rows.append([tsid, "error", str(e), "", "", ""]); continue
        u = a["unit"]; lim = f"<= {a['upper']:g} {u}" if a["upper"] is not None else ""
        rows.append([tsid, "worst case", f"{a['worst_min']:.4g} to {a['worst_max']:.4g} {u}", lim, "meets" if a["meets_worst_case"] else "exceeds", a["req"] or ""])
        rows.append([tsid, "RSS (3 sigma)", f"{a['rss_min']:.4g} to {a['rss_max']:.4g} {u}", lim, "meets" if a["meets_rss"] else "exceeds", ""])
        rows.append([tsid, "Monte Carlo", f"mean {a['mc_mean']:.4g}, sigma {a['mc_sigma']:.3g} {u}", f"yield {a['yield']:.2%}",
                     f"Cpk {a['cpk']:.2f}" if a["cpk"] is not None else "", "meets Cpk " + f"{a['capability_asked']:g}" if a["meets_capability"] else f"below Cpk {a['capability_asked']:g}"])
        for c in a["contributors"]:
            rows.append([tsid, "contributor", c["name"], f"{c['nominal']:g} +/- {c['tol']:g} {u} ({c['dist']})", f"{c['share']:.0%} of variance", c.get("part") or ""])
    headers = ["Stack", "Method", "Result", "Limit", "Verdict", "Note"]
    return [("TOLERANCE STACK ANALYSIS", len(headers))], headers, [8, 14, 40, 26, 16, 14], rows
