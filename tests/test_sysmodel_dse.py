"""System model, Modelica export and design-space exploration on the DX-500 drivetrain.

The acceptance story: with the actuator's gearbox flexible, the lowest mode lives inside the actuator
(about 114 Hz at 80 kNm/rad) and the stand's own mode sits above it (about 440 Hz). Swept over the
uncertain gearbox stiffness, the original disc-pack line is not robust to 400 Hz; a bellows line is the
cheapest robust design, and removing the couplings buys bandwidth at the price of alignment tolerance.
"""
import copy, os, yaml, pytest
from sethread import sysmodel as SM, modelica as MO, dse, correctness as C

DX = os.path.join(os.path.dirname(__file__), "..", "examples", "actuator-dyno", "model.yaml")

@pytest.fixture(scope="module")
def dx():
    return yaml.safe_load(open(DX))

def test_two_mass_matches_hand_calculation():
    m = {"parts": {"A": {}, "B": {}}, "requirements": {},
         "quantities": {"QA": {"name": "a", "kind": "inertia", "role": "inertia", "of": "A", "value": 0.18, "unit": "kg*m^2"},
                        "QK": {"name": "k", "kind": "stiffness", "role": "stiffness", "of": "B", "value": 58130, "unit": "Nm/rad"},
                        "QB": {"name": "b", "kind": "inertia", "role": "inertia", "of": "B", "value": 0.0}},
         "system_models": {"S": {"name": "two mass", "chain": ["A", "B"]}}}
    m["quantities"]["QB"] = {"name": "b", "kind": "inertia", "role": "inertia", "of": "B", "value": 0.0, "unit": "kg*m^2"}
    m["parts"]["C"] = {}
    m["quantities"]["QC"] = {"name": "c", "kind": "inertia", "role": "inertia", "of": "C", "value": 0.109, "unit": "kg*m^2"}
    m["system_models"]["S"]["chain"] = ["A", "B", "C"]
    r = SM.evaluate(m, "S")
    assert r["lowest_mode_hz"] == pytest.approx(147.2, rel=0.01)   # the paper's formula with the corrected inertia

def test_dx500_modes_separate_the_actuator_from_the_stand(dx):
    r = SM.evaluate(dx, "SM-01")
    first, stand = r["modes"][0], r["lowest_stand_mode_hz"]
    assert 100 < first["f_hz"] < 130 and first["dut_internal_share"] > 0.5
    assert 400 < stand < 480
    assert any(abs(p - first["f_hz"]) / first["f_hz"] < 0.08 for p in r["frf"]["peaks_hz"])   # the actuator mode is what the flange sees
    assert r["checks"] == [{"req": "R-05", "metric": "lowest_stand_mode_hz", "value": pytest.approx(stand), "op": ">=", "limit": 400.0, "met": True}]
    assert set(r["net"]["used"]) >= {"Q-J-LOAD", "Q-K-CPL", "Q-K-SHAFT", "Q-K-TTX", "Q-K-GEAR", "Q-J-ROTOR", "Q-N-RAL"}

def test_rigid_gearbox_reproduces_the_screening_bound(dx):
    m = copy.deepcopy(dx)
    del m["quantities"]["Q-K-GEAR"]
    r = SM.evaluate(m, "SM-01")
    assert r["lowest_mode_hz"] < 160 and r["checks"][0]["met"] is False   # the whole DUT moves as one: no stand-only mode below it

def test_modelica_export_uses_the_quantities(dx):
    txt = MO.generate(dx, "SM-01")
    assert txt.startswith("within ;") and "end DX_500_SM_01;" in txt
    for q in ("Q-K-CPL", "Q-K-SHAFT", "Q-K-TTX", "Q-K-GEAR", "Q-J-ROTOR"):
        assert q in txt
    assert txt.count("Components.Inertia ") == len(SM.build(dx, dx["system_models"]["SM-01"])["nodes"])
    assert "Sensors.TorqueSensor torqueSensor" in txt and txt.count("connect(") >= 12

def test_design_space_finds_the_robust_cheapest_and_the_trade(dx):
    r = dse.explore(dx, "DS-01")
    assert r["n"] == 96 and r["scenarios"] == 3 and 0 < r["n_feasible"] < r["n"]
    disc = [d for d in r["designs"] if d["design"]["coupling"] == "disc-pack"]
    assert not any(d["feasible"] for d in disc)                       # not robust to a soft gearbox
    assert all(d["fails"] == ["R-05"] for d in disc)
    at_req = [c for c in r["requirement_cost"] if c["is_requirement"]][0]
    assert at_req["cheapest"]["coupling"] == "bellows"
    below = [c for c in r["requirement_cost"] if c["level"] <= 350]
    assert below and all(c["cheapest"]["coupling"] == "disc-pack" for c in below)   # what 400 Hz costs over 350 Hz
    couplings = {d["design"]["coupling"] for d in r["pareto"]}
    assert {"bellows", "direct-flange"} <= couplings                   # cheapest robust vs highest bandwidth, tolerance traded away
    assert r["pick"] and r["pick"]["design"]["coupling"] in couplings

def test_infeasible_space_names_the_blocking_requirement(dx):
    m = copy.deepcopy(dx)
    m["requirements"]["R-05"]["attr"] = "f_tors_hz >= 5000"
    r = dse.explore(m, "DS-01")
    assert r["n_feasible"] == 0 and r["blocking"] == {"R-05": 96} and r["pick"] is None

def test_forms_render(dx):
    from sethread import forms
    for name in ("system_model", "design_space"):
        f = forms.form(dx, name)
        assert f["rows"], name

def test_correctness_api_waive_and_quantity_status(tmp_path):
    import shutil
    from fastapi.testclient import TestClient
    from sethread.web.server import create_app
    os.environ.pop("SETHREAD_INVITE", None)
    shutil.copytree(os.path.dirname(DX), tmp_path / "dx")
    c = TestClient(create_app(None, None, str(tmp_path))); c.post("/api/login", json={"email": "t@x.io"})
    v = c.get("/api/p/dx/correctness").json()
    assert v["summary"]["critical"] >= 5 and v["system_models"][0]["modes"][0]["dut"] is True and v["design_spaces"][0]["n"] == 96
    q = {x["id"]: x for x in v["quantities"]}
    assert q["Q-J-DUT"]["status"] == "derived" and q["Q-J-DUT"]["value"] == pytest.approx(0.109, rel=0.01)
    assert "C-01" in q["Q-J-DUT"]["used_by"] and "SM-01" in q["Q-K-GEAR"]["used_by"] and "DS-01 (uncertain)" in q["Q-K-GEAR"]["used_by"]
    crit = [f for f in v["findings"] if f["severity"] == "critical"][0]
    assert c.post("/api/p/dx/correctness/waive", json={"key": crit["key"], "reason": "accepted for concept review"}).json()["ok"]
    v2 = c.get("/api/p/dx/correctness").json()
    assert v2["summary"]["waived"] == 1 and v2["summary"]["critical"] == v["summary"]["critical"] - 1
    r = c.post("/api/p/dx/quantity/Q-K-GEAR/status", json={"status": "sourced", "source": "actuator team datasheet", "value": 95000})
    assert r.status_code == 200, r.text
    q2 = {x["id"]: x for x in c.get("/api/p/dx/correctness").json()["quantities"]}
    assert q2["Q-K-GEAR"]["status"] == "sourced" and q2["Q-K-GEAR"]["value"] == 95000
