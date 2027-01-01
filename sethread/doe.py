"""Design of experiments and robust parameter design, on the same model as everything else.

An experiment names its factors by the quantities they change, so the same experiment can run on the
system model (a computer experiment, before hardware exists) or be filled in with measured results from
test runs. Noise factors are the quantities the design cannot control (the DUT's gearbox, part-to-part
variation, temperature); crossing them with the control factors is Taguchi's inner/outer array, and the
signal-to-noise ratio finds settings whose response barely moves when the noise does.

    experiments:
      EX-01:
        name: Robust shaft line
        purpose: robust                        # screening | rsm | robust
        system_model: SM-01                    # responses computed from it; omit for a physical experiment
        design: fractional                     # full | fractional | pb | ccd | lhs
        resolution: 4                          # fractional: smallest design of at least this resolution
        factors:
          coupling_k: {quantity: Q-K-CPL, levels: [140000, 1200000]}
          shaft_d:    {quantity: Q-D-SHAFT, levels: [60, 90]}
        noise:                                 # robust: outer array, every inner run repeated at each combination
          gear_k:     {quantity: Q-K-GEAR, levels: [30000, 200000]}
        responses:
          - {metric: lowest_stand_mode_hz, goal: larger}     # larger | smaller | nominal (with target)
          - {metric: Q-J-DUT, goal: nominal, target: 0.1}    # a quantity can be a response too
        results:                               # physical experiments: one row per run, or per run x noise
          - {run: 1, noise: 1, lowest_stand_mode_hz: 431, test_run: RUN-12}

Analysis: the run matrix; main effects and two-factor interactions with their alias groups and Lenth's
significance test (unreplicated two-level designs); a quadratic response surface for CCD and LHS with its
best point in the box; and for robust experiments the S/N and mean per control factor, the recommended
settings (S/N first, then the factors that move the mean but not the S/N to hit a target), the predicted
S/N, and, when a system model is attached, the confirmation run at the recommended settings.
"""
from __future__ import annotations
import copy, itertools, math, random
import numpy as np
from . import correctness as C

# Box, Hunter & Hunter generators for 2^(k-p) designs: (k, p) -> (resolution, generator columns as base-factor index tuples)
_GEN = {
    (3, 1): (3, [(0, 1)]),
    (4, 1): (4, [(0, 1, 2)]),
    (5, 1): (5, [(0, 1, 2, 3)]), (5, 2): (3, [(0, 1), (0, 2)]),
    (6, 1): (6, [(0, 1, 2, 3, 4)]), (6, 2): (4, [(0, 1, 2), (1, 2, 3)]), (6, 3): (3, [(0, 1), (0, 2), (1, 2)]),
    (7, 1): (7, [(0, 1, 2, 3, 4, 5)]), (7, 2): (4, [(0, 1, 2, 3), (0, 1, 3, 4)]), (7, 3): (4, [(0, 1, 2), (1, 2, 3), (0, 2, 3)]),
    (7, 4): (3, [(0, 1), (0, 2), (1, 2), (0, 1, 2)]),
    (8, 2): (5, [(0, 1, 2, 3, 4), (0, 1, 2, 5)]), (8, 3): (4, [(0, 1, 2), (0, 1, 3), (1, 2, 3, 4)]), (8, 4): (4, [(1, 2, 3), (0, 2, 3), (0, 1, 2), (0, 1, 3)]),
}
# Plackett-Burman first rows (the rest are cyclic shifts plus a row of minus signs)
_PB = {12: "++-+++---+-", 20: "++--++++-+-+----++-"}
# two-sided 95 % t quantiles, for Lenth's margin of error with d = m/3 degrees of freedom
_T975 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 12: 2.18, 15: 2.13, 20: 2.09, 30: 2.04}

def _t975(d):
    d = max(1, int(round(d)))
    keys = sorted(_T975)
    for k in keys:
        if d <= k:
            return _T975[k]
    return 1.96

# ---------------------------------------------------------------------------------------------------------------------
# designs (coded -1..+1)

def full_factorial(k: int, levels: int = 2) -> np.ndarray:
    vals = [-1.0, 1.0] if levels == 2 else list(np.linspace(-1, 1, levels))
    return np.array(list(itertools.product(vals, repeat=k)))[:, ::-1]

def fractional(k: int, resolution: int = 4) -> tuple[np.ndarray, int, list[str]]:
    """Smallest 2^(k-p) design with at least the asked resolution. Returns (matrix, resolution, generators)."""
    if k <= 2:
        return full_factorial(k), 99, []
    best = None
    for p in range(k - 1, 0, -1):
        if (k, p) in _GEN and _GEN[(k, p)][0] >= resolution:
            best = p; break
    if best is None:
        return full_factorial(k), 99, []
    res, gens = _GEN[(k, best)]
    base = full_factorial(k - best)
    cols = [base[:, i] for i in range(k - best)]
    names = [chr(65 + i) for i in range(k)]
    gtxt = []
    for j, g in enumerate(gens):
        cols.append(np.prod(base[:, list(g)], axis=1))
        gtxt.append(f"{names[k - best + j]} = {''.join(names[i] for i in g)}")
    return np.column_stack(cols), res, gtxt

def plackett_burman(k: int) -> np.ndarray:
    n = 12 if k <= 11 else 20
    if k > 19:
        raise ValueError("Plackett-Burman here goes up to 19 factors")
    row = [1.0 if c == "+" else -1.0 for c in _PB[n]]
    rows = [row[-i:] + row[:-i] if i else row for i in range(n - 1)]
    rows.append([-1.0] * (n - 1))
    return np.array(rows)[:, :k]

def ccd(k: int, center: int = 3) -> np.ndarray:
    """Face-centred central composite: a resolution V (or full) two-level part, 2k axial points on the faces, centre points."""
    fact = fractional(k, 5)[0] if k >= 5 else full_factorial(k)
    axial = []
    for i in range(k):
        for s in (-1.0, 1.0):
            r = [0.0] * k; r[i] = s; axial.append(r)
    return np.vstack([fact, np.array(axial), np.zeros((center, k))])

def lhs(k: int, n: int, seed: int = 1) -> np.ndarray:
    rng = random.Random(seed)
    cols = []
    for _ in range(k):
        perm = list(range(n)); rng.shuffle(perm)
        cols.append([-1 + 2 * (p + rng.random()) / n for p in perm])
    return np.array(cols).T

def build_design(ex: dict) -> dict:
    fac = list((ex.get("factors") or {}).items())
    k = len(fac)
    if not k:
        raise ValueError("experiment has no factors")
    kind = ex.get("design", "fractional")
    info = {"design": kind, "generators": [], "resolution": None}
    if kind == "full":
        X = full_factorial(k, max(len(f[1].get("levels", [0, 0])) for f in fac) if all(len(f[1].get("levels", [])) == 3 for f in fac) else 2)
    elif kind == "fractional":
        X, res, gens = fractional(k, int(ex.get("resolution", 4)))
        info.update(resolution=res if res < 99 else "full", generators=gens)
    elif kind == "pb":
        X = plackett_burman(k); info["resolution"] = 3
    elif kind == "ccd":
        X = ccd(k, int(ex.get("center", 3)))
    elif kind == "lhs":
        X = lhs(k, int(ex.get("runs", max(10, 5 * k))), int(ex.get("seed", 1)))
    else:
        raise ValueError(f"unknown design '{kind}'")
    noise = list((ex.get("noise") or {}).items())
    N = full_factorial(len(noise)) if noise else np.zeros((1, 0))
    info.update(X=X, factors=[n for n, _ in fac], noise=[n for n, _ in noise], N=N)
    return info

def _actual(spec: dict, coded: float):
    lv = spec["levels"]
    if len(lv) == 2:
        lo, hi = float(lv[0]), float(lv[1])
        return lo + (coded + 1) / 2 * (hi - lo)
    if len(lv) == 3 and coded in (-1.0, 0.0, 1.0):
        return float(lv[int(coded) + 1])
    lo, hi = float(min(lv)), float(max(lv))
    return lo + (coded + 1) / 2 * (hi - lo)

# ---------------------------------------------------------------------------------------------------------------------
# responses

def _set(model, sets):
    m = copy.copy(model)
    qs = copy.deepcopy(model.get("quantities") or {})
    for qid, val in sets.items():
        if qid not in qs:
            raise KeyError(f"factor sets unknown quantity {qid}")
        qs[qid] = dict(qs[qid]); qs[qid]["value"] = val; qs[qid].pop("formula", None)
    m["quantities"] = qs
    return m

def simulate(model: dict, ex: dict, fac_values: dict, noise_values: dict) -> dict:
    """Responses for one run at one noise condition, from the quantities and the system model."""
    from . import sysmodel as SM
    facs, noise = ex.get("factors") or {}, ex.get("noise") or {}
    sets = {facs[n]["quantity"]: v for n, v in fac_values.items()}
    sets.update({noise[n]["quantity"]: v for n, v in noise_values.items()})
    m = _set(model, sets)
    R, _ = C.resolve(m)
    out, res = {}, None
    for r in ex.get("responses", []):
        met = r["metric"]
        if met in R:
            rq = R[met]
            out[met] = rq["q"].to(rq["unit"]) if rq["unit"] else rq["q"].v
        else:
            if res is None:
                res = SM.evaluate(m, ex["system_model"], R)
            out[met] = float(res[met])
    return out

def run_table(model: dict, ex: dict) -> dict:
    d = build_design(ex)
    facs, noise = ex.get("factors") or {}, ex.get("noise") or {}
    measured = {}
    for row in ex.get("results", []) or []:
        measured[(int(row["run"]), int(row.get("noise", 1)))] = row
    runs = []
    for i, xr in enumerate(d["X"], 1):
        fv = {n: _actual(facs[n], float(c)) for n, c in zip(d["factors"], xr)}
        cells = []
        for j, nr in enumerate(d["N"], 1):
            nv = {n: _actual(noise[n], float(c)) for n, c in zip(d["noise"], nr)}
            if (i, j) in measured:
                y = {r["metric"]: measured[(i, j)].get(r["metric"]) for r in ex["responses"]}; src = measured[(i, j)].get("test_run", "measured")
            elif ex.get("system_model"):
                y = simulate(model, ex, fv, nv); src = "simulated"
            else:
                y = {r["metric"]: None for r in ex["responses"]}; src = "to run"
            cells.append({"noise": nv, "y": y, "source": src})
        runs.append({"run": i, "coded": [float(c) for c in xr], "factors": fv, "cells": cells})
    d["runs"] = runs
    return d

# ---------------------------------------------------------------------------------------------------------------------
# analysis

def sn_ratio(ys, goal, target=None):
    ys = np.array([y for y in ys if y is not None], dtype=float)
    if not len(ys):
        return None
    if goal == "larger":
        return float(-10 * np.log10(np.mean(1.0 / np.maximum(ys, 1e-12) ** 2)))
    if goal == "smaller":
        return float(-10 * np.log10(np.mean(ys ** 2)))
    var = float(np.var(ys, ddof=1)) if len(ys) > 1 else 0.0
    return float(10 * np.log10(np.mean(ys) ** 2 / var)) if var > 0 else 99.0

def _terms(k, names, interactions=True):
    t = [((i,), names[i]) for i in range(k)]
    if interactions:
        t += [((i, j), f"{names[i]} x {names[j]}") for i, j in itertools.combinations(range(k), 2)]
    return t

def effects(X: np.ndarray, y: np.ndarray, names: list[str]) -> list[dict]:
    """Two-level effects (mean at + minus mean at -) for main effects and two-factor interactions, with aliases and Lenth's test."""
    X = np.asarray(X, float); y = np.asarray(y, float)
    two = np.all(np.isin(X, (-1.0, 1.0)))
    rows = X if two else X[np.all(np.isin(X, (-1.0, 1.0)), axis=1)]
    yy = y if two else y[np.all(np.isin(X, (-1.0, 1.0)), axis=1)]
    if len(rows) < 2:
        return []
    cols = {}
    for idx, name in _terms(X.shape[1], names):
        c = np.prod(rows[:, list(idx)], axis=1)
        key = tuple(c.astype(int))
        neg = tuple((-c).astype(int))
        if key in cols:
            cols[key]["aliases"].append(name); continue
        if neg in cols:
            cols[neg]["aliases"].append("-" + name); continue
        if abs(c.sum()) == len(c):
            continue   # aliased with the mean
        cols[key] = {"term": name, "aliases": [], "col": c}
    out = []
    for v in cols.values():
        c = v["col"]
        e = float(yy[c > 0].mean() - yy[c < 0].mean())
        out.append({"term": v["term"], "aliases": v["aliases"], "effect": e})
    a = np.array([abs(o["effect"]) for o in out])
    if len(a) >= 3:
        s0 = 1.5 * np.median(a)
        small = a[a < 2.5 * s0]
        pse = 1.5 * np.median(small) if len(small) else s0
        me = _t975(len(a) / 3) * pse
        for o in out:
            o["t"] = o["effect"] / pse if pse > 0 else float("inf")
            o["significant"] = bool(abs(o["effect"]) > me) if pse > 0 else True
        margin = me
    else:
        margin = None
        for o in out:
            o["significant"] = None
    out.sort(key=lambda o: -abs(o["effect"]))
    for o in out:
        o["margin"] = margin
    return out

def surface(X: np.ndarray, y: np.ndarray, names: list[str], goal: str = "larger", target=None) -> dict:
    """Quadratic response surface by least squares; best point on a grid over the coded box."""
    X = np.asarray(X, float); y = np.asarray(y, float); k = X.shape[1]
    def feats(Z):
        Z = np.atleast_2d(Z)
        parts = [np.ones(len(Z))] + [Z[:, i] for i in range(k)] + [Z[:, i] * Z[:, j] for i, j in itertools.combinations(range(k), 2)] + [Z[:, i] ** 2 for i in range(k)]
        return np.column_stack(parts)
    labels = ["1"] + names + [f"{names[i]} x {names[j]}" for i, j in itertools.combinations(range(k), 2)] + [f"{n}^2" for n in names]
    F = feats(X)
    if F.shape[0] < F.shape[1]:
        raise ValueError(f"{F.shape[0]} runs cannot fit {F.shape[1]} terms of a quadratic surface")
    b, *_ = np.linalg.lstsq(F, y, rcond=None)
    pred = F @ b
    ss_res = float(((y - pred) ** 2).sum()); ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
    grid = np.array(list(itertools.product(np.linspace(-1, 1, 11 if k <= 4 else 5), repeat=k)))
    g = feats(grid) @ b
    if goal == "larger":
        i = int(np.argmax(g))
    elif goal == "smaller":
        i = int(np.argmin(g))
    else:
        i = int(np.argmin(abs(g - float(target if target is not None else y.mean()))))
    return {"coefficients": dict(zip(labels, [float(v) for v in b])), "r2": r2, "best_coded": grid[i].tolist(), "best_predicted": float(g[i])}

def analyse(model: dict, exid: str) -> dict:
    ex = model["experiments"][exid]
    t = run_table(model, ex)
    names, facs = t["factors"], ex.get("factors") or {}
    X = np.array([r["coded"] for r in t["runs"]])
    out = {"id": exid, "name": ex.get("name", exid), "purpose": ex.get("purpose", "screening"), "design": t["design"], "resolution": t["resolution"],
           "generators": t["generators"], "runs": t["runs"], "n_runs": len(t["runs"]), "n_noise": len(t["N"]), "responses": {}}
    for r in ex.get("responses", []):
        met, goal = r["metric"], r.get("goal", "larger")
        per_run = [[c["y"].get(met) for c in run["cells"]] for run in t["runs"]]
        if any(v is None for row in per_run for v in row):
            out["responses"][met] = {"complete": False, "missing": sum(v is None for row in per_run for v in row)}
            continue
        means = np.array([float(np.mean(row)) for row in per_run])
        res = {"complete": True, "goal": goal, "target": r.get("target"), "mean_by_run": means.tolist()}
        if t["design"] in ("ccd", "lhs"):
            try:
                s = surface(X, means, names, goal, r.get("target"))
                s["best_actual"] = {n: _actual(facs[n], c) for n, c in zip(names, s["best_coded"])}
                res["surface"] = s
            except ValueError as e:
                res["surface_error"] = str(e)
        res["effects"] = effects(X, means, names)
        if t["N"].shape[1] > 0:
            sn = np.array([sn_ratio(row, goal, r.get("target")) for row in per_run])
            sd = np.array([float(np.std(row, ddof=1)) if len(row) > 1 else 0.0 for row in per_run])
            res.update(sn_by_run=sn.tolist(), sd_by_run=sd.tolist(), sn_effects=effects(X, sn, names))
            res["robust"] = _recommend(X, sn, means, names, facs, goal, r.get("target"))
            if ex.get("system_model"):
                res["confirmation"] = _confirm(model, ex, t, res["robust"]["settings"], met, goal, r.get("target"))
        out["responses"][met] = res
    return out

def _level_means(X, v, i):
    return {s: float(v[X[:, i] == s].mean()) for s in (-1.0, 1.0) if (X[:, i] == s).any()}

def _recommend(X, sn, means, names, facs, goal, target):
    """Taguchi two-step: pick each control factor's level by S/N when it matters; factors that move the mean much more
    than the S/N are adjustment factors, used to reach a nominal target."""
    grand_sn, grand_mu = float(sn.mean()), float(means.mean())
    settings, pred_sn, pred_mu, roles = {}, grand_sn, grand_mu, {}
    two = [i for i in range(X.shape[1]) if set(np.unique(X[:, i])) <= {-1.0, 1.0}]
    sn_span = {i: abs(_level_means(X, sn, i).get(1.0, 0) - _level_means(X, sn, i).get(-1.0, 0)) for i in two}
    mu_span = {i: abs(_level_means(X, means, i).get(1.0, 0) - _level_means(X, means, i).get(-1.0, 0)) for i in two}
    top_sn = max(sn_span.values()) if sn_span else 0
    for i in two:
        lm_sn, lm_mu = _level_means(X, sn, i), _level_means(X, means, i)
        best = max(lm_sn, key=lm_sn.get)
        is_adjust = goal == "nominal" and sn_span[i] < 0.2 * top_sn and mu_span[i] > 0
        if is_adjust:
            roles[names[i]] = "adjustment"
            lvl = min(lm_mu, key=lambda s: abs(lm_mu[s] - (target if target is not None else grand_mu)))
        else:
            roles[names[i]] = "robustness" if sn_span[i] >= 0.2 * top_sn else "minor"
            lvl = best
        settings[names[i]] = _actual(facs[names[i]], lvl)
        pred_sn += lm_sn[lvl] - grand_sn
        pred_mu += lm_mu[lvl] - grand_mu
    return {"settings": settings, "roles": roles, "predicted_sn": pred_sn, "predicted_mean": pred_mu,
            "sn_span": {names[i]: sn_span[i] for i in two}, "mean_span": {names[i]: mu_span[i] for i in two}}

def _confirm(model, ex, t, settings, met, goal, target):
    noise = ex.get("noise") or {}
    ys = []
    for nr in t["N"]:
        nv = {n: _actual(noise[n], float(c)) for n, c in zip(t["noise"], nr)}
        ys.append(simulate(model, ex, settings, nv)[met])
    return {"y": ys, "mean": float(np.mean(ys)), "sn": sn_ratio(ys, goal, target), "worst": float(min(ys) if goal == "larger" else max(ys))}

# ---------------------------------------------------------------------------------------------------------------------

def form(model):
    rows = []
    for exid in (model.get("experiments") or {}):
        try:
            a = analyse(model, exid)
        except (ValueError, KeyError) as e:
            rows.append([exid, "error", str(e), "", "", ""]); continue
        rows.append([exid, "design", f"{a['design']}" + (f", resolution {a['resolution']}" if a["resolution"] else "") + (f" ({'; '.join(a['generators'])})" if a["generators"] else ""),
                     f"{a['n_runs']} runs x {a['n_noise']} noise conditions", "", ""])
        for met, r in a["responses"].items():
            if not r.get("complete"):
                rows.append([exid, met, "waiting for results", f"{r['missing']} cells to run", "", ""]); continue
            for e in r["effects"][:10]:
                rows.append([exid, f"{met} effect", e["term"] + (f" (aliased with {', '.join(e['aliases'])})" if e["aliases"] else ""), f"{e['effect']:+.4g}",
                             "significant" if e["significant"] else ("not significant" if e["significant"] is False else ""), f"margin {e['margin']:.3g}" if e.get("margin") else ""])
            if "robust" in r:
                rb = r["robust"]
                for n, v in rb["settings"].items():
                    rows.append([exid, f"{met} robust setting", n, f"{v:g}", rb["roles"][n], f"S/N span {rb['sn_span'][n]:.2f} dB, mean span {rb['mean_span'][n]:.3g}"])
                c = r.get("confirmation")
                rows.append([exid, f"{met} prediction", f"S/N {rb['predicted_sn']:.2f} dB, mean {rb['predicted_mean']:.4g}",
                             f"confirmation: S/N {c['sn']:.2f} dB, mean {c['mean']:.4g}, worst {c['worst']:.4g}" if c else "confirm with a run", "", ""])
            if "surface" in r:
                s = r["surface"]
                rows.append([exid, f"{met} surface", f"R2 {s['r2']:.3f}", ", ".join(f"{k} {v:g}" for k, v in s["best_actual"].items()), f"predicted {s['best_predicted']:.4g}", ""])
    headers = ["Experiment", "Row", "Term or setting", "Value", "Verdict", "Note"]
    return [("DESIGN OF EXPERIMENTS AND ROBUST DESIGN", len(headers))], headers, [8, 22, 40, 30, 14, 30], rows
