"""Tolerance stacks, Weibull reliability and gauge R&R checked against known answers, plus the DX-500 cases."""
import math, pathlib, subprocess, sys
import numpy as np
import pytest, yaml
from sethread import tolerance as TOL, reliability as REL, msa as MSA, correctness as C, forms

ROOT = pathlib.Path(__file__).resolve().parents[1]
DX = ROOT / "examples" / "actuator-dyno" / "model.yaml"

def dx():
    return yaml.safe_load(DX.read_text())

# ---------------------------------------------------------------- tolerance

def _stack(contribs, **kw):
    return {"stacks": {"T": {"name": "t", "unit": "mm", "contributors": contribs, **kw}}, "requirements": {}}

def test_stack_worst_case_and_rss_by_hand():
    # a 50 +/- 0.1 block minus a 20 +/- 0.05 slot minus 29.8 +/- 0.03: gap = 0.2
    m = _stack([{"name": "block", "nominal": 50, "tol": 0.1}, {"name": "slot", "nominal": 20, "tol": 0.05, "sens": -1},
                {"name": "pin", "nominal": 29.8, "tol": 0.03, "sens": -1}], lower=0.0, limit=0.4)
    a = TOL.analyse(m, "T")
    assert a["nominal"] == pytest.approx(0.2)
    assert a["worst_min"] == pytest.approx(0.02) and a["worst_max"] == pytest.approx(0.38)
    assert a["rss_3sigma"] == pytest.approx(math.sqrt(0.1**2 + 0.05**2 + 0.03**2))   # normal tol = 3 sigma
    assert a["mc_sigma"] == pytest.approx(a["rss_3sigma"] / 3, rel=0.01)
    assert a["meets_worst_case"] and a["yield"] == 1.0
    assert a["contributors"][0]["name"] == "block" and a["contributors"][0]["share"] == pytest.approx(0.01 / 0.0134, rel=1e-3)

def test_uniform_contributor_sigma():
    a = TOL.analyse(_stack([{"name": "u", "nominal": 0, "tol": 1.0, "dist": "uniform"}]), "T")
    assert a["rss_3sigma"] == pytest.approx(3 / math.sqrt(3))
    assert a["mc_sigma"] == pytest.approx(1 / math.sqrt(3), rel=0.01)

def test_dx_alignment_stack():
    a = TOL.analyse(dx(), "TS-01")
    assert a["upper"] == 0.05 and a["req"] == "R-07"                 # limit taken from R-07's attr
    assert a["worst_max"] == pytest.approx(0.0506, abs=1e-4)         # just over worst case
    assert a["rss_max"] == pytest.approx(0.0349, abs=2e-4)           # inside statistically
    assert not a["meets_worst_case"] and a["meets_rss"] and a["meets_capability"]
    assert a["contributors"][0]["name"].startswith("Adapter plate pilot")   # the pilots dominate
    assert a["contributors"][0]["share"] + a["contributors"][1]["share"] > 0.8

# ---------------------------------------------------------------- reliability

def test_weibull_mle_recovers_parameters():
    rng = np.random.default_rng(3)
    t = 1000 * rng.weibull(2.0, 4000)
    b, e = REL.weibull_mle(t)
    assert b == pytest.approx(2.0, rel=0.04) and e == pytest.approx(1000, rel=0.03)

def test_weibull_censored_recovers_parameters():
    rng = np.random.default_rng(5)
    t = 500 * rng.weibull(3.0, 5000)
    f, s = t[t < 450], np.full((t >= 450).sum(), 450.0)              # Type I censoring at 450
    b, e = REL.weibull_mle(f, s)
    assert b == pytest.approx(3.0, rel=0.05) and e == pytest.approx(500, rel=0.03)

def test_exponential_mle_closed_form():
    # with beta free the MLE is not closed-form, but for beta = 1 data the eta is total time / failures
    f, s = [100, 300, 600], [1000, 1000]
    b, e = REL.weibull_mle(f, s)
    t = np.array(f + s)
    assert e == pytest.approx(((t ** b).sum() / 3) ** (1 / b))

def test_demonstration_classic_answers():
    assert REL.demo_units(0.9, 0.9, beta=1.0) == 22                  # ln(0.1)/ln(0.9) = 21.85
    assert REL.demo_units(0.95, 0.9, beta=1.0) == 45
    assert REL.demo_units(0.9, 0.9, beta=2.0, test_length=2.0) == 6  # Lipson: 0.9^4 per unit
    assert REL.demo_units(0.9, 0.9, beta=1.0, failures_allowed=1) == 38

def test_arrhenius():
    assert REL.arrhenius_af(0.7, 40, 85) == pytest.approx(26.0, rel=0.02)

def test_lower_bound_below_point_and_tightens_with_data():
    rng = np.random.default_rng(9)
    small = list(1000 * rng.weibull(2.0, 6))
    big = list(1000 * rng.weibull(2.0, 400))
    for f in (small, big):
        b, e = REL.weibull_mle(f)
        assert REL.lower_reliability(300, f, [], 0.9) < REL.reliability(300, b, e)
    gap = lambda f: REL.reliability(300, *REL.weibull_mle(f)) - REL.lower_reliability(300, f, [], 0.9)
    assert gap(big) < gap(small) / 3

def test_dx_coupling_life():
    a = REL.analyse(dx(), "LD-01")
    assert a["acceleration_factor"] == pytest.approx(1.5 ** 6)
    assert a["reliability_at_mission"] > 0.9 and a["lower_reliability"] < 0.9 and a["meets"] is False
    assert a["demo"]["units"] == 8

# ---------------------------------------------------------------- gauge R&R

def _synthetic(n_parts=30, n_ops=4, r=3, sd_part=5.0, sd_op=0.4, sd_rep=0.3, seed=1):
    rng = np.random.default_rng(seed)
    parts = rng.normal(100, sd_part, n_parts); ops = rng.normal(0, sd_op, n_ops)
    return {f"O{o}": {f"P{p}": list(parts[p] + ops[o] + rng.normal(0, sd_rep, r)) for p in range(n_parts)} for o in range(n_ops)}

def test_grr_recovers_components():
    g = MSA.grr(_synthetic(n_parts=60, n_ops=8, r=5, seed=2))
    assert g["sd_repeatability"] == pytest.approx(0.3, rel=0.06)
    assert g["sd_reproducibility"] == pytest.approx(0.4, rel=0.35)
    assert g["sd_part"] == pytest.approx(5.0, rel=0.2)

def test_grr_perfect_gauge():
    parts = {f"P{i}": 10.0 + i for i in range(5)}
    d = {o: {p: [v, v + 1e-9] for p, v in parts.items()} for o in ("A", "B")}
    g = MSA.grr(d)
    assert g["pct_grr_total"] < 1e-3 and g["ndc"] >= 5

def test_grr_anova_by_hand():
    # 2 operators x 2 parts x 2 repeats, worked by hand
    d = {"A": {"P1": [1, 3], "P2": [5, 7]}, "B": {"P1": [2, 4], "P2": [6, 8]}}
    g = MSA.grr(d)
    # MS_e = 2 (within-cell var), MS_o = 2, MS_p = 32, MS_op = 0 -> interaction pooled: MS_e = (0 + 8)/(1 + 4) = 1.6
    assert g["sd_repeatability"] == pytest.approx(math.sqrt(1.6))
    assert g["sd_reproducibility"] == pytest.approx(math.sqrt((2 - 1.6) / 4))
    assert g["sd_part"] == pytest.approx(math.sqrt((32 - 1.6) / 4))

def test_f_pvalue():
    assert MSA.f_pvalue(4.0, 1, 10) == pytest.approx(0.0734, abs=5e-4)
    assert MSA.f_pvalue(2.35, 18, 60) == pytest.approx(0.00708, abs=1e-4)

def test_grr_needs_a_crossed_study():
    with pytest.raises(ValueError):
        MSA.grr({"A": {"P1": [1, 2]}})

def test_dx_peak_torque_grr():
    a = MSA.analyse(dx(), "MSA-01")
    assert a["limit"] == 10 and a["meets"] and a["aiag"] == "acceptable" and a["ndc"] >= 5
    assert 6 < a["pct_grr_tolerance"] < 10 and not a["interaction_significant"]

# ---------------------------------------------------------------- integration

def test_correctness_rules():
    m = dx()
    f = [x for x in C.check(m) if x["rule"] == "robustness"]
    titles = " | ".join(x["title"] for x in f)
    assert any(x["severity"] == "major" and "TS-01" in x["elements"] and "worst case" in x["title"] for x in f), titles
    assert any(x["severity"] == "major" and "LD-01" in x["elements"] and "8 units" in x["fix"] for x in f), titles
    assert not any("MSA-01" in x["elements"] for x in f)
    # a bad gauge is critical
    rng = np.random.default_rng(4)
    for o in m["msa_studies"]["MSA-01"]["data"].values():
        for p in o:
            o[p] = [v + rng.normal(0, 3) for v in o[p]]
    assert any(x["severity"] == "critical" and "MSA-01" in x["elements"] for x in C.check(m))

def test_forms_and_cli():
    m = dx()
    for k in ("tolerance", "reliability", "msa"):
        title, headers, widths, rows = forms.FORMS[k][2](m)
        assert rows and len(headers) == len(widths)
    for cmd in ("stack", "life", "grr"):
        r = subprocess.run([sys.executable, "-m", "sethread.cli", cmd, str(DX.parent)], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0 and r.stdout.strip(), r.stderr
