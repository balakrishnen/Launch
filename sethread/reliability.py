"""Reliability: Weibull life analysis of test data, and how many units a demonstration test needs.

    life_data:
      LD-01:
        name: Disc-pack coupling, reversing +/-400 Nm endurance
        item: P-CPL
        unit: cycles
        failures: [3.1e6, 4.6e6, 5.2e6, 7.9e6]
        suspensions: [8.0e6, 8.0e6]                    # units still running when the test stopped
        req: R-17
        target: {reliability: 0.9, mission: 6.3e6, confidence: 0.9}
        demo: {beta: 2.5, test_length: 1.5, failures_allowed: 0}   # test length as a multiple of the mission
        acceleration: {model: inverse_power, s_test: 600, s_use: 400, n: 6}   # optional ALT: or {model: arrhenius, ea_ev, t_use_c, t_test_c}

Weibull parameters by maximum likelihood with right-censoring; lower confidence bounds on reliability at the
mission from the likelihood-ratio interval on the Weibull parameters; B10 life; and the reliability
demonstration plan (Weibayes / Lipson): units needed for a zero- or few-failure test of a given length.
"""
from __future__ import annotations
import math
import numpy as np

# chi-square 1 dof quantiles for two-sided likelihood-ratio bounds, by one-sided confidence
_CHI1 = {0.8: 1.642, 0.9: 2.706, 0.95: 3.841, 0.99: 6.635}

def _loglik(beta, eta, f, s):
    z = np.concatenate([f, s]) / eta
    return float(len(f) * math.log(beta / eta) + (beta - 1) * np.log(f / eta).sum() - (z ** beta).sum())

def weibull_mle(failures, suspensions=()):
    f = np.asarray(failures, float); s = np.asarray(suspensions, float)
    r = len(f)
    if r < 2:
        raise ValueError("Weibull needs at least two failures (use Weibayes with an assumed beta for fewer)")
    t = np.concatenate([f, s]); lf = np.log(f)
    def g(b):
        tb = t ** b
        return float((tb * np.log(t)).sum() / tb.sum() - 1 / b - lf.mean())
    lo, hi = 0.05, 50.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if g(lo) * g(mid) <= 0: hi = mid
        else: lo = mid
    beta = (lo + hi) / 2
    eta = float(((t ** beta).sum() / r) ** (1 / beta))
    return beta, eta

def reliability(t, beta, eta):
    return math.exp(-((t / eta) ** beta))

def b_life(p, beta, eta):
    return eta * (-math.log(1 - p)) ** (1 / beta)

def lower_reliability(mission, failures, suspensions, confidence=0.9):
    """One-sided lower bound on R(mission) by the likelihood-ratio method: the smallest R on the contour
    2(LL_max - LL(beta, eta)) = chi2_1(2C - 1)."""
    f = np.asarray(failures, float); s = np.asarray(suspensions, float)
    b0, e0 = weibull_mle(f, s)
    ll0 = _loglik(b0, e0, f, s)
    crit = _CHI1.get(round(2 * confidence - 1, 2), 2.706) / 2
    worst = reliability(mission, b0, e0)
    for b in np.geomspace(b0 / 4, b0 * 4, 160):
        # for each beta, the eta values on the contour lie either side of the conditional maximum
        t = np.concatenate([f, s])
        e_hat = float(((t ** b).sum() / len(f)) ** (1 / b))
        if _loglik(b, e_hat, f, s) < ll0 - crit:
            continue
        for direction in (-1, 1):
            lo, hi = 0.0, 3.0
            for _ in range(60):
                mid = (lo + hi) / 2
                e = e_hat * math.exp(direction * mid)
                if _loglik(b, e, f, s) >= ll0 - crit: lo = mid
                else: hi = mid
            e = e_hat * math.exp(direction * lo)
            worst = min(worst, reliability(mission, b, e))
    return worst

def demo_units(reliability_target, confidence, beta, test_length=1.0, failures_allowed=0):
    """Units needed so that passing the test demonstrates R at the mission with the confidence.
    Lipson equality: testing L missions long is worth L^beta missions per unit; binomial for allowed failures."""
    Rl = reliability_target ** (test_length ** beta)   # per-unit survival probability over the test if R(mission) = target
    for n in range(1, 100000):
        p = sum(math.comb(n, i) * (1 - Rl) ** i * Rl ** (n - i) for i in range(failures_allowed + 1))
        if p <= 1 - confidence:
            return n
    raise ValueError("demonstration needs more than 100000 units")

def arrhenius_af(ea_ev, t_use_c, t_test_c):
    k = 8.617333e-5
    return math.exp(ea_ev / k * (1 / (t_use_c + 273.15) - 1 / (t_test_c + 273.15)))

def analyse(model: dict, ldid: str) -> dict:
    d = model["life_data"][ldid]
    f, s = list(d.get("failures", [])), list(d.get("suspensions", []))
    acc = d.get("acceleration") or {}
    if acc.get("model") == "arrhenius":
        af = arrhenius_af(acc["ea_ev"], acc["t_use_c"], acc["t_test_c"])
    elif acc.get("model") == "inverse_power":      # stress-life: life ~ S^-n, e.g. torque on a coupling, n from the S-N slope
        af = (float(acc["s_test"]) / float(acc["s_use"])) ** float(acc["n"])
    else:
        af = float(acc.get("factor", 1.0))
    fu, su = [x * af for x in f], [x * af for x in s]   # test time converted to use time
    tg = d.get("target") or {}
    out = {"id": ldid, "name": d.get("name", ldid), "item": d.get("item"), "unit": d.get("unit", ""), "req": d.get("req"),
           "n_failures": len(f), "n_suspensions": len(s), "acceleration_factor": af}
    if len(f) >= 2:
        beta, eta = weibull_mle(fu, su)
        out.update(beta=beta, eta=eta, b10=b_life(0.10, beta, eta), b1=b_life(0.01, beta, eta))
        if tg.get("mission"):
            out["reliability_at_mission"] = reliability(tg["mission"], beta, eta)
            out["lower_reliability"] = lower_reliability(tg["mission"], fu, su, tg.get("confidence", 0.9))
            out["meets"] = out["lower_reliability"] >= tg.get("reliability", 0.9)
    dm = d.get("demo")
    if dm and tg.get("reliability"):
        out["demo"] = {"units": demo_units(tg["reliability"], tg.get("confidence", 0.9), dm.get("beta", out.get("beta", 1.0)), dm.get("test_length", 1.0), dm.get("failures_allowed", 0)),
                       **dm, "test_time": tg.get("mission", 0) * dm.get("test_length", 1.0) / af}
    out["target"] = tg
    return out

def form(model):
    rows = []
    for ldid in (model.get("life_data") or {}):
        try:
            a = analyse(model, ldid)
        except (ValueError, KeyError) as e:
            rows.append([ldid, "error", str(e), "", ""]); continue
        u, tg = a["unit"], a["target"]
        if "beta" in a:
            rows.append([ldid, "Weibull (MLE)", f"beta {a['beta']:.2f}, eta {a['eta']:.4g} {u}", f"{a['n_failures']} failures, {a['n_suspensions']} suspensions", f"B10 {a['b10']:.4g} {u}"])
        if "reliability_at_mission" in a:
            rows.append([ldid, "reliability at the mission", f"R({tg['mission']:g} {u}) = {a['reliability_at_mission']:.3f}", f"lower {tg.get('confidence', 0.9):.0%} bound {a['lower_reliability']:.3f}",
                         ("meets" if a["meets"] else "does not meet") + f" R >= {tg.get('reliability', 0.9):g}"])
        if "demo" in a:
            dm = a["demo"]
            rows.append([ldid, "demonstration plan", f"{dm['units']} units, {dm.get('failures_allowed', 0)} failures allowed", f"each run {dm['test_length']:g} x the mission ({dm['test_time']:.4g} {u} of test time)", f"assumes beta {dm.get('beta')}"])
        if a["acceleration_factor"] != 1.0:
            rows.append([ldid, "acceleration", f"factor {a['acceleration_factor']:.3g}", "test time converted to use time", ""])
    headers = ["Life data", "Analysis", "Result", "Basis", "Verdict"]
    return [("RELIABILITY: WEIBULL AND DEMONSTRATION", len(headers))], headers, [8, 22, 38, 40, 24], rows
