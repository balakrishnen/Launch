"""Calibrate the model's physics against test data: the inverse problem from physics-informed learning, on Launch's lumped models.

Raissi, Perdikaris & Karniadakis (J. Comput. Phys. 378, 2019) train a network so that it fits the data AND satisfies the
governing equations, and in the inverse setting recover unknown physical parameters from scattered, noisy data. Launch's
models are lumped algebraic physics (requirements.<id>.predict), not PDE fields, so no network is needed: the physics is exact
by construction and only the parameters are unknown. The same objective applies:

    J(theta) = sum_i ((predict(theta; conditions_i) - measured_i) / sigma_meas)^2  +  sum_k ((theta_k - prior_k) / sigma_prior_k)^2
               data misfit                                                         prior (the engineering knowledge in meta.uncertainty)

solved by Levenberg-Marquardt with finite-difference Jacobians, giving the maximum a posteriori parameters, their posterior
standard deviations and correlations (Laplace approximation).

Identifiability first: the follow-up literature (e.g. "The Ill-Posed Foundations of Physics-Informed Neural Networks", 2026)
shows these problems can have infinitely many minimisers. Here that is checked directly: the scaled Jacobian's singular values
say how many parameter combinations the data can pin down. Sixteen brew-time runs at the same conditions identify ONE
combination (volume / (power x efficiency) for BrewMaster), so freeing three parameters would just trade them against each
other; the report names the combination and asks for runs at different conditions (mains voltage, inlet temperature) or a
direct measurement, instead of returning a confident wrong answer.

Per-run conditions: test_runs.<id>.conditions = {"UC-01.mains_v": 108, "UC-01.inlet_temp_c": 12} override nominals for that run."""
from __future__ import annotations
import numpy as np
from . import derivation as DV
from . import montecarlo as MC

def _prior(model, ref):
    spec = ((model.get("meta") or {}).get("uncertainty") or {}).get(ref) or {}
    nom = DV._value(model, ref)
    draws = MC.sample(spec, nom, 4000, np.random.default_rng(3)) if spec else np.array([nom])
    sd = float(np.std(draws)) or abs(nom) * 0.05 or 1.0
    return float(np.mean(draws)) if spec.get("dist") in ("triangular", "uniform") else nom, sd

def _runs(model, var):
    out = []
    for k, r in model.get("test_runs", {}).items():
        v = (r.get("metrics") or {}).get(var)
        if isinstance(v, (int, float)): out.append((k, float(v), r.get("conditions") or {}))
    return out

def _predict(model, expr, theta: dict, cond: dict) -> float:
    vals = {**theta, **{k: float(v) for k, v in cond.items()}}
    y, _ = MC._vec(model, expr, {k: np.array([v]) for k, v in vals.items()}, 1)
    return float(y[0])

def calibrate(model, rid: str, free: list[str] | None = None, sigma_meas: float | None = None, iters: int = 60) -> dict:
    req = model["requirements"][rid]; spec = req.get("predict") or {}
    if not spec.get("expr"): raise ValueError(f"{rid} has no prediction to calibrate")
    var, op, limit = DV.limit(req)
    runs = _runs(model, var)
    if len(runs) < 2: raise ValueError(f"{rid}: fewer than two test runs record {var}")
    refs = list(dict.fromkeys(m.group(1) for m in DV.REF.finditer(spec["expr"])))
    unc = (model.get("meta") or {}).get("uncertainty") or {}
    free = free or [r for r in refs if r in unc]
    if not free: raise ValueError(f"{rid}: no uncertain parameters to calibrate; add them to meta.uncertainty")
    pri = {r: _prior(model, r) for r in free}; mu0 = np.array([pri[r][0] for r in free]); sd0 = np.array([pri[r][1] for r in free])
    y = np.array([v for _, v, _ in runs])
    smeas = sigma_meas or max(float(np.std(y, ddof=1)), 1e-9 + abs(float(np.mean(y))) * 0.005)
    fixed = lambda th: dict(zip(free, th))
    pred = lambda th: np.array([_predict(model, spec["expr"], fixed(th), c) for _, _, c in runs])
    def resid(th): return np.concatenate([(pred(th) - y) / smeas, (th - mu0) / sd0])
    def jac(th):
        r0 = resid(th); J = np.zeros((len(r0), len(th)))
        for k in range(len(th)):
            h = sd0[k] * 1e-3; t = th.copy(); t[k] += h; J[:, k] = (resid(t) - r0) / h
        return J
    th = mu0.copy(); lam = 1e-2; cost = float(resid(th) @ resid(th))
    for _ in range(iters):
        r = resid(th); J = jac(th); A = J.T @ J; g = J.T @ r
        step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
        t2 = th + step; c2 = float(resid(t2) @ resid(t2))
        if c2 < cost: th, cost, lam = t2, c2, lam / 3
        else: lam *= 5
        if np.linalg.norm(step / sd0) < 1e-6: break
    # identifiability from the data alone: singular values of the data Jacobian in prior-sd units
    Jd = jac(th)[: len(runs)] * sd0
    sv = np.linalg.svd(Jd, compute_uv=False) if Jd.size else np.array([])
    rank = int(np.sum(sv > sv[0] * 1e-3)) if len(sv) and sv[0] > 0 else 0
    _, _, Vt = np.linalg.svd(Jd) if Jd.size else (None, None, np.eye(len(free)))
    combo = {free[k]: float(Vt[0][k]) for k in range(len(free))} if len(free) else {}
    J = jac(th); cov = np.linalg.inv(J.T @ J); sd = np.sqrt(np.diag(cov)); corr = cov / np.outer(sd, sd)
    shrink = 1 - sd / sd0
    y0, y1 = pred(mu0), pred(th)
    conds = {tuple(sorted(c.items())) for _, _, c in runs}
    params = [{"ref": r, "prior": float(mu0[k]), "prior_sd": float(sd0[k]), "map": float(th[k]), "sd": float(sd[k]), "shift_sd": float((th[k] - mu0[k]) / sd0[k]),
               "learned": float(shrink[k]), "basis": (unc.get(r) or {}).get("basis", "")} for k, r in enumerate(free)]
    verdict = []
    if rank < len(free):
        verdict.append(f"the data identify {rank} of {len(free)} parameters: {len(conds)} distinct test condition set(s), so only the combination "
                       + " ".join(f"{'+' if w >= 0 else '-'}{abs(w):.2f}·{r}" for r, w in sorted(combo.items(), key=lambda kv: -abs(kv[1])) if abs(w) > 0.05)
                       + " (in prior-sd units) is pinned down; the rest is the prior. Two different explanations fit the data equally well. "
                       + "Record each run's conditions (test_runs.conditions) for " + ", ".join(free[:4]) + (", ..." if len(free) > 4 else "")
                       + ", run at other conditions, or measure one parameter directly, then calibrate again")
    for p in params:
        if abs(p["shift_sd"]) > 2: verdict.append(f"{p['ref']} moves {p['shift_sd']:+.1f} prior sd from {p['prior']:.4g} to {p['map']:.4g}: the prior assumption is probably wrong")
    return {"req": rid, "var": var, "op": op, "limit": limit, "expr": spec["expr"], "n_runs": len(runs), "sigma_meas": smeas, "measured_mean": float(y.mean()),
            "before": {"mean": float(y0.mean()), "rms": float(np.sqrt(np.mean((y0 - y) ** 2)))}, "after": {"mean": float(y1.mean()), "rms": float(np.sqrt(np.mean((y1 - y) ** 2)))},
            "params": params, "correlation": {free[i]: {free[j]: float(corr[i, j]) for j in range(len(free))} for i in range(len(free))},
            "singular_values": [float(s) for s in sv], "identifiable": rank, "free": free, "verdict": verdict, "conditions": len(conds)}

def apply_ops(model, result: dict, only: list[str] | None = None):
    """Model changes that adopt the calibration: nominal values to the MAP estimate, uncertainty to the posterior sd. Returned
    as Ops plus a meta.uncertainty update for the caller to stage and review."""
    from .store import Op
    ops, unc = [], dict((model.get("meta") or {}).get("uncertainty") or {})
    for p in result["params"]:
        if only and p["ref"] not in only: continue
        if p["learned"] < 0.2: continue                      # the data taught little: keep the engineering prior
        head, _, key = p["ref"].partition(".")
        for kind, bag in (("use_cases", "params"), ("parts", "attrs"), ("constraints", "inputs")):
            if head in model.get(kind, {}):
                cur = dict(model[kind][head].get(bag) or {}); cur[key] = round(p["map"], 6); ops.append(Op("update", kind, head, {bag: cur})); break
        unc[p["ref"]] = {"dist": "normal", "sd": round(p["sd"], 6), "basis": f"calibrated to {result['n_runs']} runs of {result['var']} ({result['req']}); was: {p['basis'] or 'prior'}"}
    return ops, unc
