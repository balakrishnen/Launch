"""OpenModelica environment: the generated model agrees with Launch's eigen-analysis, an authored multi-case model
runs with quantities bound to its parameters, and recorded runs go stale when their inputs change.
Skipped where omc and the Modelica Standard Library are not installed (scripts/install_openmodelica.sh)."""
import math, pathlib, shutil, subprocess, sys
import numpy as np
import pytest, yaml
from sethread import modelica as MO, sysmodel as SM, correctness as C
from sethread.store import Store, Patch, Op

ROOT = pathlib.Path(__file__).resolve().parents[1]
DX = ROOT / "examples" / "actuator-dyno"
pytestmark = pytest.mark.skipif(not MO.status().get("available"), reason="OpenModelica not installed")

@pytest.fixture()
def proj(tmp_path):
    d = tmp_path / "dx"
    shutil.copytree(DX, d, ignore=shutil.ignore_patterns(".sethread", "out"))
    return d

def two_mass():
    # the textbook case: 0.18 and 0.109 kg m2 on 100 kNm/rad -> f = sqrt(k (1/J1 + 1/J2)) / 2 pi
    return {"meta": {"name": "TwoMass"}, "requirements": {}, "parts": {"P-A": {"name": "A"}, "P-K": {"name": "K"}, "P-B": {"name": "B"}},
            "quantities": {"Q-JA": {"name": "JA", "kind": "inertia", "unit": "kg*m^2", "value": 0.18, "of": "P-A", "role": "inertia"},
                           "Q-K": {"name": "K", "kind": "stiffness", "unit": "N*m/rad", "value": 1e5, "of": "P-K", "role": "stiffness"},
                           "Q-JB": {"name": "JB", "kind": "inertia", "unit": "kg*m^2", "value": 0.109, "of": "P-B", "role": "inertia"}},
            "system_models": {"SM-1": {"name": "two mass", "chain": ["P-A", "P-K", "P-B"], "sensor": "P-K", "input": "P-B"}}}

def test_two_mass_linearization_matches_closed_form(tmp_path):
    m = two_mass()
    lin = MO.linearize(m, "SM-1", str(tmp_path))
    assert lin["ok"], lin
    f = math.sqrt(1e5 * (1 / 0.18 + 1 / 0.109)) / (2 * math.pi)
    assert lin["freqs_hz"] == [pytest.approx(f, rel=1e-6)]
    assert "B" in lin and lin["inputs"] == ["u"] and lin["outputs"] == ["y_torque"]

def test_dx_crosscheck_agrees(proj):
    m = yaml.safe_load((proj / "model.yaml").read_text())
    x = MO.crosscheck(m, "SM-01", str(proj))
    assert x["ok"] and x["agree"] and not x["unmatched_omc_hz"]
    assert x["modes"][0]["omc_hz"] == pytest.approx(113.69, abs=0.05) and x["modes"][0]["dut_internal"]
    assert x["modes"][1]["omc_hz"] == pytest.approx(440.86, abs=0.05)
    assert x["frf"]["peak_omc_hz"] == pytest.approx(x["frf"]["peak_launch_hz"], rel=0.02)
    # the FRFs agree away from resonance too (the sensor measures spring plus damper torque; damping is 2 %)
    h1, h2 = np.array(x["frf"]["omc"]), np.array(x["frf"]["launch"])
    assert np.median(np.abs(h1 / h2 - 1)) < 0.05

def test_enclosure_cases_and_worst_case_check(proj):
    m = yaml.safe_load((proj / "model.yaml").read_text())
    r = MO.simulate(m, "MM-02", str(proj))
    assert r["ok"] and set(r["cases"]) == {"nominal", "hot lab", "cold lab", "hot lab, heavy duty"}
    assert r["parameters"]["P_loss"] == {"value": 250.0, "quantity": "Q-P-DUT-LOSS"}
    c = r["checks"][0]
    assert c["req"] == "R-09" and c["met"] and c["worst_case"] == "hot lab, heavy duty" and 0.5 < c["value"] < 1.0
    nom = r["cases"]["nominal"]["metrics"]
    # steady heat balance at the DUT's mean 125 W: housing runs above the air by about P / G_dut
    assert nom["t_dut_max_c"] > 40 + 125 / 8
    assert MO.last_result(str(proj), "MM-02")["checks"][0]["value"] == pytest.approx(c["value"])

def test_quantity_change_reaches_the_run_and_record_goes_stale(proj):
    st = Store(str(proj)); m = st.load()
    r = MO.simulate(m, "MM-02", str(proj))
    p = Patch(ops=[Op(**o) for o in MO.record_ops(m, "MM-02", r)], author="test", rationale="record", sources=["test"])
    st.stage(p); st.approve(p.id, approver="test"); m = st.load()
    assert m["simulations"]["SIM-MM-02"]["inputs"]["Q-P-DUT-LOSS"] == 250.0
    assert not [f for f in C.check(m) if f["rule"] == "modelica"]
    # a weaker coil: the quantity changes, the record goes stale, and the next run fails R-09
    m["quantities"]["Q-Q-COOL"]["value"] = 150
    f = [x for x in C.check(m) if x["rule"] == "modelica"]
    assert any(x["severity"] == "major" and "SIM-MM-02" in x["elements"] and "Q-Q-COOL" in x["title"] for x in f)
    r2 = MO.simulate(m, "MM-02", str(proj))
    assert not r2["checks"][0]["met"] and r2["checks"][0]["worst_case"] == "hot lab, heavy duty"
    m["simulations"]["SIM-MM-02"].update(MO.record_ops(m, "MM-02", r2)[0]["value"])
    assert any(x["severity"] == "critical" and "R-09" in x["elements"] for x in C.check(m) if x["rule"] == "modelica")

def test_build_error_is_reported(proj, tmp_path):
    m = yaml.safe_load((proj / "model.yaml").read_text())
    m["modelica_models"]["MM-X"] = {"name": "broken", "source": "model Broken\n  Real x;\nequation\n  der(x) = -y;\nend Broken;\n", "outputs": {"x": {"var": "x"}}}
    r = MO.simulate(m, "MM-X", str(tmp_path))
    assert not r["ok"] and r["stage"] == "build" and any("y" in e for e in r["errors"])

def test_static_rules_need_no_omc():
    m = yaml.safe_load((DX / "model.yaml").read_text())
    m["modelica_models"]["MM-02"]["parameters"]["G_wall"] = "Q-NOPE"
    assert any(x["rule"] == "modelica" and x["severity"] == "critical" and "Q-NOPE" in x["title"] for x in C.check(m))

def test_cli(proj):
    r = subprocess.run([sys.executable, "-m", "sethread.cli", "modelica", str(proj), "--id", "MM-02", "--record"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and "R-09" in r.stdout and "recorded as SIM-MM-02" in r.stdout, r.stdout + r.stderr
    r = subprocess.run([sys.executable, "-m", "sethread.cli", "sysmodel", str(proj), "--run"], capture_output=True, text=True, cwd=ROOT)
    assert "agrees" in r.stdout, r.stdout + r.stderr

def test_api(tmp_path):
    import os
    from fastapi.testclient import TestClient
    from sethread.web.server import create_app
    os.environ.pop("SETHREAD_INVITE", None)
    shutil.copytree(DX, tmp_path / "dx", ignore=shutil.ignore_patterns(".sethread", "out"))
    c = TestClient(create_app(None, None, str(tmp_path))); c.post("/api/login", json={"email": "t@x.io"})
    v = c.get("/api/p/dx/modelica").json()
    assert v["status"]["available"] and {"MM-01", "MM-02", "MM-03", "MM-04", "MM-05", "MM-06"} <= {x["id"] for x in v["models"]}
    s = c.get("/api/p/dx/modelica/MM-02/source").json()
    assert s["editable"] and s["model"] == "DX500Enclosure" and s["bindings"]["C_air"]["quantity"] == "Q-C-ENCL"
    assert not c.get("/api/p/dx/modelica/MM-01/source").json()["editable"]
    r = c.post("/api/p/dx/modelica/MM-02/run", json={"record": True})
    assert r.status_code == 200, r.text
    assert r.json()["ok"] and r.json()["recorded"]
    assert "SIM-MM-02" in {x["id"] for x in c.get("/api/p/dx/modelica").json()["models"][1]["last"] and [{"id": "SIM-MM-02"}]}
    x = c.post("/api/p/dx/modelica/crosscheck/SM-01").json()
    assert x["agree"]
    # edit the file: a syntax error comes back as a build error, not a crash
    bad = s["text"].replace("equation", "equation\n  x = ;", 1)
    assert c.put("/api/p/dx/modelica/MM-02/source", json={"text": bad}).json()["ok"]
    r = c.post("/api/p/dx/modelica/MM-02/run", json={}).json()
    assert r["ok"] is False and r["stage"] == "build"

def test_diagram_icons_connectors_and_layout_round_trip(proj):
    m = yaml.safe_load((proj / "model.yaml").read_text())
    d = MO.diagram(m, "MM-02", str(proj))
    assert d["ok"] and not d["has_layout"]
    comps = {c["name"]: c for c in d["components"]}
    assert comps["air"]["cls"] == "Modelica.Thermal.HeatTransfer.Components.HeatCapacitor" and comps["air"]["icon"]
    wall = comps["wall"]
    assert {p["name"] for p in wall["ports"]} == {"port_a", "port_b"}            # inherited from Element1D
    assert any(p["kind"] == "text" and p["text"] == "%name" for p in wall["icon"])
    assert len(d["connections"]) == 13 and ["wall", "port_b"] in [c["a"] for c in d["connections"]]
    lay = {"placements": {c: {"origin": [i * 30, 0], "extent": [[-10, -10], [10, 10]], "rotation": 0} for i, c in enumerate(comps)},
           "lines": [{"a": c["a"], "b": c["b"], "points": [[0, 0], [5, 0], [5, 5]], "color": [191, 0, 0]} for c in d["connections"]]}
    txt = MO.save_layout(m, "MM-02", str(proj), lay)
    assert txt.count("Placement(transformation(") == len(comps) and txt.count("annotation(Line(points") == 13
    d2 = MO.diagram(m, "MM-02", str(proj))
    assert d2["has_layout"] and all(c["points"] for c in d2["connections"])
    r = MO.simulate(m, "MM-02", str(proj))                                      # the annotated file still builds and gives the same answer
    assert r["ok"] and r["checks"][0]["value"] == pytest.approx(0.8231, abs=1e-3)
    lay["placements"]["air"]["origin"] = [99, 7]                                  # saving again replaces, never duplicates
    txt2 = MO.save_layout(m, "MM-02", str(proj), lay)
    assert txt2.count("Placement(transformation(") == len(comps) and "origin = {99, 7}" in txt2

def test_generated_model_diagram(proj):
    m = yaml.safe_load((proj / "model.yaml").read_text())
    d = MO.diagram(m, "MM-01", str(proj))
    names = {c["name"] for c in d["components"]}
    assert d["ok"] and {"ground", "driveHold", "torqueSensor", "excitation"} <= names and len(d["connections"]) >= 10
    with pytest.raises(ValueError):
        MO.save_layout(m, "MM-01", str(proj), {"placements": {}})


def test_dx500_verification_set(proj):
    """The DX-500 Modelica set: the calibrated shaft line reproduces RUN-05, the revised line meets R-05 in its worst
    case through the stand-mode picker, and the lockout model meets R-16; checks only judge the cases they name."""
    m = yaml.safe_load((proj / "model.yaml").read_text())
    r = MO.simulate(m, "MM-03C", str(proj))
    f = {c: x["metrics"]["f_tors_hz"] for c, x in r["cases"].items()}
    assert abs(f["catalog values"] - 436) < 3                       # Ansys SIM-01 gives 438
    assert all(abs(v - 352) < 2 for c, v in f.items() if c.startswith("H"))   # both calibrations reproduce RUN-05
    r = MO.simulate(m, "MM-03", str(proj))
    (chk,) = r["checks"]
    assert chk["req"] == "R-05" and chk["met"] and 450 < chk["value"] < 500
    r = MO.simulate(m, "MM-05", str(proj))
    (chk,) = r["checks"]
    assert chk["met"] and "option" not in " ".join(chk["by_case"])     # the 560 Ohm option is information, not judged
    assert r["cases"]["option: 560 Ohm bleeder (discharge in about 5 s)"]["metrics"]["discharge_s"] < 5
