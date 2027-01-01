"""Design of experiments and robust parameter design.

Checked against known answers: effects of a planted linear model, the alias structure of standard
fractional factorials, Plackett-Burman orthogonality, Taguchi S/N definitions, a quadratic surface,
and on the DX-500 a robust design whose confirmation run agrees with its prediction.
"""
import copy, os, yaml, numpy as np, pytest
from sethread import doe, correctness as C

DX = os.path.join(os.path.dirname(__file__), "..", "examples", "actuator-dyno", "model.yaml")

@pytest.fixture(scope="module")
def dx():
    return yaml.safe_load(open(DX))

def test_effects_recover_a_planted_model():
    X = doe.full_factorial(3)
    y = 10 + 3 * X[:, 0] - 2 * X[:, 1] + 1.5 * X[:, 0] * X[:, 1]
    e = {x["term"]: x["effect"] for x in doe.effects(X, y, ["A", "B", "C"])}
    assert e["A"] == pytest.approx(6) and e["B"] == pytest.approx(-4) and e["A x B"] == pytest.approx(3) and abs(e["C"]) < 1e-12

def test_fractional_designs_have_the_textbook_resolution_and_aliases():
    X, res, gens = doe.fractional(4, 4)
    assert X.shape == (8, 4) and res == 4 and gens == ["D = ABC"]
    al = {x["term"]: x["aliases"] for x in doe.effects(X, np.arange(8.0), list("ABCD"))}
    assert al["A x B"] == ["C x D"]                     # resolution IV: two-factor interactions aliased in pairs
    X3, res3, _ = doe.fractional(7, 3)
    assert X3.shape == (8, 7) and res3 == 3
    assert doe.fractional(5, 5)[0].shape == (16, 5)      # 2^(5-1), resolution V

def test_plackett_burman_is_orthogonal_and_balanced():
    X = doe.plackett_burman(11)
    assert X.shape == (12, 11)
    assert np.allclose(X.T @ X, 12 * np.eye(11)) and np.allclose(X.sum(axis=0), 0)

def test_lenth_flags_only_the_real_effects():
    X = doe.full_factorial(4)
    rng = np.random.default_rng(3)
    y = 50 + 8 * X[:, 0] + 5 * X[:, 2] + rng.normal(0, 0.3, len(X))
    sig = {x["term"] for x in doe.effects(X, y, list("ABCD")) if x["significant"]}
    assert sig == {"A", "C"}

def test_signal_to_noise_definitions():
    assert doe.sn_ratio([10, 10], "larger") == pytest.approx(20.0)
    assert doe.sn_ratio([0.1, 0.1], "smaller") == pytest.approx(20.0)
    assert doe.sn_ratio([9, 11], "nominal") == pytest.approx(10 * np.log10(100 / 2))

def test_surface_fits_a_quadratic_and_finds_its_peak():
    X = doe.ccd(2, 3)
    y = 5 + 2 * X[:, 0] - 3 * X[:, 0] ** 2 + X[:, 1]
    s = doe.surface(X, y, ["a", "b"], "larger")
    assert s["r2"] == pytest.approx(1.0) and s["best_coded"][1] == pytest.approx(1.0) and s["best_coded"][0] == pytest.approx(0.4, abs=0.11)

def test_dx500_robust_design(dx):
    a = doe.analyse(dx, "EX-01")
    assert a["design"] == "fractional" and a["resolution"] == 4 and a["n_runs"] == 8 and a["n_noise"] == 4
    r = a["responses"]["lowest_stand_mode_hz"]
    top = r["sn_effects"][0]
    assert top["term"] == "coupling_k" and top["significant"]           # the coupling decides robustness
    rb = r["robust"]
    assert rb["settings"]["coupling_k"] == 1200000 and rb["roles"]["coupling_k"] == "robustness"
    c = r["confirmation"]
    assert abs(c["sn"] - rb["predicted_sn"]) < 1.5                     # prediction confirmed within 1.5 dB
    assert c["worst"] > 400                                             # meets R-05 across every noise condition

def test_dx500_response_surface(dx):
    s = doe.analyse(dx, "EX-02")["responses"]["lowest_stand_mode_hz"]["surface"]
    assert s["r2"] > 0.98 and s["best_actual"] == {"shaft_d": 90.0, "coupling_k": 1200000.0}

def test_physical_experiment_waits_for_results_then_analyses(dx):
    m = copy.deepcopy(dx)
    ex = m["experiments"]["EX-02"]; ex.pop("system_model"); ex["design"] = "full"
    a = doe.analyse(m, "EX-02")
    assert a["responses"]["lowest_stand_mode_hz"] == {"complete": False, "missing": 4}
    ex["results"] = [{"run": i + 1, "lowest_stand_mode_hz": v, "test_run": f"RUN-{i + 1}"} for i, v in enumerate([400, 700, 430, 760])]
    r = doe.analyse(m, "EX-02")["responses"]["lowest_stand_mode_hz"]
    e = {x["term"]: x["effect"] for x in r["effects"]}
    assert e["shaft_d"] == pytest.approx(315) and e["coupling_k"] == pytest.approx(45)   # standard order: the first factor changes fastest

def test_correctness_flags_bad_experiments(dx):
    m = copy.deepcopy(dx)
    m["experiments"]["EX-01"]["noise"]["gear_k"]["quantity"] = "Q-NOPE"
    m["experiments"]["EX-02"]["design"] = "fractional"
    t = [x["title"] for x in C.check(m) if x["rule"] == "experiments"]
    assert any("Q-NOPE" in x for x in t) and any("two levels" in x for x in t)

def test_form_renders(dx):
    from sethread import forms
    assert forms.form(dx, "doe")["rows"]
