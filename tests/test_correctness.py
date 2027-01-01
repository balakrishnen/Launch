"""Engineering-correctness checks: units, and the DX-500 review findings as an acceptance test.

The DX-500 example was fully traceable yet had six physics and consistency errors that two independent
reviews found by hand. The checks must raise each of them, and must go quiet once the model is fixed.
"""
import copy, os, yaml, pytest
from sethread import correctness as C, units as U, schema

DX = os.path.join(os.path.dirname(__file__), "..", "examples", "actuator-dyno", "model.yaml")

@pytest.fixture(scope="module")
def dx():
    return yaml.safe_load(open(DX))

def _titles(fs):
    return [f"{x['rule']}: {x['title']}" for x in fs]

def test_units_convert_and_refuse_mixing():
    assert U.Q.of(382, "rpm").to("rad/s") == pytest.approx(40.0, rel=1e-3)
    assert (0.5 * U.Q.of(100, "g") * U.Q.of(50, "m/s") ** 2).to("J") == pytest.approx(125.0)
    assert U.Q.of(48, "V") * U.Q.of(100, "A") > U.Q.of(4, "kW")
    with pytest.raises(U.UnitError):
        U.Q.of(1, "kg") + U.Q.of(1, "m")
    with pytest.raises(U.UnitError):
        U.Q.of(1, "furlong")

def test_quantities_validate_as_a_kind(dx):
    assert "quantities" in schema.KINDS
    assert not [i for i in schema.validate(dx) if i.level == "error" and i.where.startswith("quantities")]

def test_dx500_review_findings_are_all_raised(dx):
    fs = C.check(dx); t = " | ".join(_titles(fs))
    crit = [x for x in fs if x["severity"] == "critical"]
    # 1. the DUT inertia ignored the reflected rotor: 0.008 typed, 0.109 from the model's own quantities
    assert any(x["rule"] == "conflicts" and "C-01" in x["elements"] and "Q-J-DUT" in x["elements"] for x in crit), t
    # 1b. the two-inertia formula with consistent inputs gives 147 Hz (ceiling 357 Hz); the system model supersedes it
    rc = [x for x in fs if x["rule"] == "recompute" and "R-05" in x["elements"] and "SM-01" in x["elements"]]
    assert rc and "147" in rc[0]["title"] and "357 Hz" in rc[0]["evidence"], t
    # 1c. the system model's load path has steps with no physical interface behind them
    assert any(x["rule"] == "sysmodel" and "P-CPL-P-SHAFT" in x["title"] for x in fs), t
    # 2. 600 Nm asked through a 500 Nm flange
    assert any(x["rule"] == "ratings" and "P-TTX" in x["elements"] for x in fs), t
    # 3. 24 kW corner against a 4.8 kW DUT supply, with no operating envelope
    assert any(x["rule"] == "power" for x in fs), t
    # 4. the slip clutch (1.2 x 250 = 300 Nm) stops the 375 Nm impact test and the 600 Nm TST-01
    assert any(x["rule"] == "limits" and "Q-T-IMPACT-RAL" in x["elements"] for x in crit), t
    assert any(x["rule"] == "limits" and "TST-01" in x["elements"] for x in crit), t
    # 5. 100 g at 50 m/s is 125 J, not the stated 250 J
    assert any(x["rule"] == "quantities" and "Q-E-FRAG" in x["elements"] and "125" in x["title"] for x in crit), t
    # 6. TST-04 covers 0 and 0.5 Nm of a 0.05 to 5 Nm requirement; R-06 critical speed by a torsional modal test
    assert any(x["rule"] == "coverage" and "R-04" in x["elements"] for x in fs), t
    assert any(x["rule"] == "methods" and "R-06" in x["elements"] for x in fs), t
    # the stored 438 Hz is not called stale against the superseded formula: SM-01 is the reference (its stand mode is about 441 Hz)
    assert not any(x["rule"] == "recompute" and "SIM-01" in x["elements"] for x in fs), t
    assert [x["id"] for x in fs] == [f"CF-{i:02d}" for i in range(1, len(fs) + 1)]

def test_fixes_clear_the_critical_findings(dx):
    m = copy.deepcopy(dx)
    # analyses read the shared quantities; the drivetrain is redesigned (80 mm shaft, rigid flexure coupling, stiffer flange)
    m["quantities"]["Q-K-TTX"]["value"] = 1500000
    m["quantities"]["Q-D-SHAFT"]["value"] = 80
    m["quantities"]["Q-K-SHAFT"].pop("value")             # the derived value follows its inputs
    m["quantities"]["Q-K-CPL"]["value"] = 10000000000
    m["constraints"]["C-01"]["inputs"] = {"k_cpl": "Q-K-CPL", "k_ttx": "Q-K-TTX", "k_shaft": "Q-K-SHAFT", "J_load": "Q-J-LOAD", "J_dut": "Q-J-DUT"}
    m["constraints"]["C-02"]["inputs"]["J_dut"] = "Q-J-DUT"
    m["simulations"]["SIM-01"]["outputs"]["f_tors_hz"] = 559
    m["quantities"]["Q-V-FRAG"]["value"] = 71
    m["quantities"]["Q-T-IMPACT-RAL"]["kind"] = "torque"          # impact testing gets its own limiter configuration
    m["tests"]["TST-01"].setdefault("attrs", {})["bypasses"] = ["Q-T-SLIP"]
    fs = C.check(m)
    assert not [x for x in fs if x["severity"] == "critical"], _titles(fs)

def test_form_renders(dx):
    from sethread import forms
    f = forms.form(dx, "correctness")
    assert f["rows"] and f["headers"][0] == "Finding"

def test_a_model_without_quantities_still_checks():
    m = schema.empty_model("x")
    assert C.check(m) == []

EX = os.path.join(os.path.dirname(__file__), "..", "examples")

@pytest.mark.parametrize("ex", sorted(d for d in os.listdir(EX) if d != "actuator-dyno" and os.path.exists(os.path.join(EX, d, "model.yaml"))))
def test_other_examples_raise_no_false_alarms(ex):
    """Guard against noisy rules: the other shipped examples have no known physics errors."""
    fs = C.check(yaml.safe_load(open(os.path.join(EX, ex, "model.yaml"))))
    assert not [x for x in fs if x["severity"] in ("critical", "major")], _titles(fs)

def test_critical_findings_hold_the_gate_until_waived():
    import shutil, tempfile
    from sethread.store import Store
    from sethread import lifecycle
    d = tempfile.mkdtemp(); shutil.copytree(os.path.dirname(DX), os.path.join(d, "dx"))
    st = Store(os.path.join(d, "dx")); m = st.load()
    g = lifecycle.gate_readiness(m, st)["gates"][0]
    assert not g["ready"] and g["blockers"]["correctness"]
    m["meta"]["correctness_waivers"] = {x["key"]: "accepted" for x in C.blocking(C.check(m))}
    g = lifecycle.gate_readiness(m, st)["gates"][0]
    assert not g["blockers"]["correctness"] and [r for r in g["criteria"] if r["key"] == "correctness_critical"][0]["ok"]

def test_correctness_agent_is_independent_and_writes_findings_only():
    from sethread.agents import roles
    r = roles.ROLES["correctness"]
    assert r["kinds"] == ["findings"] and "not seen how it was built" in r["prompt"]
    assert roles.ORDER.index("correctness") < roles.ORDER.index("reviewer")
