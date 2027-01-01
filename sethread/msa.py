"""Measurement system analysis: crossed gauge R&R by ANOVA (AIAG MSA, 4th ed.).

    msa_studies:
      MSA-01:
        name: Peak torque gauge R&R
        test: TST-17
        req: R-19                      # its attr gives the %GRR limit (grr_pct <= 10)
        characteristic: peak torque
        unit: Nm
        tolerance: 30                  # USL - LSL; %GRR is reported against it and against total variation
        data:                          # operator -> part -> repeated readings
          A: {P1: [368.2, 368.4, 368.1], P2: [...]}

Variance components (repeatability, reproducibility with the operator-by-part interaction when it is
significant, part variation), %GRR of total variation and of tolerance, the number of distinct categories,
and the AIAG verdict (under 10 % acceptable, 10 to 30 % marginal, over 30 % not acceptable).
"""
from __future__ import annotations
import math
import numpy as np
from . import correctness as C

def _betacf(a, b, x):
    # continued fraction for the regularized incomplete beta (Numerical Recipes 6.4)
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > 1e-300 else 1e-300); h = d
    for m in range(1, 300):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1 + aa * d; d = 1 / (d if abs(d) > 1e-300 else 1e-300)
            c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
            h *= d * c
        if abs(d * c - 1) < 3e-14:
            break
    return h

def _ibeta(a, b, x):
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    return bt * _betacf(a, b, x) / a if x < (a + 1) / (a + b + 2) else 1 - bt * _betacf(b, a, 1 - x) / b

def f_pvalue(F, d1, d2):
    """Upper-tail probability of the F distribution."""
    if F <= 0: return 1.0
    return 1 - _ibeta(d1 / 2, d2 / 2, d1 * F / (d1 * F + d2))

def grr(data: dict, alpha_interaction: float = 0.05) -> dict:
    ops = sorted(data)
    parts = sorted({p for o in ops for p in data[o]})
    r = min(len(data[o][p]) for o in ops for p in parts)
    o_, p_ = len(ops), len(parts)
    if p_ < 2 or o_ < 2 or r < 2:
        raise ValueError(f"a crossed study needs at least 2 parts, 2 operators and 2 repeats (has {p_}, {o_}, {r})")
    Y = np.array([[data[o][p][:r] for p in parts] for o in ops], float)   # operators x parts x repeats
    gm = Y.mean()
    mo, mp, mop = Y.mean(axis=(1, 2)), Y.mean(axis=(0, 2)), Y.mean(axis=2)
    ss_o = p_ * r * ((mo - gm) ** 2).sum()
    ss_p = o_ * r * ((mp - gm) ** 2).sum()
    ss_op = r * ((mop - mo[:, None] - mp[None, :] + gm) ** 2).sum()
    ss_e = ((Y - mop[:, :, None]) ** 2).sum()
    df_o, df_p, df_op, df_e = o_ - 1, p_ - 1, (o_ - 1) * (p_ - 1), o_ * p_ * (r - 1)
    ms_o, ms_p, ms_op, ms_e = ss_o / df_o, ss_p / df_p, ss_op / df_op, ss_e / df_e
    p_int = f_pvalue(ms_op / ms_e, df_op, df_e) if ms_e > 0 else 0.0
    interaction = p_int < alpha_interaction
    if not interaction:   # pool the interaction into repeatability, as AIAG does when it is not significant
        ms_e = (ss_op + ss_e) / (df_op + df_e); ms_op = ms_e
    v_rep = ms_e
    v_int = max(0.0, (ms_op - ms_e) / r) if interaction else 0.0
    v_op = max(0.0, (ms_o - ms_op) / (p_ * r))
    v_part = max(0.0, (ms_p - ms_op) / (o_ * r))
    v_grr = v_rep + v_op + v_int
    v_tot = v_grr + v_part
    return {"p_interaction": p_int, "parts": p_, "operators": o_, "repeats": r, "interaction_significant": bool(interaction),
            "sd_repeatability": math.sqrt(v_rep), "sd_reproducibility": math.sqrt(v_op + v_int), "sd_grr": math.sqrt(v_grr),
            "sd_part": math.sqrt(v_part), "sd_total": math.sqrt(v_tot),
            "pct_grr_total": 100 * math.sqrt(v_grr / v_tot) if v_tot > 0 else float("inf"),
            "ndc": int(1.41 * math.sqrt(v_part) / math.sqrt(v_grr)) if v_grr > 0 else 99}

def analyse(model: dict, sid: str) -> dict:
    st = model["msa_studies"][sid]
    g = grr(st["data"])
    tol = st.get("tolerance")
    g["pct_grr_tolerance"] = 100 * 6 * g["sd_grr"] / tol if tol else None
    lim = 10.0
    if st.get("req"):
        for _, key, op, v in C._req_limits(model, [st["req"]]):
            if op in ("<=", "<"): lim = v
    basis = g["pct_grr_tolerance"] if g["pct_grr_tolerance"] is not None else g["pct_grr_total"]
    g.update(id=sid, name=st.get("name", sid), unit=st.get("unit", ""), req=st.get("req"), test=st.get("test"), limit=lim, basis=basis,
             meets=basis <= lim, aiag="acceptable" if basis < 10 else "marginal" if basis <= 30 else "not acceptable", ndc_ok=g["ndc"] >= 5)
    return g

def form(model):
    rows = []
    for sid in (model.get("msa_studies") or {}):
        try:
            a = analyse(model, sid)
        except (ValueError, KeyError) as e:
            rows.append([sid, "error", str(e), "", ""]); continue
        u = a["unit"]
        rows.append([sid, "study", f"{a['parts']} parts x {a['operators']} operators x {a['repeats']} repeats", "operator x part interaction " + ("significant" if a["interaction_significant"] else "pooled"), a.get("test") or ""])
        rows.append([sid, "repeatability (EV)", f"sigma {a['sd_repeatability']:.3g} {u}", "", ""])
        rows.append([sid, "reproducibility (AV)", f"sigma {a['sd_reproducibility']:.3g} {u}", "", ""])
        rows.append([sid, "gauge R&R", f"sigma {a['sd_grr']:.3g} {u}", f"{a['pct_grr_total']:.1f} % of total variation" + (f", {a['pct_grr_tolerance']:.1f} % of tolerance" if a["pct_grr_tolerance"] is not None else ""),
                     f"{a['aiag']}; " + ("meets" if a["meets"] else "does not meet") + f" {a['req'] or ''} (<= {a['limit']:g} %)"])
        rows.append([sid, "distinct categories", str(a["ndc"]), "AIAG asks for 5 or more", "ok" if a["ndc_ok"] else "too few"])
    headers = ["Study", "Component", "Result", "Basis", "Verdict"]
    return [("MEASUREMENT SYSTEM ANALYSIS: GAUGE R&R", len(headers))], headers, [8, 20, 36, 40, 30], rows
